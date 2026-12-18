"""Tests for 6.7 quarantine_sheet and Excel sheet exclusion."""

from uuid import uuid4

import pytest

from app.core.exceptions import NotFound, ValidationFailed
from app.db.repositories.audit_repo import AuditRepository
from app.db.repositories.case_repo import CaseRepository
from app.modules.ingestion.quarantine import (
    confirm_quarantined_sheet,
    list_quarantined_sheets,
    quarantine_sheet,
    quarantined_sheet_names,
)
from app.modules.ingestion.service import register_document
from app.modules.ingestion.storage import FileStorage
from app.modules.parsing.readers.office import read_office_document
from tests.fixtures.ingestion_files import (
    BytesUpload,
    office_zip_bytes,
    rhp_metadata,
    text_pdf_bytes,
)
from tests.fixtures.pg_db import pg_session


def _case(session, prefix: str):
    return CaseRepository(session).create(
        issuer_name="Tonbo",
        issue_type="MAINBOARD",
        structure="OFS",
        case_id=f"{prefix}-{uuid4()}",
    )


def _xlsx_bytes(sheets: dict[str, list[list[object]]]) -> bytes:
    import io
    from openpyxl import Workbook

    wb = Workbook()
    first = True
    for name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(title=name)
        ws.title = name
        first = False
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_6_7_t1_quarantine_sheet_persists_and_audits(tmp_path):
    payload = _xlsx_bytes(
        {
            "Financials": [["Metric", "FY26"], ["Revenue", 362.64]],
            "Working Draft": [["Note", "Value"], ["Temp", 999]],
        }
    )
    with pg_session() as session:
        case = _case(session, "6_7_T1")
        doc = register_document(
            session,
            case.id,
            BytesUpload("working.xlsx", payload),
            rhp_metadata(document_type="EXPECTED_WORKING"),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document

        rec = quarantine_sheet(
            session,
            doc.id,
            "Working Draft",
            "Contains unverified formula links",
            "reviewer-1",
        )
        assert rec.document_id == doc.id
        assert rec.sheet_name == "Working Draft"
        assert rec.reason == "Contains unverified formula links"
        assert rec.reviewer == "reviewer-1"
        assert rec.confirmed is False

        listed = list_quarantined_sheets(session, doc.id)
        assert [row.sheet_name for row in listed] == ["Working Draft"]
        assert quarantined_sheet_names(session, doc.id) == {"Working Draft"}

        events = AuditRepository(session).list_by_case(case.id)
        assert [e.action for e in events] == ["DOCUMENT_INGESTED", "SHEET_QUARANTINED"]
        assert events[1].entity_id == rec.id
        assert events[1].actor == "reviewer-1"


def test_6_7_t2_quarantine_sheet_is_idempotent_and_confirmable(tmp_path):
    with pg_session() as session:
        case = _case(session, "6_7_T2")
        doc = register_document(
            session,
            case.id,
            BytesUpload("working.xlsx", office_zip_bytes()),
            rhp_metadata(document_type="EXPECTED_WORKING"),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document

        first = quarantine_sheet(
            session, doc.id, "Scratch", "Draft only", "reviewer-1"
        )
        second = quarantine_sheet(
            session, doc.id, "Scratch", "Draft only", "reviewer-1"
        )
        assert second.id == first.id
        assert len(list_quarantined_sheets(session, doc.id)) == 1

        confirmed = confirm_quarantined_sheet(
            session, doc.id, "Scratch", "senior-reviewer"
        )
        assert confirmed.confirmed is True
        assert confirmed.reviewer == "senior-reviewer"

        actions = [e.action for e in AuditRepository(session).list_by_case(case.id)]
        assert actions == [
            "DOCUMENT_INGESTED",
            "SHEET_QUARANTINED",
            "SHEET_QUARANTINE_CONFIRMED",
        ]


def test_6_7_t3_rejects_blank_inputs(tmp_path):
    with pg_session() as session:
        case = _case(session, "6_7_T3")
        doc = register_document(
            session,
            case.id,
            BytesUpload("working.xlsx", office_zip_bytes()),
            rhp_metadata(document_type="EXPECTED_WORKING"),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document

        for sheet, reason, reviewer in (
            ("", "valid reason", "rev-1"),
            ("Sheet1", "   ", "rev-1"),
            ("Sheet1", "valid reason", ""),
        ):
            with pytest.raises(ValidationFailed):
                quarantine_sheet(session, doc.id, sheet, reason, reviewer)


def test_6_7_t4_rejects_non_excel_and_missing_document(tmp_path):
    with pg_session() as session:
        with pytest.raises(NotFound):
            quarantine_sheet(
                session, f"missing-{uuid4()}", "Sheet1", "reason", "reviewer-1"
            )

        case = _case(session, "6_7_T4")
        pdf_doc = register_document(
            session,
            case.id,
            BytesUpload("tonbo_rhp.pdf", text_pdf_bytes()),
            rhp_metadata(),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document
        with pytest.raises(ValidationFailed):
            quarantine_sheet(
                session, pdf_doc.id, "Sheet1", "Not a workbook", "reviewer-1"
            )


def test_6_7_t5_read_office_document_skips_quarantined_sheet(tmp_path):
    payload = _xlsx_bytes(
        {
            "Verified": [["Metric", "FY26"], ["Revenue", 362.64]],
            "Quarantined": [["Secret", "Val"], ["Bad", 123]],
        }
    )
    with pg_session() as session:
        case = _case(session, "6_7_T5")
        doc = register_document(
            session,
            case.id,
            BytesUpload("working.xlsx", payload),
            rhp_metadata(document_type="EXPECTED_WORKING"),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document

        quarantine_sheet(
            session,
            doc.id,
            "Quarantined",
            "Broken macro sheet",
            "reviewer-1",
        )

        office_doc = read_office_document(doc.id, session=session)
        assert [s.name for s in office_doc.slides] == ["Verified"]
        assert office_doc.skipped_quarantined_sheets == ("Quarantined",)

        full_doc = read_office_document(
            doc.id, session=session, include_quarantined=True
        )
        assert [s.name for s in full_doc.slides] == ["Verified", "Quarantined"]
        assert full_doc.skipped_quarantined_sheets == ()
