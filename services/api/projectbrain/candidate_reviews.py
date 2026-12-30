"""B13 reviewed standup statements, commitments, and separately approved task proposals."""
from datetime import date, datetime, timezone
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, func, and_

from .models import CandidateReviewRow, ExtractionBatch, ExtractionCandidateRow, Membership, User
from .proposals import create_proposal, digest
from .sources import latest_source
from .tasks import LocalTaskStore, InvalidTask, TaskConflict
from .work_drafts import DraftFields, create_linked_draft, suggested_title
from .model_policy import get_policy


class CandidateConflict(Exception):
    pass


class CandidateInvalid(Exception):
    pass


class CandidateCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["candidateReview"]
    id: str = Field(min_length=1, max_length=36)
    revision: int = Field(ge=0)
    hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    proposeAssignment: bool = False
    draft: DraftFields | None = None
    action: Literal["draft", "clarify", "reject", "record", "propose", "commit", "resolve"]
    note: str = Field(min_length=1, max_length=2000)
    owner: str | None = Field(default=None, min_length=1, max_length=36)
    due: str | None = Field(default=None, max_length=10)
    condition: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_fields(self):
        if (self.action == "draft") != (self.draft is not None):
            raise ValueError("Task details required only for a draft")
        if self.proposeAssignment and self.action != "commit":
            raise ValueError("Assignment requires a commitment")
        if not self.note.strip():
            raise ValueError("Review rationale is required")
        if self.action == "commit":
            if not self.owner or not self.due or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", self.due):
                raise ValueError("Commitment requires explicit owner and date")
            date.fromisoformat(self.due)
        elif any(v is not None for v in (self.owner, self.due, self.condition)):
            raise ValueError("Only commitment review accepts owner, due date or condition")
        return self


REVIEW_STATUS = {"draft": "Pending review", "clarify": "Needs clarification", "reject": "Rejected", "record": "Recorded",
                 "propose": "Proposed", "commit": "Committed", "resolve": "Resolved"}


def token(candidate, review):
    return digest({"project": candidate.project_id, "candidate": candidate.id,
                   "source": [candidate.source_key, candidate.source_revision, candidate.line,
                              candidate.span_start, candidate.span_end, candidate.quote],
                   "task": [candidate.task_key, candidate.task_revision], "kind": candidate.kind,
                   "revision": review.revision if review else 0,
                   "prior": review.command_hash if review else None})


def available_actions(candidate, review, stale):
    if stale:
        return []
    if review and review.action == "commit":
        return ["resolve"]
    if review and review.action not in ("clarify", "draft"):
        return []
    actions = ["clarify", "reject"]
    if suggested_title(candidate):
        actions.append("draft")
    if candidate.kind == "clarification":
        return actions
    if candidate.kind == "commitment":
        return [*actions, "commit"]
    actions.append("record")
    if candidate.kind in ("blocker", "done") and candidate.task_key:
        actions.append("propose")
    return actions


def review_dto(r):
    return {"revision": r.revision, "action": r.action, "note": r.note, "reviewer": r.reviewer_id,
            "at": r.reviewed_at, "owner": r.owner_id, "due": r.due, "condition": r.condition,
            "proposalId": r.proposal_id}


async def review_history(db, project_id, candidate_ids):
    data = {}
    if candidate_ids:
        rows = (await db.scalars(select(CandidateReviewRow).where(CandidateReviewRow.project_id == project_id,
                    CandidateReviewRow.candidate_id.in_(candidate_ids)).order_by(CandidateReviewRow.revision))).all()
        for row in rows:
            data.setdefault(row.candidate_id, []).append(row)
    return data


async def get_candidate(db, project_id, id):
    return await db.scalar(select(ExtractionCandidateRow).where(
        ExtractionCandidateRow.project_id == project_id, ExtractionCandidateRow.id == id))


async def latest_review(db, project_id, id):
    return await db.scalar(select(CandidateReviewRow).where(CandidateReviewRow.project_id == project_id,
                   CandidateReviewRow.candidate_id == id).order_by(CandidateReviewRow.revision.desc()).limit(1))


