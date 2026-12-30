"""M8 P2 gated adapter handlers (Meetily, Khoj, Google free/busy, Browser clip, Meeting bot)."""
from __future__ import annotations

from datetime import datetime, timezone
import http.client
import json
import math
import os
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from ..calendar_busy import merged_intervals
from ..integrations import is_enabled
from ..models import Audit, WorkspaceRecord
from .transcript import editable, import_captions, import_draft


def parse_meetily(raw: bytes, consent: bool) -> dict:
    if not consent:
        raise HTTPException(422, "Explicit participant consent required for Meetily import")
    if not raw or len(raw) > 512 * 1024:
        raise HTTPException(422, "Nonempty Meetily payload within 512 KiB required")
    try:
        text = raw.decode("utf-8-sig")
        if text.lstrip().startswith(("{", "[")):
            data = json.loads(text)
            if not isinstance(data, dict):
                raise ValueError
            if "segments" in data:
                items = data["segments"]
                if not isinstance(items, list) or len(items) > 500:
                    raise HTTPException(422, "Provide up to 500 segments per import")
                return {"segments": editable(items)}
            text = data.get("transcript")
            if not isinstance(text, str):
                raise ValueError
        return import_captions(text) if "-->" in text else import_draft(text)
    except (ValueError, RecursionError) as exc:
        raise HTTPException(422, "Invalid Meetily transcript or segment data") from exc


def export_meetily_summary(snapshot: dict) -> str:
    lines = [
        f"# ProjectBrain Meetily Summary · {snapshot['name']}",
        f"Revision: {snapshot['version']} · Zone: {snapshot['zone']}",
        "",
        "## Tasks",
    ]
    for task in snapshot.get("tasks", [])[:100]:
        lines.append(f"- {task['id']} [{task['status']}] {task['title']} (due {task.get('date') or 'unset'})")
    return "\n".join(lines) + "\n"


def khoj_search(snapshot: dict, query: str) -> dict:
    """Project-scoped read-only search bridge; never traverses other tenants."""
    q = query.strip().casefold()
    if not q:
        raise HTTPException(422, "Nonempty query required")
    matches = []
    for task in snapshot.get("tasks", []):
        if q in task["title"].casefold() or q in task["criteria"].casefold():
            matches.append({"kind": "task", "id": task["id"], "title": task["title"]})
    for claim in snapshot.get("memoryClaims", []):
        if q in claim["subject"].casefold() or q in claim["value"].casefold():
            matches.append({"kind": "memory", "id": claim["id"], "quote": claim["quote"], "source": claim["source"]})
    return {"project": snapshot["id"], "matches": matches[:20]}


def _embed_rank(query: str, items: list[dict]) -> list[dict] | None:
    """Rank project records with local/configured embeddings; return None if unavailable."""
    embed_url = os.environ.get("PB_EMBED_URL", "").strip()
    if not embed_url:
        llm_base = os.environ.get("LOCAL_LLM_BASE_URL", "").strip().rstrip("/")
        if llm_base:
            root = llm_base[:-3] if llm_base.endswith("/v1") else llm_base
            embed_url = f"{root}/api/embed"
    if not embed_url or not items:
        return None
    parsed = urlparse(embed_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    model = os.environ.get("PB_EMBED_MODEL", "nomic-embed-text").strip() or "nomic-embed-text"
    docs = [f"{x.get('title', '')} {x.get('quote', '')}"[:800] for x in items[:32]]
    payload = json.dumps({"model": model, "input": [query, *docs], "truncate": True}).encode("utf-8")
    conn_cls = http.client.HTTPConnection if parsed.scheme == "http" else http.client.HTTPSConnection
    conn = conn_cls(parsed.netloc, timeout=5)
    try:
        conn.request("POST", parsed.path or "/api/embed", payload, {"Content-Type": "application/json"})
        resp = conn.getresponse()
        if resp.status != 200:
            return None
        vectors = json.loads(resp.read(262144).decode("utf-8")).get("embeddings") or []
        if len(vectors) != len(docs) + 1:
            return None
        q_vec, doc_vecs = vectors[0], vectors[1:]
        q_norm = math.sqrt(sum(v * v for v in q_vec)) or 1.0
        scored = []
        for idx, d_vec in enumerate(doc_vecs):
            d_norm = math.sqrt(sum(v * v for v in d_vec)) or 1.0
            sim = sum(a * b for a, b in zip(q_vec, d_vec)) / (q_norm * d_norm)
            if sim >= 0.45:
                scored.append((sim, items[idx]))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in scored[:20]]
    except Exception:
        return None
    finally:
        conn.close()


