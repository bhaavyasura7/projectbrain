"""B17 local deterministic allocation and two-stage assignment review."""
import asyncio
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo
from uuid import uuid4
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from .calendar_busy import daily_windows
from .scheduling import fits, window, optimize, workday_hours
from .models import SourceVersion, Membership, User, CapacityRevision, ProposalRow, Project, WorkspaceRecord
from .tasks import LocalTaskStore, TaskInput, InvalidTask, TaskConflict
from .proposals import digest, guards_for, finish, effective_status, now


class DelegateCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["delegations"]
    commitment: str | None = Field(default=None, min_length=1, max_length=36)
    previous: str = Field(default="", max_length=36)
    id: str = Field(min_length=1,max_length=80)
    owner: str = Field(min_length=1,max_length=36)


class AutoAllocate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["autoAllocate"]
    preview: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")


def decimal(value):
    return Decimal(str(value))


def skillset(value):
    return {s.strip().casefold() for s in value.split(",") if s.strip()}


def basic_reason(tasks, t, profile, today):
    if not t or t["status"] == "Done":
        return "Active task required"
    if t["hours"] is None:
        return "Unknown estimate"
    if not t["start"] or not t["date"] or t["start"] < today:
        return "Current explicit start and due dates required"
    start,end=date.fromisoformat(t["start"]),date.fromisoformat(t["date"])
    weeks,remainder=divmod((end-start).days+1,7)
    weekdays=weeks*5+sum((start.weekday()+i)%7<5 for i in range(remainder))
    hours_per_day = workday_hours()
    if decimal(t["hours"])>Decimal(weekdays*hours_per_day):
        return f"Estimate does not fit the {hours_per_day}-hour weekday schedule"
    # Walk predecessor chains: unknown duration, missing dates and a missed
    # predecessor deadline cannot become a confident allocation.
    todo=[(d,t["start"]) for d in t["deps"]]
    seen=set()
    while todo:
        key,deadline=todo.pop()
        predecessor=tasks.get(key)
        if not predecessor or not predecessor["date"] or predecessor["date"]>=deadline:
            return "Unknown or unmet predecessor schedule"
        if predecessor["status"]!="Done" and (predecessor["hours"] is None or not predecessor["start"] or predecessor["date"]<today):
            return "Unknown or overdue predecessor schedule"
        if key not in seen and predecessor["status"]!="Done":
            seen.add(key)
            todo.extend((d,predecessor["start"]) for d in predecessor["deps"])
    if not profile:
        return "No current verified capacity"
    if not profile.starts <= t["start"] <= t["date"] <= profile.ends:
        return "Outside verified availability"
    if not skillset(t["skills"]) <= skillset(profile.skills):
        return "Missing verified skills"
    return ""


class Reservations(dict[str, Decimal]):
    """Total committed hours per member, with dated constraints for scheduling."""

    def __init__(self, profiles):
        super().__init__((key, decimal(p.reserved)) for key, p in profiles.items())
        self.current_evidence: set[str] = set()
        self.calendar: dict[str, tuple[tuple[int, int, Decimal], ...]] = {}


async def current_assignment_evidence(db, project_id, rows):
    from .candidate_reviews import review_history

    linked = {r.id: r.payload["evidence"] for r in rows
              if r.payload.get("assignment") and r.payload.get("evidence")}
    if not linked:
        return set()
    history = await review_history(db, project_id, [e["candidateId"] for e in linked.values()])
    keys = {e["sourceKey"] for e in linked.values()}
    versions = await db.execute(select(SourceVersion.key, SourceVersion.revision,
                                       SourceVersion.content_hash, SourceVersion.consent).where(
        SourceVersion.project_id == project_id, SourceVersion.key.in_(keys)
    ).order_by(SourceVersion.revision))
    latest = {key: (rev, digest, consent) for key, rev, digest, consent in versions}
    current = set()
    for key, e in linked.items():
        reviews = history.get(e["candidateId"])
        if (reviews and reviews[-1].action == "commit" and
                latest.get(e["sourceKey"]) == (e["sourceRevision"], e["sourceHash"], True)):
            current.add(key)
    return current


