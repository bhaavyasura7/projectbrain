"""Immutable source revisions and transcript segments."""
from alembic import op
import sqlalchemy as sa

revision = "0003_sources"
down_revision = "0002_tasks"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("source_versions",
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("key", sa.String(80), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("author_id", sa.String(36), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("date", sa.String(10), nullable=False),
        sa.Column("at", sa.String(40), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("consent", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "author_id"], ["memberships.project_id", "memberships.user_id"]))
    op.create_table("transcript_segments",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("source_key", sa.String(80), primary_key=True),
        sa.Column("source_revision", sa.Integer(), primary_key=True),
        sa.Column("line", sa.Integer(), primary_key=True),
        sa.Column("speaker", sa.String(50), nullable=True),
        sa.Column("start", sa.String(8), nullable=True),
        sa.Column("end", sa.String(8), nullable=True),
        sa.Column("span_start", sa.Integer(), nullable=False),
        sa.Column("span_end", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "source_key", "source_revision"],
            ["source_versions.project_id", "source_versions.key", "source_versions.revision"], ondelete="CASCADE"))


def downgrade():
    op.drop_table("transcript_segments")
    op.drop_table("source_versions")
