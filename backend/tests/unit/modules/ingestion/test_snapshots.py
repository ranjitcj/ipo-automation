"""Tests for 6.4 register_snapshot and 6.5 staleness."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.config import get_settings
from app.core.exceptions import ValidationFailed
from app.db.repositories.case_repo import CaseRepository
from app.modules.ingestion.snapshots import is_stale, market_data_age, register_snapshot
from app.modules.ingestion.storage import FileStorage
from tests.fixtures.ingestion_files import BytesUpload, rhp_metadata, text_pdf_bytes
from tests.fixtures.pg_db import pg_session


def test_6_4_t1_valid_snapshot_stores_retrieved_at_distinct_from_ingested_at(tmp_path):
    retrieved_at = datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc)
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"6_4_T1-{uuid4()}",
        )
        result = register_snapshot(
            session,
            case.id,
            BytesUpload("nse_issue.pdf", text_pdf_bytes("NSE issue information page 2 of 4")),
            source_label="NSE issue information, page 2 of 4",
            retrieved_at=retrieved_at,
            actor="analyst-1",
            source_url_text="https://www.nseindia.com/example",
            metadata=rhp_metadata(document_type="SNAPSHOT", source_owner="exchange"),
            storage=FileStorage(tmp_path),
        )
        assert result.duplicate is False
        assert result.document.retrieved_at == retrieved_at
        assert result.document.ingested_at != result.document.retrieved_at
        assert result.document.source_label == "NSE issue information, page 2 of 4"
        assert result.document.doc_type == "SNAPSHOT"


def test_6_4_t2_missing_retrieved_at_rejected(tmp_path):
    with pytest.raises(ValidationFailed) as exc:
        register_snapshot(
            None,
            "case",
            BytesUpload("snap.pdf", text_pdf_bytes()),
            source_label="NSE issue information, page 2 of 4",
            retrieved_at=None,
            actor="analyst-1",
            metadata=rhp_metadata(document_type="SNAPSHOT", source_owner="exchange"),
            storage=FileStorage(tmp_path),
        )
    assert any(item["field"] == "retrieved_at" for item in exc.value.details["errors"])
    assert not any(path.is_file() for path in tmp_path.rglob("*"))


def test_6_4_t3_future_retrieved_at_rejected(tmp_path):
    with pytest.raises(ValidationFailed) as exc:
        register_snapshot(
            None,
            "case",
            BytesUpload("snap.pdf", text_pdf_bytes()),
            source_label="NSE issue information, page 2 of 4",
            retrieved_at=datetime.now(timezone.utc) + timedelta(hours=1),
            actor="analyst-1",
            metadata=rhp_metadata(document_type="SNAPSHOT", source_owner="exchange"),
            storage=FileStorage(tmp_path),
        )
    assert any("future" in item["message"] for item in exc.value.details["errors"])


def test_6_4_t4_naive_retrieved_at_rejected():
    with pytest.raises(ValidationFailed) as exc:
        register_snapshot(
            None,
            "case",
            BytesUpload("snap.pdf", text_pdf_bytes()),
            source_label="NSE issue information, page 2 of 4",
            retrieved_at=datetime(2026, 12, 17, 9, 0),
            actor="analyst-1",
            metadata=rhp_metadata(document_type="SNAPSHOT", source_owner="exchange"),
        )
    assert any("timezone-aware" in item["message"] for item in exc.value.details["errors"])


def test_6_5_t1_age_equal_to_limit_is_not_stale():
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    limit = timedelta(hours=get_settings().snapshot_max_age_hours)
    document = SimpleNamespace(
        doc_type="SNAPSHOT",
        retrieved_at=now - limit,
    )
    assert market_data_age(document, now) == limit
    assert is_stale(document, now) is False


def test_6_5_t2_one_second_past_limit_is_stale():
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    limit = timedelta(hours=get_settings().snapshot_max_age_hours)
    document = SimpleNamespace(
        doc_type="PRICE_BAND_AD",
        retrieved_at=now - limit - timedelta(seconds=1),
    )
    assert is_stale(document, now) is True


def test_6_5_t3_missing_retrieved_at_rejected():
    document = SimpleNamespace(doc_type="SNAPSHOT", retrieved_at=None)
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    with pytest.raises(ValidationFailed):
        market_data_age(document, now)
    with pytest.raises(ValidationFailed):
        is_stale(document, now)
