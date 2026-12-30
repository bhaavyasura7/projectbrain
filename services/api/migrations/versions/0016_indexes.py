"""Add secondary indexes for project audit, runs, memory, evidence, and workspace records."""
from alembic import op

revision = "0016_indexes"
down_revision = "0015_monitoring"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("ix_audit_project_at", "audit", ["project_id", "at"])
    op.create_index("ix_model_runs_project_status", "model_runs", ["project_id", "status"])
    op.create_index("ix_memory_claims_project_subject", "memory_claims", ["project_id", "subject"])
    op.create_index("ix_evidence_events_project_task", "evidence_events", ["project_id", "task_key"])
    op.create_index("ix_workspace_records_project_kind", "workspace_records", ["project_id", "kind"])


def downgrade():
    op.drop_index("ix_workspace_records_project_kind", table_name="workspace_records")
    op.drop_index("ix_evidence_events_project_task", table_name="evidence_events")
    op.drop_index("ix_memory_claims_project_subject", table_name="memory_claims")
    op.drop_index("ix_model_runs_project_status", table_name="model_runs")
    op.drop_index("ix_audit_project_at", table_name="audit")
