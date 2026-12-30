from sqlalchemy import Boolean, ForeignKey, ForeignKeyConstraint, Integer, String, Text, UniqueConstraint, Float, JSON, BigInteger, Index
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(256))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    csrf: Mapped[str] = mapped_column(String(64))
    expires: Mapped[int] = mapped_column(Integer)


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    zone: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(Integer, default=1)


class Membership(Base):
    __tablename__ = "memberships"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(16))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)


class Invitation(Base):
    __tablename__ = "invitations"
    __table_args__ = (
        UniqueConstraint("project_id", "email"),
        ForeignKeyConstraint(["project_id", "issued_by"], ["memberships.project_id", "memberships.user_id"]),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(254))
    role: Mapped[str] = mapped_column(String(16))
    issued_by: Mapped[str] = mapped_column(String(36))


class Audit(Base):
    __tablename__ = "audit"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "actor_id"], ["memberships.project_id", "memberships.user_id"]),
        Index("ix_audit_project_at", "project_id", "at"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[str] = mapped_column(String(36))
    at: Mapped[str] = mapped_column(String(40))
    action: Mapped[str] = mapped_column(Text)


class RequestKey(Base):
    __tablename__ = "request_keys"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    response_id: Mapped[str] = mapped_column(String(36))


class TaskRow(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        UniqueConstraint("project_id", "key"),
        ForeignKeyConstraint(["project_id", "owner_id"], ["memberships.project_id", "memberships.user_id"]),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(240))
    criteria: Mapped[str] = mapped_column(Text)
    labels: Mapped[str] = mapped_column(String(500))
    skills: Mapped[str] = mapped_column(String(500))
    hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    priority: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20))
    start: Mapped[str | None] = mapped_column(String(10), nullable=True)
    date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    owner_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    revision: Mapped[int] = mapped_column(Integer)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)


class DependencyRow(Base):
    __tablename__ = "dependencies"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "task_key"], ["tasks.project_id", "tasks.key"]),
        ForeignKeyConstraint(["project_id", "predecessor_key"], ["tasks.project_id", "tasks.key"]),
    )
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    predecessor_key: Mapped[str] = mapped_column(String(80), primary_key=True)


class TaskHistory(Base):
    __tablename__ = "task_history"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "task_key"], ["tasks.project_id", "tasks.key"]),
        ForeignKeyConstraint(["project_id", "actor_id"], ["memberships.project_id", "memberships.user_id"]),
    )
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_id: Mapped[str] = mapped_column(String(36))
    at: Mapped[str] = mapped_column(String(40))
    snapshot: Mapped[dict] = mapped_column(JSON)


class SourceVersion(Base):
    __tablename__ = "source_versions"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "author_id"], ["memberships.project_id", "memberships.user_id"]),
    )
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    author_id: Mapped[str] = mapped_column(String(36))
    kind: Mapped[str] = mapped_column(String(16))
    text: Mapped[str] = mapped_column(Text)
    date: Mapped[str] = mapped_column(String(10))
    at: Mapped[str] = mapped_column(String(40))
    content_hash: Mapped[str] = mapped_column(String(64))
    consent: Mapped[bool] = mapped_column(Boolean)


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "source_key", "source_revision"],
                             ["source_versions.project_id", "source_versions.key", "source_versions.revision"], ondelete="CASCADE"),
    )
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    source_revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    line: Mapped[int] = mapped_column(Integer, primary_key=True)
    speaker: Mapped[str | None] = mapped_column(String(50), nullable=True)
    start: Mapped[str | None] = mapped_column(String(8), nullable=True)
    end: Mapped[str | None] = mapped_column(String(8), nullable=True)
    span_start: Mapped[int] = mapped_column(Integer)
    span_end: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)


class ModelPolicy(Base):
    __tablename__ = "model_policies"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    daily_calls: Mapped[int] = mapped_column(Integer, default=20)
    daily_tokens: Mapped[int] = mapped_column(Integer, default=20000)
    run_calls: Mapped[int] = mapped_column(Integer, default=2)
    run_tokens: Mapped[int] = mapped_column(Integer, default=2000)
    monthly_micros: Mapped[int] = mapped_column(BigInteger, default=0)
    retention: Mapped[int] = mapped_column(Integer, default=30)
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    # Not writable through the web budget command. A separate reviewed approval
    # path is required before enabling any non-fake adapter.
    paid_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    approved_providers: Mapped[list] = mapped_column(JSON, default=list)


