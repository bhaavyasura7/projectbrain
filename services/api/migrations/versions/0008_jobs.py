"""B11 durable local events, leases and execution receipts."""
from alembic import op
import sqlalchemy as sa

revision = "0008_jobs"
down_revision = "0007_proposals"
branch_labels = None
depends_on = None


def upgrade():
    for table, clock in (("outbox_events", "created_at"), ("inbox_events", "received_at")):
        columns = [
            sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("kind", sa.String(40), nullable=False),
            sa.Column("external_id", sa.String(128), nullable=False),
            sa.Column("payload", sa.JSON(), nullable=False),
            sa.Column("fingerprint", sa.String(64), nullable=False),
            sa.Column("actor_id", sa.String(36), nullable=False),
            sa.Column(clock, sa.BigInteger(), nullable=False),
            sa.UniqueConstraint("project_id", "kind", "external_id"),
            sa.ForeignKeyConstraint(["project_id", "actor_id"], ["memberships.project_id", "memberships.user_id"]),
        ]
        if table == "outbox_events":
            columns.append(sa.Column("dispatched_at", sa.BigInteger(), nullable=True))
            columns.append(sa.Column("dispatch_error", sa.String(40), nullable=True))
        op.create_table(table, *columns)
    op.create_index("ix_outbox_pending", "outbox_events", ["dispatched_at", "created_at"])
    op.create_table("jobs",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("available_at", sa.BigInteger(), nullable=False),
        sa.Column("lease_token", sa.String(36), nullable=True),
        sa.Column("leased_until", sa.BigInteger(), nullable=True),
        sa.Column("worker_id", sa.String(36), nullable=True),
        sa.Column("detail", sa.String(80), nullable=False),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("updated_at", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "id"], ["inbox_events.project_id", "inbox_events.id"], ondelete="CASCADE"))
    op.create_index("ix_jobs_available", "jobs", ["state", "available_at"])
    op.create_index("ix_jobs_lease", "jobs", ["state", "leased_until"])
    op.create_table("local_executions",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("proposal_id", sa.String(36), primary_key=True),
        sa.Column("event_id", sa.String(36), nullable=False),
        sa.Column("proposal_hash", sa.String(64), nullable=False),
        sa.Column("task_revision", sa.Integer(), nullable=False),
        sa.Column("applied_at", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "proposal_id"], ["proposals.project_id", "proposals.id"]),
        sa.ForeignKeyConstraint(["project_id", "event_id"], ["outbox_events.project_id", "outbox_events.id"]))


def downgrade():
    op.drop_table("local_executions")
    op.drop_table("jobs")
    op.drop_table("inbox_events")
    op.drop_table("outbox_events")
