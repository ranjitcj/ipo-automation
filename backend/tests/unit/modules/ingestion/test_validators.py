"""Unit tests for 6.1 validate_upload."""

from datetime import date

import pytest

from app.core.exceptions import ValidationFailed
from app.modules.ingestion.validators import ScanStatus, validate_upload
from tests.fixtures.ingestion_files import (
    PNG_BYTES,
    BytesUpload,
    office_zip_bytes,
    rhp_metadata,
    text_pdf_bytes,
)


def test_6_1_t1_valid_rhp_pdf_ok():
    validated = validate_upload(
        BytesUpload("tonbo_rhp.pdf", text_pdf_bytes()),
        rhp_metadata(),
    )
    assert validated.doc_type == "RHP"
    assert validated.extension == "pdf"
    assert validated.file_name == "tonbo_rhp.pdf"
    assert validated.scan_status == ScanStatus.NOT_SCANNED.value
    assert validated.reference_only is False
    assert validated.version_date == date(2026, 10, 12)


def test_6_1_t2_pdf_extension_with_png_bytes_rejected():
    with pytest.raises(ValidationFailed) as exc:
        validate_upload(BytesUpload("filing.pdf", PNG_BYTES), rhp_metadata())
    assert any(item["field"] == "file" for item in exc.value.details["errors"])


def test_6_1_t3_file_over_limit_rejected():
    payload = text_pdf_bytes()
    with pytest.raises(ValidationFailed) as exc:
        validate_upload(
            BytesUpload("tonbo_rhp.pdf", payload),
            rhp_metadata(),
            max_bytes=len(payload) - 1,
        )
    assert any("limit" in item["message"] for item in exc.value.details["errors"])


def test_6_1_t4_missing_version_date_and_owner_reports_both():
    meta = rhp_metadata()
    del meta["version_date"]
    del meta["source_owner"]
    with pytest.raises(ValidationFailed) as exc:
        validate_upload(BytesUpload("tonbo_rhp.pdf", text_pdf_bytes()), meta)
    fields = {item["field"] for item in exc.value.details["errors"]}
    assert "version_date" in fields
    assert "source_owner" in fields


def test_6_1_t5_rating_rationale_without_license_flag_rejected():
    meta = rhp_metadata(
        document_type="RATING_RATIONALE",
        license_restricted=False,
        source_owner="approved public provider",
    )
    with pytest.raises(ValidationFailed) as exc:
        validate_upload(BytesUpload("rating.pdf", text_pdf_bytes()), meta)
    assert any(item["field"] == "license_restricted" for item in exc.value.details["errors"])


def test_6_1_t6_expected_working_forces_reference_only():
    meta = rhp_metadata(document_type="EXPECTED_WORKING", reference_only=False)
    validated = validate_upload(
        BytesUpload("expected.xlsx", office_zip_bytes()),
        meta,
    )
    assert validated.reference_only is True
    assert validated.doc_type == "EXPECTED_WORKING"


def test_6_1_t7_infected_scan_rejected_and_nothing_stored(tmp_path):
    def infected(_content: bytes) -> str:
        return ScanStatus.INFECTED

    with pytest.raises(ValidationFailed) as exc:
        validate_upload(
            BytesUpload("tonbo_rhp.pdf", text_pdf_bytes()),
            rhp_metadata(),
            scanner=infected,
        )
    assert any(item["field"] == "scan_status" for item in exc.value.details["errors"])
    assert list(tmp_path.iterdir()) == []


def test_6_1_t8_source_owner_not_in_controlled_list_rejected():
    with pytest.raises(ValidationFailed) as exc:
        validate_upload(
            BytesUpload("tonbo_rhp.pdf", text_pdf_bytes()),
            rhp_metadata(source_owner="random blog"),
        )
    assert any(item["field"] == "source_owner" for item in exc.value.details["errors"])
