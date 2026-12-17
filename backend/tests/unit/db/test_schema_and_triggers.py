"""Unit tests for 5.1 schema design rules and immutability triggers on PostgreSQL 16."""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.exceptions import Conflict
from app.core.periods import parse_period
from app.db.repositories.audit_repo import AuditRepository
from app.db.repositories.case_repo import CaseRepository
from app.db.repositories.document_repo import DocumentRepository
from app.db.repositories.field_repo import FieldRepository
from app.db.repositories.page_repo import PageRepository
from tests.fixtures.pg_db import pg_session


FY26 = parse_period("FY26")


def test_5_1_t1_duplicate_document_checksum_in_same_case_rejected():
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_1_T1-{uuid4()}",
        )
        repo = DocumentRepository(session)
        repo.add(
            case_id=case.id,
            document_uid="doc-uid-1",
            version_no=1,
            file_name="rhp.pdf",
            doc_type="RHP",
            version_date=date(2026, 10, 12),
            source_owner="issuer",
            confidentiality="PUBLIC",
            license_restricted=False,
            reference_only=False,
            sha256="a" * 64,
            size=1024,
            storage_path="/tmp/a.pdf",
        )
        with pytest.raises(Conflict):
            repo.add(
                case_id=case.id,
                document_uid="doc-uid-2",
                version_no=1,
                file_name="rhp_copy.pdf",
                doc_type="RHP",
                version_date=date(2026, 10, 12),
                source_owner="issuer",
                confidentiality="PUBLIC",
                license_restricted=False,
                reference_only=False,
                sha256="a" * 64,
                size=1024,
                storage_path="/tmp/b.pdf",
            )


def test_5_1_t2_update_on_extracted_fields_rejected_by_pg_trigger():
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_1_T2-{uuid4()}",
        )
        field = FieldRepository(session).add_field(
            case_id=case.id,
            field_key="revenue_from_operations",
            unit="INR crore",
            period_label="FY26",
            value_numeric=Decimal("362.64"),
        )
        session.flush()

        with pytest.raises(DBAPIError, match="immutable"):
            session.execute(
                text("UPDATE extracted_fields SET value_numeric = 999 WHERE id = :fid"),
                {"fid": field.id},
            )


def test_5_1_t3_delete_on_audit_events_rejected_by_pg_trigger():
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_1_T3-{uuid4()}",
        )
        evt = AuditRepository(session).append(
            case_id=case.id,
            actor="system",
            action="CASE_CREATED",
            entity="case",
            entity_id=case.id,
        )
        session.flush()

        with pytest.raises(DBAPIError, match="immutable"):
            session.execute(
                text("DELETE FROM audit_events WHERE id = :eid"),
                {"eid": evt.id},
            )


def test_5_1_update_and_delete_on_documents_and_pages_rejected_by_pg_trigger():
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_1_DOCPG-{uuid4()}",
        )
        doc = DocumentRepository(session).add(
            case_id=case.id,
            document_uid="doc-uid-immut",
            version_no=1,
            file_name="rhp.pdf",
            doc_type="RHP",
            version_date=date(2026, 10, 12),
            source_owner="issuer",
            confidentiality="PUBLIC",
            license_restricted=False,
            reference_only=False,
            sha256="b" * 64,
            size=2048,
            storage_path="/tmp/immut.pdf",
        )
        pages = PageRepository(session).bulk_insert(
            doc.id, [{"pdf_page_no": 1, "text": "Immutable page text"}]
        )
        session.flush()

        with pytest.raises(DBAPIError, match="immutable"):
            session.execute(
                text("UPDATE documents SET file_name = 'tampered.pdf' WHERE id = :did"),
                {"did": doc.id},
            )
        session.rollback()

    with pg_session() as session:
        # Verify DELETE on document_pages also blocked when committed/flushed inside session
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_1_PGDEL-{uuid4()}",
        )
        doc = DocumentRepository(session).add(
            case_id=case.id,
            document_uid="doc-uid-pgdel",
            version_no=1,
            file_name="rhp2.pdf",
            doc_type="RHP",
            version_date=date(2026, 10, 12),
            source_owner="issuer",
            confidentiality="PUBLIC",
            license_restricted=False,
            reference_only=False,
            sha256="c" * 64,
            size=2048,
            storage_path="/tmp/pgdel.pdf",
        )
        pages = PageRepository(session).bulk_insert(
            doc.id, [{"pdf_page_no": 1, "text": "Immutable page text"}]
        )
        session.flush()

        with pytest.raises(DBAPIError, match="immutable"):
            session.execute(
                text("DELETE FROM document_pages WHERE id = :pid"),
                {"pid": pages[0].id},
            )


def test_5_1_t4_money_columns_are_numeric_round_trip_keeps_exact_scale():
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_1_T4-{uuid4()}",
        )
        exact_val = Decimal("3626.48123456")
        field = FieldRepository(session).add_field(
            case_id=case.id,
            field_key="revenue_from_operations",
            unit="INR million",
            period_label=FY26.label,
            value_numeric=exact_val,
        )
        session.commit()

        eff = FieldRepository(session).get_effective_value(
            case.id, "revenue_from_operations", FY26
        )
        assert isinstance(eff.value, Decimal)
        assert eff.value == exact_val
        assert str(eff.value) == "3626.48123456"
        assert field.id == eff.field_id
