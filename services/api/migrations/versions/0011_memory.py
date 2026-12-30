"""B14 memory claims and source purge tombstones."""
from alembic import op
import sqlalchemy as sa

revision = "0011_memory"
down_revision = "0010_candidate_reviews"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("memory_claims",
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("source_key", sa.String(80), nullable=False),
        sa.Column("source_revision", sa.Integer(), nullable=False),
        sa.Column("line", sa.Integer(), nullable=False),
        sa.Column("subject", sa.String(240), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("author_id", sa.String(36), nullable=False),
        sa.Column("observed_at", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reviewer_id", sa.String(36)),
        sa.Column("reviewed_at", sa.String(40)),
        sa.Column("rationale", sa.Text()),
        sa.Column("superseded_at", sa.String(40)),
        sa.ForeignKeyConstraint(["project_id", "source_key", "source_revision", "line"], ["transcript_segments.project_id", "transcript_segments.source_key", "transcript_segments.source_revision", "transcript_segments.line"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id", "author_id"], ["memberships.project_id", "memberships.user_id"]),
        sa.ForeignKeyConstraint(["project_id", "reviewer_id"], ["memberships.project_id", "memberships.user_id"]))
    op.create_table("purged_sources",
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("key", sa.String(80), primary_key=True))


def downgrade():
    op.drop_table("purged_sources")
    op.drop_table("memory_claims")
