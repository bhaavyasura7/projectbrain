"""B12 immutable, exact-span extraction candidate batches."""
from alembic import op
import sqlalchemy as sa

revision = "0009_extraction"
down_revision = "0008_jobs"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("extraction_batches",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("source_key", sa.String(80), primary_key=True),
        sa.Column("source_revision", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.String(36), nullable=False),
        sa.Column("source_hash", sa.String(64), nullable=False),
        sa.Column("method", sa.String(80), nullable=False),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.Column("abstain_reason", sa.String(500), nullable=True),
        sa.Column("rejected_count", sa.Integer(), nullable=False),
        sa.Column("truncated", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "source_key", "source_revision"],
                                ["source_versions.project_id", "source_versions.key", "source_versions.revision"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id", "event_id"], ["inbox_events.project_id", "inbox_events.id"]),
        sa.UniqueConstraint("project_id", "event_id"))
    op.create_table("extraction_candidates",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("source_key", sa.String(80), primary_key=True),
        sa.Column("source_revision", sa.Integer(), primary_key=True),
        sa.Column("number", sa.Integer(), primary_key=True),
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("line", sa.Integer(), nullable=False),
        sa.Column("span_start", sa.Integer(), nullable=False),
        sa.Column("span_end", sa.Integer(), nullable=False),
        sa.Column("quote", sa.Text(), nullable=False),
        sa.Column("task_key", sa.String(80), nullable=True),
        sa.Column("task_revision", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("due", sa.String(10), nullable=True),
        sa.Column("condition", sa.Text(), nullable=True),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "source_key", "source_revision"],
                                ["extraction_batches.project_id", "extraction_batches.source_key", "extraction_batches.source_revision"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id", "source_key", "source_revision", "line"],
                                ["transcript_segments.project_id", "transcript_segments.source_key", "transcript_segments.source_revision", "transcript_segments.line"]),
        sa.ForeignKeyConstraint(["project_id", "task_key"], ["tasks.project_id", "tasks.key"]),
        sa.UniqueConstraint("project_id", "id"))


def downgrade():
    op.drop_table("extraction_candidates")
    op.drop_table("extraction_batches")
