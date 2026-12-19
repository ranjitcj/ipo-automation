"""Store reference reconciliation items separately from financial evidence."""
from alembic import op
import sqlalchemy as sa

revision = "0005_reference_reconciliation"
down_revision = "0004_indexes_and_constraints"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("reference_reconciliations",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("case_id", sa.String(64), sa.ForeignKey("cases.id"), nullable=False),
        sa.Column("run_id", sa.String(64), nullable=False),
        sa.Column("reference_document_id", sa.String(64), sa.ForeignKey("documents.id"), nullable=False),
        sa.Column("metric", sa.String(128), nullable=False),
        sa.Column("period_label", sa.String(64), nullable=False),
        sa.Column("system_value", sa.Numeric(28, 10)),
        sa.Column("reference_value", sa.Numeric(28, 10)),
        sa.Column("unit", sa.String(64)),
        sa.Column("reference_unit", sa.String(64)),
        sa.Column("difference", sa.Numeric(28, 10)),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("reference_validated", sa.Boolean(), nullable=False),
        sa.Column("system_refs", sa.JSON(), nullable=False),
        sa.Column("reference_refs", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_reference_reconciliations_case_id", "reference_reconciliations", ["case_id"])
    op.create_index("ix_reference_reconciliations_run_id", "reference_reconciliations", ["run_id"])


def downgrade():
    op.drop_index("ix_reference_reconciliations_run_id", table_name="reference_reconciliations")
    op.drop_index("ix_reference_reconciliations_case_id", table_name="reference_reconciliations")
    op.drop_table("reference_reconciliations")