def review_digest(actor_id, command):
    # Preserve replay of reviews saved before the combined command existed.
    fields = command.model_dump()
    if command.draft is None:
        fields.pop("draft")
    if not command.proposeAssignment:
        fields.pop("proposeAssignment")
    return digest({"actor": actor_id, "command": fields})


def evidence_for(candidate, source_hash):
    return {"candidateId": candidate.id, "kind": candidate.kind, "sourceKey": candidate.source_key,
            "sourceRevision": candidate.source_revision, "sourceHash": source_hash,
            "line": candidate.line, "start": candidate.span_start, "end": candidate.span_end,
            "quote": candidate.quote}


async def propose_commitment(db, project, actor, candidate, owner, due, condition, task, source_hash):
    from .delegation import make_assignment
    from .model_policy import get_policy
    from .tasks import TaskConflict

    if (await get_policy(db, project)).paused:
        raise CandidateConflict("Automation paused")
    if not task or task["owner"] or candidate.kind != "commitment":
        raise CandidateInvalid("An unassigned matched task is required")
    if task["revision"] != candidate.task_revision:
        raise CandidateConflict("Task changed since the standup")
    if condition or candidate.condition:
        raise CandidateInvalid("Resolve the condition before proposing an assignment")
    if not task["date"] or due != task["date"]:
        raise CandidateInvalid("Review the task schedule first. The commitment and task dates differ.")
    try:
        return await make_assignment(db, project, actor, task["id"], owner,
                                     evidence=evidence_for(candidate, source_hash))
    except InvalidTask as exc:
        raise CandidateInvalid(str(exc)) from exc
    except TaskConflict as exc:
        raise CandidateConflict(str(exc)) from exc


async def assign_reviewed(db, project, actor, command):
    candidate = await get_candidate(db, project, command.commitment)
    review = await latest_review(db, project, command.commitment)
    if (not candidate or not review or review.action != "commit" or review.owner_id != command.owner
            or candidate.task_key != command.id or command.previous):
        raise CandidateConflict("Current confirmed commitment required")
    source = await latest_source(db, project, candidate.source_key)
    batch = await db.get(ExtractionBatch, (project, candidate.source_key, candidate.source_revision))
    if (not source or not source.consent or source.revision != candidate.source_revision or not batch
            or batch.source_hash != source.content_hash
            or source.text[candidate.span_start:candidate.span_end] != candidate.quote):
        raise CandidateConflict("Standup evidence changed")
    task = await LocalTaskStore(db).get(project, command.id)
    return await propose_commitment(db, project, actor, candidate, command.owner, review.due,
                                    review.condition, task, batch.source_hash)


def check_command(candidate, previous, command, actor_id):
    """Return True on exact idempotent replay of the immediately previous command."""
    fingerprint = review_digest(actor_id, command)
    if previous and previous.revision == command.revision + 1 and previous.command_hash == fingerprint:
        return True
    if command.revision != (previous.revision if previous else 0) or command.hash != token(candidate, previous):
        raise CandidateConflict("Stale candidate review revision or hash")
    return False


