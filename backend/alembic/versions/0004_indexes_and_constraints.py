"""Query performance indexes for Unit 5 repositories (0004)."""

from alembic import op


revision = "0004_indexes_and_constraints"
down_revision = "0003_immutability_triggers"
branch_labels = None
depends_on = None


_INDEXES = (
    ("ix_documents_case_id", "documents", ["case_id"]),
    ("ix_documents_document_uid", "documents", ["document_uid"]),
    ("ix_document_pages_document_id", "document_pages", ["document_id"]),
    ("ix_extracted_fields_case_key_period", "extracted_fields", ["case_id", "field_key", "period_label"]),
    ("ix_extracted_fields_run_id", "extracted_fields", ["run_id"]),
    ("ix_field_candidates_field_id", "field_candidates", ["field_id"]),
    ("ix_field_overrides_field_id", "field_overrides", ["field_id"]),
    ("ix_case_inputs_case_key", "case_inputs", ["case_id", "input_key"]),
    ("ix_calculated_metrics_case_run", "calculated_metrics", ["case_id", "run_id"]),
    ("ix_compliance_tests_case_run", "compliance_tests", ["case_id", "run_id"]),
    ("ix_exceptions_case_status", "exceptions", ["case_id", "status"]),
    ("ix_audit_events_case_seq", "audit_events", ["case_id", "seq"]),
)


def upgrade() -> None:
    for name, table, cols in _INDEXES:
        op.create_index(name, table, cols)


def downgrade() -> None:
    for name, table, _ in reversed(_INDEXES):
        op.drop_index(name, table_name=table)
