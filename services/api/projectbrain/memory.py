"""B14 explicit reviewed claims, exact source evidence and scoped purge."""
from datetime import datetime, timezone
from uuid import uuid4
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, delete, and_
from .models import (MemoryClaim, PurgedSource, SourceVersion, TranscriptSegment, CandidateReviewRow,
                     ExtractionCandidateRow, ExtractionBatch, ProposalRow, LocalExecution,
                     OutboxEvent, InboxEvent, RequirementVersion, ArtifactVersion, ScopePlan, TaskRow, TaskHistory, EvidenceEvent, WorkspaceRecord)
from .sources import latest_source


class MemoryInvalid(Exception):
    pass


class MemoryConflict(Exception):
    pass


class ClaimCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["memoryClaim"]
    source: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}@[1-9][0-9]{0,8}$")
    line: int = Field(ge=1)
    subject: str = Field(min_length=1, max_length=240)
    value: str = Field(min_length=1, max_length=4000)

    @model_validator(mode="after")
    def nonblank(self):
        if not self.subject.strip() or not self.value.strip():
            raise ValueError("Subject and value required")
        return self


class ClaimReview(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["memoryReview"]
    id: str = Field(min_length=1, max_length=36)
    action: Literal["approve", "reject"]
    note: str = Field(min_length=1, max_length=2000)
    supersedes: str | None = Field(default=None, max_length=36)

    @model_validator(mode="after")
    def valid(self):
        if not self.note.strip() or (self.action == "reject" and self.supersedes):
            raise ValueError("Review rationale required")
        return self


def now():
    return datetime.now(timezone.utc).isoformat()


def norm(value):
    return " ".join(value.casefold().split())


def search_claims(items: list[dict], query: str, limit: int = 50) -> list[dict]:
    """Rank claims using phrase matches plus multi-field normalized token matching."""
    q_norm = norm(query)
    if not q_norm:
        return list(reversed(items))[:limit]
    tokens = list(dict.fromkeys(q_norm.split()))
    scored: list[tuple[tuple[int, int, int], dict]] = []
    for idx, c in enumerate(items):
        subj = norm(c["subject"])
        val = norm(c["value"])
        quote = norm(c["quote"])
        src = norm(c.get("source", ""))
        combined = f"{subj} {val} {quote} {src}"
        exact_subj = q_norm in subj
        exact_val = q_norm in val
        exact_quote = q_norm in quote
        exact_combined = q_norm in f"{subj} {val} {quote}"
        all_tokens = all(tok in combined for tok in tokens)
        if not (exact_subj or exact_val or exact_quote or exact_combined or all_tokens):
            continue
        score = (
            (120 if exact_subj else 0)
            + (100 if exact_val else 0)
            + (80 if exact_quote else 0)
            + (60 if exact_combined else 0)
            + sum(12 for tok in tokens if tok in subj or tok in val)
            + sum(6 for tok in tokens if tok in quote)
            + (10 if c.get("status") == "Current" else 0)
        )
        scored.append(((score, 1 if c.get("status") == "Current" else 0, idx), c))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [c for _, c in scored[:limit]]


async def create_claim(db, project, actor, c):
    key, rev = c.source.rsplit("@", 1)
    source = await latest_source(db, project, key)
    segment = await db.get(TranscriptSegment, (project, key, int(rev), c.line))
    if not source or source.revision != int(rev) or not source.consent or not segment:
        raise MemoryConflict("Current consented source line required")
    rows = (await db.scalars(select(MemoryClaim).where(MemoryClaim.project_id == project,
            MemoryClaim.source_key == key, MemoryClaim.source_revision == int(rev), MemoryClaim.line == c.line))).all()
    if any(norm(r.subject) == norm(c.subject) and norm(r.value) == norm(c.value) for r in rows):
        raise MemoryConflict("Claim already recorded for this evidence")
    db.add(MemoryClaim(project_id=project, id=str(uuid4()), source_key=key, source_revision=int(rev),
            line=c.line, subject=c.subject.strip(), value=c.value.strip(), author_id=actor,
            observed_at=now(), status="Proposed"))
    await db.flush()


async def review_claim(db, project, actor, c):
    row = await db.get(MemoryClaim, (project, c.id))
    if not row or row.status != "Proposed":
        raise MemoryConflict("Pending claim required")
    source = await latest_source(db, project, row.source_key)
    if not source or not source.consent or source.revision != row.source_revision:
        raise MemoryConflict("Source corrected")
    if c.supersedes:
        other = await db.get(MemoryClaim, (project, c.supersedes))
        if not other or other.status != "Approved" or other.superseded_at or norm(other.subject) != norm(row.subject):
            raise MemoryInvalid("Supersede an approved claim on the same subject")
        other.superseded_at = now()
    row.status = "Approved" if c.action == "approve" else "Rejected"
    row.reviewer_id, row.reviewed_at, row.rationale = actor, now(), c.note.strip()
    await db.flush()


async def claims(db, project, sources, as_of=None):
    latest = {}
    for s in sources:
        if not as_of or s["at"][:10] <= as_of:
            latest[s["id"]] = max(latest.get(s["id"], 0), s["revision"])
    rows = (await db.execute(select(MemoryClaim, TranscriptSegment).join(TranscriptSegment, and_(
        MemoryClaim.project_id == TranscriptSegment.project_id, MemoryClaim.source_key == TranscriptSegment.source_key,
        MemoryClaim.source_revision == TranscriptSegment.source_revision, MemoryClaim.line == TranscriptSegment.line
    )).where(MemoryClaim.project_id == project).order_by(MemoryClaim.observed_at))).all()
    output, current = [], {}
    for r, seg in rows:
        if as_of and r.observed_at[:10] > as_of:
            continue
        status = r.status if not as_of or not r.reviewed_at or r.reviewed_at[:10] <= as_of else "Proposed"
        if latest.get(r.source_key) != r.source_revision or (r.superseded_at and (not as_of or r.superseded_at[:10] <= as_of)):
            status = "Historical"
        elif status == "Approved":
            status = "Current"
            current.setdefault(norm(r.subject), set()).add(norm(r.value))
        output.append({"id": r.id, "subject": r.subject, "value": r.value, "source": f"{r.source_key}@{r.source_revision}",
                       "line": r.line, "start": seg.span_start, "end": seg.span_end, "quote": seg.text,
                       "at": r.observed_at, "status": status,
                       "rationale": r.rationale if not as_of or not r.reviewed_at or r.reviewed_at[:10] <= as_of else None})
    for c in output:
        if c["status"] == "Current" and len(current[norm(c["subject"])]) > 1:
            c["status"] = "Contested"
    return output


async def purge_source(db, project, key):
    if not await latest_source(db, project, key):
        raise MemoryConflict("Source unavailable")
    # Lock and remove outbox rows first, so any dispatcher holding a row lock
    # finishes before we collect its matching inbox event.
    requirements = (await db.scalars(select(RequirementVersion).where(RequirementVersion.project_id == project))).all()
    affected = {(r.key, r.revision) for r in requirements if r.source == key or r.source.startswith(key + "@")}
    plans = (await db.scalars(select(ScopePlan).where(ScopePlan.project_id == project))).all()
    derived_tasks = {t["id"] for plan in plans if (plan.requirement_key, plan.requirement_revision) in affected
                     and plan.status == "Applied" for t in plan.payload["items"]}
    # Retain approved work, redacting titles copied from the removed source.
    drafts = dict((await db.execute(select(ExtractionCandidateRow.task_key, CandidateReviewRow.note)
        .join(CandidateReviewRow, and_(
            CandidateReviewRow.project_id == ExtractionCandidateRow.project_id,
            CandidateReviewRow.candidate_id == ExtractionCandidateRow.id))
        .where(ExtractionCandidateRow.project_id == project, ExtractionCandidateRow.source_key == key,
               CandidateReviewRow.action == "draft"))).all())
    if drafts:
        derived_tasks.update(drafts)
        for task in await db.scalars(select(TaskRow).where(TaskRow.project_id == project, TaskRow.key.in_(drafts))):
            if task.title == drafts[task.key]:
                task.title = "[Purged source]"
                task.revision += 1
        for entry in await db.scalars(select(TaskHistory).where(
                TaskHistory.project_id == project, TaskHistory.task_key.in_(drafts))):
            if entry.snapshot.get("title") == drafts[entry.task_key]:
                entry.snapshot = {**entry.snapshot, "title": "[Purged source]"}
    affected_refs = {f"{k}@{rev}" for k,rev in affected}
    artifacts = (await db.scalars(select(ArtifactVersion).where(ArtifactVersion.project_id == project))).all()
    affected_artifacts = {f"{r.key}@{r.revision}" for r in artifacts
                          if r.source == key or r.source.startswith(key + "@")}
    events = (await db.scalars(select(EvidenceEvent).where(EvidenceEvent.project_id == project))).all()
    removed_refs=set()
    for event in events:
        payload = event.payload
        if (event.task_key in derived_tasks or payload["scope"] in affected_refs or
                payload.get("test") in affected_artifacts or
                payload["kind"].removeprefix("Checklist ") in affected_artifacts):
            removed_refs.add(event.delivery)
            await db.delete(event)
    proposals = (await db.scalars(select(ProposalRow).where(ProposalRow.project_id == project))).all()
    ids = [r.id for r in proposals if (r.payload.get("evidence") or {}).get("sourceKey") == key or r.task_key in derived_tasks]
    outbox = (await db.scalars(select(OutboxEvent).where(OutboxEvent.project_id == project).with_for_update())).all()
    def related(r):
        return ((r.kind in ("source.version", "source.extract") and r.payload.get("key") == key) or
                (r.kind == "proposal.applied" and r.payload.get("proposal_id") in ids))
    out_ids = [r.id for r in outbox if related(r)]
    # Explicit child-first removal even on databases enforcing every FK.
    candidates = select(ExtractionCandidateRow.id).where(ExtractionCandidateRow.project_id == project, ExtractionCandidateRow.source_key == key)
    await db.execute(delete(CandidateReviewRow).where(CandidateReviewRow.project_id == project, CandidateReviewRow.candidate_id.in_(candidates)))
    await db.execute(delete(ExtractionCandidateRow).where(ExtractionCandidateRow.project_id == project, ExtractionCandidateRow.source_key == key))
    await db.execute(delete(ExtractionBatch).where(ExtractionBatch.project_id == project, ExtractionBatch.source_key == key))
    await db.execute(delete(MemoryClaim).where(MemoryClaim.project_id == project, MemoryClaim.source_key == key))
    if ids:
        await db.execute(delete(CandidateReviewRow).where(CandidateReviewRow.project_id == project, CandidateReviewRow.proposal_id.in_(ids)))
        await db.execute(delete(LocalExecution).where(LocalExecution.project_id == project, LocalExecution.proposal_id.in_(ids)))
        await db.execute(delete(ProposalRow).where(ProposalRow.project_id == project, ProposalRow.id.in_(ids)))
    await db.execute(delete(OutboxEvent).where(OutboxEvent.project_id == project, OutboxEvent.id.in_(out_ids)))
    inbox = (await db.scalars(select(InboxEvent).where(InboxEvent.project_id == project))).all()
    await db.execute(delete(InboxEvent).where(InboxEvent.project_id == project, InboxEvent.id.in_([r.id for r in inbox if related(r)])))
    # Existing manually typed artifacts have free-text provenance, not normalized
    # source links. Explicit matching source references are invalidated and redacted.
    for model in (RequirementVersion, ArtifactVersion):
        records = (await db.scalars(select(model).where(model.project_id == project))).all()
        for r in records:
            if r.source == key or r.source.startswith(key + "@"):
                if isinstance(r, RequirementVersion):
                    plans = (await db.scalars(select(ScopePlan).where(ScopePlan.project_id == project,
                             ScopePlan.requirement_key == r.key, ScopePlan.requirement_revision == r.revision))).all()
                    for plan in plans:
                        if plan.status == "Applied":
                            for item in plan.payload["items"]:
                                task = await db.scalar(select(TaskRow).where(TaskRow.project_id == project, TaskRow.key == item["id"]))
                                if task:
                                    for field in ("title", "criteria"):
                                        if getattr(task, field) == item[field]:
                                            setattr(task, field, "[Purged source]")
                                    # A source purge must invalidate downstream review guards.
                                    task.revision += 1
                                history = (await db.scalars(select(TaskHistory).where(TaskHistory.project_id == project,
                                           TaskHistory.task_key == item["id"]))).all()
                                for entry in history:
                                    snapshot = dict(entry.snapshot)
                                    for field in ("title", "criteria"):
                                        if snapshot.get(field) == item[field]:
                                            snapshot[field] = "[Purged source]"
                                    entry.snapshot = snapshot
                        await db.delete(plan)
                r.title = r.body = r.source = "[Purged source]"
                r.approved = False
                if isinstance(r, ArtifactVersion):
                    r.alternatives = None
                    r.outcome = None
    await db.execute(delete(TranscriptSegment).where(TranscriptSegment.project_id == project, TranscriptSegment.source_key == key))
    await db.execute(delete(SourceVersion).where(SourceVersion.project_id == project, SourceVersion.key == key))
    # Invalidate snapshots containing the removed evidence or its derived work.
    reports=(await db.scalars(select(WorkspaceRecord).where(WorkspaceRecord.project_id==project,
                                      WorkspaceRecord.kind=="report"))).all()
    for r in reports:
        if any(ref in r.payload["text"] for ref in ({key+"@"} | affected_refs | derived_tasks | removed_refs)):
            await db.delete(r)
    db.add(PurgedSource(project_id=project, key=key))
    await db.flush()