async def decide(db, project_id, actor_id, candidate, previous, command):
    source = await latest_source(db, project_id, candidate.source_key)
    batch = await db.get(ExtractionBatch, (project_id, candidate.source_key, candidate.source_revision))
    if (not source or not batch or not source.consent or source.revision != candidate.source_revision or
            source.content_hash != batch.source_hash or source.text[candidate.span_start:candidate.span_end] != candidate.quote):
        raise CandidateConflict("Source corrected or unavailable")
    task = await LocalTaskStore(db).get(project_id, candidate.task_key) if candidate.task_key else None
    stale = bool(candidate.task_key and (not task or task["revision"] != candidate.task_revision))
    # A previously recorded commitment is separate from task revision state.
    if previous and previous.action == "commit":
        stale = False
    if stale:
        raise CandidateConflict("Referenced task revision has changed")
    if command.action not in available_actions(candidate, previous, False):
        raise CandidateInvalid("Review action not permitted for this candidate")
    owner_id = due = condition = proposal_id = None
    if command.action == "draft":
        if (await get_policy(db, project_id)).paused:
            raise CandidateConflict("Automation is paused")
        try:
            await create_linked_draft(db, project_id, actor_id, candidate, command.draft)
        except TaskConflict as exc:
            raise CandidateConflict(str(exc)) from exc
        except (ValueError, InvalidTask) as exc:
            raise CandidateInvalid("Review the title, dates and possible duplicate tasks") from exc
    elif command.action == "commit":
        member = await db.get(Membership, (project_id, command.owner))
        user = await db.get(User, command.owner)
        if not member or not member.active or member.role == "Observer" or not user or not user.active:
            raise CandidateInvalid("Select an active project member")
        # Retain the original extracted condition unless reviewer explicitly specifies it;
        # never silently strip a condition present in source.
        if candidate.condition and not (command.condition or "").strip():
            raise CandidateInvalid("Explicitly retain or clarify the identified condition")
        owner_id, due, condition = command.owner, command.due, (command.condition or "").strip()
        if command.proposeAssignment:
            proposal = await propose_commitment(db, project_id, actor_id, candidate, owner_id,
                                                due, condition, task, batch.source_hash)
            proposal_id = proposal.id
    elif command.action == "resolve":
        owner_id, due, condition = previous.owner_id, previous.due, previous.condition
    elif command.action == "propose":
        if not task:
            raise CandidateInvalid("Exact matched task required")
        status = {"blocker": "Blocked", "done": "In review"}[candidate.kind]
        evidence = evidence_for(candidate, batch.source_hash)
        try:
            p = await create_proposal(db, project_id, actor_id, candidate.task_key, {"status": status},
                                      command.note, evidence=evidence)
        except InvalidTask as exc:
            raise CandidateInvalid(str(exc)) from exc
        proposal_id = p.id
    db.add(CandidateReviewRow(project_id=project_id, candidate_id=candidate.id, revision=command.revision+1,
                action=command.action, note=command.draft.title if command.draft else command.note, reviewer_id=actor_id,
                reviewed_at=datetime.now(timezone.utc).isoformat(),
                command_hash=review_digest(actor_id, command),
                owner_id=owner_id, due=due, condition=condition, proposal_id=proposal_id))
    await db.flush()


async def list_commitments(db, project_id, sources, members):
    # Do not silently omit old commitments when the candidate panel is bounded.
    latest_source_versions = {}
    for source in sources:
        latest_source_versions[source["id"]] = max(latest_source_versions.get(source["id"], 0), source["revision"])
    active = {m["id"]: m["name"] for m in members if m["active"] and m["role"] != "Observer"}
    latest = select(CandidateReviewRow.candidate_id, func.max(CandidateReviewRow.revision).label("revision")).where(
        CandidateReviewRow.project_id == project_id).group_by(CandidateReviewRow.candidate_id).subquery()
    rows = (await db.execute(select(CandidateReviewRow, ExtractionCandidateRow).join(latest, and_(
        CandidateReviewRow.candidate_id == latest.c.candidate_id, CandidateReviewRow.revision == latest.c.revision))
        .join(ExtractionCandidateRow, and_(CandidateReviewRow.project_id == ExtractionCandidateRow.project_id,
            CandidateReviewRow.candidate_id == ExtractionCandidateRow.id))
        .where(CandidateReviewRow.project_id == project_id, CandidateReviewRow.action.in_(["commit", "resolve"]))
        .order_by(CandidateReviewRow.due, CandidateReviewRow.candidate_id))).all()
    result = []
    for r, c in rows:
        stale = latest_source_versions.get(c.source_key) != c.source_revision
        status = "Stale" if stale else "Resolved" if r.action == "resolve" else "Open" if r.owner_id in active else "Needs clarification"
        result.append({"id": c.id, "source": f"{c.source_key}@{c.source_revision}", "quote": c.quote, "owner": r.owner_id,
                       "ownerName": active.get(r.owner_id, "Inactive member"), "due": r.due,
                       "condition": r.condition, "status": status, "note": r.note})
    return result
