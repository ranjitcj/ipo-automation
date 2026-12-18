"""Integration tests for 6.3 register_document and 6.6 detect_document_kind."""

import hashlib
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.core.exceptions import ExtractionError
from app.db.repositories.audit_repo import AuditRepository
from app.db.repositories.case_repo import CaseRepository
from app.db.repositories.document_repo import DocumentRepository
from app.modules.ingestion.service import DocumentKind, detect_document_kind, register_document
from app.modules.ingestion.storage import FileStorage
from tests.fixtures.ingestion_files import (
    BytesUpload,
    blank_pdf_bytes,
    rhp_metadata,
    text_pdf_bytes,
    write_xlsx,
)
from tests.fixtures.pg_db import pg_session


def test_6_3_t1_upload_rhp_records_checksum_and_audit(tmp_path):
    payload = text_pdf_bytes("Tonbo Imaging issue structure")
    expected = hashlib.sha256(payload).hexdigest()
    with pg_session() as session:
        case = _case(session, "6_3_T1")
        result = register_document(
            session,
            case.id,
            BytesUpload("tonbo_rhp.pdf", payload),
            rhp_metadata(),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        )
        assert result.duplicate is False
        assert result.document.sha256 == expected
        assert result.document.file_name == "tonbo_rhp.pdf"
        with open(result.document.storage_path, "rb") as handle:
            assert hashlib.sha256(handle.read()).hexdigest() == expected
        events = AuditRepository(session).list_by_case(case.id)
        assert [event.action for event in events] == ["DOCUMENT_INGESTED"]
        assert events[0].entity_id == result.document.id


def test_6_3_t2_same_file_again_is_duplicate(tmp_path):
    payload = text_pdf_bytes("same bytes")
    with pg_session() as session:
        case = _case(session, "6_3_T2")
        storage = FileStorage(tmp_path)
        first = register_document(
            session,
            case.id,
            BytesUpload("tonbo_rhp.pdf", payload),
            rhp_metadata(),
            actor="analyst-1",
            storage=storage,
        )
        second = register_document(
            session,
            case.id,
            BytesUpload("tonbo_rhp.pdf", payload),
            rhp_metadata(),
            actor="analyst-1",
            storage=storage,
        )
        assert second.duplicate is True
        assert second.document.id == first.document.id
        rows = DocumentRepository(session).list_by_case(case.id)
        assert len(rows) == 1


def test_6_3_t3_edited_file_same_name_creates_version_2(tmp_path):
    with pg_session() as session:
        case = _case(session, "6_3_T3")
        storage = FileStorage(tmp_path)
        first = register_document(
            session,
            case.id,
            BytesUpload("tonbo_rhp.pdf", text_pdf_bytes("version one")),
            rhp_metadata(),
            actor="analyst-1",
            storage=storage,
        )
        second = register_document(
            session,
            case.id,
            BytesUpload("tonbo_rhp.pdf", text_pdf_bytes("version two")),
            rhp_metadata(),
            actor="analyst-1",
            storage=storage,
        )
        assert second.duplicate is False
        assert second.document.document_uid == first.document.document_uid
        assert second.document.version_no == 2
        assert second.document.id != first.document.id


def test_6_3_t4_db_failure_removes_stored_file(tmp_path, monkeypatch):
    def fail_add(self, **kwargs):
        raise RuntimeError("db down")

    monkeypatch.setattr(DocumentRepository, "add", fail_add)
    with pg_session() as session:
        case = _case(session, "6_3_T4")
        with pytest.raises(RuntimeError, match="db down"):
            register_document(
                session,
                case.id,
                BytesUpload("tonbo_rhp.pdf", text_pdf_bytes("will roll back")),
                rhp_metadata(),
                actor="analyst-1",
                storage=FileStorage(tmp_path),
            )
    assert not any(path.is_file() for path in tmp_path.rglob("*"))


def test_6_3_t5_ingested_at_is_utc(tmp_path, monkeypatch):
    frozen = datetime(2026, 12, 18, 4, 30, tzinfo=timezone.utc)
    monkeypatch.setattr("app.modules.ingestion.service.utc_now", lambda: frozen)
    with pg_session() as session:
        case = _case(session, "6_3_T5")
        result = register_document(
            session,
            case.id,
            BytesUpload("tonbo_rhp.pdf", text_pdf_bytes("clock")),
            rhp_metadata(),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        )
        ingested = result.document.ingested_at
        assert ingested == frozen
        assert ingested.tzinfo is not None
        assert ingested.utcoffset().total_seconds() == 0


def test_6_6_t1_text_layer_pdf_is_pdf_text(tmp_path):
    path = tmp_path / "tonbo_rhp.pdf"
    path.write_bytes(text_pdf_bytes("Offer document text layer"))
    kind = detect_document_kind(_probe(path))
    assert kind is DocumentKind.PDF_TEXT


def test_6_6_t2_blank_pdf_is_pdf_scanned(tmp_path):
    path = tmp_path / "policy_scan.pdf"
    path.write_bytes(blank_pdf_bytes())
    kind = detect_document_kind(_probe(path))
    assert kind is DocumentKind.PDF_SCANNED


def test_6_6_t3_truncated_pdf_raises_and_flags_unreadable(tmp_path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.4\nthis is truncated")
    document = _probe(path)
    with pytest.raises(ExtractionError) as exc:
        detect_document_kind(document)
    assert exc.value.details["unreadable"] is True
    assert document.document_kind == DocumentKind.UNREADABLE.value


def test_6_6_t4_xlsx_kind(tmp_path):
    path = tmp_path / "working.xlsx"
    write_xlsx(path)
    assert detect_document_kind(_probe(path)) is DocumentKind.XLSX


def _case(session, prefix: str):
    return CaseRepository(session).create(
        issuer_name="Tonbo",
        issue_type="MAINBOARD",
        structure="OFS",
        case_id=f"{prefix}-{uuid4()}",
    )


class _Probe:
    def __init__(self, path):
        self.storage_path = str(path)
        self.file_name = path.name
        self.document_kind = None


def _probe(path):
    return _Probe(path)
