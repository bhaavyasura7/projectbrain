"""B10 local-only deterministic date/dependency proposals.

Caller serializes all writes by project and rechecks the human role. No model-facing
write path exists. Task change, proposal terminal state, history and audit commit
in one database transaction.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from .models import ProposalRow
from .sources import latest_source
from .monitoring import schedule
from .tasks import InvalidTask, LocalTaskStore, TaskInput, validate_graph


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ReplanCommand(Strict):
    type: Literal["replans"]
    id: str = Field(min_length=1, max_length=80)
    date: str = Field(max_length=10)
    option: Literal["Revise date", "Resequence", "Keep date", "Shift successors"]
    deps: list[str] | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def check_option(self):
        if (self.option == "Resequence") != (self.deps is not None):
            raise ValueError("Only resequence accepts dependencies")
        return self


class ProposalPatch(Strict):
    date: str | None = Field(default=None, max_length=10)
    deps: list[str] | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def one_change(self):
        if (self.date is None) == (self.deps is None):
            raise ValueError("Exactly one allowed change required")
        if self.date is not None and not self.date:
            raise ValueError("Due date required")
        return self


class ReviewCommand(Strict):
    type: Literal["proposals"]
    op: Literal["approve", "reject", "edit", "rebuild", "accept"]
    id: str = Field(min_length=1, max_length=36)
    revision: int = Field(ge=1)
    hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    target: str | None = Field(default=None, max_length=80)
    patch: ProposalPatch | None = None
    reason: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def check_operation(self):
        if self.op == "edit":
            if self.patch is None or not self.reason or not self.reason.strip():
                raise ValueError("Edit requires patch and rationale")
        elif self.patch is not None or self.target is not None:
            raise ValueError("Operation cannot alter the proposal")
        if self.reason is not None and self.op not in ("edit", "reject"):
            raise ValueError("Unexpected rationale")
        return self


def now():
    return datetime.now(timezone.utc)


def digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def validate_change(tasks, target, patch, evidence=None):
    if target is None or target["status"] == "Done":
        raise InvalidTask("Active, non-completed task required")
    if evidence is not None:
        expected = {"blocker": "Blocked", "done": "In review"}.get(evidence["kind"])
        if not expected or patch != {"status": expected}:
            raise InvalidTask("Only reported blocker or review transition permitted")
    elif target["owner"]:
        raise InvalidTask("Assigned schedule changes require reviewed reassignment")
    elif set(patch) not in ({"date"}, {"deps"}):
        raise InvalidTask("Only a date or dependency change is supported")
    if "date" in patch and not patch["date"]:
        raise InvalidTask("Due date required")
    if all(target[k] == v for k, v in patch.items()):
        raise InvalidTask("No change to propose")
    try:
        item = TaskInput.model_validate({**target, **patch})
    except ValueError as exc:
        raise InvalidTask("Invalid proposed task change") from exc
    graph = {key: t["deps"] for key, t in tasks.items()}
    graph[target["id"]] = item.deps
    validate_graph(graph)
    return item


def guards_for(tasks, target, patch):
    # Capture connected predecessor/successor state relevant to the change.
    related = set(target["deps"]) | set(patch.get("deps", []))
    related.update(t["id"] for t in tasks.values() if target["id"] in t["deps"])
    return [{"task": key, "revision": tasks[key]["revision"], "date": tasks[key]["date"]} for key in sorted(related)]


async def create_proposal(db, project_id, actor_id, target_key, patch, reason, parent=None, evidence=None, cascade=False):
    tasks = {t["id"]: t for t in await LocalTaskStore(db).list(project_id)}
    task = tasks.get(target_key)
    validate_change(tasks, task, patch, evidence)
    created = now()
    id = str(uuid4())
    revision = parent.revision + 1 if parent else 1
    expires = (created + timedelta(days=1)).isoformat()
    payload = {"title": ("Review reported status · " if evidence else "Reschedule " if "date" in patch else "Resequence ") + task["title"],
               "task": target_key, "patch": patch, "before": {k: task[k] for k in patch},
               "expected": task["revision"], "guards": guards_for(tasks, task, patch),
               "reason": reason, "source": f"{target_key}@{task['revision']}", "quote": task["title"]}
    if evidence is not None:
        payload.update({"source": f"{evidence['sourceKey']}@{evidence['sourceRevision']}",
                        "quote": evidence["quote"], "evidence": evidence})
    if cascade:
        _, impact = schedule(tasks,target_key,patch["date"])
        if any(x["assigned"] and x["after"] and x["before"]!=x["after"] for x in impact):
            raise InvalidTask("Assigned successors require capacity review")
        payload["impact"]=impact
        payload["basis"]={k:v["revision"] for k,v in tasks.items()}
    fingerprint = digest({"project": project_id, "id": id, "revision": revision, "payload": payload,
                          "expires": expires, "creator": actor_id, "parent": parent.id if parent else None})
    row = ProposalRow(project_id=project_id, id=id, task_key=target_key, revision=revision, payload=payload,
                      fingerprint=fingerprint, status="Pending", created_by=actor_id,
                      created_at=created.isoformat(), expires=expires, parent_id=parent.id if parent else None)
    db.add(row)
    await db.flush()
    return row


def effective_status(row, tasks, sources=None):
    if row.status != "Pending" and not (row.payload.get("assignment") and row.status == "Awaiting acceptance"):
        return row.status
    if datetime.fromisoformat(row.expires) <= now():
        return "Expired"
    evidence = row.payload.get("evidence")
    if evidence and (sources is None or sources.get(evidence["sourceKey"]) != evidence["sourceRevision"]):
        return "Stale"
    if "basis" in row.payload and row.payload["basis"] != {k:v["revision"] for k,v in tasks.items()}:
        return "Stale"
    target = tasks.get(row.task_key)
    if target is None or target["revision"] != row.payload["expected"]:
        return "Stale"
    for guard in row.payload["guards"]:
        t = tasks.get(guard["task"])
        if t is None or t["revision"] != guard["revision"] or t["date"] != guard["date"]:
            return "Stale"
    # A new successor was added, or dependency adjacency changed since review.
    if guards_for(tasks, target, row.payload["patch"]) != row.payload["guards"]:
        return "Stale"
    return row.status


async def list_proposals(db, project_id, tasks, sources=None):
    tasks = {t["id"]: t for t in tasks}
    latest = {}
    for source in sources or []:
        latest[source["id"]] = max(latest.get(source["id"], 0), source["revision"])
    rows = (await db.scalars(select(ProposalRow).where(ProposalRow.project_id == project_id)
                             .order_by(ProposalRow.created_at.desc(), ProposalRow.id))).all()
    from .delegation import context, status_for
    ctx = await context(db, project_id, tasks) if any(r.payload.get("assignment") for r in rows) else None
    return [{"id": r.id, "revision": r.revision, "hash": r.fingerprint, **{k:v for k,v in r.payload.items() if k != "basis"},
             "status": status_for(r, ctx) if r.payload.get("assignment") else effective_status(r, tasks, latest), "expires": r.expires,
             **({"approver": r.reviewed_by} if r.status == "Applied" else {}),
             **({"parent": r.parent_id} if r.parent_id else {}),
             **({"rationale": r.rationale} if r.rationale else {})} for r in rows]


def finish(row, actor_id, status, rationale=None):
    row.status = status
    row.reviewed_by = actor_id
    row.reviewed_at = now().isoformat()
    row.rationale = rationale


async def review_proposal(db, project_id, actor_id, row, command):
    if row.payload.get("assignment"):
        from .delegation import decide
        return await decide(db, project_id, actor_id, row, command)
    if command.op == "accept":
        raise InvalidTask("Only assignment proposals can be accepted")
    store = LocalTaskStore(db)
    tasks = {t["id"]: t for t in await store.list(project_id)}
    if "impact" in row.payload and command.op in ("edit","rebuild"):
        raise InvalidTask("Recompute the successor schedule before review")
    evidence = row.payload.get("evidence")
    latest = {}
    if evidence:
        current = await latest_source(db, project_id, evidence["sourceKey"])
        if current and current.consent and current.content_hash == evidence["sourceHash"]:
            latest[current.key] = current.revision
        if command.op in ("edit", "rebuild"):
            raise InvalidTask("Source-linked proposals must be reviewed from fresh source evidence")
    status = effective_status(row, tasks, latest)
    if command.op == "approve":
        if status in ("Stale", "Expired"):
            finish(row, actor_id, status, "Task or guarded state changed" if status == "Stale" else "Review expired")
            return status
        if status != "Pending":
            raise InvalidTask("Proposal is not pending")
        item = validate_change(tasks, tasks.get(row.task_key), row.payload["patch"], evidence)
        await store.apply_patch(project_id, actor_id, item)
        for change in row.payload.get("impact",[]):
            if change["after"] and change["after"]!=change["before"]:
                successor = tasks[change["task"]]
                updated = validate_change(tasks,successor,{"date":change["after"]})
                await store.apply_patch(project_id,actor_id,updated)
        finish(row, actor_id, "Applied")
        return "Applied"
    if command.op == "reject":
        if status != "Pending":
            raise InvalidTask("Only pending proposals may be rejected")
        finish(row, actor_id, "Rejected", command.reason or "Rejected by reviewer")
        return "Rejected"
    if command.op == "edit":
        if status != "Pending" or command.target not in (None, row.task_key):
            raise InvalidTask("Edit requires a pending proposal and original target")
        patch = command.patch.model_dump(exclude_none=True)
        reason = command.reason
    else:
        if status not in ("Stale", "Expired"):
            raise InvalidTask("Only stale or expired proposals may be rebuilt")
        patch, reason = row.payload["patch"], "Rebuilt against current task state"
    await create_proposal(db, project_id, actor_id, row.task_key, patch, reason, parent=row)
    finish(row, actor_id, "Superseded")
    return "Superseded"
