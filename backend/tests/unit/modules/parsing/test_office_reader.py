"""Tests for 7.12 read_office_document and exposure_loader integration."""

import io
from datetime import date
from decimal import Decimal
from uuid import uuid4

import docx
import pytest
from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches

from app.core.exceptions import ExtractionError
from app.db.repositories.case_repo import CaseRepository
from app.modules.ingestion.service import register_document
from app.modules.ingestion.storage import FileStorage
from app.modules.parsing.readers.office import read_office_document
from app.modules.policy.exposure_loader import parse_exposure_summary
from tests.fixtures.ingestion_files import (
    BytesUpload,
    rhp_metadata,
    text_pdf_bytes,
)
from tests.fixtures.pg_db import new_isolated_case, pg_session


def _exposure_pptx_bytes() -> bytes:
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = "Capital Market Limits & Exposure"
    table_shape = slide.shapes.add_table(
        5, 5, Inches(0.5), Inches(1.5), Inches(9.0), Inches(2.5)
    )
    rows = [
        ("S. No.", "Exposure details", "Limits Regulatory", "Limits Internal", "Limit utilisation status"),
        ("1", "Capital market exposure", "40% of net worth", "15% of net worth", "4.41%"),
        ("2", "", "", "", ""),
        ("3", "-", "-", "-", "-"),
        ("", "Total", "", "", ""),
    ]
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            table_shape.table.cell(r_idx, c_idx).text = val

    textbox = slide.shapes.add_textbox(Inches(0.5), Inches(4.5), Inches(9.0), Inches(0.8))
    textbox.text_frame.text = (
        "Current capital market exposure: INR 902.71 crore as on 30 September 2026."
    )
    slide.notes_slide.notes_text_frame.text = "Source: Internal Treasury Slide"

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _sample_docx_bytes() -> bytes:
    doc = docx.Document()
    doc.add_paragraph("Tonbo Imaging IC Working Memo")
    doc.add_paragraph("Key risks: defense procurement concentration.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Metric"
    table.cell(0, 1).text = "FY26"
    table.cell(1, 0).text = "Revenue"
    table.cell(1, 1).text = "362.64"
    doc.sections[0].footer.paragraphs[0].text = "Internal Confidential Draft"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _formula_xlsx_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "IPO Summary"
    ws.append(["Field", "Value"])
    ws.append(["Floor", 100.0])
    ws.append(["Multiplier", 2])
    ws.append(["Total", "=B2*B3"])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_7_12_t1_read_office_document_pptx_extracts_tables_and_footnotes(tmp_path):
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"7_12_T1-{uuid4()}",
        )
        doc = register_document(
            session,
            case.id,
            BytesUpload("exposure.pptx", _exposure_pptx_bytes()),
            rhp_metadata(
                document_type="EXPOSURE_SUMMARY",
                source_owner="internal policy owner",
                confidentiality="RESTRICTED",
            ),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document

        office = read_office_document(doc.id, session=session)
        assert office.document_kind == "pptx"
        assert len(office.slides) == 1
        slide = office.slides[0]
        assert slide.title == "Capital Market Limits & Exposure"
        assert len(slide.tables) == 1
        assert slide.tables[0].headers[1] == "Exposure details"
        assert slide.tables[0].rows[0][4] == "4.41%"
        assert any("902.71 crore" in fn for fn in slide.footnotes)
        assert any("Internal Treasury Slide" in fn for fn in slide.footnotes)


def test_7_12_t2_read_office_document_wires_directly_into_parse_exposure_summary(tmp_path):
    case_id, session_factory = new_isolated_case("7_12_T2")
    with session_factory() as session:
        doc = register_document(
            session,
            case_id,
            BytesUpload("exposure.pptx", _exposure_pptx_bytes()),
            rhp_metadata(
                document_type="EXPOSURE_SUMMARY",
                source_owner="internal policy owner",
                confidentiality="RESTRICTED",
            ),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document
        doc_id = doc.id
        session.commit()

    # Calls Unit 4 parse_exposure_summary with NO custom reader (uses Unit 7.12).
    summary = parse_exposure_summary(doc_id)
    assert summary.document_id == doc_id
    assert summary.current_exposure == Decimal("902.71")
    assert summary.as_on_date == date(2026, 9, 30)
    assert summary.limit_utilisation_percent == Decimal("4.41")
    assert summary.ignored_empty_rows == 3


def test_7_12_t3_read_office_document_docx(tmp_path):
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"7_12_T3-{uuid4()}",
        )
        doc = register_document(
            session,
            case.id,
            BytesUpload("prev_note.docx", _sample_docx_bytes()),
            rhp_metadata(document_type="PREVIOUS_NOTE"),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document

        office = read_office_document(doc.id, session=session)
        assert office.document_kind == "docx"
        assert len(office.slides) == 1
        slide = office.slides[0]
        assert "Tonbo Imaging IC Working Memo" in slide.text_blocks
        assert slide.tables[0].headers == ("Metric", "FY26")
        assert slide.tables[0].rows == (("Revenue", "362.64"),)
        assert "Internal Confidential Draft" in slide.footnotes


def test_7_12_t4_read_office_document_xlsx_avoids_sci_notation_and_flags_uncached_formulas(
    tmp_path,
):
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"7_12_T4-{uuid4()}",
        )
        doc = register_document(
            session,
            case.id,
            BytesUpload("working.xlsx", _formula_xlsx_bytes()),
            rhp_metadata(document_type="EXPECTED_WORKING"),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document

        office = read_office_document(doc.id, session=session)
        assert office.document_kind == "xlsx"
        assert office.uncached_formulas == ("IPO Summary!B4",)
        table = office.slides[0].tables[0]
        assert table.headers == ("Field", "Value")
        assert table.rows == (
            ("Floor", "100"),
            ("Multiplier", "2"),
            ("Total", "=B2*B3"),
        )


def test_7_12_t5_read_office_document_rejects_non_office_document(tmp_path):
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"7_12_T5-{uuid4()}",
        )
        pdf_doc = register_document(
            session,
            case.id,
            BytesUpload("rhp.pdf", text_pdf_bytes()),
            rhp_metadata(),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document

        with pytest.raises(ExtractionError):
            read_office_document(pdf_doc.id, session=session)
