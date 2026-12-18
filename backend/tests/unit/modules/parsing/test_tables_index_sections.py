"""Tests for 7.5 table extraction, 7.6 page index, and 7.7 RHP section locator."""

from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pymupdf
import pytest

from app.core.exceptions import ExtractionError, NotFound
from app.db.repositories.case_repo import CaseRepository
from app.db.repositories.page_repo import PageRepository
from app.modules.ingestion.service import register_document
from app.modules.ingestion.storage import FileStorage
from app.modules.parsing.ocr import OcrResult
from app.modules.parsing.page_index import build_page_index
from app.modules.parsing.sections import locate_sections
from app.modules.parsing.tables import (
    QUALITY_THRESHOLD,
    extract_tables,
    quality_score,
)
from tests.fixtures.ingestion_files import BytesUpload, rhp_metadata
from tests.fixtures.pg_db import pg_session


def _draw_table_pdf(path, rows: list[list[str]], *, narrative_only: bool = False):
    doc = pymupdf.open()
    page = doc.new_page()
    if narrative_only:
        page.insert_text((72, 72), "Narrative only. No table present on this page.")
    else:
        x0, y0, cw, rh = 72, 72, 150, 24
        for r, row in enumerate(rows):
            for c, val in enumerate(row):
                x = x0 + c * cw
                y = y0 + r * rh
                page.draw_rect(pymupdf.Rect(x, y, x + cw, y + rh))
                page.insert_text((x + 4, y + 16), val, fontsize=9)
    doc.save(str(path))
    doc.close()


def _mixed_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text(
        (72, 72),
        "Table of Contents\n"
        "Summary of Financial Information .... 2\n"
        "Objects of the Offer .... 3\n",
    )
    p2 = doc.new_page()
    p2.insert_text(
        (72, 72),
        "Summary of Financial Information\nRevenue from Operations INR 362.64 crore in FY26.",
    )
    p3 = doc.new_page()
    p3.insert_text(
        (72, 72),
        "Objects of the Offer\nCapital expenditure and general corporate purposes.\nRisk Factors",
    )
    doc.new_page()  # Page 4: blank scanned page
    data = doc.tobytes()
    doc.close()
    return data


def test_7_5_t1_extract_tables_line_strategy_and_empty_narrative(tmp_path):
    table_pdf = tmp_path / "table.pdf"
    _draw_table_pdf(
        table_pdf,
        [
            ["Particulars", "FY25", "FY26"],
            ["Revenue", "300.00", "362.64"],
            ["PAT", "41.20", "50.88"],
        ],
    )
    tables = extract_tables(SimpleNamespace(storage_path=str(table_pdf)), 1)
    assert len(tables) == 1
    assert tables[0].strategy_used == "lines"
    assert tables[0].column_headers == ("Particulars", "FY25", "FY26")
    assert tables[0].row_labels == ("Revenue", "PAT")
    assert tables[0].quality_score == Decimal("1")

    narrative_pdf = tmp_path / "narrative.pdf"
    _draw_table_pdf(narrative_pdf, [], narrative_only=True)
    assert extract_tables(SimpleNamespace(storage_path=str(narrative_pdf)), 1) == []

    with pytest.raises(NotFound):
        extract_tables(SimpleNamespace(storage_path=str(table_pdf)), 2)

    bad_pdf = tmp_path / "bad.pdf"
    bad_pdf.write_bytes(b"not a pdf")
    with pytest.raises(ExtractionError):
        extract_tables(SimpleNamespace(storage_path=str(bad_pdf)), 1)


def test_7_5_t2_quality_score_penalizes_ragged_and_mixed_columns():
    clean = [["Item", "FY26"], ["Revenue", "362.64"]]
    assert quality_score(clean) >= QUALITY_THRESHOLD

    ragged = [["Item", "FY26"], ["Revenue"]]
    assert quality_score(ragged) < QUALITY_THRESHOLD

    mixed = [["Item", "Amount"], ["Fees", "12"], ["Misc", "see note"]]
    assert quality_score(mixed) < QUALITY_THRESHOLD


def test_7_6_t1_build_page_index_persists_partial_and_is_idempotent(tmp_path):
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"7_6_T1-{uuid4()}",
        )
        doc = register_document(
            session,
            case.id,
            BytesUpload("tonbo_rhp.pdf", _mixed_pdf_bytes()),
            rhp_metadata(),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document

        summary = build_page_index(session, doc.id)
        assert summary.pages == 4
        assert summary.ocr_pages == 1
        assert summary.status == "PARTIAL"

        stored = PageRepository(session).list_pages(doc.id)
        assert len(stored) == 4
        assert stored[3].ocr_failed is True

        # Second call returns stored summary without re-inserting.
        again = build_page_index(session, doc.id)
        assert again == summary


def test_7_6_t2_build_page_index_with_custom_ocr_completes(tmp_path):
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"7_6_T2-{uuid4()}",
        )
        doc = register_document(
            session,
            case.id,
            BytesUpload("tonbo_rhp.pdf", _mixed_pdf_bytes()),
            rhp_metadata(),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document

        def fake_ocr(_doc, page_no: int) -> OcrResult:
            return OcrResult(
                text=f"OCR text for page {page_no}",
                words=(),
                mean_conf=Decimal("0.912"),
            )

        summary = build_page_index(session, doc.id, ocr_page=fake_ocr)
        assert summary.pages == 4
        assert summary.ocr_pages == 1
        assert summary.status == "COMPLETE"

        page4 = PageRepository(session).get_page(doc.id, 4)
        assert page4.ocr_used is True
        assert page4.ocr_failed is False
        assert page4.ocr_confidence == Decimal("0.912")
        assert "OCR text for page 4" in page4.text


def test_7_7_t1_locate_sections_toc_keyword_and_missing(tmp_path):
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"7_7_T1-{uuid4()}",
        )
        doc = register_document(
            session,
            case.id,
            BytesUpload("tonbo_rhp.pdf", _mixed_pdf_bytes()),
            rhp_metadata(),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document
        build_page_index(session, doc.id)

        located = locate_sections(
            session,
            case.id,
            [
                "Summary of Financial Information",
                "Objects of the Offer",
                "Risk Factors",
                "Related Party Transactions",
            ],
        )

        fin = located["Summary of Financial Information"]
        assert fin.found is True
        assert fin.start_page == 2
        assert fin.end_page == 2
        assert fin.method == "toc"
        assert fin.confidence == Decimal("0.90")

        obj = located["Objects of the Offer"]
        assert obj.found is True
        assert obj.start_page == 3
        assert obj.end_page == 4
        assert obj.method == "toc"

        rf = located["Risk Factors"]
        assert rf.found is True
        assert rf.start_page == 3
        assert rf.end_page is None
        assert rf.method == "keyword"
        assert rf.confidence == Decimal("0.40")

        rpt = located["Related Party Transactions"]
        assert rpt.found is False
        assert rpt.start_page is None
        assert rpt.end_page is None
        assert rpt.confidence == Decimal("0")
