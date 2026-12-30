"""B15 declared capacity revisions and explicit review."""
from alembic import op
import sqlalchemy as sa

revision = "0012_capacity"
down_revision = "0011_memory"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("capacity_revisions",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("skills", sa.String(500), nullable=False),
        sa.Column("hours", sa.Float(), nullable=False),
        sa.Column("reserved", sa.Float(), nullable=False),
        sa.Column("starts", sa.String(10), nullable=False),
        sa.Column("ends", sa.String(10), nullable=False),
        sa.Column("consent", sa.Boolean(), nullable=False),
        sa.Column("reviewer_id", sa.String(36), nullable=True),
        sa.Column("at", sa.String(40), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "user_id"], ["memberships.project_id", "memberships.user_id"]),
        sa.ForeignKeyConstraint(["project_id", "reviewer_id"], ["memberships.project_id", "memberships.user_id"]))


def downgrade():
    op.drop_table("capacity_revisions")
