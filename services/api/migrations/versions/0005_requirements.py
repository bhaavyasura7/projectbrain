"""B08 immutable requirements and pinned task-to-scope links."""
from alembic import op
import sqlalchemy as sa

revision = "0005_requirements"
down_revision = "0004_model_gateway"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("requirement_versions",
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("key", sa.String(80), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("links", sa.JSON(), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=False),
        sa.Column("author_id", sa.String(36), nullable=False),
        sa.Column("at", sa.String(40), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "author_id"], ["memberships.project_id", "memberships.user_id"]))
    op.create_table("task_requirement_links",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("task_key", sa.String(80), primary_key=True),
        sa.Column("requirement_key", sa.String(80), nullable=False),
        sa.Column("requirement_revision", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "task_key"], ["tasks.project_id", "tasks.key"]),
        sa.ForeignKeyConstraint(["project_id", "requirement_key", "requirement_revision"],
                                ["requirement_versions.project_id", "requirement_versions.key", "requirement_versions.revision"]))


def downgrade():
    op.drop_table("task_requirement_links")
    op.drop_table("requirement_versions")
