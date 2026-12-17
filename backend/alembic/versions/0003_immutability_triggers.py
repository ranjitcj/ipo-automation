"""Database triggers enforcing append-only immutability on core evidence and audit tables (0003)."""

from alembic import op


revision = "0003_immutability_triggers"
down_revision = "0002_unit5_schema"
branch_labels = None
depends_on = None


_IMMUTABLE_TABLES = (
    "documents",
    "document_pages",
    "extracted_fields",
    "audit_events",
)


def upgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            """
            CREATE OR REPLACE FUNCTION reject_immutable_mutation()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'Table % is immutable: % not permitted', TG_TABLE_NAME, TG_OP
                    USING ERRCODE = '55000';
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        for table in _IMMUTABLE_TABLES:
            op.execute(
                f"""
                CREATE TRIGGER trg_{table}_immutable
                BEFORE UPDATE OR DELETE ON {table}
                FOR EACH ROW
                EXECUTE FUNCTION reject_immutable_mutation();
                """
            )
    elif dialect == "sqlite":
        for table in _IMMUTABLE_TABLES:
            op.execute(
                f"""
                CREATE TRIGGER trg_{table}_no_update
                BEFORE UPDATE ON {table}
                BEGIN
                    SELECT RAISE(ABORT, 'Table {table} is immutable: UPDATE not permitted');
                END;
                """
            )
            op.execute(
                f"""
                CREATE TRIGGER trg_{table}_no_delete
                BEFORE DELETE ON {table}
                BEGIN
                    SELECT RAISE(ABORT, 'Table {table} is immutable: DELETE not permitted');
                END;
                """
            )


def downgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        for table in _IMMUTABLE_TABLES:
            op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_immutable ON {table};")
        op.execute("DROP FUNCTION IF EXISTS reject_immutable_mutation();")
    elif dialect == "sqlite":
        for table in _IMMUTABLE_TABLES:
            op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_no_update;")
            op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_no_delete;")
