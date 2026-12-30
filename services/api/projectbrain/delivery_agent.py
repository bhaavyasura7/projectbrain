"""Owner-enabled internal blocker questions and review-only dependency replans."""
from datetime import datetime, timezone
import logging
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select

from .delegation import capacity_reason, context, make_assignment
from .model_policy import get_policy, lock_project
from .models import Audit, Membership, User, WorkspaceRecord
from .monitoring import schedule
from .proposals import create_proposal, list_proposals
from .sources import list_sources
from .tasks import LocalTaskStore, InvalidTask

KIND = "delivery_agent"
KEY = "policy"


async def propose_assignments(db, project, actor, tasks, proposals, occupied):
    """Reserve only an unambiguous match, once per task revision."""
    reviewed = {(q["task"], q["expected"]) for q in proposals if q.get("assignment")}
    priority = {"High": 0, "Medium": 1, "Low": 2}
    candidates = sorted(
        (t for t in tasks.values() if not t["owner"] and t["status"] in ("Draft", "Backlog")
         and t["id"] not in occupied and (t["id"], t["revision"]) not in reviewed
         and t["skills"].strip() and t["start"] and t["date"] and t["hours"]),
        key=lambda t: (priority.get(t["priority"], 3), t["date"], t["id"]),
    )
    if not candidates:
        return []
    ctx = await context(db, project.id, tasks=tasks, project=project)
    actions = []
    for task in candidates[:500]:
        key = task["id"]
        matches = [person for person in ctx[1] if not capacity_reason(ctx, key, person)]
        if len(matches) != 1:
            continue
        # make_assignment rechecks eligibility and reserves hours in this context.
        await make_assignment(db, project.id, actor, key, matches[0], ctx)
        actions.append(f"Assignment proposed for {key}")
        if len(actions) == 5:
            break
    return actions


def daily_summary(tasks, local):
    active = [t for t in tasks if t["status"] != "Done"]
    today = local.date().isoformat()
    return {
        "date": today,
        "blocked": sum(t["status"] == "Blocked" for t in active),
        "overdue": sum(bool(t["date"]) and t["date"] < today for t in active),
        "due": sum(t["date"] == today for t in active),
        "unassigned": sum(not t["owner"] for t in active),
    }


async def sweep(db, project_id, *, background=False):
    project = await lock_project(db, project_id)
    config = await db.get(WorkspaceRecord, (project_id, KIND, KEY), populate_existing=True)
    if not project or not config or not config.payload["enabled"]:
        return
    actor = config.actor_id
    member = await db.get(Membership, (project_id, actor))
    user = await db.get(User, actor)
    if not member or not member.active or member.role != "Owner" or not user or not user.active:
        config.payload = {"enabled": False}
        project.version += 1
        return
    if (await get_policy(db, project_id)).paused:
        return

    tasks = await LocalTaskStore(db).list(project_id)
    by_id = {t["id"]: t for t in tasks}
    finish, _ = schedule(by_id)
    proposals = await list_proposals(db, project_id, tasks, await list_sources(db, project_id))
    pending = [q for q in proposals if q["status"] in ("Pending", "Awaiting acceptance", "Needs clarification")]
    occupied = {q["task"] for q in pending} | {i["task"] for q in pending for i in q.get("impact", [])}
    prior = {(q["task"], q["expected"], q["patch"].get("date")) for q in proposals}
    questions = (await db.scalars(select(WorkspaceRecord).where(
        WorkspaceRecord.project_id == project_id, WorkspaceRecord.kind == "question"))).all()
    asked = {r.payload["task"] for r in questions if not r.payload.get("answer")
             or r.payload.get("revision") == by_id.get(r.payload["task"], {}).get("revision", -1)}
    now = datetime.now(timezone.utc)
    today = now.astimezone(ZoneInfo(project.zone)).date().isoformat()
    actions = []
    for t in tasks:
        key = t["id"]
        if key in occupied or key in asked or t["status"] != "Blocked":
            continue
        count = sum(key in x["deps"] and x["status"] != "Done" for x in tasks)
        impact = f" It holds up {count} dependent task{'s' if count != 1 else ''}." if count else ""
        question = f"What is blocking {key}, who can unblock it, and when can work resume?{impact}"
        qid = str(uuid4())
        db.add(WorkspaceRecord(project_id=project_id, kind="question", key=qid, actor_id=actor,
            payload={"id": qid, "task": key, "author": actor, "question": question,
                     "revision": t["revision"], "automatic": True}))
        actions.append(f"Blocker follow-up opened for {key}")
        if len(actions) >= 10:
            break

    replan = False
    # A cascade guards all task revisions. Only prepare one at a time.
    if not any(q.get("impact") is not None for q in pending):
        for key, due in finish.items():
            t = by_id[key]
            if (key in occupied or t["owner"] or not t["deps"] or not t["date"]
                    or t["status"] in ("Blocked", "Done") or not due or due <= t["date"] or due < today
                    or (key, t["revision"], due) in prior):
                continue
            _, impact = schedule(by_id, key, due)
            if any(i["task"] in occupied or not i["after"] or by_id[i["task"]]["status"] == "Blocked"
                   or (i["assigned"] and i["before"] != i["after"]) for i in impact):
                continue
            reason = f"Deadline watch forecasts {due} from dependencies and estimated hours using eight-hour weekdays."
            try:
                await create_proposal(db, project_id, actor, key, {"date": due}, reason, cascade=True)
            except InvalidTask:
                continue
            replan = True
            actions.append(f"Dependency replan proposed for {key}")
            break
    # Do not reserve against dates that a pending cascade could invalidate.
    if (config.payload.get("assignments") and not any(q.get("impact") is not None for q in pending)
            and not replan):
        actions.extend(await propose_assignments(db, project, actor, by_id, proposals, occupied))
    local = now.astimezone(ZoneInfo(project.zone))
    hour = config.payload.get("digestHour")
    if (hour is not None and local.hour >= hour
            and config.payload.get("summary", {}).get("date", "") < today):
        config.payload = {**config.payload, "summary": daily_summary(tasks, local)}
        actions.append("Daily summary delivered to Inbox")
    if background:
        config.payload = {**config.payload, "checked": now.isoformat()}
    if actions:
        project.version += 1
        for action in actions:
            db.add(Audit(id=str(uuid4()), project_id=project_id, actor_id=actor,
                         at=now.isoformat(), action="Deadline watch · " + action))


async def run_enabled(sessions):
    async with sessions.begin() as db:
        ids = (await db.scalars(select(WorkspaceRecord.project_id).where(
            WorkspaceRecord.kind == KIND, WorkspaceRecord.key == KEY,
            WorkspaceRecord.payload["enabled"].as_boolean().is_(True)))).all()
    for pid in ids:
        try:
            async with sessions.begin() as db:
                await sweep(db, pid, background=True)
        except Exception:
            logging.getLogger(__name__).warning("Delivery check rolled back. Retrying on the next cycle.")
