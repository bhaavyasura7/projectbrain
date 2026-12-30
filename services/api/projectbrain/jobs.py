"""Durable local event receipt and leased processing with optional local extraction."""
from dataclasses import dataclass
import hashlib
import json
import time
from uuid import uuid4

from sqlalchemy import and_, exists, or_, select, update

from .models import ExtractionBatch, InboxEvent, JobRow, LocalExecution, Membership, ModelPolicy, OutboxEvent, SourceVersion, User
from .model_policy import get_policy, lock_project
from .extraction import prepare, persist
from .sources import latest_source

MAX_ATTEMPTS = 3
LEASE_SECONDS = 60
KINDS = {"source.version", "source.extract", "proposal.applied", "diagnostic"}
DETAILS = {
    "queued": "Waiting for worker",
    "leased": "Worker lease active",
    "retry": "Retry scheduled after a transient failure",
    "lease_expired": "Worker lease expired; recovery scheduled",
    "exhausted": "Dead letter: retry limit reached",
    "invalid_event": "Dead letter: invalid or unavailable event",
    "source_ready": "Source revision verified; extraction is a separate explicit request",
    "extraction_ready": "Local extraction complete. Review the results before changing tasks.",
    "execution_verified": "Local approval execution receipt verified",
    "diagnostic_complete": "Local worker check completed; no AI calls",
}
STATUSES = {"queued": "Queued", "running": "Running", "complete": "Complete", "dead": "Failed"}


class EventConflict(Exception):
    pass


class InvalidEvent(Exception):
    pass


def ts():
    return int(time.time())


