from . import brief_ai, vectors, delivery_agent
import asyncio
import hashlib
import json
import secrets
import time
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import standup_ai as ai
from .sarvam import configured as sarvam_configured

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from .accounts import normalize_email
from .agenda import project_agenda
from . import evidence, exports, integrations, monitoring, retention
from .adapters import github_app, p2, plane, speech
from .models import WorkspaceRecord
from .models import EvidenceEvent
from .extraction import list_extractions
from .candidate_reviews import assign_reviewed, CandidateCommand, CandidateConflict, CandidateInvalid, get_candidate, latest_review, check_command, decide, list_commitments
from .jobs import emit, receive, list_jobs, retry_now, EventConflict, ts as job_time
from .artifacts import ArtifactInput, list_artifacts, save_artifact
from .proposals import ReplanCommand, ReviewCommand, create_proposal, list_proposals, review_proposal
from .requirements import RequirementInput, RequirementConflict, RequirementInvalid, list_requirements, save_requirement
from .model_policy import PolicyInput, apply_policy, get_policy, policy_dto, usage_dto, runs_dto, default_policy, lock_project
from .model_gateway import ModelRequest, GatewayDenied, AlreadyUsed, reconcile_runs
from .models import Audit, Invitation, LoginSession, Membership, Project, RequestKey, User, ModelRun, ModelAttempt, ProposalRow, LocalExecution, InboxEvent
from .delegation import allocation_plan, context as allocation_context, DelegateCommand, AutoAllocate, make_assignment, allocate, allocation_options, assigned_risks
from .scope_plans import PlanCommand, PlanReview, create_plan, review_plan, list_plans
from .models import ScopePlan
from .capacity import Declaration, CapacityReview, CapacityConflict, CapacityInvalid, declare as declare_capacity, review as review_capacity, capacity_view, latest as latest_capacity
from .memory import ClaimCommand, ClaimReview, MemoryConflict, MemoryInvalid, create_claim, review_claim, claims, purge_source
from .models import PurgedSource
from .sources import SourceInput, list_sources, latest_source, save_source
from .tasks import LocalTaskStore, TaskInput, InvalidTask, TaskConflict
from .security import Actor, COOKIE, DB, Identity, LIFETIME, check_origin, token_hash, verify_password

router = APIRouter()
Role = Literal["Owner", "Lead", "Developer", "QA", "Observer"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class CreateProject(Strict):
    name: str = Field(min_length=1, max_length=120)
    zone: str = Field(min_length=1, max_length=64)


class Respond(Strict):
    accept: bool


class CommandBody(Strict):
    expected_version: int = Field(ge=1)
    command: dict


def uid():
    return str(uuid4())


def now():
    return datetime.now(timezone.utc).isoformat()


async def membership(db, project_id, user_id):
    result = await db.execute(select(Project, Membership).join(
        Membership, Membership.project_id == Project.id
    ).where(Project.id == project_id, Membership.user_id == user_id, Membership.active.is_(True)))
    row = result.one_or_none()
    if not row:
        raise HTTPException(404, "Project unavailable")
    return row


def owner(member):
    if member.role != "Owner":
        raise HTTPException(403, "Permission denied")


def log(db, project_id, user_id, action):
    db.add(Audit(id=uid(), project_id=project_id, actor_id=user_id, at=now(), action=action))


async def advance(db, project, expected):
    changed = await db.execute(update(Project).where(Project.id == project.id, Project.version == expected).values(version=expected + 1))
    if changed.rowcount != 1:
        raise HTTPException(409, "Stale project version")
    await db.refresh(project)


async def snapshot(db, project, actor, *, actor_membership=None):
    if actor_membership is None:
        _, actor_membership = await membership(db, project.id, actor.id)
    observer = actor_membership.role == "Observer"
    rows = (await db.execute(select(Membership, User).join(User, User.id == Membership.user_id).where(
        Membership.project_id == project.id
    ))).all()
    members = [{
        "id": user.id, "name": user.name, "role": m.role, "active": m.active,
        "revision": m.revision, "skills": "", "hours": 0, "reserved": 0, "from": "", "to": "",
        "verified": False, "consent": False,
    } for m, user in rows if not observer or user.id == actor.id]
    profiles = [] if observer else await capacity_view(db, project.id, actor.id, members)
    store = LocalTaskStore(db)
    tasks = [] if observer else await store.list(project.id)
    history = [] if observer else await store.history(project.id)
    sources = [] if observer else await list_sources(db, project.id)
    requirements = [] if observer else (await list_requirements(db, project.id) + await list_artifacts(db, project.id))
    invitations = []
    if actor_membership.role == "Owner":
        invitations = (await db.scalars(select(Invitation).where(Invitation.project_id == project.id))).all()
    audits = (await db.scalars(select(Audit).where(Audit.project_id == project.id).order_by(Audit.at.desc()))).all()
    names = {u.id: u.name for _, u in rows}
    model_policy = default_policy(project.id) if observer else await get_policy(db, project.id)
    model_runs = [] if observer else await runs_dto(db, project.id)
    usage = {} if observer else {"usage": await usage_dto(db, project)}
    events = [] if observer else await evidence.events_for(db, project.id)
    commitments = [] if observer else await list_commitments(db, project.id, sources, members)
    ws_rows = (await db.scalars(
        select(WorkspaceRecord).where(WorkspaceRecord.project_id == project.id).order_by(WorkspaceRecord.key)
    )).all()
    lead_role = not observer and actor_membership.role in ("Owner", "Lead")
    delivery = next((r.payload for r in ws_rows if r.kind == delivery_agent.KIND and r.key == delivery_agent.KEY), {})
    freebusy_rows = [r for r in ws_rows if r.kind == "freebusy"] if lead_role else ()
    alloc_ctx = await allocation_context(
        db, project.id, tasks={t["id"]: t for t in tasks}, project=project, freebusy_rows=freebusy_rows
    ) if lead_role else None
    capacity = await assigned_risks(db, project.id, ctx=alloc_ctx) if lead_role else []
    options = await allocation_options(db, project.id, ctx=alloc_ctx) if lead_role else []
    proposals = [] if observer else await list_proposals(db, project.id, tasks, sources)
    checks = evidence.gates(tasks, requirements, events)
    monitor = await monitoring.dashboard(
        db, project, actor.id, observer, tasks, requirements, commitments, events, checks, capacity, proposals,
        ws_rows=ws_rows,
    )
    capabilities = await integrations.capabilities_view(db, project.id, observer, ws_rows=ws_rows)
    connections = await integrations.connections_view(db, project.id, observer, capabilities=capabilities, ws_rows=ws_rows)
    recordings = await integrations.recordings_view(db, project.id, observer, ws_rows=ws_rows)
    github_repo = "" if observer else next((r.key for r in ws_rows if r.kind == "github_bind"), "")
    github_activity = (
        None
        if observer or not github_repo
        else next((r.payload for r in ws_rows if r.kind == "github_sync" and r.key == github_repo), None)
    )
    return {
        "id": project.id, "name": project.name, "zone": project.zone, "version": project.version,
        "assignmentPreview": lead_role,
        "standupAssignments": lead_role,
        **({"deliveryAgent": delivery.get("enabled", False), "deliveryChecked": delivery.get("checked"),
            "assignmentWatch": delivery.get("assignments", False), "digestHour": delivery.get("digestHour")}
           if lead_role else {}),
        "vectorSearch": lead_role and await vectors.available(db),
        "githubRepo": github_repo,
        **({"githubActivity": github_activity} if github_activity else {}),
        "me": actor.id, "members": members, "profiles": profiles, "tasks": tasks, "history": history,
        "artifacts": requirements, "scopePlans": [] if observer else await list_plans(db, project.id), "allocationOptions": options, "assignmentRisks": capacity, "sources": sources, "memoryClaims": [] if observer else await claims(db, project.id, sources), "extractions": [] if observer else await list_extractions(db, project.id, sources, tasks), "commitments": commitments, "proposals": proposals, "events": events, "verification": checks, **monitor,
        "runs": model_runs, **usage, "agenda": [] if observer else project_agenda(tasks, sources, project.zone, commitments=commitments), "jobs": [] if observer else await list_jobs(db, project.id),
        "connections": connections,
        "capabilities": capabilities,
        "recordings": recordings,
        "invitations": [f"{i.email} · {i.role}" for i in invitations],
        "access": [{"code": i.id, "email": i.email, "role": i.role} for i in invitations],
        "policy": policy_dto(model_policy),
        "audit": [{"at": a.at, "actor": "Project member" if observer else names.get(a.actor_id, "Former member"),
                   "action": a.action.split(":", 1)[0] if observer else a.action} for a in audits],
    }


LOGIN = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>ProjectBrain · Sign in</title><style>body{font:16px system-ui;background:#f5f7fb;color:#172339;display:grid;min-height:95vh;place-items:center}form{max-width:360px;width:85%;background:white;border:1px solid #dce2ec;border-radius:18px;padding:28px}label,input,button{display:block;width:100%;box-sizing:border-box}input,button{padding:12px;margin:8px 0 18px;border:1px solid #aab6c8;border-radius:8px}button{background:#202c48;color:white;font-weight:600}</style><form method="post"><h1>Sign in to ProjectBrain</h1><label for="email">Email</label><input id="email" name="email" type="email" autocomplete="username" required><label for="password">Password</label><input id="password" name="password" type="password" autocomplete="current-password" required><input name="nonce" type="hidden" value="NONCE"><button>Sign in</button></form></html>"""


@router.get("/auth/login", response_class=HTMLResponse)
async def login_page(request: Request):
    nonce = secrets.token_hex(32)
    response = HTMLResponse(LOGIN.replace("NONCE", nonce))
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie("pb_login", nonce, max_age=600, httponly=True,
                        secure=request.app.state.settings.secure_cookie, samesite="strict")
    return response


@router.post("/auth/login")
async def login(request: Request, db: DB, email: str = Form(max_length=254), password: str = Form(max_length=128), nonce: str = Form(max_length=64)):
    check_origin(request)
    if not nonce or not secrets.compare_digest(nonce, request.cookies.get("pb_login", "")):
        raise HTTPException(403, "Invalid login challenge")
    throttle = getattr(request.app.state, "login_throttle", None)
    if throttle is not None:
        throttle.check(request, email)
    user = await db.scalar(select(User).where(User.email == email.strip().lower(), User.active.is_(True)))
    # Also perform a password hash for unknown users to reduce enumeration via timing.
    encoded = user.password_hash if user else "00" * 16 + ":" + "00" * 64
    valid = await asyncio.to_thread(verify_password, password, encoded)
    if not user or not valid:
        if throttle is not None:
            throttle.record_failure(request, email)
        raise HTTPException(401, "Invalid credentials")
    if throttle is not None:
        throttle.reset_account(request, email)
    return await start_session(request, db, user)


@router.post("/auth/local")
async def local_session(request: Request, db: DB):
    settings = request.app.state.settings
    if not settings.local_enabled:
        raise HTTPException(404, "Local profile disabled")
    check_origin(request)
    supplied = request.headers.get("x-pb-local-key", "")
    if not secrets.compare_digest(supplied.encode(), settings.local_key.encode()):
        raise HTTPException(403, "Local access denied")
    # Only use this dedicated identity. Never select the first account or
    # grant access to an existing user by matching an email address.
    uid_local = "00000000-0000-4000-8000-000000000001"
    user = await db.get(User, uid_local)
    if not user:
        try:
            async with db.begin_nested():
                user = User(id=uid_local, name="Local user", email="local@projectbrain.invalid",
                            password_hash="!local-only")
                db.add(user)
                await db.flush()
        except IntegrityError:
            user = await db.get(User, uid_local)
    if not user or not user.active or user.password_hash != "!local-only":
        raise HTTPException(403, "Local profile unavailable")
    return await start_session(request, db, user)


async def start_session(request, db, user):
    previous = request.cookies.get(COOKIE)
    if previous:
        await db.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash(previous)))
    raw = secrets.token_urlsafe(32)
    db.add(LoginSession(token_hash=token_hash(raw), user_id=user.id, csrf=secrets.token_hex(32), expires=int(time.time()) + LIFETIME))
    response = RedirectResponse("/workspace", status_code=303)
    response.set_cookie(COOKIE, raw, max_age=LIFETIME, httponly=True,
                        secure=request.app.state.settings.secure_cookie, samesite="lax")
    response.delete_cookie("pb_login")
    return response