class ModelRun(Base):
    __tablename__ = "model_runs"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "actor_id"], ["memberships.project_id", "memberships.user_id"]),
        Index("ix_model_runs_project_status", "project_id", "status"),
    )
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    actor_id: Mapped[str] = mapped_column(String(36))
    operation: Mapped[str] = mapped_column(String(16))
    prompt_version: Mapped[str] = mapped_column(String(100))
    at: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(24))
    detail: Mapped[str] = mapped_column(String(120))
    chosen_model: Mapped[str | None] = mapped_column(String(160), nullable=True)
    elapsed_ms: Mapped[int] = mapped_column(Integer, default=0)


class ModelAttempt(Base):
    __tablename__ = "model_attempts"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "run_id"], ["model_runs.project_id", "model_runs.id"], ondelete="CASCADE"),
        Index("ix_model_attempts_day", "project_id", "day"),
        Index("ix_model_attempts_month", "project_id", "month"),
    )
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    number: Mapped[int] = mapped_column(Integer, primary_key=True)
    model: Mapped[str] = mapped_column(String(160))
    provider: Mapped[str] = mapped_column(String(80))
    day: Mapped[str] = mapped_column(String(10))
    month: Mapped[str] = mapped_column(String(7))
    outcome: Mapped[str] = mapped_column(String(24))
    reserved_input: Mapped[int] = mapped_column(Integer)
    reserved_output: Mapped[int] = mapped_column(Integer)
    reserved_micros: Mapped[int] = mapped_column(BigInteger)
    input_rate: Mapped[str] = mapped_column(String(32))
    output_rate: Mapped[str] = mapped_column(String(32))
    # Accounted usage includes reservations for response-loss/timeouts.
    accounted_tokens: Mapped[int] = mapped_column(Integer)
    accounted_micros: Mapped[int] = mapped_column(BigInteger)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    elapsed_ms: Mapped[int] = mapped_column(Integer, default=0)


class ModelCache(Base):
    __tablename__ = "model_cache"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), primary_key=True)
    output: Mapped[dict] = mapped_column(JSON)


class RequirementVersion(Base):
    __tablename__ = "requirement_versions"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "author_id"], ["memberships.project_id", "memberships.user_id"]),
    )
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(240))
    body: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    links: Mapped[list] = mapped_column(JSON)
    approved: Mapped[bool] = mapped_column(Boolean)
    author_id: Mapped[str] = mapped_column(String(36))
    at: Mapped[str] = mapped_column(String(40))


class TaskRequirementLink(Base):
    __tablename__ = "task_requirement_links"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "task_key"], ["tasks.project_id", "tasks.key"]),
        ForeignKeyConstraint(["project_id", "requirement_key", "requirement_revision"],
                             ["requirement_versions.project_id", "requirement_versions.key", "requirement_versions.revision"]),
    )
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    requirement_key: Mapped[str] = mapped_column(String(80))
    requirement_revision: Mapped[int] = mapped_column(Integer)


class ArtifactVersion(Base):
    due: Mapped[str | None] = mapped_column(String(10), nullable=True)
    __tablename__ = "artifact_versions"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "author_id"], ["memberships.project_id", "memberships.user_id"]),
    )
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(240))
    body: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    alternatives: Mapped[str | None] = mapped_column(Text, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(20), nullable=True)
    approved: Mapped[bool] = mapped_column(Boolean)
    author_id: Mapped[str] = mapped_column(String(36))
    at: Mapped[str] = mapped_column(String(40))


class ArtifactTrace(Base):
    __tablename__ = "artifact_traces"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "artifact_key", "artifact_revision"],
                             ["artifact_versions.project_id", "artifact_versions.key", "artifact_versions.revision"], ondelete="CASCADE"),
    )
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    artifact_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    artifact_revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    target_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    target_revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    target_kind: Mapped[str] = mapped_column(String(40))


class ProposalRow(Base):
    __tablename__ = "proposals"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "task_key"], ["tasks.project_id", "tasks.key"]),
        ForeignKeyConstraint(["project_id", "created_by"], ["memberships.project_id", "memberships.user_id"]),
        ForeignKeyConstraint(["project_id", "reviewed_by"], ["memberships.project_id", "memberships.user_id"]),
        ForeignKeyConstraint(["project_id", "parent_id"], ["proposals.project_id", "proposals.id"]),
    )
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_key: Mapped[str] = mapped_column(String(80))
    revision: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict] = mapped_column(JSON)
    fingerprint: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24))
    created_by: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[str] = mapped_column(String(40))
    expires: Mapped[str] = mapped_column(String(40))
    reviewed_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reviewed_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    parent_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (
        UniqueConstraint("project_id", "kind", "external_id"),
        ForeignKeyConstraint(["project_id", "actor_id"], ["memberships.project_id", "memberships.user_id"]),
        Index("ix_outbox_pending", "dispatched_at", "created_at"),
    )
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    external_id: Mapped[str] = mapped_column(String(128))
    payload: Mapped[dict] = mapped_column(JSON)
    fingerprint: Mapped[str] = mapped_column(String(64))
    actor_id: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[int] = mapped_column(BigInteger)
    dispatched_at: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    dispatch_error: Mapped[str | None] = mapped_column(String(40), nullable=True)


