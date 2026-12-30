"""Initial identity, membership and audit schema."""
from alembic import op
import sqlalchemy as sa

revision = "0001_identity"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("users", sa.Column("id", sa.String(36), primary_key=True), sa.Column("email", sa.String(254), nullable=False, unique=True), sa.Column("name", sa.String(100), nullable=False), sa.Column("password_hash", sa.String(256), nullable=False), sa.Column("active", sa.Boolean(), nullable=False))
    op.create_table("projects", sa.Column("id", sa.String(36), primary_key=True), sa.Column("name", sa.String(120), nullable=False), sa.Column("zone", sa.String(64), nullable=False), sa.Column("version", sa.Integer(), nullable=False))
    op.create_table("login_sessions", sa.Column("token_hash", sa.String(64), primary_key=True), sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False), sa.Column("csrf", sa.String(64), nullable=False), sa.Column("expires", sa.Integer(), nullable=False))
    op.create_index("ix_login_sessions_user_id", "login_sessions", ["user_id"])
    op.create_table("memberships", sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True), sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True), sa.Column("role", sa.String(16), nullable=False), sa.Column("active", sa.Boolean(), nullable=False), sa.Column("revision", sa.Integer(), nullable=False))
    op.create_table("invitations", sa.Column("id", sa.String(36), primary_key=True), sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False), sa.Column("email", sa.String(254), nullable=False), sa.Column("role", sa.String(16), nullable=False), sa.Column("issued_by", sa.String(36), nullable=False), sa.UniqueConstraint("project_id", "email"), sa.ForeignKeyConstraint(["project_id", "issued_by"], ["memberships.project_id", "memberships.user_id"]))
    op.create_index("ix_invitations_project_id", "invitations", ["project_id"])
    op.create_table("audit", sa.Column("id", sa.String(36), primary_key=True), sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False), sa.Column("actor_id", sa.String(36), nullable=False), sa.Column("at", sa.String(40), nullable=False), sa.Column("action", sa.Text(), nullable=False), sa.ForeignKeyConstraint(["project_id", "actor_id"], ["memberships.project_id", "memberships.user_id"]))
    op.create_index("ix_audit_project_id", "audit", ["project_id"])
    op.create_table("request_keys", sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True), sa.Column("key", sa.String(128), primary_key=True), sa.Column("fingerprint", sa.String(64), nullable=False), sa.Column("response_id", sa.String(36), nullable=False))


def downgrade():
    for table in ["request_keys", "audit", "invitations", "memberships", "login_sessions", "projects", "users"]:
        op.drop_table(table)
