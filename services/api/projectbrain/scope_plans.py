"""B16 immutable, reviewed, requirement-bound draft planning."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from .models import ScopePlan, TaskRow, RequirementVersion, ArtifactVersion
from .requirements import latest_requirement
from .tasks import TaskInput, LocalTaskStore, InvalidTask, TaskConflict, validate_graph
from .proposals import digest


class PlanCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["plans"]
    source: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}@[1-9][0-9]{0,8}$")
    items: list[TaskInput] = Field(min_length=1, max_length=100)


class PlanReview(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["planReview"]
    id: str = Field(min_length=1, max_length=36)
    hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    action: Literal["approve", "reject"]
    note: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def validate_note(self):
        if not self.note.strip():
            raise ValueError("Review rationale required")
        return self


def now():
    return datetime.now(timezone.utc)


def normalized(value):
    return " ".join(value.casefold().split())


def requirement_hash(req):
    return digest({"key": req.key, "revision": req.revision, "title": req.title,
                   "body": req.body, "source": req.source, "links": req.links, "approved": req.approved})


async def validate_scope(db, project, source, items):
    key, rev = source.rsplit("@", 1)
    rev = int(rev)
    req = await latest_requirement(db, project, key, approved=True)
    if not req or req.revision != rev:
        raise TaskConflict("Latest approved requirement revision required")
    lines = [s.strip() for s in req.body.splitlines() if s.strip()]
    if len(lines) != len(set(lines)):
        raise InvalidTask("Duplicate acceptance criteria; clarify the requirement first")
    existing = await LocalTaskStore(db).list(project)
    covered = {t["criteria"].strip() for t in existing
               if t["requirement"] == key and t.get("requirementRevision") == rev}
    missing = set(lines) - covered
    if not missing or set(t.criteria.strip() for t in items) != missing or len(items) != len(missing):
        raise InvalidTask("Drafts must cover every uncovered exact acceptance criterion once")
    if any(t.revision or t.status != "Draft" or t.owner or t.start or t.date or t.requirement != key
           or (t.requirementRevision is not None and t.requirementRevision != rev) for t in items):
        raise InvalidTask("Only unassigned, undated new drafts with exact requirement links are allowed")
    keys = {t.id for t in items}
    titles = {normalized(t.title) for t in items}
    if len(keys) != len(items) or len(titles) != len(items):
        raise InvalidTask("Duplicate draft keys or titles")
    if any(normalized(t["title"]) in titles for t in existing):
        raise InvalidTask("Duplicate existing task title")
    for model in (TaskRow, RequirementVersion, ArtifactVersion):
        if await db.scalar(select(model.key).where(model.project_id == project, model.key.in_(keys)).limit(1)):
            raise TaskConflict("Task key already used")
    graph = {t["id"]: t["deps"] for t in existing}
    graph.update({t.id: t.deps for t in items})
    validate_graph(graph)
    guards = {t["id"]: t["revision"] for t in existing
              if t["id"] in {d for item in items for d in item.deps}
              or (t["requirement"] == key and t.get("requirementRevision") == rev)}
    return {"requirementHash": requirement_hash(req), "source": source, "items": [
        {**t.model_dump(exclude_none=False), "requirementRevision": rev} for t in items],
        "guards": guards, "coverage": len(lines)}


async def active_status(db, row):
    if row.status != "Pending":
        return row.status
    if datetime.fromisoformat(row.expires) <= now():
        return "Expired"
    try:
        state = await validate_scope(db, row.project_id, row.payload["source"],
                      [TaskInput.model_validate(t) for t in row.payload["items"]])
        if digest(state) != row.fingerprint:
            return "Stale"
    except (InvalidTask, TaskConflict, ValueError):
        return "Stale"
    return "Pending"


async def create_plan(db, project, actor, cmd):
    payload = await validate_scope(db, project, cmd.source, cmd.items)
    rows = (await db.scalars(select(ScopePlan).where(ScopePlan.project_id == project,
                                               ScopePlan.status == "Pending"))).all()
    for r in rows:
        if await active_status(db, r) != "Pending":
            continue
        if (r.payload["source"] == cmd.source or
                {t["id"] for t in r.payload["items"]} & {t.id for t in cmd.items} or
                {normalized(t["title"]) for t in r.payload["items"]} & {normalized(t.title) for t in cmd.items}):
            raise TaskConflict("Overlapping pending scope plan")
    key, rev = cmd.source.rsplit("@", 1)
    row = ScopePlan(project_id=project, id=str(uuid4()), requirement_key=key, requirement_revision=int(rev),
              payload=payload, fingerprint=digest(payload), status="Pending", created_by=actor,
              created_at=now().isoformat(), expires=(now()+timedelta(days=1)).isoformat())
    db.add(row)
    await db.flush()
    return row


async def review_plan(db, row, actor, cmd):
    status = await active_status(db, row)
    if cmd.action == "reject":
        if row.status != "Pending":
            raise TaskConflict("Plan is already terminal")
        status = "Rejected"
    elif status == "Pending":
        store = LocalTaskStore(db)
        # Dependencies on sibling drafts are created in topological order.
        remaining = {t["id"]: TaskInput.model_validate(t) for t in row.payload["items"]}
        while remaining:
            ready = [t for t in remaining.values() if not set(t.deps) & remaining.keys()]
            if not ready:
                raise InvalidTask("Dependency cycle")
            for t in ready:
                await store.create_draft(row.project_id, actor, t)
                del remaining[t.id]
        status = "Applied"
    elif status not in ("Stale","Expired"):
        raise TaskConflict("Plan is already terminal")
    row.status, row.reviewed_by, row.reviewed_at, row.rationale = status, actor, now().isoformat(), cmd.note.strip()
    await db.flush()
    return status


async def list_plans(db, project):
    rows = (await db.scalars(select(ScopePlan).where(ScopePlan.project_id == project)
                             .order_by(ScopePlan.created_at.desc()))).all()
    return [{"id": r.id, "hash": r.fingerprint, "status": await active_status(db, r), "source": r.payload["source"],
             "items": r.payload["items"], "coverage": r.payload["coverage"], "expires": r.expires,
             "rationale": r.rationale} for r in rows]