def fingerprint(kind, payload, actor):
    return hashlib.sha256(json.dumps({"kind": kind, "payload": payload, "actor": actor},
                                     sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def check_payload(kind, payload):
    if kind not in KINDS or not isinstance(payload, dict):
        raise InvalidEvent()
    string_fields = {"source.version": ("key", "hash"), "source.extract": ("key", "hash"), "proposal.applied": ("proposal_id", "hash"),
                     "diagnostic": ()}[kind]
    expected = set(string_fields) | ({"revision"} if kind != "diagnostic" else set())
    if set(payload) != expected or any(not isinstance(payload[k], str) or not payload[k] or len(payload[k]) > 80 for k in string_fields):
        raise InvalidEvent()
    if kind != "diagnostic" and (type(payload["revision"]) is not int or payload["revision"] < 1 or
                                len(payload["hash"]) != 64 or any(c not in "0123456789abcdef" for c in payload["hash"])):
        raise InvalidEvent()


async def emit(db, project_id, actor, kind, external_id, payload):
    """Called inside domain transaction; caller holds project write lock."""
    check_payload(kind, payload)
    digest = fingerprint(kind, payload, actor)
    previous = await db.scalar(select(OutboxEvent).where(
        OutboxEvent.project_id == project_id, OutboxEvent.kind == kind, OutboxEvent.external_id == external_id))
    if previous:
        if previous.fingerprint != digest:
            raise EventConflict()
        return previous
    row = OutboxEvent(project_id=project_id, id=str(uuid4()), kind=kind, external_id=external_id,
                      payload=payload, fingerprint=digest, actor_id=actor, created_at=ts())
    db.add(row)
    await db.flush()
    return row


async def receive(db, project_id, actor, kind, external_id, payload, event_id=None):
    """Durable inbox deduplication + job in a single transaction.

    Serialize receipts by project, including on SQLite. This starts a write
    transaction before reads/inserts and avoids a savepoint-only SQLite commit.
    No public generic external-event endpoint is registered in B11.
    """
    check_payload(kind, payload)
    if not await lock_project(db, project_id):
        raise InvalidEvent()
    digest = fingerprint(kind, payload, actor)
    existing = await db.scalar(select(InboxEvent).where(InboxEvent.project_id == project_id,
                               InboxEvent.kind == kind, InboxEvent.external_id == external_id))
    if existing:
        if existing.fingerprint != digest or (event_id and existing.id != event_id):
            raise EventConflict()
        return existing
    event = InboxEvent(project_id=project_id, id=event_id or str(uuid4()), kind=kind, external_id=external_id,
                       payload=payload, fingerprint=digest, actor_id=actor, received_at=ts())
    db.add(event)
    await db.flush()
    db.add(JobRow(project_id=project_id, id=event.id, state="queued", attempts=0,
                  available_at=event.received_at, detail="queued", updated_at=event.received_at))
    await db.flush()
    return event


async def dispatch_one(db, at=None):
    at = ts() if at is None else at
    candidate = (await db.execute(select(OutboxEvent.project_id, OutboxEvent.id)
                          .where(OutboxEvent.dispatched_at.is_(None))
                          .order_by(OutboxEvent.created_at, OutboxEvent.id).limit(1))).first()
    if not candidate or not await lock_project(db, candidate.project_id):
        return False
    # Global lock order is project then outbox (also used by source purge).
    row = await db.scalar(select(OutboxEvent).where(OutboxEvent.project_id == candidate.project_id,
                          OutboxEvent.id == candidate.id, OutboxEvent.dispatched_at.is_(None)).with_for_update(skip_locked=True))
    if not row:
        return False
    # Compare-and-swap also prevents SQLite duplicate dispatch.
    updated = await db.execute(update(OutboxEvent).where(OutboxEvent.project_id == row.project_id,
                   OutboxEvent.id == row.id, OutboxEvent.dispatched_at.is_(None)).values(dispatched_at=at))
    if updated.rowcount != 1:
        return False
    try:
        check_payload(row.kind, row.payload)
        if fingerprint(row.kind, row.payload, row.actor_id) != row.fingerprint:
            raise InvalidEvent()
        await receive(db, row.project_id, row.actor_id, row.kind, row.external_id, row.payload, row.id)
    except (InvalidEvent, EventConflict):
        # Internal invalid/corrupt events must not block subsequent outbox work.
        row.dispatch_error = "invalid_event"
    return True


@dataclass(frozen=True)
class Lease:
    project_id: str
    id: str
    token: str
    attempt: int


def available(at):
    return or_(and_(JobRow.state == "queued", JobRow.available_at <= at),
               and_(JobRow.state == "running", JobRow.leased_until <= at))


async def claim(db, worker_id, at=None, lease_seconds=LEASE_SECONDS):
    at = ts() if at is None else at
    if lease_seconds < 1:
        raise ValueError("Positive lease required")
    # Expired leases at the attempt limit become durable dead letters, even if paused.
    await db.execute(update(JobRow).where(JobRow.state == "running", JobRow.leased_until <= at,
                                        JobRow.attempts >= MAX_ATTEMPTS).values(
        state="dead", detail="exhausted", lease_token=None, leased_until=None, worker_id=None, updated_at=at))
    paused = exists(select(ModelPolicy.project_id).where(ModelPolicy.project_id == JobRow.project_id, ModelPolicy.paused.is_(True)))
    row = await db.scalar(select(JobRow).where(available(at), JobRow.attempts < MAX_ATTEMPTS, ~paused)
                          .order_by(JobRow.available_at, JobRow.id).limit(1).with_for_update(skip_locked=True))
    if not row:
        return None
    token, attempt = str(uuid4()), row.attempts + 1
    result = await db.execute(update(JobRow).where(JobRow.project_id == row.project_id, JobRow.id == row.id,
               JobRow.attempts == attempt - 1, available(at), ~paused).values(
        state="running", attempts=attempt, lease_token=token, leased_until=at + lease_seconds,
        worker_id=worker_id, detail="leased", updated_at=at))
    return Lease(row.project_id, row.id, token, attempt) if result.rowcount == 1 else None


async def settle(db, lease, outcome, detail, result=None, at=None):
    """Fenced finalization: old/expired workers may never settle a newer claim."""
    at = ts() if at is None else at
    if outcome == "complete" and detail in ("source_ready", "extraction_ready", "execution_verified", "diagnostic_complete"):
        state, available_at = "complete", at
    elif outcome == "retry" and lease.attempt < MAX_ATTEMPTS:
        state, detail, available_at = "queued", "retry", at + 2 ** lease.attempt
    elif outcome in ("retry", "dead"):
        state, detail, available_at = "dead", "exhausted" if outcome == "retry" else "invalid_event", at
    else:
        raise ValueError("Unknown settlement")
    changed = await db.execute(update(JobRow).where(JobRow.project_id == lease.project_id, JobRow.id == lease.id,
                JobRow.state == "running", JobRow.lease_token == lease.token, JobRow.attempts == lease.attempt,
                JobRow.leased_until > at).values(state=state, detail=detail, result=result if state == "complete" else None,
                    available_at=available_at, lease_token=None, leased_until=None, worker_id=None, updated_at=at))
    return changed.rowcount == 1


async def process(db, lease, at=None):
    event = await db.get(InboxEvent, (lease.project_id, lease.id))
    if not event:
        return await settle(db, lease, "dead", "invalid_event", at=at)
    try:
        check_payload(event.kind, event.payload)
        if fingerprint(event.kind, event.payload, event.actor_id) != event.fingerprint:
            raise InvalidEvent()
        if event.kind == "source.extract":
            # Project lock serializes source corrections, permission changes and
            # publication of candidates. Fence settlement before persisting them.
            if not await lock_project(db, lease.project_id):
                raise InvalidEvent()
            member = await db.get(Membership, (lease.project_id, event.actor_id))
            user = await db.get(User, event.actor_id)
            if not member or not member.active or member.role not in ("Owner", "Lead") or not user or not user.active:
                raise InvalidEvent()
            if (await get_policy(db, lease.project_id)).paused:
                return await settle(db, lease, "retry", "retry", at=at)
            source = await latest_source(db, lease.project_id, event.payload["key"])
            if (not source or not source.consent or source.revision != event.payload["revision"] or
                    source.content_hash != event.payload["hash"] or
                    hashlib.sha256(source.text.encode("utf-8")).hexdigest() != source.content_hash):
                raise InvalidEvent()
            if await db.get(ExtractionBatch, (lease.project_id, source.key, source.revision)):
                raise InvalidEvent()
            prepared = await prepare(db, source)
            finished_at = ts() if at is None else at
            if not await settle(db, lease, "complete", "extraction_ready",
                                {"checkpoint": "extraction_ready", "candidates": len(prepared[0])}, at=finished_at):
                return False
            await persist(db, source, event.id, prepared, finished_at)
            return True
        if event.kind == "source.version":
            row = (await db.execute(select(SourceVersion.consent, SourceVersion.content_hash).where(
                SourceVersion.project_id == lease.project_id, SourceVersion.key == event.payload["key"],
                SourceVersion.revision == event.payload["revision"]))).one_or_none()
            if not row or not row.consent or row.content_hash != event.payload["hash"]:
                raise InvalidEvent()
            detail = "source_ready"
        elif event.kind == "proposal.applied":
            row = await db.get(LocalExecution, (lease.project_id, event.payload["proposal_id"]))
            if not row or row.event_id != event.id or row.proposal_hash != event.payload["hash"] or row.task_revision != event.payload["revision"]:
                raise InvalidEvent()
            detail = "execution_verified"
        else:
            detail = "diagnostic_complete"
        # No source contents, model invocation or domain mutation in the worker.
        return await settle(db, lease, "complete", detail, {"checkpoint": detail}, at=at)
    except InvalidEvent:
        return await settle(db, lease, "dead", "invalid_event", at=at)


async def retry_now(db, project_id, job_id):
    """Expedite a scheduled safe local retry, never reset the attempt limit."""
    changed = await db.execute(update(JobRow).where(JobRow.project_id == project_id, JobRow.id == job_id,
                   JobRow.state == "queued", JobRow.detail == "retry", JobRow.attempts < MAX_ATTEMPTS,
                   JobRow.available_at > ts()).values(available_at=ts(), updated_at=ts()))
    return changed.rowcount == 1


async def list_jobs(db, project_id):
    # Pending-first prevents transient disappearance across a concurrent dispatch.
    pending = (await db.scalars(select(OutboxEvent).where(OutboxEvent.project_id == project_id,
                    or_(OutboxEvent.dispatched_at.is_(None), OutboxEvent.dispatch_error.is_not(None)))
                    .order_by(OutboxEvent.created_at.desc()).limit(100))).all()
    rows = (await db.execute(select(JobRow, InboxEvent).join(InboxEvent, and_(
        JobRow.project_id == InboxEvent.project_id, JobRow.id == InboxEvent.id))
        .where(JobRow.project_id == project_id).order_by(JobRow.updated_at.desc(), JobRow.id).limit(100))).all()
    data = [{"id": j.id, "status": STATUSES[j.state], "source": e.kind, "attempts": j.attempts,
             "detail": DETAILS[j.detail], "deadLetter": j.state == "dead",
             "retryable": j.state == "queued" and j.detail == "retry" and j.available_at > ts()}
            for j, e in rows]
    ids = {item["id"] for item in data}
    waiting = [{"id": e.id, "status": "Failed" if e.dispatch_error else "Queued",
                "source": e.kind, "attempts": 0, "detail": DETAILS["invalid_event"] if e.dispatch_error else
                "Durable outbox; waiting for dispatch", "deadLetter": bool(e.dispatch_error), "retryable": False}
               for e in pending if e.id not in ids]
    return (waiting + data)[:100]
