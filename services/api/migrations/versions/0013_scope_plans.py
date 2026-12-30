"""B16 immutable requirement scope plans."""
from alembic import op
import sqlalchemy as sa

revision = "0013_scope_plans"
down_revision = "0012_capacity"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("scope_plans",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("requirement_key", sa.String(80), nullable=False),
        sa.Column("requirement_revision", sa.Integer(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_by", sa.String(36), nullable=False),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.Column("expires", sa.String(40), nullable=False),
        sa.Column("reviewed_by", sa.String(36)),
        sa.Column("reviewed_at", sa.String(40)),
        sa.Column("rationale", sa.Text()),
        sa.ForeignKeyConstraint(["project_id", "requirement_key", "requirement_revision"], ["requirement_versions.project_id", "requirement_versions.key", "requirement_versions.revision"]),
        sa.ForeignKeyConstraint(["project_id", "created_by"], ["memberships.project_id", "memberships.user_id"]),
        sa.ForeignKeyConstraint(["project_id", "reviewed_by"], ["memberships.project_id", "memberships.user_id"]))


def downgrade():
    op.drop_table("scope_plans")