class InboxEvent(Base):
    __tablename__ = "inbox_events"
    __table_args__ = (
        UniqueConstraint("project_id", "kind", "external_id"),
        ForeignKeyConstraint(["project_id", "actor_id"], ["memberships.project_id", "memberships.user_id"]),
    )
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    external_id: Mapped[str] = mapped_column(String(128))
    payload: Mapped[dict] = mapped_column(JSON)
    fingerprint: Mapped[str] = mapped_column(String(64))
    actor_id: Mapped[str] = mapped_column(String(36))
    received_at: Mapped[int] = mapped_column(BigInteger)


class JobRow(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "id"], ["inbox_events.project_id", "inbox_events.id"], ondelete="CASCADE"),
        Index("ix_jobs_available", "state", "available_at"),
        Index("ix_jobs_lease", "state", "leased_until"),
    )
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    state: Mapped[str] = mapped_column(String(16))
    attempts: Mapped[int] = mapped_column(Integer)
    available_at: Mapped[int] = mapped_column(BigInteger)
    lease_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    leased_until: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    worker_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    detail: Mapped[str] = mapped_column(String(80))
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[int] = mapped_column(BigInteger)


class LocalExecution(Base):
    __tablename__ = "local_executions"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "proposal_id"], ["proposals.project_id", "proposals.id"]),
        ForeignKeyConstraint(["project_id", "event_id"], ["outbox_events.project_id", "outbox_events.id"]),
    )
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    proposal_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(36))
    proposal_hash: Mapped[str] = mapped_column(String(64))
    task_revision: Mapped[int] = mapped_column(Integer)
    applied_at: Mapped[int] = mapped_column(BigInteger)


class ExtractionBatch(Base):
    __tablename__ = "extraction_batches"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "source_key", "source_revision"],
                             ["source_versions.project_id", "source_versions.key", "source_versions.revision"], ondelete="CASCADE"),
        ForeignKeyConstraint(["project_id", "event_id"], ["inbox_events.project_id", "inbox_events.id"]),
        UniqueConstraint("project_id", "event_id"),
    )
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    source_revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(String(36))
    source_hash: Mapped[str] = mapped_column(String(64))
    method: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[int] = mapped_column(BigInteger)
    abstain_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    rejected_count: Mapped[int] = mapped_column(Integer)
    truncated: Mapped[bool] = mapped_column(Boolean)


class ExtractionCandidateRow(Base):
    __tablename__ = "extraction_candidates"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "source_key", "source_revision"],
                             ["extraction_batches.project_id", "extraction_batches.source_key", "extraction_batches.source_revision"], ondelete="CASCADE"),
        ForeignKeyConstraint(["project_id", "source_key", "source_revision", "line"],
                             ["transcript_segments.project_id", "transcript_segments.source_key", "transcript_segments.source_revision", "transcript_segments.line"]),
        ForeignKeyConstraint(["project_id", "task_key"], ["tasks.project_id", "tasks.key"]),
        UniqueConstraint("project_id", "id"),
    )
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    source_revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    number: Mapped[int] = mapped_column(Integer, primary_key=True)
    id: Mapped[str] = mapped_column(String(36))
    kind: Mapped[str] = mapped_column(String(24))
    line: Mapped[int] = mapped_column(Integer)
    span_start: Mapped[int] = mapped_column(Integer)
    span_end: Mapped[int] = mapped_column(Integer)
    quote: Mapped[str] = mapped_column(Text)
    task_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    task_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32))
    due: Mapped[str | None] = mapped_column(String(10), nullable=True)
    condition: Mapped[str | None] = mapped_column(Text, nullable=True)
    reasons: Mapped[list] = mapped_column(JSON)