@router.get("/auth")
async def session(db: DB, auth: Identity):
    user, login_session = auth
    projects = (await db.scalars(select(Project).join(Membership).where(Membership.user_id == user.id, Membership.active.is_(True)))).all()
    pending = (await db.execute(select(Invitation, Project).join(Project, Project.id == Invitation.project_id)
                                .where(Invitation.email == user.email))).all()
    return {"projects": [{"id": p.id, "name": p.name} for p in projects], "csrf": login_session.csrf,
            "pending": [{"id": i.id, "project": p.name, "role": i.role} for i, p in pending]}


@router.post("/auth/logout", status_code=204)
async def logout(request: Request, db: DB, actor: Actor, auth: Identity):
    await db.delete(auth[1])
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, secure=request.app.state.settings.secure_cookie, httponly=True, samesite="lax")
    return response


@router.post("/projects")
async def create_project(request: Request, body: CreateProject, db: DB, actor: Actor):
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Name required")
    try:
        ZoneInfo(body.zone)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(422, "Invalid time zone")
    key = request.headers.get("idempotency-key", "")
    if not 1 <= len(key) <= 128:
        raise HTTPException(422, "Idempotency-Key required")
    fingerprint = hashlib.sha256(json.dumps(body.model_dump(), sort_keys=True).encode()).hexdigest()
    cached = await db.get(RequestKey, (actor.id, key))
    if cached:
        if cached.fingerprint != fingerprint:
            raise HTTPException(409, "Idempotency key reused with different input")
        await membership(db, cached.response_id, actor.id)
        return {"id": cached.response_id}
    project = Project(id=uid(), name=name, zone=body.zone, version=1)
    db.add(project)
    await db.flush()
    db.add(Membership(project_id=project.id, user_id=actor.id, role="Owner", active=True, revision=1))
    await db.flush()
    log(db, project.id, actor.id, "Project created")
    db.add(RequestKey(user_id=actor.id, key=key, fingerprint=fingerprint, response_id=project.id))
    try:
        await db.flush()
    except IntegrityError:
        raise HTTPException(409, "Concurrent request; retry with the same key")
    return {"id": project.id}


@router.get("/projects/{project_id}")
async def load_project(project_id: str, db: DB, auth: Identity):
    project, member = await membership(db, project_id, auth[0].id)
    data = await snapshot(db, project, auth[0], actor_membership=member)
    return Response(
        content=json.dumps(data, ensure_ascii=False, separators=(",", ":")),
        media_type="application/json",
    )


@router.get("/projects/{project_id}/export")
async def export_project(project_id: str, db: DB, auth: Identity):
    project, m = await membership(db, project_id, auth[0].id)
    owner(m)
    return await snapshot(db, project, auth[0])


