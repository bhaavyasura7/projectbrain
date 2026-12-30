"""B05 project policies, reservations, run logs and synthetic cache."""
from alembic import op
import sqlalchemy as sa

revision = "0004_model_gateway"
down_revision = "0003_sources"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("model_policies",
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("daily_calls", sa.Integer(), nullable=False),
        sa.Column("daily_tokens", sa.Integer(), nullable=False),
        sa.Column("run_calls", sa.Integer(), nullable=False),
        sa.Column("run_tokens", sa.Integer(), nullable=False),
        sa.Column("monthly_micros", sa.BigInteger(), nullable=False),
        sa.Column("retention", sa.Integer(), nullable=False),
        sa.Column("paused", sa.Boolean(), nullable=False),
        sa.Column("paid_approved", sa.Boolean(), nullable=False),
        sa.Column("approved_providers", sa.JSON(), nullable=False))
    op.create_table("model_runs",
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("actor_id", sa.String(36), nullable=False),
        sa.Column("operation", sa.String(16), nullable=False),
        sa.Column("prompt_version", sa.String(100), nullable=False),
        sa.Column("at", sa.String(40), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("detail", sa.String(120), nullable=False),
        sa.Column("chosen_model", sa.String(160), nullable=True),
        sa.Column("elapsed_ms", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "actor_id"], ["memberships.project_id", "memberships.user_id"]))
    op.create_table("model_attempts",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("run_id", sa.String(36), primary_key=True),
        sa.Column("number", sa.Integer(), primary_key=True),
        sa.Column("model", sa.String(160), nullable=False),
        sa.Column("provider", sa.String(80), nullable=False),
        sa.Column("day", sa.String(10), nullable=False),
        sa.Column("month", sa.String(7), nullable=False),
        sa.Column("outcome", sa.String(24), nullable=False),
        sa.Column("reserved_input", sa.Integer(), nullable=False),
        sa.Column("reserved_output", sa.Integer(), nullable=False),
        sa.Column("reserved_micros", sa.BigInteger(), nullable=False),
        sa.Column("input_rate", sa.String(32), nullable=False),
        sa.Column("output_rate", sa.String(32), nullable=False),
        sa.Column("accounted_tokens", sa.Integer(), nullable=False),
        sa.Column("accounted_micros", sa.BigInteger(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("elapsed_ms", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "run_id"], ["model_runs.project_id", "model_runs.id"], ondelete="CASCADE"))
    op.create_index("ix_model_attempts_day", "model_attempts", ["project_id", "day"])
    op.create_index("ix_model_attempts_month", "model_attempts", ["project_id", "month"])
    op.create_table("model_cache",
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("fingerprint", sa.String(64), primary_key=True),
        sa.Column("output", sa.JSON(), nullable=False))


def downgrade():
    for table in ("model_cache", "model_attempts", "model_runs", "model_policies"):
        op.drop_table(table)