class CandidateReviewRow(Base):
    """Append-only human review of a specific extracted candidate."""
    __tablename__ = "candidate_reviews"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "candidate_id"], ["extraction_candidates.project_id", "extraction_candidates.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["project_id", "reviewer_id"], ["memberships.project_id", "memberships.user_id"]),
        ForeignKeyConstraint(["project_id", "owner_id"], ["memberships.project_id", "memberships.user_id"]),
        ForeignKeyConstraint(["project_id", "proposal_id"], ["proposals.project_id", "proposals.id"]),
        UniqueConstraint("project_id", "proposal_id"),
    )
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    action: Mapped[str] = mapped_column(String(24))
    note: Mapped[str] = mapped_column(Text)
    reviewer_id: Mapped[str] = mapped_column(String(36))
    reviewed_at: Mapped[str] = mapped_column(String(40))
    command_hash: Mapped[str] = mapped_column(String(64))
    owner_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    due: Mapped[str | None] = mapped_column(String(10), nullable=True)
    condition: Mapped[str | None] = mapped_column(Text, nullable=True)
    proposal_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class MemoryClaim(Base):
    __tablename__ = "memory_claims"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "source_key", "source_revision", "line"],
                             ["transcript_segments.project_id", "transcript_segments.source_key", "transcript_segments.source_revision", "transcript_segments.line"], ondelete="CASCADE"),
        ForeignKeyConstraint(["project_id", "author_id"], ["memberships.project_id", "memberships.user_id"]),
        ForeignKeyConstraint(["project_id", "reviewer_id"], ["memberships.project_id", "memberships.user_id"]),
        Index("ix_memory_claims_project_subject", "project_id", "subject"),
    )
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_key: Mapped[str] = mapped_column(String(80))
    source_revision: Mapped[int] = mapped_column(Integer)
    line: Mapped[int] = mapped_column(Integer)
    subject: Mapped[str] = mapped_column(String(240))
    value: Mapped[str] = mapped_column(Text)
    author_id: Mapped[str] = mapped_column(String(36))
    observed_at: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20))
    reviewer_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reviewed_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    superseded_at: Mapped[str | None] = mapped_column(String(40), nullable=True)


class PurgedSource(Base):
    __tablename__ = "purged_sources"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(String(80), primary_key=True)


class CapacityRevision(Base):
    __tablename__ = "capacity_revisions"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "user_id"], ["memberships.project_id", "memberships.user_id"]),
        ForeignKeyConstraint(["project_id", "reviewer_id"], ["memberships.project_id", "memberships.user_id"]),
    )
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    skills: Mapped[str] = mapped_column(String(500))
    hours: Mapped[float] = mapped_column(Float)
    reserved: Mapped[float] = mapped_column(Float)
    starts: Mapped[str] = mapped_column(String(10))
    ends: Mapped[str] = mapped_column(String(10))
    consent: Mapped[bool] = mapped_column(Boolean)
    reviewer_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    at: Mapped[str] = mapped_column(String(40))


class ScopePlan(Base):
    __tablename__ = "scope_plans"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "requirement_key", "requirement_revision"],
                             ["requirement_versions.project_id", "requirement_versions.key", "requirement_versions.revision"]),
        ForeignKeyConstraint(["project_id", "created_by"], ["memberships.project_id", "memberships.user_id"]),
        ForeignKeyConstraint(["project_id", "reviewed_by"], ["memberships.project_id", "memberships.user_id"]),
    )
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    requirement_key: Mapped[str] = mapped_column(String(80))
    requirement_revision: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict] = mapped_column(JSON)
    fingerprint: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20))
    created_by: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[str] = mapped_column(String(40))
    expires: Mapped[str] = mapped_column(String(40))
    reviewed_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reviewed_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)


class EvidenceEvent(Base):
    __tablename__ = "evidence_events"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "task_key"], ["tasks.project_id", "tasks.key"]),
        ForeignKeyConstraint(["project_id", "actor_id"], ["memberships.project_id", "memberships.user_id"]),
        UniqueConstraint("project_id", "project_version"),
        Index("ix_evidence_events_project_task", "project_id", "task_key"),
    )
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    delivery: Mapped[str] = mapped_column(String(150), primary_key=True)
    task_key: Mapped[str] = mapped_column(String(80))
    actor_id: Mapped[str] = mapped_column(String(36))
    project_version: Mapped[int] = mapped_column(Integer)
    fingerprint: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSON)


class WorkspaceRecord(Base):
    __tablename__ = "workspace_records"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "actor_id"], ["memberships.project_id", "memberships.user_id"]),
        Index("ix_workspace_records_project_kind", "project_id", "kind"),
    )
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(24), primary_key=True)
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    actor_id: Mapped[str] = mapped_column(String(36))
    payload: Mapped[dict] = mapped_column(JSON)