def assignment_status(row, tasks, reserved):
    evidence = row.payload.get("evidence")
    versions = None
    if evidence and row.id in reserved.current_evidence:
        versions = {evidence["sourceKey"]: evidence["sourceRevision"]}
    return effective_status(row, tasks, versions)


async def context(db, project_id, tasks=None, *, project=None, freebusy_rows=None):
    project = project or await db.get(Project, project_id)
    today = datetime.now(timezone.utc).astimezone(ZoneInfo(project.zone)).date().isoformat()
    if tasks is None:
        tasks = {t["id"]: t for t in await LocalTaskStore(db).list(project_id)}
    profiles = {r.user_id:r for r in (await db.scalars(select(CapacityRevision).join(Membership,
        (Membership.project_id == CapacityRevision.project_id) & (Membership.user_id == CapacityRevision.user_id) &
        (Membership.revision == CapacityRevision.revision)).join(User, User.id == Membership.user_id)
        .where(CapacityRevision.project_id == project_id, Membership.active.is_(True), User.active.is_(True),
               Membership.role != "Observer", CapacityRevision.consent.is_(True), CapacityRevision.reviewer_id.is_not(None)))).all()}
    rows = (await db.scalars(select(ProposalRow).where(ProposalRow.project_id == project_id,
                 ProposalRow.status.in_(["Pending","Awaiting acceptance"])))).all()
    reserved = Reservations(profiles)
    if freebusy_rows is None:
        fb_rows = (await db.scalars(select(WorkspaceRecord).where(
            WorkspaceRecord.project_id == project_id, WorkspaceRecord.kind == "freebusy"
        ))).all()
    else:
        fb_rows = freebusy_rows
    for fb in fb_rows:
        profile = profiles.get(fb.key)
        if not profile:
            continue
        windows = tuple(daily_windows(
            fb.payload.get("busy_intervals", []), project.zone, profile.starts, profile.ends
        ))
        reserved.calendar[fb.key] = windows
        reserved[fb.key] += sum(hours for _, _, hours in windows)
    for t in tasks.values():
        if t["owner"] in reserved and t["status"] != "Done":
            # Unknown existing assigned duration exhausts automatic capacity.
            reserved[t["owner"]] += decimal(t["hours"]) if t["hours"] is not None else decimal(profiles[t["owner"]].hours)
    reserved.current_evidence = await current_assignment_evidence(db, project_id, rows)
    live = []
    for row in rows:
        if not row.payload.get("assignment"):
            continue
        owner = row.payload["patch"]["owner"]
        t = tasks.get(row.task_key)
        p = profiles.get(owner)
        if assignment_status(row, tasks, reserved) not in ("Pending","Awaiting acceptance") or basic_reason(tasks,t,p,today) or p.revision != row.payload["profile"]:
            continue
        live.append(row)
    return tasks, profiles, reserved, live, today


def bookings(ctx, owner, exclude=None):
    tasks, _, reserved, live, _ = ctx
    calendar = getattr(reserved, "calendar", {}).get(owner, ())
    assigned = [t for t in tasks.values() if t["owner"] == owner and t["status"] != "Done"]
    pending = [tasks[r.task_key] for r in live
               if r.id != exclude and r.payload["patch"]["owner"] == owner]
    return calendar + tuple(window(t) for t in assigned + pending if t["start"] and t["date"] and t["hours"])


def capacity_reason(ctx, task, owner, exclude=None):
    tasks, profiles, reserved, live, today = ctx
    t = tasks.get(task)
    p = profiles.get(owner)
    reason = basic_reason(tasks,t,p,today)
    if reason:
        return reason
    if owner == t["owner"]:
        return "Already assigned"
    if any(r.task_key==task and r.id!=exclude for r in live):
        return "Task already has an active assignment proposal"
    booked = reserved[owner] + sum((decimal(tasks[r.task_key]["hours"]) for r in live
                     if r.id!=exclude and r.payload["patch"]["owner"]==owner), Decimal(0))
    if booked + decimal(t["hours"]) > decimal(p.hours):
        return "Insufficient verified capacity"
    schedule = bookings(ctx, owner, exclude) + (window(t),)
    if not fits(schedule):
        calendar = getattr(reserved, "calendar", {}).get(owner, ())
        if calendar and fits(schedule[len(calendar):]):
            return "Calendar commitments leave too few hours in the task window"
        return f"Overlapping tasks exceed {workday_hours()} hours per weekday"
    return ""


