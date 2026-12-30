"""Deliver explicitly authorized meeting captions to the existing extraction queue."""
import asyncio
from datetime import datetime, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select

from .adapters import recall
from .integrations import is_enabled
from .jobs import emit, receive
from .model_policy import get_policy, lock_project
from .models import Audit, Membership, User, WorkspaceRecord
from .sources import SourceInput, save_source


async def permitted(db, project, actor):
    member = await db.get(Membership, (project, actor))
    user = await db.get(User, actor)
    return (member and member.active and member.role == "Owner" and user and user.active
            and not (await get_policy(db, project)).paused
            and await is_enabled(db, project, "Meeting bot"))


def pending(payload):
    return payload.get("delivery") == "pending" and payload["state"] not in {"failed", "deleted"}


def transcript_text(rows):
    lines = []
    for row in rows:
        time = row["start"] or ""
        if row["end"]:
            time += " – " + row["end"]
        lines.append(f"{time + ' ' if time else ''}{row['speaker']}: {row['text']}")
    return "\n".join(lines)


async def poll_meetings(sessions, provider):
    """Read provider status without holding a project lock or repeating a paid join."""
    project = provider.project
    async with sessions.begin() as db:
        rows = (await db.scalars(select(WorkspaceRecord).where(
            WorkspaceRecord.project_id == project, WorkspaceRecord.kind == "recall_session",
            WorkspaceRecord.payload["delivery"].as_string() == "pending",
        ))).all()
        work = [(r.key, r.actor_id, dict(r.payload)) for r in rows
                if pending(r.payload) and await permitted(db, project, r.actor_id)]
    for key, actor, data in work:
        state = data["state"]
        remote = data.get("remote")
        text = None
        failures = data.get("failures", 0)
        try:
            remote, bot = await asyncio.to_thread(provider.inspect, remote, data["nonce"])
            state = recall.public_status(bot)
            if state == "finished":
                rows = await asyncio.to_thread(provider.transcript, bot)
                text = transcript_text(rows)
                if not text.strip() or len(text) > 100000 or "\x00" in text:
                    raise ValueError("Transcript requires manual review")
            failures = 0
        except recall.ERRORS:
            failures += 1

        async with sessions.begin() as db:
            current = await lock_project(db, project)
            row = await db.get(WorkspaceRecord, (project, "recall_session", key))
            # A concurrent poll, cancellation, deletion or change of permissions wins.
            if (not current or not row or row.actor_id != actor or row.payload != data
                    or not await permitted(db, project, actor)):
                continue
            if data["state"] == "leaving" and state in recall.ACTIVE:
                state = "leaving"
            update = {**data, "remote": remote, "state": state, "failures": failures}
            if failures >= 10 or state == "failed":
                update["delivery"] = "manual"
            elif text and not failures:
                date = datetime.fromisoformat(data["created"]).astimezone(ZoneInfo(current.zone)).date()
                source = SourceInput(id=str(uuid4()), text=text, revision=0, consent=True,
                                     date=date.isoformat(), author=actor, at=data["created"])
                saved = await save_source(db, project, actor, "meetings", source)
                ref = f"{saved.key}@{saved.revision}"
                event = {"key": saved.key, "revision": saved.revision, "hash": saved.content_hash}
                await emit(db, project, actor, "source.version", ref, event)
                await receive(db, project, actor, "source.extract", ref, event)
                current.version += 1
                update.update(delivery="saved", source=ref)
                db.add(Audit(id=str(uuid4()), project_id=project, actor_id=actor,
                             at=datetime.now(timezone.utc).isoformat(),
                             action=f"Meeting transcript saved and extraction queued: {ref}"))
            row.payload = update
