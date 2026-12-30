"""Project-scoped local task store and revision history."""
from alembic import op
import sqlalchemy as sa

revision = "0002_tasks"
down_revision = "0001_identity"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("tasks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("key", sa.String(80), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("criteria", sa.Text(), nullable=False),
        sa.Column("labels", sa.String(500), nullable=False),
        sa.Column("skills", sa.String(500), nullable=False),
        sa.Column("hours", sa.Float(), nullable=True),
        sa.Column("priority", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("start", sa.String(10), nullable=True),
        sa.Column("date", sa.String(10), nullable=True),
        sa.Column("owner_id", sa.String(36), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("deleted", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("project_id", "key"),
        sa.ForeignKeyConstraint(["project_id", "owner_id"], ["memberships.project_id", "memberships.user_id"]))
    op.create_index("ix_tasks_project_id", "tasks", ["project_id"])
    op.create_table("dependencies",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("task_key", sa.String(80), primary_key=True),
        sa.Column("predecessor_key", sa.String(80), primary_key=True),
        sa.ForeignKeyConstraint(["project_id", "task_key"], ["tasks.project_id", "tasks.key"]),
        sa.ForeignKeyConstraint(["project_id", "predecessor_key"], ["tasks.project_id", "tasks.key"]))
    op.create_table("task_history",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("task_key", sa.String(80), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("actor_id", sa.String(36), nullable=False),
        sa.Column("at", sa.String(40), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "task_key"], ["tasks.project_id", "tasks.key"]),
        sa.ForeignKeyConstraint(["project_id", "actor_id"], ["memberships.project_id", "memberships.user_id"]))


def downgrade():
    for table in ("task_history", "dependencies", "tasks"):
        op.drop_table(table)
