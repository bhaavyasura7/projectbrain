"""B10 local human-reviewed proposal execution."""
from alembic import op
import sqlalchemy as sa

revision = "0007_proposals"
down_revision = "0006_artifacts"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("proposals",
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("task_key", sa.String(80), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("created_by", sa.String(36), nullable=False),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.Column("expires", sa.String(40), nullable=False),
        sa.Column("reviewed_by", sa.String(36), nullable=True),
        sa.Column("reviewed_at", sa.String(40), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("parent_id", sa.String(36), nullable=True),
        sa.ForeignKeyConstraint(["project_id", "task_key"], ["tasks.project_id", "tasks.key"]),
        sa.ForeignKeyConstraint(["project_id", "created_by"], ["memberships.project_id", "memberships.user_id"]),
        sa.ForeignKeyConstraint(["project_id", "reviewed_by"], ["memberships.project_id", "memberships.user_id"]),
        sa.ForeignKeyConstraint(["project_id", "parent_id"], ["proposals.project_id", "proposals.id"]))


def downgrade():
    op.drop_table("proposals")
