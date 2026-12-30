"""B09 versioned artifacts and trace links."""
from alembic import op
import sqlalchemy as sa

revision = "0006_artifacts"
down_revision = "0005_requirements"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("artifact_versions",
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("key", sa.String(80), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("alternatives", sa.Text(), nullable=True),
        sa.Column("outcome", sa.String(20), nullable=True),
        sa.Column("approved", sa.Boolean(), nullable=False),
        sa.Column("author_id", sa.String(36), nullable=False),
        sa.Column("at", sa.String(40), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "author_id"], ["memberships.project_id", "memberships.user_id"]))
    op.create_table("artifact_traces",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("artifact_key", sa.String(80), primary_key=True),
        sa.Column("artifact_revision", sa.Integer(), primary_key=True),
        sa.Column("target_key", sa.String(80), primary_key=True),
        sa.Column("target_revision", sa.Integer(), primary_key=True),
        sa.Column("target_kind", sa.String(40), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "artifact_key", "artifact_revision"],
                                ["artifact_versions.project_id", "artifact_versions.key", "artifact_versions.revision"], ondelete="CASCADE"))


def downgrade():
    op.drop_table("artifact_traces")
    op.drop_table("artifact_versions")