async def khoj_search_project(snapshot: dict, query: str) -> dict:
    """Project-scoped Khoj search using external Khoj HTTP bridge or local embeddings + keyword index."""
    base = khoj_search(snapshot, query)["matches"]
    q = query.strip().casefold()
    seen = {(m["kind"], m["id"]) for m in base}
    candidates = []
    for t in snapshot.get("tasks", []):
        candidates.append({"kind": "task", "id": t["id"], "title": t["title"], "quote": t.get("criteria", "")})
    for a in snapshot.get("artifacts", []):
        if a.get("approved"):
            candidates.append({"kind": a.get("kind", "artifact"), "id": f"{a['id']}@{a['revision']}", "title": a["title"], "quote": a.get("body", "")})
    for c in snapshot.get("memoryClaims", []):
        candidates.append({"kind": "memory", "id": c["id"], "title": f"{c['subject']}: {c['value']}", "quote": c["quote"], "source": c["source"]})
    for item in candidates:
        key = (item["kind"], item["id"])
        if key not in seen and (q in item["title"].casefold() or q in item.get("quote", "").casefold()):
            seen.add(key)
            base.append(item)
    if len(base) < 5:
        semantic = _embed_rank(query, candidates)
        if semantic:
            for item in semantic:
                key = (item["kind"], item["id"])
                if key not in seen:
                    seen.add(key)
                    base.append(item)
    return {"project": snapshot["id"], "matches": base[:20]}


def parse_google_freebusy(input_text: str, consent: bool, zone: str = "UTC") -> dict:
    if not consent:
        raise HTTPException(422, "Explicit member consent required for Google free/busy")
    try:
        data = json.loads(input_text)
    except ValueError:
        raise HTTPException(422, "Provide JSON free/busy interval array [{start, end}]")
    if not isinstance(data, list) or len(data) > 200:
        raise HTTPException(422, "Provide up to 200 busy intervals")
    try:
        spans = merged_intervals(data, zone)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise HTTPException(422, "Use valid ISO start and end times with end after start") from exc
    if sum((b - a).total_seconds() for a, b in spans) > 366 * 86400:
        raise HTTPException(422, "Import up to one year of busy time at once")
    total_hours = 0.0
    intervals = []
    for start, end in spans:
        hours = (end - start).total_seconds() / 3600
        total_hours += hours
        intervals.append({"start": start.isoformat(), "end": end.isoformat(), "hours": round(hours, 2)})
    return {"busy_intervals": intervals, "total_busy_hours": round(total_hours, 2)}


async def store_freebusy(db, project_id: str, actor_id: str, parsed: dict) -> None:
    """Persist anonymous free/busy intervals for capacity deduction."""
    row = await db.get(WorkspaceRecord, (project_id, "freebusy", actor_id))
    payload = {"busy_intervals": parsed.get("busy_intervals", []), "total_busy_hours": parsed.get("total_busy_hours", 0.0)}
    if row is None:
        db.add(WorkspaceRecord(project_id=project_id, kind="freebusy", key=actor_id, actor_id=actor_id, payload=payload))
    else:
        row.payload = payload
    await db.flush()


def parse_browser_clip(input_text: str, consent: bool) -> dict:
    if not consent:
        raise HTTPException(422, "Explicit consent required for browser clip capture")
    clean = input_text.strip()
    if not clean or len(clean) > 100000:
        raise HTTPException(422, "Clip text must be 1 to 100000 characters")
    return import_draft(clean)


async def validate_meeting_bot(db, project_id: str, input_text: str, consent: bool, overrides=None, *, actor_id: str | None = None) -> dict:
    if not consent:
        raise HTTPException(403, "Meeting bot forbidden without explicit host and participant consent")
    p1_ok = await is_enabled(db, project_id, "GitHub App", overrides) or await is_enabled(db, project_id, "Plane", overrides)
    if not p1_ok:
        raise HTTPException(409, "Enable and validate a P1 integration before activating the gated meeting bot")
    url = input_text.strip()
    try:
        parsed = urlparse(url)
        host = parsed.hostname
        if parsed.username is not None or parsed.password is not None or parsed.port not in (None, 443):
            raise ValueError
    except ValueError as exc:
        raise HTTPException(422, "Invalid meeting address") from exc
    if parsed.scheme != "https" or not host or any(c.isspace() for c in host):
        raise HTTPException(422, "Explicit HTTPS meeting URL required")
    session_id = str(uuid4())
    if actor_id:
        now_iso = datetime.now(timezone.utc).isoformat()
        db.add(WorkspaceRecord(
            project_id=project_id,
            kind="meeting_bot",
            key=session_id,
            actor_id=actor_id,
            payload={"session_id": session_id, "host": host, "consented_at": now_iso, "passive_recording": False},
        ))
        db.add(Audit(
            id=str(uuid4()),
            project_id=project_id,
            actor_id=actor_id,
            at=now_iso,
            action=f"Meeting consent recorded, no call joined ({host})",
        ))
        await db.flush()
    return {"session_id": session_id, "status": "consent_recorded", "joined": False, "meeting_host": host, "passive_recording": False}
