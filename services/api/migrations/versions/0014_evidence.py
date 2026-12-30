"""Scoped delivery receipts and task evidence."""
from alembic import op
import sqlalchemy as sa

revision = "0014_evidence"
down_revision = "0013_scope_plans"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("evidence_events",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("delivery", sa.String(150), primary_key=True),
        sa.Column("task_key", sa.String(80), nullable=False),
        sa.Column("actor_id", sa.String(36), nullable=False),
        sa.Column("project_version", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "task_key"], ["tasks.project_id", "tasks.key"]),
        sa.ForeignKeyConstraint(["project_id", "actor_id"], ["memberships.project_id", "memberships.user_id"]),
        sa.UniqueConstraint("project_id", "project_version"))


def downgrade():
    op.drop_table("evidence_events")