async def make_assignment(db, project_id, actor, task, owner, ctx=None, previous="", *, evidence=None):
    ctx = ctx or await context(db,project_id)
    reason = capacity_reason(ctx,task,owner)
    if reason:
        raise InvalidTask(reason)
    tasks,profiles,_,live,_ = ctx
    t,p = tasks[task],profiles[owner]
    if previous != t["owner"]:
        raise TaskConflict("Current assignee changed")
    created=now()
    id=str(uuid4())
    expires=(created+timedelta(days=1)).isoformat()
    patch={"owner":owner}
    payload={"title":("Reassign " if previous else "Assign ")+t["title"],"task":task,"patch":patch,"before":{"owner":previous},
             "expected":t["revision"],"guards":guards_for(tasks,t,patch),"reason":"Verified skills, dates and capacity; assignee acceptance required",
             "source":f"{task}@{t['revision']}","quote":t["title"],"profile":p.revision,"assignment":True}
    if evidence:
        payload.update(source=f"{evidence['sourceKey']}@{evidence['sourceRevision']}",
                       quote=evidence["quote"], evidence=evidence,
                       reason="Confirmed standup commitment matches verified skills, dates and capacity. Assignee acceptance required.")
    row=ProposalRow(project_id=project_id,id=id,task_key=task,revision=1,payload=payload,
        fingerprint=digest({"project":project_id,"id":id,"payload":payload,"expires":expires,"creator":actor}),
        status="Pending",created_by=actor,created_at=created.isoformat(),expires=expires)
    db.add(row)
    await db.flush()
    live.append(row)
    return row


def allocation_plan(ctx, project, actor, version):
    tasks,profiles,reserved,live,_=ctx
    ranks={"High":0,"Medium":1,"Low":2}
    totals = {k: decimal(p.hours) for k,p in profiles.items()}
    free = {k: totals[k] - reserved[k] for k in profiles}
    for row in live:
        free[row.payload["patch"]["owner"]] -= decimal(tasks[row.task_key]["hours"])
    booked = {k: bookings(ctx,k) for k in profiles}
    ordered = sorted((t for t in tasks.values() if not t["owner"] and t["status"]!="Done"),
                     key=lambda t:(ranks.get(t["priority"],3),t["date"] or "9999",t["id"]))
    jobs = []
    for t in ordered[:500]:
        eligible = [k for k in sorted(profiles) if not capacity_reason(ctx,t["id"],k)]
        if eligible:
            jobs.append((t,eligible))
    chosen, greedy, complete = optimize(jobs, free, totals, booked)
    picked = dict(chosen)
    eligible = {t["id"] for t, _ in jobs}
    def counts(pairs):
        return {"total": len(pairs), "high": sum(tasks[k]["priority"] == "High" for k, _ in pairs)}

    result = {
        "selected": counts(chosen), "baseline": counts(greedy),
        "complete": complete and len(ordered) <= 500,
        "deferred": max(0, len(ordered) - 500),
        "assignments": [{"task": k, "owner": owner} for k, owner in chosen],
        "unassigned": [{"task": t["id"], "reason":
            ("Batch limit" if len(chosen) == 100 else "Shared capacity or schedule conflict")
            if t["id"] in eligible else "No eligible owner"}
            for t in ordered[:500] if t["id"] not in picked],
    }
    result["preview"] = digest({"project": project, "actor": actor, "version": version, "result": result})
    return result


async def allocate(db, project, actor, version, preview=None):
    ctx = await context(db, project)
    result = await asyncio.to_thread(allocation_plan, ctx, project, actor, version)
    if preview and result["preview"] != preview:
        raise TaskConflict("Allocation changed. Preview again.")
    chosen = [(row["task"], row["owner"]) for row in result["assignments"]]
    created = []
    for task, owner in chosen:
        created.append(await make_assignment(db,project,actor,task,owner,ctx))
    return created