@router.get("/projects/{project_id}/calendar.ics")
async def export_calendar_ics(project_id: str, db: DB, auth: Identity):
    project, m = await membership(db, project_id, auth[0].id)
    if m.role == "Observer":
        raise HTTPException(403, "Calendar export requires project contributor access")
    data = await snapshot(db, project, auth[0])
    content = exports.calendar_ics(data)
    return Response(
        content=content,
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="project-{project.id}.ics"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/projects/{project_id}/digest")
async def export_digest(project_id: str, db: DB, auth: Identity):
    project, m = await membership(db, project_id, auth[0].id)
    data = await snapshot(db, project, auth[0])
    content = exports.digest_text(data, observer=(m.role == "Observer"))
    return Response(
        content=content,
        media_type="text/plain; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


class InviteCommand(Strict):
    type: Literal["invitations"]
    email: str
    role: Role


@router.post("/projects/{project_id}/invitations")
async def invite(project_id: str, body: CommandBody, db: DB, actor: Actor):
    project, m = await membership(db, project_id, actor.id)
    owner(m)
    try:
        command = InviteCommand.model_validate(body.command)
        email = normalize_email(command.email)
    except ValueError:
        raise HTTPException(422, "Invalid invitation")
    if email == actor.email or command.role == "Owner":
        raise HTTPException(422, "Cannot invite another owner or yourself")
    await advance(db, project, body.expected_version)
    existing = await db.scalar(select(Invitation).where(Invitation.project_id == project_id, Invitation.email == email))
    already = await db.scalar(select(Membership).join(User, User.id == Membership.user_id).where(Membership.project_id == project_id, User.email == email, Membership.active.is_(True)))
    if existing or already:
        raise HTTPException(409, "Invitation or membership already exists")
    db.add(Invitation(id=uid(), project_id=project_id, email=email, role=command.role, issued_by=actor.id))
    log(db, project_id, actor.id, "Invitation created")
    await db.flush()
    return await snapshot(db, project, actor)


@router.post("/auth/invitations/{invite_id}")
async def respond(invite_id: str, body: Respond, db: DB, actor: Actor):
    invitation = await db.scalar(select(Invitation).where(Invitation.id == invite_id, Invitation.email == actor.email))
    if not invitation:
        raise HTTPException(404, "Invitation unavailable")
    project = await db.get(Project, invitation.project_id)
    await advance(db, project, project.version)
    # Project mutation lock precedes the invitation lock for every invite action.
    invitation = await db.scalar(select(Invitation).where(
        Invitation.id == invite_id, Invitation.email == actor.email
    ).with_for_update())
    if not invitation:
        raise HTTPException(404, "Invitation unavailable")
    if body.accept:
        m = await db.get(Membership, (project.id, actor.id))
        if m and m.active:
            raise HTTPException(409, "Already a member")
        if m:
            m.active, m.role, m.revision = True, invitation.role, m.revision + 1
        else:
            db.add(Membership(project_id=project.id, user_id=actor.id, role=invitation.role, active=True, revision=1))
        await db.flush()
        log(db, project.id, actor.id, "Invitation accepted")
    await db.delete(invitation)
    return {"project": project.id} if body.accept else {}


class RevokeCommand(Strict):
    type: Literal["invitationActions"]
    action: Literal["revoke"]
    code: str


@router.post("/projects/{project_id}/invitationActions")
async def revoke_invitation(project_id: str, body: CommandBody, db: DB, actor: Actor):
    project, m = await membership(db, project_id, actor.id)
    owner(m)
    try:
        command = RevokeCommand.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid invitation action")
    await advance(db, project, body.expected_version)
    i = await db.scalar(select(Invitation).where(Invitation.project_id == project_id, Invitation.id == command.code))
    if not i:
        raise HTTPException(404, "Invitation unavailable")
    await db.delete(i)
    log(db, project_id, actor.id, "Invitation revoked")
    await db.flush()
    return await snapshot(db, project, actor)


class MemberChange(Strict):
    id: str
    role: Role
    active: bool
    revision: int
    name: str
    skills: str
    hours: float
    reserved: float
    from_: str = Field(alias="from")
    to: str
    consent: bool
    verified: bool
    verifiedBy: str | None = None


class MembersCommand(Strict):
    type: Literal["members"]
    member: MemberChange


@router.post("/projects/{project_id}/members")
async def change_member(project_id: str, body: CommandBody, db: DB, actor: Actor):
    project, m = await membership(db, project_id, actor.id)
    owner(m)
    try:
        command = MembersCommand.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid member")
    change = command.member
    await advance(db, project, body.expected_version)
    target = await db.get(Membership, (project_id, change.id))
    if not target:
        raise HTTPException(404, "Member unavailable")
    if target.revision != change.revision:
        raise HTTPException(409, "Stale member revision")
    if target.role == "Owner" or change.role == "Owner" or target.user_id == actor.id:
        raise HTTPException(403, "Owner membership cannot be changed here")
    # This endpoint updates membership only; reject attempts to smuggle different
    # declaration fields or verification via membership administration.
    profile = await latest_capacity(db, project_id, target.user_id)
    visible = profile and profile.consent and target.active and target.role != "Observer"
    actual = ((profile.skills, profile.hours, profile.reserved, profile.starts, profile.ends, True,
               bool(profile.reviewer_id and profile.revision == target.revision)) if visible else
              ("", 0, 0, "", "", False, False))
    if (change.skills, change.hours, change.reserved, change.from_, change.to, change.consent, change.verified) != actual:
        raise HTTPException(422, "Capacity changes require a separate declaration or review")
    target.role, target.active, target.revision = change.role, change.active, target.revision + 1
    log(db, project_id, actor.id, "Membership updated")
    await db.flush()
    return await snapshot(db, project, actor)


class TasksCommand(Strict):
    type: Literal["tasks"]
    task: TaskInput
    remove: bool = False


@router.post("/projects/{project_id}/tasks")
async def save_task(project_id: str, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    if member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    try:
        command = TasksCommand.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid task fields")
    await advance(db, project, body.expected_version)
    # Recheck role after taking the project write lock (revocations also take this lock).
    await db.refresh(member)
    if not member.active or member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    store = LocalTaskStore(db)
    try:
        if command.task.revision == 0 and not command.remove:
            await store.create_draft(project_id, actor.id, command.task)
        else:
            await store.apply_patch(project_id, actor.id, command.task, command.remove)
    except TaskConflict as e:
        raise HTTPException(409, str(e))
    except InvalidTask as e:
        raise HTTPException(422, str(e))
    log(db, project_id, actor.id, "Task removed" if command.remove else "Task saved")
    await db.flush()
    return await snapshot(db, project, actor)


class SourcesCommand(Strict):
    type: Literal["meetings", "checkins"]
    source: SourceInput
    queueExtraction: bool = False


@router.post("/projects/{project_id}/meetings")
@router.post("/projects/{project_id}/checkins")
async def ingest_source(project_id: str, request: Request, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    if member.role == "Observer":
        raise HTTPException(403, "Permission denied")
    try:
        command = SourcesCommand.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid source fields")
    if (command.type != request.url.path.rsplit("/", 1)[-1] or not command.source.consent
            or command.source.kind not in (None, command.type)):
        raise HTTPException(422, "Source type and participant consent required")
    await advance(db, project, body.expected_version)
    await db.refresh(member)
    if not member.active or member.role == "Observer":
        raise HTTPException(403, "Permission denied")
    if command.queueExtraction:
        if member.role not in ("Owner", "Lead"):
            raise HTTPException(403, "Lead permission required to queue extraction")
        if (await get_policy(db, project_id)).paused:
            raise HTTPException(409, "Automation paused")
    source = command.source
    if await db.get(PurgedSource, (project_id, source.id)):
        raise HTTPException(409, "Purged source key cannot be reused")
    prev = await latest_source(db, project_id, source.id)
    if (prev.revision if prev else 0) != source.revision:
        raise HTTPException(409, "Stale source revision")
    if prev and (prev.kind != command.type or
                 (prev.author_id != actor.id and member.role not in ("Owner", "Lead"))):
        raise HTTPException(403, "Source correction not permitted")
    saved = await save_source(db, project_id, actor.id, command.type, source)
    await emit(db, project_id, actor.id, "source.version", f"{saved.key}@{saved.revision}",
               {"key": saved.key, "revision": saved.revision, "hash": saved.content_hash})
    log(db, project_id, actor.id, "Source saved")
    if command.queueExtraction:
        await enqueue_extraction(db, project_id, actor.id, saved)
    await db.flush()
    return await snapshot(db, project, actor)


class BudgetCommand(Strict):
    type: Literal["budget"]
    policy: PolicyInput


@router.post("/projects/{project_id}/budget")
async def update_budget(project_id: str, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    owner(member)
    try:
        command = BudgetCommand.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid budget fields")
    await advance(db, project, body.expected_version)
    await db.refresh(member)
    if not member.active:
        raise HTTPException(403, "Permission denied")
    owner(member)
    policy = await get_policy(db, project_id, create=True)
    apply_policy(policy, command.policy)
    log(db, project_id, actor.id, "Model budget updated")
    await db.flush()
    return await snapshot(db, project, actor)


class ModelCheck(Strict):
    provider: Literal["sarvam"]
    operation: Literal["extraction", "planning"] = "extraction"


@router.post("/projects/{project_id}/runs/check")
async def check_model(project_id: str, request: Request, body: ModelCheck, db: DB, actor: Actor):
    _, member = await membership(db, project_id, actor.id)
    owner(member)
    actor_id = actor.id
    if not sarvam_configured():
        raise HTTPException(422, "Sarvam key missing from API environment")
    gateway = request.app.state.sarvam_gateway
    # Gateway commits reservations separately from the provider invocation.
    # Release the read-only auth transaction before acquiring a new write lock.
    await db.commit()
    try:
        result = await gateway.run(
            project_id, actor_id,
            ModelRequest(body.operation, "connection-check-v2", {"operation": "connectivity"},
                         synthetic=True, use_cache=False, max_output_tokens=512),
        )
    except GatewayDenied:
        raise HTTPException(404, "Project unavailable")
    return {"run_id": result.run_id, "status": result.status, "reason": result.reason,
            "model": result.model, "output": result.output.model_dump() if result.output else None}


class ReconcileRunsInput(Strict):
    max_age_seconds: int = Field(default=300, ge=0, le=86400)


@router.post("/projects/{project_id}/runs/reconcile")
async def reconcile_model_runs(
    project_id: str,
    db: DB,
    actor: Actor,
    body: ReconcileRunsInput = ReconcileRunsInput(),
):
    _, member = await membership(db, project_id, actor.id)
    owner(member)
    run_ids = await reconcile_runs(
        db,
        project_id,
        max_age_seconds=body.max_age_seconds,
        actor_id=actor.id,
    )
    return {"reconciled": len(run_ids), "run_ids": run_ids}


@router.get("/projects/{project_id}/model-runs/{run_id}")
async def model_run_detail(project_id: str, run_id: str, db: DB, auth: Identity):
    _, member = await membership(db, project_id, auth[0].id)
    if member.role == "Observer":
        raise HTTPException(403, "Permission denied")
    row = await db.get(ModelRun, (project_id, run_id))
    if row is None:
        raise HTTPException(404, "Model run unavailable")
    attempts = (await db.scalars(select(ModelAttempt).where(
        ModelAttempt.project_id == project_id, ModelAttempt.run_id == run_id
    ).order_by(ModelAttempt.number))).all()
    return {"id": row.id, "operation": row.operation, "prompt_version": row.prompt_version,
            "status": row.status, "reason": row.detail, "model": row.chosen_model,
            "attempts": [{"number": a.number, "model": a.model, "provider": a.provider,
                          "outcome": a.outcome, "reported_input_tokens": a.input_tokens,
                          "reported_output_tokens": a.output_tokens, "reserved_input_tokens": a.reserved_input,
                          "reserved_output_tokens": a.reserved_output, "accounted_tokens": a.accounted_tokens,
                          "reserved_inr": a.reserved_micros / 1_000_000, "input_inr_per_million": a.input_rate,
                          "output_inr_per_million": a.output_rate, "accounted_inr": a.accounted_micros / 1_000_000,
                          "latency_ms": a.elapsed_ms}
                         for a in attempts]}


class RequirementCommand(Strict):
    type: Literal["requirements"]
    item: RequirementInput


@router.post("/projects/{project_id}/requirements")
@router.post("/projects/{project_id}/requirements/{requirement_id}/versions")
async def write_requirement(project_id: str, body: CommandBody, db: DB, actor: Actor, requirement_id: str | None = None):
    project, member = await membership(db, project_id, actor.id)
    if member.role == "Observer":
        raise HTTPException(403, "Permission denied")
    try:
        command = RequirementCommand.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid requirement fields")
    item = command.item
    if requirement_id is not None and (requirement_id != item.id or item.revision == 0):
        raise HTTPException(422, "Requirement route does not match version")
    if requirement_id is None and item.revision != 0:
        raise HTTPException(422, "Use revision route for existing requirements")
    if item.approved and member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Approval requires Owner or Lead")
    await advance(db, project, body.expected_version)
    await db.refresh(member)
    if not member.active or member.role == "Observer" or (item.approved and member.role not in ("Owner", "Lead")):
        raise HTTPException(403, "Permission denied")
    try:
        await save_requirement(db, project_id, actor.id, item)
    except RequirementConflict as exc:
        raise HTTPException(409, str(exc))
    except RequirementInvalid as exc:
        raise HTTPException(422, str(exc))
    log(db, project_id, actor.id, "Requirement approved" if item.approved else "Requirement draft saved")
    await db.flush()
    return await snapshot(db, project, actor)


class ArtifactCommand(Strict):
    type: Literal["adrs", "documents", "tests", "milestones"]
    item: ArtifactInput


@router.post("/projects/{project_id}/milestones")
@router.post("/projects/{project_id}/adrs")
@router.post("/projects/{project_id}/documents")
@router.post("/projects/{project_id}/tests")
async def write_artifact(project_id: str, request: Request, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    try:
        command = ArtifactCommand.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid artifact fields")
    item = command.item
    route = {"Milestone": "milestones", "ADR": "adrs", "Document": "documents", "Test case": "tests",
             "Definition of done": "tests", "Test result": "tests"}[item.kind]
    if command.type != route or request.url.path.rsplit("/", 1)[-1] != route:
        raise HTTPException(422, "Artifact kind and route do not match")
    def permitted():
        return member.active and member.role != "Observer" and (
            not item.approved or member.role in ("Owner", "Lead") or
            (item.kind == "Test result" and member.role == "QA"))
    if not permitted():
        raise HTTPException(403, "Permission denied")
    await advance(db, project, body.expected_version)
    await db.refresh(member)
    if not permitted():
        raise HTTPException(403, "Permission denied")
    try:
        await save_artifact(db, project_id, actor.id, item)
    except RequirementConflict as exc:
        raise HTTPException(409, str(exc))
    except RequirementInvalid as exc:
        raise HTTPException(422, str(exc))
    log(db, project_id, actor.id, f"{item.kind} {'approved' if item.approved else 'draft saved'}")
    await db.flush()
    return await snapshot(db, project, actor)


@router.post("/projects/{project_id}/replans")
async def propose_replan(project_id: str, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    if member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    try:
        command = ReplanCommand.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid replan fields")
    await advance(db, project, body.expected_version)
    await db.refresh(member)
    if not member.active or member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    try:
        if command.option == "Keep date":
            if not await LocalTaskStore(db).get(project_id, command.id):
                raise InvalidTask("Task unavailable")
            log(db, project_id, actor.id, f"Date retained: {command.id}")
        else:
            patch = {"deps": command.deps} if command.option == "Resequence" else {"date": command.date}
            row = await create_proposal(db, project_id, actor.id, command.id, patch, f"Manual {command.option.lower()} requested by project lead", cascade=command.option=="Shift successors")
            log(db, project_id, actor.id, f"Proposal created: {row.id}")
    except InvalidTask as exc:
        raise HTTPException(422, str(exc))
    await db.flush()
    return await snapshot(db, project, actor)


@router.post("/projects/{project_id}/proposals/{proposal_id}/{operation}")
async def decide_proposal(project_id: str, proposal_id: str, operation: str, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    try:
        command = ReviewCommand.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid proposal review")
    if command.id != proposal_id or command.op != operation:
        raise HTTPException(422, "Proposal route mismatch")
    # PostgreSQL: serialize retries, decisions, revocations and all task edits by project.
    # SQLite: advance() still guards one committed write via project compare-and-swap.
    await lock_project(db, project_id)
    await db.refresh(member)
    if not member.active or member.role == "Observer":
        raise HTTPException(403, "Permission denied")
    row = await db.get(ProposalRow, (project_id, proposal_id))
    if not row:
        raise HTTPException(404, "Proposal unavailable")
    assignment = row.payload.get("assignment")
    intended = assignment and row.payload["patch"]["owner"] == actor.id
    permitted = ((intended if command.op == "accept" else
                  member.role in ("Owner", "Lead") or (intended and command.op == "reject" and row.status == "Awaiting acceptance")))
    if not permitted or (command.op == "accept" and not assignment):
        raise HTTPException(403, "Permission denied")
    if row.revision != command.revision or not secrets.compare_digest(row.fingerprint, command.hash):
        raise HTTPException(409, "Stale proposal revision or hash")
    # Exact duplicate approve of an already-applied proposal is a read, not another write.
    if row.status == "Applied" and command.op == ("accept" if assignment else "approve"):
        return await snapshot(db, project, actor)
    await advance(db, project, body.expected_version)
    await db.refresh(member)
    if not member.active or member.role == "Observer":
        raise HTTPException(403, "Permission denied")
    try:
        result = await review_proposal(db, project_id, actor.id, row, command)
    except TaskConflict as exc:
        raise HTTPException(409, str(exc))
    except InvalidTask as exc:
        raise HTTPException(422, str(exc))
    if result == "Applied":
        revision = row.payload["expected"] + 1
        event = await emit(db, project_id, actor.id, "proposal.applied", row.id,
                           {"proposal_id": row.id, "hash": row.fingerprint, "revision": revision})
        db.add(LocalExecution(project_id=project_id, proposal_id=row.id, event_id=event.id,
                              proposal_hash=row.fingerprint, task_revision=revision, applied_at=job_time()))
    log(db, project_id, actor.id, f"Proposal {result.lower()}: {row.id} r{row.revision}")
    await db.flush()
    return await snapshot(db, project, actor)


class JobCheckCommand(Strict):
    type: Literal["jobCheck"]


@router.post("/projects/{project_id}/jobs/check")
async def queue_job_check(project_id: str, request: Request, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    if member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    try:
        JobCheckCommand.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Only the fixed local diagnostic is supported")
    key = request.headers.get("Idempotency-Key", "")
    if not key or len(key) > 128:
        raise HTTPException(422, "Idempotency key required")
    await lock_project(db, project_id)
    await db.refresh(project)
    await db.refresh(member)
    if not member.active or member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    if project.version != body.expected_version:
        raise HTTPException(409, "Stale project version")
    policy = await get_policy(db, project_id)
    if policy.paused:
        raise HTTPException(409, "Automation paused")
    external_id = hashlib.sha256(f"{actor.id}:{key}".encode()).hexdigest()
    try:
        await receive(db, project_id, actor.id, "diagnostic", external_id, {})
    except EventConflict:
        raise HTTPException(409, "Conflicting event")
    return await snapshot(db, project, actor)


class RecoveryCommand(Strict):
    type: Literal["recovery"]
    id: str = Field(min_length=1, max_length=36)
    action: Literal["retry"]


@router.post("/projects/{project_id}/recovery")
async def recover_local_job(project_id: str, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    owner(member)
    try:
        command = RecoveryCommand.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Only safe local scheduled retry is supported")
    await advance(db, project, body.expected_version)
    await db.refresh(member)
    if not member.active or member.role != "Owner":
        raise HTTPException(403, "Permission denied")
    if (await get_policy(db, project_id)).paused:
        raise HTTPException(409, "Automation paused")
    if not await retry_now(db, project_id, command.id):
        raise HTTPException(409, "Retry unavailable or already scheduled")
    log(db, project_id, actor.id, f"Local job retry expedited: {command.id}")
    await db.flush()
    return await snapshot(db, project, actor)


async def enqueue_extraction(db, project_id, actor_id, source):
    source_ref = f"{source.key}@{source.revision}"
    already = await db.scalar(select(InboxEvent).where(InboxEvent.project_id == project_id,
                    InboxEvent.kind == "source.extract", InboxEvent.external_id == source_ref))
    if already:
        return
    await receive(db, project_id, actor_id, "source.extract", source_ref,
                  {"key": source.key, "revision": source.revision, "hash": source.content_hash})
    log(db, project_id, actor_id, f"Local extraction queued: {source_ref}")


class ExtractCommand(Strict):
    type: Literal["extract"]
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}@[1-9][0-9]{0,8}$")


@router.post("/projects/{project_id}/standups/{source_ref}/extract")
async def request_extraction(project_id: str, source_ref: str, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    if member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    try:
        command = ExtractCommand.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Exact source revision required")
    if command.id != source_ref:
        raise HTTPException(422, "Source route mismatch")
    await lock_project(db, project_id)
    await db.refresh(project)
    await db.refresh(member)
    if not member.active or member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    if project.version != body.expected_version:
        raise HTTPException(409, "Stale project version")
    source_key, revision = source_ref.rsplit("@", 1)
    source = await latest_source(db, project_id, source_key)
    if not source:
        raise HTTPException(404, "Source unavailable")
    if source.revision != int(revision) or not source.consent:
        raise HTTPException(409, "Latest consented source required")
    if (await get_policy(db, project_id)).paused:
        raise HTTPException(409, "Automation paused")
    await enqueue_extraction(db, project_id, actor.id, source)
    await db.flush()
    return await snapshot(db, project, actor)


@router.post("/projects/{project_id}/candidates/{candidate_id}/review")
async def candidate_review(project_id: str, candidate_id: str, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    if member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    try:
        command = CandidateCommand.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid candidate review fields")
    if command.id != candidate_id:
        raise HTTPException(422, "Candidate route mismatch")
    # Serialize with source corrections, task edits, role changes and competing reviews.
    await lock_project(db, project_id)
    await db.refresh(project)
    await db.refresh(member)
    if not member.active or member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    candidate = await get_candidate(db, project_id, candidate_id)
    if not candidate:
        raise HTTPException(404, "Candidate unavailable")
    previous = await latest_review(db, project_id, candidate_id)
    try:
        if check_command(candidate, previous, command, actor.id):
            return await snapshot(db, project, actor)
        await advance(db, project, body.expected_version)
        await decide(db, project_id, actor.id, candidate, previous, command)
    except CandidateConflict as exc:
        raise HTTPException(409, str(exc))
    except CandidateInvalid as exc:
        raise HTTPException(422, str(exc))
    log(db, project_id, actor.id, f"Candidate {command.action}: {candidate_id} r{command.revision+1}")
    await db.flush()
    return await snapshot(db, project, actor)

class PurgeCommand(Strict):
    type: Literal["purge"]
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")


@router.post("/projects/{project_id}/memoryClaim")
@router.post("/projects/{project_id}/memoryReview")
@router.post("/projects/{project_id}/purge")
async def memory_command(project_id: str, request: Request, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    kind = request.url.path.rsplit("/", 1)[-1]
    allowed = ("Owner",) if kind == "purge" else ("Owner", "Lead")
    if member.role not in allowed:
        raise HTTPException(403, "Permission denied")
    try:
        cmd = {"memoryClaim": ClaimCommand, "memoryReview": ClaimReview, "purge": PurgeCommand}[kind].model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid memory command")
    await lock_project(db, project_id)
    await db.refresh(member)
    if not member.active or member.role not in allowed:
        raise HTTPException(403, "Permission denied")
    await advance(db, project, body.expected_version)
    try:
        if kind == "memoryClaim":
            await create_claim(db, project_id, actor.id, cmd)
        elif kind == "memoryReview":
            await review_claim(db, project_id, actor.id, cmd)
        else:
            await purge_source(db, project_id, cmd.id)
    except MemoryConflict as exc:
        raise HTTPException(409, str(exc))
    except MemoryInvalid as exc:
        raise HTTPException(422, str(exc))
    log(db, project_id, actor.id, {"memoryClaim": "Memory claim proposed", "memoryReview": "Memory claim reviewed", "purge": "Source purged"}[kind])
    await db.flush()
    return await snapshot(db, project, actor)


@router.get("/projects/{project_id}/memory")
async def search_memory(project_id: str, db: DB, auth: Identity, q: str = "", as_of: str | None = None, k: int = 50):
    project, member = await membership(db, project_id, auth[0].id)
    if member.role == "Observer":
        raise HTTPException(403, "Permission denied")
    from datetime import date
    from .memory import search_claims
    try:
        if as_of and date.fromisoformat(as_of).isoformat() != as_of:
            raise ValueError()
    except ValueError:
        raise HTTPException(422, "Use YYYY-MM-DD")
    if not 1 <= k <= 100 or len(q) > 400:
        raise HTTPException(422, "Invalid search bounds")
    items = await claims(db, project.id, await list_sources(db, project.id), as_of)
    matched = search_claims(items, q, k)
    return {"status": "known" if matched else "unknown", "claims": matched}


class RetentionInput(Strict):
    expected_version: int = Field(ge=1)


@router.post("/projects/{project_id}/retention/preview")
async def preview_project_retention(project_id: str, db: DB, actor: Actor):
    _, member = await membership(db, project_id, actor.id)
    if member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Owner or Lead access required")
    return await retention.apply_retention(db, project_id, dry_run=True)


@router.post("/projects/{project_id}/retention/purge")
async def purge_expired_sources(project_id: str, body: RetentionInput, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    owner(member)
    project = await lock_project(db, project_id)
    if not project:
        raise HTTPException(404, "Project unavailable")
    await db.refresh(member)
    if not member.active or member.role != "Owner":
        raise HTTPException(403, "Owner access required")
    if project.version != body.expected_version:
        raise HTTPException(409, "Project updated; refresh before purging")
    result = await retention.apply_retention(db, project_id, actor_id=actor.id, dry_run=False)
    await db.flush()
    return {"retention": result, "project": await snapshot(db, project, actor)}

@router.post("/projects/{project_id}/capacityDeclare")
@router.post("/projects/{project_id}/profileReview")
async def capacity_command(project_id: str, request: Request, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    reviewing = request.url.path.endswith("/profileReview")
    if member.role == "Observer" or (reviewing and member.role != "Owner"):
        raise HTTPException(403, "Permission denied")
    try:
        cmd = (CapacityReview if reviewing else Declaration).model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid capacity fields")
    await lock_project(db, project_id)
    await db.refresh(member)
    if not member.active or member.role == "Observer" or (reviewing and member.role != "Owner"):
        raise HTTPException(403, "Permission denied")
    await advance(db, project, body.expected_version)
    try:
        if reviewing:
            await review_capacity(db, project_id, actor.id, cmd)
        else:
            await declare_capacity(db, project_id, member, cmd)
    except CapacityConflict as exc:
        raise HTTPException(409, str(exc))
    except CapacityInvalid as exc:
        raise HTTPException(422, str(exc))
    log(db, project_id, actor.id, "Capacity reviewed" if reviewing else "Capacity declaration saved")
    await db.flush()
    return await snapshot(db, project, actor)

@router.post("/projects/{project_id}/plans")
@router.post("/projects/{project_id}/planReview")
async def scope_plan_command(project_id: str, request: Request, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    if member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    reviewing = request.url.path.endswith("/planReview")
    try:
        cmd = (PlanReview if reviewing else PlanCommand).model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid plan fields")
    await lock_project(db, project_id)
    await db.refresh(member)
    if not member.active or member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    if not reviewing and (await get_policy(db, project_id)).paused:
        raise HTTPException(409, "Automation paused")
    if reviewing:
        row = await db.get(ScopePlan, (project_id, cmd.id))
        if not row:
            raise HTTPException(404, "Plan unavailable")
        if not secrets.compare_digest(row.fingerprint, cmd.hash):
            raise HTTPException(409, "Stale plan hash")
        if row.status == "Applied" and cmd.action == "approve":
            return await snapshot(db, project, actor)
        if row.status != "Pending":
            raise HTTPException(409, "Plan is already terminal")
    await advance(db, project, body.expected_version)
    try:
        if reviewing:
            result = await review_plan(db, row, actor.id, cmd)
            log(db, project_id, actor.id, f"Scope plan {result.lower()}: {row.id}")
        else:
            row = await create_plan(db, project_id, actor.id, cmd)
            log(db, project_id, actor.id, f"Scope plan proposed: {row.id}")
    except TaskConflict as exc:
        raise HTTPException(409, str(exc))
    except InvalidTask as exc:
        raise HTTPException(422, str(exc))
    await db.flush()
    return await snapshot(db, project, actor)

@router.get("/projects/{project_id}/allocation-preview")
async def preview_allocation(project_id: str, version: int, db: DB, auth: Identity):
    actor = auth[0]
    project, member = await membership(db, project_id, actor.id)
    if member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    if project.version != version or (await get_policy(db, project_id)).paused:
        raise HTTPException(409, "Automation paused or project changed")
    ctx = await allocation_context(db, project_id)
    result = await asyncio.to_thread(allocation_plan, ctx, project_id, actor.id, version)
    await db.refresh(project)
    await db.refresh(member)
    if not member.active or member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    if project.version != version:
        raise HTTPException(409, "Project changed")
    return result


@router.post("/projects/{project_id}/delegations")
@router.post("/projects/{project_id}/autoAllocate")
async def delegation_command(project_id: str, request: Request, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    if member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    automatic = request.url.path.endswith("/autoAllocate")
    try:
        cmd = (AutoAllocate if automatic else DelegateCommand).model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid delegation fields")
    await lock_project(db, project_id)
    await db.refresh(member)
    if not member.active or member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    await advance(db, project, body.expected_version)
    try:
        if automatic:
            if (await get_policy(db, project_id)).paused:
                raise HTTPException(409, "Automation paused")
            rows = await allocate(db, project_id, actor.id, body.expected_version, cmd.preview)
            log(db, project_id, actor.id, f"Coordinated allocation proposed: {len(rows)}")
        elif cmd.commitment:
            row = await assign_reviewed(db, project_id, actor.id, cmd)
            log(db, project_id, actor.id, f"Commitment assignment proposed: {row.id}")
        else:
            row = await make_assignment(db, project_id, actor.id, cmd.id, cmd.owner, previous=cmd.previous)
            log(db, project_id, actor.id, f"Assignment proposed: {row.id}")
    except (InvalidTask, CandidateInvalid) as exc:
        raise HTTPException(422, str(exc))
    except (TaskConflict, CandidateConflict) as exc:
        raise HTTPException(409, str(exc))
    await db.flush()
    return await snapshot(db, project, actor)

@router.post("/projects/{project_id}/evidence")
async def ingest_evidence(project_id: str, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    allowed = ("Owner", "Lead", "QA")
    if member.role not in allowed:
        raise HTTPException(403, "Permission denied")
    try:
        item, delivery, fingerprint = evidence.parse(body.command, actor.id)
    except ValueError:
        raise HTTPException(422, "Invalid evidence fields")
    await lock_project(db, project_id)
    await db.refresh(member)
    await db.refresh(project)
    if not member.active or member.role not in allowed:
        raise HTTPException(403, "Permission denied")
    existing = await db.get(EvidenceEvent, (project_id, delivery))
    if existing:
        if existing.fingerprint != fingerprint:
            raise HTTPException(409, "Delivery ID already used with different evidence")
        return await snapshot(db,project,actor)
    await advance(db,project,body.expected_version)
    task = await LocalTaskStore(db).get(project_id,item.task)
    artifacts = await list_requirements(db,project_id) + await list_artifacts(db,project_id)
    evidence.validate(item, task, artifacts)
    payload = {**item.model_dump(exclude_none=True),"id":delivery,"reviewer":actor.id,"at":now(),
               "origin":"Manual"}
    db.add(EvidenceEvent(project_id=project_id,delivery=delivery,task_key=item.task,actor_id=actor.id,
                         project_version=project.version,fingerprint=fingerprint,payload=payload))
    log(db,project_id,actor.id,f"Evidence recorded: {delivery}")
    await db.flush()
    return await snapshot(db,project,actor)

class ReadCommand(Strict):
    type: Literal["notifications"]
    ids: list[str] = Field(max_length=5000)


class ReportCommand(Strict):
    type: Literal["reports"]
    approve: str | None = Field(default=None,max_length=50)


class QuestionCommand(Strict):
    type: Literal["questions"]
    task: str = Field(min_length=1,max_length=80)
    question: str = Field(min_length=1,max_length=2000)
    answer: str | None = Field(default=None,min_length=1,max_length=2000)
    id: str | None = Field(default=None,max_length=36)


@router.post("/projects/{project_id}/reports")
@router.post("/projects/{project_id}/notifications")
@router.post("/projects/{project_id}/questions")
async def monitor_command(project_id: str, request: Request, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db,project_id,actor.id)
    path = request.url.path.rsplit("/",1)[-1]
    try:
        cmd = {"reports":ReportCommand,"notifications":ReadCommand,"questions":QuestionCommand}[path].model_validate(body.command)
    except ValueError:
        raise HTTPException(422,"Invalid monitoring command")
    await lock_project(db,project_id)
    await db.refresh(member)
    await db.refresh(project)
    if not member.active or member.role=="Observer":
        raise HTTPException(403,"Permission denied")
    if (path=="reports" or (path=="questions" and cmd.answer is not None)) and member.role not in ("Owner","Lead"):
        raise HTTPException(403,"Lead review required")
    view = await snapshot(db,project,actor)
    await advance(db,project,body.expected_version)
    def record(kind,key,payload):
        db.add(WorkspaceRecord(project_id=project_id,kind=kind,key=key,actor_id=actor.id,payload=payload))
    if path=="notifications":
        if not set(cmd.ids).issubset(view["findings"]):
            raise HTTPException(409,"Findings changed")
        seen=sorted({monitoring.fingerprint(f) for f in view["read"]+cmd.ids})
        prior=await db.get(WorkspaceRecord,(project_id,"read",actor.id))
        if prior:
            prior.payload={"seen":seen}
        else:
            record("read",actor.id,{"seen":seen})
        action="Notifications acknowledged"
    elif path=="reports":
        if cmd.approve:
            prior=await db.get(WorkspaceRecord,(project_id,"report",cmd.approve))
            if not prior or prior.payload["approved"]:
                raise HTTPException(409,"Draft unavailable")
            prior.payload={**prior.payload,"approved":True}
            action="Report approved"
        else:
            at=now()
            record("report",at,{"at":at,"text":view["currentReport"],"approved":False})
            action="Report saved"
    else:
        if not cmd.question.strip() or (cmd.answer is not None and not cmd.answer.strip()):
            raise HTTPException(422,"Provide nonempty text")
        if cmd.answer is None:
            if cmd.id or not any(t["id"]==cmd.task for t in view["tasks"]):
                raise HTTPException(422,"Current task required")
            key=uid()
            record("question",key,{"id":key,"task":cmd.task,"question":cmd.question,"author":actor.id})
            action="Question asked"
        else:
            prior=await db.get(WorkspaceRecord,(project_id,"question",cmd.id or ""))
            if not prior or prior.payload.get("answer") or prior.payload["task"]!=cmd.task or prior.payload["question"]!=cmd.question:
                raise HTTPException(409,"Question unavailable")
            prior.payload={**prior.payload,"answer":cmd.answer}
            action="Question answered"
    log(db,project_id,actor.id,action)
    await db.flush()
    return await snapshot(db,project,actor)


@router.post("/projects/{project_id}/standups/{source_ref}/analysis")
async def analyze_standup(project_id: str, source_ref: str, body: ai.Analysis, request: Request, db: DB, actor: Actor):
    actor_id = actor.id
    project, member = await membership(db, project_id, actor_id)
    owner(member)
    try:
        ExtractCommand(type="extract", id=source_ref)
    except ValueError:
        raise HTTPException(422, "Invalid source reference")
    if not 0 <= body.end - body.start < 8:
        raise HTTPException(422, "Choose between one and eight consecutive lines.")
    found = await ai.excerpt(db, project_id, source_ref, body.start, body.end)
    if not found or project.version != body.expected_version:
        raise HTTPException(409, "Refresh the source before analysis")
    source, segments, data = found
    if not segments or any(len(s.text) > 2000 or not data["lines"][str(s.line)] or ai.INJECTION.search(s.text)
                           for s in segments):
        raise HTTPException(422, "Select nonempty lines without instructions or secrets, up to 2000 characters each.")
    nonce = body.preview[:32] if body.preview else uuid4().hex
    token = ai.fingerprint(project_id, actor_id, body, data, nonce)
    gateway = request.app.state.standup_gateway
    model_request = ModelRequest("extraction", ai.VERSION, dict(data, version=project.version, consent=True),
                                 max_output_tokens=768, use_cache=False, preview_id=nonce)
    bounds = gateway.providers["sarvam"].bounds(model_request, ai.configured_model())
    required = bounds.input_tokens + bounds.output_tokens
    if body.preview is None and not body.consent:
        return {"preview": token, "lines": [{"line": int(k), "text": v} for k,v in data["lines"].items()], "tokens": required}
    if not body.consent or body.preview != token:
        raise HTTPException(409, "Review this exact excerpt and confirm consent")
    if not sarvam_configured():
        raise HTTPException(422, "Sarvam key missing from API environment")
    await db.commit()
    try:
        result = await gateway.run(project_id, actor_id, model_request)
    except AlreadyUsed:
        raise HTTPException(409, "Preview already used. Check Agent runs before requesting another.")
    except GatewayDenied:
        raise HTTPException(404, "Project unavailable")
    async with request.app.state.sessions.begin() as fresh:
        project, member = await membership(fresh, project_id, actor_id)
        owner(member)
        found = await ai.excerpt(fresh, project_id, source_ref, body.start, body.end)
        if not found or found[2] != data or project.version != body.expected_version:
            raise HTTPException(409, "Source changed during analysis")
        items = await ai.suggestions(fresh, found[0], found[1], result.output) if result.output else []
        return {"run_id": result.run_id, "status": result.status, "reason": result.reason,
                "items": items, "rejected": len(result.output.candidates) - len(items) if result.output else 0}


@router.post("/projects/{project_id}/brief/answer")
async def answer_brief(project_id: str, body: brief_ai.Question, request: Request, db: DB, actor: Actor):
    actor_id = actor.id
    project, member = await membership(db, project_id, actor_id)
    owner(member)
    if project.version != body.expected_version:
        raise HTTPException(409, "Refresh the project")
    try:
        excerpt = brief_ai.evidence(await snapshot(db, project, actor), body)
    except ValueError:
        raise HTTPException(422, "Check the question and evidence")
    nonce = body.preview[:32] if body.preview else uuid4().hex
    token = ai.fingerprint(project_id, actor_id, body, excerpt, nonce)
    gateway = request.app.state.answer_gateway
    model_request = ModelRequest("planning", brief_ai.VERSION, dict(excerpt=excerpt, version=project.version, consent=True),
                                 max_output_tokens=512, use_cache=False, preview_id=nonce)
    bounds = gateway.providers["sarvam"].bounds(model_request, ai.configured_model())
    if not body.consent and not body.preview:
        return {"preview": token, "excerpt": excerpt, "tokens": bounds.input_tokens + bounds.output_tokens}
    if not body.consent or body.preview != token:
        raise HTTPException(409, "Review the new preview")
    if not sarvam_configured():
        raise HTTPException(422, "Sarvam key missing from API environment")
    await db.commit()
    try:
        result = await gateway.run(project_id, actor_id, model_request)
    except AlreadyUsed:
        raise HTTPException(409, "Already submitted")
    except GatewayDenied:
        raise HTTPException(404, "Project unavailable")
    async with request.app.state.sessions.begin() as fresh:
        project, member = await membership(fresh, project_id, actor_id)
        owner(member)
        if project.version != body.expected_version:
            raise HTTPException(409, "Project changed during analysis")
        return {"run_id": result.run_id, "status": result.status, "reason": result.reason,
                "answers": brief_ai.validated(result.output, excerpt["records"])}


@router.post("/projects/{project_id}/brief/vectors")
async def vector_search(project_id: str, body: vectors.Search, db: DB, actor: Actor):
    await membership(db, project_id, actor.id)
    await lock_project(db, project_id)
    project, member = await membership(db, project_id, actor.id)
    await db.refresh(project)
    await db.refresh(member)
    if not member.active or member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Permission denied")
    if project.version != body.version:
        raise HTTPException(409, "Stale revision")
    policy = await get_policy(db, project_id)
    if policy and policy.paused:
        raise HTTPException(403, "Automation paused")
    return await vectors.scores(db, project, actor, body)


class TriageItem(Strict):
    task: str = Field(min_length=1, max_length=80)
    revision: int = Field(ge=1)
    question: str = Field(min_length=1, max_length=320)


class TriageCommand(Strict):
    type: Literal["triage"]
    items: list[TriageItem] = Field(min_length=1, max_length=10)


class DeliverySettings(Strict):
    type: Literal["deliveryAgent"]
    enabled: bool
    assignments: bool = False
    digestHour: int | None = Field(default=None, ge=0, le=23)


@router.post("/projects/{project_id}/deliveryAgent")
async def delivery_settings(project_id: str, body: CommandBody, db: DB, actor: Actor):
    try:
        cmd = DeliverySettings.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid delivery settings")
    project, member = await membership(db, project_id, actor.id)
    owner(member)
    await advance(db, project, body.expected_version)
    await db.refresh(member)
    owner(member)
    if not member.active:
        raise HTTPException(403, "Inactive owner")
    if cmd.enabled and (await get_policy(db, project_id)).paused:
        raise HTTPException(409, "Automation paused")
    row = await db.get(WorkspaceRecord, (project_id, delivery_agent.KIND, delivery_agent.KEY))
    if row is None:
        row = WorkspaceRecord(project_id=project_id, kind=delivery_agent.KIND, key=delivery_agent.KEY)
        db.add(row)
    row.actor_id = actor.id
    previous = row.payload or {}
    row.payload = {"enabled": cmd.enabled, "assignments": cmd.enabled and cmd.assignments,
                   "digestHour": cmd.digestHour if cmd.enabled else None}
    if "summary" in previous:
        row.payload["summary"] = previous["summary"]
    log(db, project_id, actor.id, "Background deadline watch " + ("enabled" if cmd.enabled else "disabled"))
    await db.flush()
    if cmd.enabled:
        await delivery_agent.sweep(db, project_id)
        await db.flush()
    return await snapshot(db, project, actor)


@router.post("/projects/{project_id}/triage")
async def triage(project_id: str, body: CommandBody, db: DB, actor: Actor):
    """One approved batch, one revision. Recheck every action before writing any."""
    try:
        cmd = TriageCommand.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid follow-up batch")
    await membership(db, project_id, actor.id)
    project = await lock_project(db, project_id)
    _, member = await membership(db, project_id, actor.id)
    await db.refresh(member)
    if not member.active or member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Lead required")
    view = await snapshot(db, project, actor)
    if view["policy"]["paused"] or project.version != body.expected_version:
        raise HTTPException(409, "Automation paused or project changed")
    tasks = {t["id"]: t for t in view["tasks"] if t["status"] == "Blocked"}
    excluded = {n["task"] for n in view["notes"]}
    excluded.update(q["task"] for q in view["proposals"] if q["status"] in ("Pending", "Needs clarification", "Awaiting acceptance"))
    for item in cmd.items:
        if (not item.question.strip() or item.task in excluded
                or tasks.get(item.task, {}).get("revision") != item.revision):
            raise HTTPException(409, "Review changed blockers")
        excluded.add(item.task)
    await advance(db, project, body.expected_version)
    for item in cmd.items:
        key = uid()
        db.add(WorkspaceRecord(project_id=project_id, actor_id=actor.id, kind="question", key=key,
                               payload=dict(id=key, task=item.task, question=item.question.strip(), author=actor.id)))
        log(db, project_id, actor.id, "Approved blocker follow-up · " + item.task)
    at = now()
    db.add(WorkspaceRecord(project_id=project_id, actor_id=actor.id, kind="report", key=at,
                           payload=dict(at=at, text=view["currentReport"], approved=False)))
    log(db, project_id, actor.id, "Triage snapshot saved")
    await db.flush()
    return await snapshot(db, project, actor)


@router.post("/projects/{project_id}/integrations")
async def configure_integration(project_id: str, body: CommandBody, db: DB, actor: Actor):
    project, member = await membership(db, project_id, actor.id)
    owner(member)
    try:
        cmd = integrations.IntegrationCommand.model_validate(body.command)
    except ValueError:
        raise HTTPException(422, "Invalid integration command")
    await advance(db, project, body.expected_version)
    await db.refresh(member)
    if not member.active or member.role != "Owner":
        raise HTTPException(403, "Owner access required")
    try:
        updated = await integrations.toggle_integration(db, project_id, actor.id, cmd)
    except PermissionError as exc:
        raise HTTPException(403, str(exc))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    log(db, project_id, actor.id, f"Integration {updated['name']} {'enabled' if updated['enabled'] else 'disabled'}")
    await db.flush()
    return await snapshot(db, project, actor)


@router.get("/projects/{project_id}/integrations/khoj/search")
async def khoj_project_search(project_id: str, q: str, db: DB, auth: Identity):
    project, member = await membership(db, project_id, auth[0].id)
    if member.role == "Observer":
        raise HTTPException(403, "Contributor access required")
    if not await integrations.is_enabled(db, project_id, "Khoj"):
        raise HTTPException(403, "Khoj integration disabled")
    snap = await snapshot(db, project, auth[0])
    return await p2.khoj_search_project(snap, q)


class BindRepoInput(Strict):
    repository: str = Field(min_length=3, max_length=300)


class SyncRepoInput(Strict):
    repository: str | None = Field(default=None, max_length=300)
    token: str | None = Field(default=None, max_length=400)


async def _ensure_github_enabled(db: DB, project_id: str, actor_id: str) -> None:
    if await integrations.is_enabled(db, project_id, "GitHub App"):
        return
    spec = integrations.CATALOG_BY_NAME.get("GitHub App")
    if spec is None or not integrations.is_available(spec):
        raise HTTPException(403, "GitHub App integration disabled")
    await integrations.toggle_integration(
        db,
        project_id,
        actor_id,
        integrations.IntegrationCommand(
            type="integrations",
            adapter=spec.name,
            enabled=True,
            scope=spec.scope,
        ),
    )
    log(db, project_id, actor_id, f"Integration {spec.name} enabled")


@router.post("/projects/{project_id}/integrations/github/bind")
async def bind_github_repo(project_id: str, body: BindRepoInput, db: DB, actor: Actor):
    await membership(db, project_id, actor.id)
    await lock_project(db, project_id)
    _, member = await membership(db, project_id, actor.id)
    owner(member)
    await _ensure_github_enabled(db, project_id, actor.id)
    res = await github_app.bind_repository(db, project_id, actor.id, body.repository)
    log(db, project_id, actor.id, f"Bound GitHub repository {res['repository']}")
    await db.flush()
    return res


@router.post("/projects/{project_id}/integrations/github/sync")
async def sync_github_repo(
    project_id: str,
    request: Request,
    db: DB,
    actor: Actor,
    body: SyncRepoInput = SyncRepoInput(),
):
    await membership(db, project_id, actor.id)
    await lock_project(db, project_id)
    _, member = await membership(db, project_id, actor.id)
    owner(member)
    await _ensure_github_enabled(db, project_id, actor.id)
    transport = getattr(request.app.state, "github_transport", None) or github_app.HttpxGitHubTransport()
    res = await github_app.sync_repository(
        db,
        project_id,
        actor.id,
        transport,
        repository=body.repository,
        token=body.token,
    )
    await db.flush()
    return res


@router.post("/webhooks/github")
@router.post("/integrations/github/webhook")
async def github_webhook(request: Request, db: DB):
    raw = await request.body()
    secret = getattr(request.app.state, "github_webhook_secret", None)
    return await github_app.ingest_webhook(db, raw, dict(request.headers), secret=secret)


class PlaneSyncInput(Strict):
    task: str = Field(min_length=1, max_length=80)
    workspace: str = Field(default="default", min_length=1, max_length=80)


class PlaneReconcileInput(Strict):
    task: str = Field(min_length=1, max_length=80)
    applied_remotely: bool
    external_id: str | None = Field(default=None, max_length=120)


@router.post("/projects/{project_id}/integrations/plane/check")
async def plane_mirror_check(project_id: str, request: Request, db: DB, actor: Actor):
    _, member = await membership(db, project_id, actor.id)
    owner(member)
    transport = getattr(request.app.state, "plane_transport", None) or plane.HttpxPlaneTransport()
    if getattr(request.app.state, "plane_transport", None) is None and (not transport.base_url or not transport.api_key):
        raise HTTPException(422, "Configure PB_PLANE_BASE_URL and PB_PLANE_API_KEY in .env before checking Plane")
    return await plane.check_mirror(db, project_id, actor.id, transport)


@router.post("/projects/{project_id}/integrations/plane/sync")
async def plane_sync_task(project_id: str, body: PlaneSyncInput, request: Request, db: DB, actor: Actor):
    _, member = await membership(db, project_id, actor.id)
    if member.role not in ("Owner", "Lead"):
        raise HTTPException(403, "Owner or Lead required")
    transport = getattr(request.app.state, "plane_transport", None) or plane.HttpxPlaneTransport()
    if getattr(request.app.state, "plane_transport", None) is None and (not transport.base_url or not transport.api_key):
        raise HTTPException(422, "Configure PB_PLANE_BASE_URL and PB_PLANE_API_KEY in .env before syncing Plane")
    return await plane.push_task(db, project_id, actor.id, body.task, transport, project_ref=body.workspace)


@router.post("/projects/{project_id}/integrations/plane/reconcile")
async def plane_reconcile_write(project_id: str, body: PlaneReconcileInput, db: DB, actor: Actor):
    _, member = await membership(db, project_id, actor.id)
    owner(member)
    return await plane.reconcile_write(
        db, project_id, actor.id, body.task, external_id=body.external_id, applied_remotely=body.applied_remotely,
    )


class MeetingRequest(Strict):
    action: Literal["list", "join", "status", "leave", "import", "delete", "cancel_delivery"]
    session: str = Field(default="", pattern=r"^(?:[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12})?$")
    url: str = Field(default="", max_length=4096)
    consent: bool = False
    approve_cost: bool = False
    auto_review: bool = False


def meeting_view(row):
    return {"session": row.key, **{k: row.payload[k] for k in ("host", "state", "created", "delivery", "source") if k in row.payload}}


@router.post("/projects/{project_id}/meeting-sessions")
async def meeting_sessions(project_id: str, body: MeetingRequest, request: Request, db: DB, actor: Actor):
    from .adapters import recall

    action = body.action
    if action != "list":
        await lock_project(db, project_id)
    _, member = await membership(db, project_id, actor.id)
    owner(member)
    provider = request.app.state.recall
    configured = bool(provider and provider.project == project_id)
    rows = (await db.scalars(select(WorkspaceRecord).where(
        WorkspaceRecord.project_id == project_id, WorkspaceRecord.kind == "recall_session"
    ))).all()
    if action == "list":
        return {"configured": configured, "autoReview": True, "sessions": sorted(
            [meeting_view(r) for r in rows if r.payload["state"] != "deleted"],
            key=lambda s: s["created"], reverse=True)}
    if action == "cancel_delivery":
        row = next((r for r in rows if r.key == body.session), None)
        if not row or row.payload.get("delivery") != "pending":
            raise HTTPException(409, "No pending import. Refresh meeting sessions.")
        row.payload = {**row.payload, "delivery": "manual"}
        log(db, project_id, actor.id, "Automatic transcript import cancelled")
        return meeting_view(row)
    if not configured:
        raise HTTPException(409, "Meeting provider unavailable for this project")
    # Leaving and deleting must remain possible after a pause or disconnect.
    if action in ("join", "import"):
        if not await integrations.is_enabled(db, project_id, "Meeting bot"):
            raise HTTPException(403, "Enable Meeting bot before capture")
        policy = await get_policy(db, project_id)
        if policy and policy.paused:
            raise HTTPException(409, "Automation paused")
    if not body.session:
        raise HTTPException(422, "Session identifier required")
    row = next((r for r in rows if r.key == body.session), None)
    if action == "join":
        if not body.consent or not body.approve_cost:
            raise HTTPException(403, "Host, participant and cost approval required")
        host = recall.meeting_host(body.url)
        if not (await integrations.is_enabled(db, project_id, "GitHub App")
                or await integrations.is_enabled(db, project_id, "Plane")):
            raise HTTPException(409, "Enable a P1 integration first")
        if row:
            if row.actor_id != actor.id or row.payload["host"] != host:
                raise HTTPException(409, "Session already used")
            return meeting_view(row)
        if any(r.payload["state"] in recall.ACTIVE for r in rows):
            raise HTTPException(409, "Check the existing session before joining again")
        # Commit a receipt before sending a potentially billable request. A crash
        # or timeout is reconciled by server-generated metadata, never by rejoining.
        nonce = uid()
        row = WorkspaceRecord(project_id=project_id, kind="recall_session", key=body.session,
                              actor_id=actor.id, payload={"host": host, "created": now(),
                              "state": "unconfirmed", "nonce": nonce,
                              **({"delivery": "pending"} if body.auto_review else {})})
        db.add(row)
        if body.auto_review:
            log(db, project_id, actor.id, "Automatic transcript storage and extraction authorized")
        log(db, project_id, actor.id, f"Meeting consent and provider cost approved ({host})")
        await db.commit()
        try:
            remote, state = await asyncio.to_thread(provider.join, body.url, nonce)
        except recall.Rejected:
            remote, state = None, "failed"
        except recall.ERRORS:
            return meeting_view(row)
        async with request.app.state.sessions.begin() as fresh:
            await lock_project(fresh, project_id)
            saved = await fresh.get(WorkspaceRecord, (project_id, "recall_session", body.session))
            if not saved.payload.get("remote"):
                saved.payload = {**saved.payload, "remote": remote, "state": state}
                log(fresh, project_id, actor.id, f"Meeting provider returned {state} ({host})")
            return meeting_view(saved)

    if not row:
        raise HTTPException(404, "Meeting session unavailable")
    if action == "import" and row.payload.get("delivery") in ("pending", "saved"):
        raise HTTPException(409, "Automatic import is pending or already completed")
    old = row.payload["state"]
    if old == "deleted":
        return meeting_view(row)
    if old == "failed" and not row.payload.get("remote"):
        if action == "delete" and body.consent:
            row.payload = {**row.payload, "state": "deleted"}
            log(db, project_id, actor.id, "Dismissed rejected meeting request")
        return meeting_view(row)
    try:
        remote, bot = await asyncio.to_thread(provider.inspect, row.payload.get("remote"), row.payload["nonce"])
        state = recall.public_status(bot)
        segments = None
        if action == "leave" and state in recall.ACTIVE:
            if old != "leaving":
                await asyncio.to_thread(provider.control, remote, "leave")
            state = "leaving"
        elif action == "delete":
            if not body.consent or state not in {"finished", "failed"}:
                raise HTTPException(409, "Confirm deletion after the call finishes")
            await asyncio.to_thread(provider.control, remote, "delete")
            state = "deleted"
        elif action == "import":
            if state != "finished":
                raise HTTPException(409, "Wait for the meeting to finish")
            segments = await asyncio.to_thread(provider.transcript, bot)
        elif old == "leaving" and state in recall.ACTIVE:
            state = "leaving"
    except recall.ERRORS:
        raise HTTPException(503, "Provider result unavailable. Check status before retrying.") from None
    row.payload = {**row.payload, "remote": remote, "state": state}
    if old != state or segments:
        log(db, project_id, actor.id, f"Meeting {action} · {state} ({row.payload['host']})")
    return {**meeting_view(row), **({"segments": segments} if segments else {})}


@router.post("/projects/{project_id}/integrations/{rest:path}")
async def run_integration_action(
    project_id: str,
    rest: str,
    request: Request,
    db: DB,
    actor: Actor,
    file: UploadFile | None = File(default=None),
    input: str | None = Form(default=None),
    consent: str | None = Form(default=None),
):
    name, sep, action = rest.rpartition("/")
    if not sep or not name or not action:
        raise HTTPException(404, "Not Found")
    calendar = (name, action) == ("Google free/busy", "calendar")
    if calendar:
        await lock_project(db, project_id)
    project, member = await membership(db, project_id, actor.id)
    if member.role == "Observer":
        raise HTTPException(403, "Contributor access required")
    policy = await get_policy(db, project_id)
    if policy and policy.paused:
        raise HTTPException(409, "Automation paused")
    if not await integrations.is_enabled(db, project_id, name):
        raise HTTPException(403, f"Integration {name} is disabled")

    spec = integrations.CATALOG_BY_NAME.get(name)
    if spec is None or spec.action != action:
        raise HTTPException(422, "Unsupported integration action")

    consented = str(consent or "").strip().lower() in ("1", "true", "on", "yes")
    if calendar:
        parsed = p2.parse_google_freebusy(input or "", consented, project.zone)
        await p2.store_freebusy(db, project_id, actor.id, parsed)
        await advance(db, project, project.version)
        return parsed
    snap = await snapshot(db, project, actor)

    if (name, action) == ("ICS export", "export"):
        return Response(
            content=exports.calendar_ics(snap),
            media_type="text/calendar; charset=utf-8",
            headers={"Cache-Control": "no-store"},
        )
    if (name, action) == ("Notification digest", "export"):
        return Response(
            content=exports.digest_text(snap, observer=False),
            media_type="text/plain; charset=utf-8",
            headers={"Cache-Control": "no-store"},
        )
    if (name, action) == ("Audio transcription", "transcribe"):
        if file is None:
            raise HTTPException(422, "Recording file required")
        raw = await file.read(25 * 1024 * 1024 + 1)
        engine = getattr(request.app.state, "speech_engine", None)
        return await speech.transcribe_upload(db, project_id, actor.id, file.filename or "audio.wav", raw, consented, engine=engine)
    if (name, action) == ("Meetily", "import"):
        if file is None:
            raise HTTPException(422, "Meetily transcript file required")
        return p2.parse_meetily(await file.read(512 * 1024 + 1), consented)
    if (name, action) == ("Meetily", "export"):
        return Response(
            content=p2.export_meetily_summary(snap),
            media_type="text/plain; charset=utf-8",
            headers={"Cache-Control": "no-store"},
        )
    if (name, action) == ("Browser clip", "capture"):
        return p2.parse_browser_clip(input or "", consented)
    if (name, action) == ("Meeting bot", "meeting"):
        return await p2.validate_meeting_bot(db, project_id, input or "", consented, actor_id=actor.id)
    raise HTTPException(422, "Integration action requires dedicated endpoint")


@router.post("/projects/{project_id}/recordings/{recording}/purge")
async def purge_project_recording(project_id: str, recording: str, db: DB, actor: Actor):
    _, member = await membership(db, project_id, actor.id)
    owner(member)
    removed = await integrations.purge_recording(db, project_id, recording)
    if not removed:
        raise HTTPException(404, "Recording unavailable")
    log(db, project_id, actor.id, f"Purged recording {recording[:12]}")
    await db.flush()
    return Response(status_code=204)
