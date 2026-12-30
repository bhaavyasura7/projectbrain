"""Milestone deadlines, reports, questions and read receipts."""
from alembic import op
import sqlalchemy as sa

revision = "0015_monitoring"
down_revision = "0014_evidence"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("artifact_versions", sa.Column("due", sa.String(10), nullable=True))
    op.create_table("workspace_records",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("kind", sa.String(24), primary_key=True),
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("actor_id", sa.String(36), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["project_id","actor_id"],["memberships.project_id","memberships.user_id"]))


def downgrade():
    op.drop_table("workspace_records")
    op.drop_column("artifact_versions","due")