def status_for(row,ctx):
    tasks,profiles,_,_,_=ctx
    status = assignment_status(row, tasks, ctx[2])
    if status not in ("Pending","Awaiting acceptance"):
        return status
    owner=row.payload["patch"]["owner"]
    if not profiles.get(owner) or profiles[owner].revision!=row.payload["profile"] or capacity_reason(ctx,row.task_key,owner,row.id):
        return "Stale"
    return status


async def decide(db,project,actor,row,command):
    ctx=await context(db,project)
    status=status_for(row,ctx)
    if command.op in ("edit","rebuild"):
        raise InvalidTask("Create a new assignment proposal from current reviewed capacity")
    if command.op=="reject":
        if row.status not in ("Pending","Awaiting acceptance"):
            raise TaskConflict("Assignment is terminal")
        finish(row,actor,"Rejected",command.reason or "Rejected")
        return "Rejected"
    if status in ("Stale","Expired"):
        finish(row,actor,status,"Assignment prerequisites changed or expired")
        return status
    if command.op=="approve" and status=="Pending":
        finish(row,actor,"Awaiting acceptance")
        return "Awaiting acceptance"
    if command.op=="accept" and status=="Awaiting acceptance":
        t=ctx[0][row.task_key]
        owner=row.payload["patch"]["owner"]
        if actor!=owner:
            raise InvalidTask("Only the intended assignee may accept")
        await LocalTaskStore(db).apply_patch(project,actor,TaskInput.model_validate({**t,"owner":owner}),assignment_owner=owner, previous_owner=row.payload["before"]["owner"])
        # Preserve the lead's reviewer identity on the proposal; acceptance is
        # independently recorded by the execution receipt and audit actor.
        row.status="Applied"
        row.rationale="Accepted by intended assignee"
        await db.flush()
        return "Applied"
    raise TaskConflict("Assignment must be approved before acceptance")


async def allocation_options(db, project, ctx=None):
    ctx = ctx or await context(db, project)
    tasks, profiles, _, _, _ = ctx
    return [{"id": t["id"], "candidates": [{"owner": k, "reason": capacity_reason(ctx, t["id"], k)} for k in sorted(profiles)]}
            for t in sorted((t for t in tasks.values() if t["status"] != "Done"),
               key=lambda t: (bool(t["owner"]), {"High": 0, "Medium": 1, "Low": 2}.get(t["priority"], 3), t["date"] or "9999", t["id"]))[:500]]


async def assigned_risks(db, project, ctx=None):
    ctx = ctx or await context(db, project)
    tasks, profiles, booked, _, today = ctx
    conflicts = set()
    for owner, calendar in getattr(booked, "calendar", {}).items():
        if not calendar:
            continue
        # Pending proposals have their own review checks. Assess accepted work here.
        assigned = bookings((tasks, profiles, booked, [], today), owner)
        if not fits(assigned) and fits(assigned[len(calendar):]):
            conflicts.add(owner)
    result=[]
    for t in tasks.values():
        owner=t["owner"]
        if not owner or t["status"]=="Done":
            continue
        p=profiles.get(owner)
        reason=""
        if not p:
            reason="Assignee no longer has a current verified capacity declaration"
        elif booked[owner]>decimal(p.hours):
            reason="Assigned workload exceeds newly declared available hours"
        elif not skillset(t["skills"])<=skillset(p.skills):
            reason="Required skills no longer verified"
        elif not t["start"] or not t["date"] or not p.starts<=t["start"]<=t["date"]<=p.ends:
            reason="Assignment falls outside newly declared availability"
        elif owner in conflicts and t["hours"]:
            start, end, _ = window(t)
            if any(start < b and a < end for a, b, _ in booked.calendar[owner]):
                reason="Calendar commitments conflict with assigned work in this window"
        if reason:
            result.append({"task":t["id"],"reason":reason})
    return result
