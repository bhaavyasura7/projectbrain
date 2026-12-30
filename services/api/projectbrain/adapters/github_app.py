"""B25 Read-only GitHub App signed webhook ingestion & delivery deduplication."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import re
from typing import Protocol
import urllib.error
import urllib.request
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from ..evidence import Event as EvidenceModel, gates
from ..integrations import is_enabled
from ..model_policy import lock_project
from ..models import Audit, EvidenceEvent, InboxEvent, Membership, TaskRequirementLink, TaskRow, WorkspaceRecord

REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
TASK_RE = re.compile(r"\b(PB-[A-Za-z0-9_-]+)\b", re.I)


def normalize_repository(repository: str) -> str:
    """Normalize a GitHub HTTPS/SSH URL or owner/repo slug into `owner/repo`."""
    raw = repository.strip()
    if raw.startswith(("https://github.com/", "http://github.com/")):
        raw = raw.split("github.com/", 1)[1]
    elif raw.startswith("git@github.com:"):
        raw = raw.split("git@github.com:", 1)[1]
    elif raw.startswith("github.com/"):
        raw = raw.split("github.com/", 1)[1]
    raw = raw.strip("/")
    parts = [part for part in raw.split("/") if part]
    if len(parts) >= 2:
        owner_name, repo_name = parts[0], parts[1]
        if repo_name.endswith(".git"):
            repo_name = repo_name[:-4]
        raw = f"{owner_name}/{repo_name}"
    if not REPO_RE.fullmatch(raw) or len(raw) > 100:
        raise HTTPException(422, "Enter owner/repo or a https://github.com/owner/repo URL")
    return raw


def verify_signature(secret: str, raw_body: bytes, header: str) -> bool:
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.digest(secret.encode("utf-8"), raw_body, "sha256").hex()
    return hmac.compare_digest(expected, header.strip().lower())


async def bind_repository(db, project_id: str, actor_id: str, repository: str) -> dict:
    repo = normalize_repository(repository)
    existing = await db.scalar(
        select(WorkspaceRecord).where(
            WorkspaceRecord.kind == "github_bind",
            WorkspaceRecord.key == repo,
        )
    )
    if existing and existing.project_id != project_id:
        raise HTTPException(409, "Repository already bound to another project")
    payload = {"repository": repo, "bound_at": datetime.now(timezone.utc).isoformat()}
    if existing:
        existing.payload = payload
    else:
        db.add(WorkspaceRecord(
            project_id=project_id,
            kind="github_bind",
            key=repo,
            actor_id=actor_id,
            payload=payload,
        ))
    await db.flush()
    return payload


def _extract_event(event_type: str, payload: dict) -> tuple[str, str, str, str, str | None]:
    """Extract normalized `(repo, kind, outcome, commit_sha, task_key)` from webhook JSON."""
    repo = ((payload.get("repository") or {}).get("full_name") or "").strip()
    commit = ""
    title_blob = ""
    kind = "CI"
    outcome = "Unknown"

    if event_type == "pull_request":
        pr = payload.get("pull_request") or {}
        merged = bool(pr.get("merged"))
        kind = "PR merged" if merged else "PR open"
        outcome = "Passed"
        commit = ((pr.get("head") or {}).get("sha") or "")[:40]
        title_blob = f"{pr.get('title', '')} {(pr.get('head') or {}).get('ref', '')}"
    elif event_type in ("check_run", "check_suite"):
        obj = payload.get(event_type) or {}
        kind = "CI"
        conclusion = (obj.get("conclusion") or "").lower()
        outcome = "Passed" if conclusion == "success" else ("Failed" if conclusion in ("failure", "timed_out", "cancelled") else "Unknown")
        commit = (obj.get("head_sha") or "")[:40]
        title_blob = obj.get("name") or obj.get("head_branch") or ""
    elif event_type == "push":
        kind = "Commit"
        outcome = "Passed"
        commit = (payload.get("after") or "")[:40]
        head_commit = payload.get("head_commit") or {}
        title_blob = f"{head_commit.get('message', '')} {payload.get('ref', '')}"
    else:
        raise HTTPException(422, "Unsupported GitHub event type")

    m = TASK_RE.search(title_blob)
    task_key = m.group(1).upper() if m else None
    return repo, kind, outcome, commit, task_key


async def ingest_webhook(
    db,
    raw_body: bytes,
    headers: dict[str, str],
    *,
    secret: str | None = None,
    capability_overrides: dict[str, bool] | None = None,
) -> dict:
    """Authenticate, deduplicate, and record read-only GitHub webhook evidence."""
    if len(raw_body) > 65536:
        raise HTTPException(413, "Webhook payload too large")
    cfg_secret = (secret if secret is not None else os.environ.get("PB_GITHUB_WEBHOOK_SECRET", "")).strip()
    sig = headers.get("x-hub-signature-256") or headers.get("X-Hub-Signature-256") or ""
    if not verify_signature(cfg_secret, raw_body, sig):
        raise HTTPException(403, "Invalid GitHub webhook signature")

    delivery = (headers.get("x-github-delivery") or headers.get("X-GitHub-Delivery") or "").strip()
    event_type = (headers.get("x-github-event") or headers.get("X-GitHub-Event") or "").strip()
    if not delivery or len(delivery) > 128 or not event_type:
        raise HTTPException(422, "Missing delivery or event header")

    try:
        data = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise HTTPException(422, "Invalid JSON payload")
    if not isinstance(data, dict):
        raise HTTPException(422, "Webhook payload must be an object")

    repo, kind, outcome, commit, task_key = _extract_event(event_type, data)
    binding = await db.scalar(
        select(WorkspaceRecord).where(WorkspaceRecord.kind == "github_bind", WorkspaceRecord.key == repo)
    )
    if binding is None:
        raise HTTPException(404, "Repository is not bound to any project")

    project_id = binding.project_id
    project = await lock_project(db, project_id)
    if project is None:
        raise HTTPException(404, "Project unavailable")
    if not await is_enabled(db, project_id, "GitHub App", capability_overrides):
        raise HTTPException(403, "GitHub App capability is disabled for this project")

    fp = hashlib.sha256(raw_body).hexdigest()
    prior_inbox = await db.scalar(
        select(InboxEvent).where(
            InboxEvent.project_id == project_id,
            InboxEvent.kind == "github.webhook",
            InboxEvent.external_id == delivery,
        )
    )
    if prior_inbox is not None:
        if prior_inbox.fingerprint != fp:
            raise HTTPException(409, "Delivery ID reused with altered payload")
        return {"status": "duplicate", "delivery": delivery, "project_id": project_id, "evidence_recorded": False}

    owner_member = await db.scalar(
        select(Membership).where(Membership.project_id == project_id, Membership.role == "Owner")
    )
    actor_id = owner_member.user_id if owner_member else binding.actor_id
    now_ts = int(datetime.now(timezone.utc).timestamp())
    db.add(InboxEvent(
        project_id=project_id,
        id=str(uuid4()),
        kind="github.webhook",
        external_id=delivery,
        payload={"event": event_type, "repository": repo, "commit": commit, "kind": kind},
        fingerprint=fp,
        actor_id=actor_id,
        received_at=now_ts,
    ))

    evidence_recorded = False
    if task_key and re.fullmatch(r"[0-9a-f]{40}", commit or ""):
        task = await db.scalar(
            select(TaskRow).where(
                TaskRow.project_id == project_id,
                TaskRow.key == task_key,
                TaskRow.deleted.is_(False),
            )
        )
        # Never bypass requirement scope or auto-complete a task from webhook events.
        if task is not None:
            from ..models import TaskRequirementLink
            link = await db.scalar(
                select(TaskRequirementLink).where(
                    TaskRequirementLink.project_id == project_id,
                    TaskRequirementLink.task_key == task_key,
                )
            )
            if link is not None:
                scope = f"{link.requirement_key}@{link.requirement_revision}"
                ev_id = str(uuid4())
                now_iso = datetime.now(timezone.utc).isoformat()
                db.add(EvidenceEvent(
                    project_id=project_id,
                    delivery=f"github-{delivery}",
                    task_key=task_key,
                    actor_id=actor_id,
                    project_version=project.version + 1,
                    fingerprint=fp,
                    payload={
                        "id": ev_id,
                        "project": project_id,
                        "task": task_key,
                        "revision": task.revision,
                        "scope": scope,
                        "origin": "GitHub App",
                        "repository": repo,
                        "commit": commit,
                        "run": delivery,
                        "detail": f"{kind} observed from {repo}",
                        "outcome": outcome,
                        "kind": kind,
                        "at": now_iso,
                    },
                ))
                project.version += 1
                evidence_recorded = True

    db.add(Audit(
        id=str(uuid4()),
        project_id=project_id,
        actor_id=actor_id,
        at=datetime.now(timezone.utc).isoformat(),
        action=f"GitHub App webhook {event_type} ({repo} · {delivery[:12]})",
    ))
    await db.flush()
    return {
        "status": "accepted",
        "delivery": delivery,
        "project_id": project_id,
        "kind": kind,
        "outcome": outcome,
        "evidence_recorded": evidence_recorded,
    }


class GitHubTransport(Protocol):
    def get_json(self, path: str, *, token: str | None = None) -> dict | list: ...


class HttpxGitHubTransport:
    """Read-only HTTPS transport against api.github.com; tokens are never persisted."""

    def __init__(self, base_url: str = "https://api.github.com"):
        self.base_url = base_url.rstrip("/")

    def get_json(self, path: str, *, token: str | None = None) -> dict | list:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "ProjectBrain-ReadOnly/1.0",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        tok = (token or os.environ.get("PB_GITHUB_TOKEN", "")).strip()
        if tok:
            headers["Authorization"] = f"Bearer {tok}"
        req = urllib.request.Request(f"{self.base_url}{path}", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                return json.loads(resp.read(524288).decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise HTTPException(422, "GitHub access denied or rate limited; supply a read-only token if private") from None
            if exc.code == 404:
                raise HTTPException(404, "GitHub repository not found (or private without token)") from None
            raise HTTPException(502, f"GitHub returned HTTP {exc.code}") from None
        except (OSError, TimeoutError, ValueError):
            raise HTTPException(502, "Unable to reach GitHub API right now") from None


async def sync_repository(
    db,
    project_id: str,
    actor_id: str,
    transport: GitHubTransport,
    *,
    repository: str | None = None,
    token: str | None = None,
    capability_overrides: dict[str, bool] | None = None,
) -> dict:
    """Pull read-only commits, pull requests, and CI workflow runs from GitHub."""
    project = await lock_project(db, project_id)
    if project is None:
        raise HTTPException(404, "Project unavailable")
    if not await is_enabled(db, project_id, "GitHub App", capability_overrides):
        raise HTTPException(403, "GitHub App capability is disabled for this project")

    if repository:
        repo = normalize_repository(repository)
        await bind_repository(db, project_id, actor_id, repo)
    else:
        bound = await db.scalar(
            select(WorkspaceRecord).where(WorkspaceRecord.project_id == project_id, WorkspaceRecord.kind == "github_bind")
        )
        if not bound:
            raise HTTPException(422, "Bind a GitHub repository first")
        repo = bound.key

    repo_info = transport.get_json(f"/repos/{repo}", token=token)
    if not isinstance(repo_info, dict):
        raise HTTPException(502, "Unexpected GitHub repository response")
    commits_raw = transport.get_json(f"/repos/{repo}/commits?per_page=10", token=token)
    pulls_raw = transport.get_json(f"/repos/{repo}/pulls?state=all&per_page=10", token=token)
    try:
        runs_raw = transport.get_json(f"/repos/{repo}/actions/runs?per_page=10", token=token)
    except HTTPException:
        runs_raw = {"workflow_runs": []}

    commits = []
    if isinstance(commits_raw, list):
        for c in commits_raw[:10]:
            msg = str(((c.get("commit") or {}).get("message") or "")).splitlines()[0][:140]
            author = str(((c.get("commit") or {}).get("author") or {}).get("name") or "")[:60]
            date = str(((c.get("commit") or {}).get("author") or {}).get("date") or "")[:20]
            commits.append({"sha": str(c.get("sha") or "")[:40], "message": msg, "author": author, "date": date})

    pulls = []
    if isinstance(pulls_raw, list):
        for pr in pulls_raw[:10]:
            pulls.append({
                "number": pr.get("number"),
                "title": str(pr.get("title") or "")[:140],
                "state": str(pr.get("state") or ""),
                "merged": bool(pr.get("merged_at")),
                "sha": str(((pr.get("head") or {}).get("sha") or ""))[:40],
                "ref": str(((pr.get("head") or {}).get("ref") or ""))[:80],
            })

    runs = []
    wf_list = runs_raw.get("workflow_runs") if isinstance(runs_raw, dict) else []
    if isinstance(wf_list, list):
        for r in wf_list[:10]:
            concl = str(r.get("conclusion") or r.get("status") or "unknown").lower()
            runs.append({
                "id": str(r.get("id") or ""),
                "name": str(r.get("name") or "Workflow")[:100],
                "status": str(r.get("status") or ""),
                "conclusion": concl,
                "sha": str(r.get("head_sha") or "")[:40],
                "branch": str(r.get("head_branch") or "")[:80],
            })

    now_iso = datetime.now(timezone.utc).isoformat()
    summary = {
        "repository": repo,
        "htmlUrl": str(repo_info.get("html_url") or f"https://github.com/{repo}"),
        "defaultBranch": str(repo_info.get("default_branch") or "main"),
        "private": bool(repo_info.get("private", False)),
        "description": str(repo_info.get("description") or "")[:240],
        "syncedAt": now_iso,
        "commits": commits,
        "pulls": pulls,
        "runs": runs,
    }
    row = await db.get(WorkspaceRecord, (project_id, "github_sync", repo))
    if row is None:
        db.add(WorkspaceRecord(project_id=project_id, kind="github_sync", key=repo, actor_id=actor_id, payload=summary))
    else:
        row.payload = summary

    # Record read-only EvidenceEvents for any commits/PRs/CI runs referencing tasks with approved scope.
    links = {
        link.task_key: f"{link.requirement_key}@{link.requirement_revision}"
        for link in (await db.scalars(select(TaskRequirementLink).where(TaskRequirementLink.project_id == project_id))).all()
    }
    tasks_by_key = {
        t.key: t
        for t in (await db.scalars(select(TaskRow).where(TaskRow.project_id == project_id, TaskRow.deleted.is_(False)))).all()
    }
    existing_deliveries = {
        d for d in (await db.scalars(select(EvidenceEvent.delivery).where(EvidenceEvent.project_id == project_id))).all()
    }
    recorded = 0
    candidate_events: list[tuple[str, str, str, str, str, str]] = []
    for c in reversed(commits):
        m = TASK_RE.search(c["message"])
        if m and re.fullmatch(r"[0-9a-f]{40}", c["sha"]):
            candidate_events.append((
                f"ghsync-commit-{c['sha'][:16]}",
                m.group(1).upper(),
                "Commit",
                "Passed",
                c["sha"],
                f"GitHub commit: {c['message']}",
            ))
    for pr in reversed(pulls):
        m = TASK_RE.search(f"{pr['title']} {pr['ref']}")
        if m and re.fullmatch(r"[0-9a-f]{40}", pr["sha"]):
            candidate_events.append((
                f"ghsync-pr-{pr['number']}-{pr['sha'][:12]}",
                m.group(1).upper(),
                "PR merged" if pr["merged"] else "PR open",
                "Passed",
                pr["sha"],
                f"GitHub PR #{pr['number']}: {pr['title']}",
            ))
    for r in reversed(runs):
        m = TASK_RE.search(f"{r['name']} {r['branch']}")
        if m and re.fullmatch(r"[0-9a-f]{40}", r["sha"]):
            outcome = "Passed" if r["conclusion"] == "success" else ("Failed" if r["conclusion"] in ("failure", "timed_out", "cancelled") else "Unknown")
            candidate_events.append((
                f"ghsync-ci-{r['id']}",
                m.group(1).upper(),
                "CI",
                outcome,
                r["sha"],
                f"GitHub CI {r['name']} ({r['conclusion']})",
            ))

    for delivery_id, task_key, kind, outcome, commit_sha, detail in candidate_events:
        if delivery_id in existing_deliveries:
            continue
        t_row = tasks_by_key.get(task_key)
        scope = links.get(task_key)
        if not t_row or not scope:
            continue
        existing_deliveries.add(delivery_id)
        project.version += 1
        recorded += 1
        db.add(EvidenceEvent(
            project_id=project_id,
            delivery=delivery_id,
            task_key=task_key,
            actor_id=actor_id,
            project_version=project.version,
            fingerprint=hashlib.sha256(f"{delivery_id}:{commit_sha}:{outcome}".encode()).hexdigest(),
            payload={
                "id": str(uuid4()),
                "project": project_id,
                "task": task_key,
                "revision": t_row.revision,
                "scope": scope,
                "origin": "GitHub App",
                "repository": repo,
                "commit": commit_sha,
                "run": delivery_id,
                "detail": detail,
                "outcome": outcome,
                "kind": kind,
                "at": now_iso,
            },
        ))

    db.add(Audit(
        id=str(uuid4()),
        project_id=project_id,
        actor_id=actor_id,
        at=now_iso,
        action=f"Synced GitHub repository {repo} ({len(commits)} commits, {len(pulls)} PRs, {recorded} task evidence)",
    ))
    await db.flush()
    return {"status": "synced", "repository": repo, "evidence_recorded": recorded, "summary": summary}
