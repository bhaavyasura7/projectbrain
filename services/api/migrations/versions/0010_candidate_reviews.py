"""B13 append-only human candidate decisions and commitments."""
from alembic import op
import sqlalchemy as sa

revision = "0010_candidate_reviews"
down_revision = "0009_extraction"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("candidate_reviews",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("candidate_id", sa.String(36), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("reviewer_id", sa.String(36), nullable=False),
        sa.Column("reviewed_at", sa.String(40), nullable=False),
        sa.Column("command_hash", sa.String(64), nullable=False),
        sa.Column("owner_id", sa.String(36), nullable=True),
        sa.Column("due", sa.String(10), nullable=True),
        sa.Column("condition", sa.Text(), nullable=True),
        sa.Column("proposal_id", sa.String(36), nullable=True),
        sa.ForeignKeyConstraint(["project_id", "candidate_id"], ["extraction_candidates.project_id", "extraction_candidates.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id", "reviewer_id"], ["memberships.project_id", "memberships.user_id"]),
        sa.ForeignKeyConstraint(["project_id", "owner_id"], ["memberships.project_id", "memberships.user_id"]),
        sa.ForeignKeyConstraint(["project_id", "proposal_id"], ["proposals.project_id", "proposals.id"]),
        sa.UniqueConstraint("project_id", "proposal_id"))


def downgrade():
    op.drop_table("candidate_reviews")
