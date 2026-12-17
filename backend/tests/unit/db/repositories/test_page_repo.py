"""Unit tests for 5.3 PageRepository against PostgreSQL 16."""

from datetime import date
from uuid import uuid4

import pytest

from app.core.exceptions import NotFound
from app.db.repositories.case_repo import CaseRepository
from app.db.repositories.document_repo import DocumentRepository
from app.db.repositories.page_repo import PageRepository
from tests.fixtures.pg_db import pg_session


def _seed_doc(session):
    case = CaseRepository(session).create(
        issuer_name="Tonbo",
        issue_type="MAINBOARD",
        structure="OFS",
        case_id=f"5_3-{uuid4()}",
    )
    return DocumentRepository(session).add(
        case_id=case.id,
        document_uid="uid-pages",
        version_no=1,
        file_name="tonbo_rhp.pdf",
        doc_type="RHP",
        version_date=date(2026, 10, 12),
        source_owner="issuer",
        confidentiality="PUBLIC",
        license_restricted=False,
        reference_only=False,
        sha256=uuid4().hex.ljust(64, "0")[:64],
        size=1000,
        storage_path="/tmp/pages.pdf",
    )


def test_5_3_t1_insert_554_pages_count_ordered():
    with pg_session() as session:
        doc = _seed_doc(session)
        repo = PageRepository(session)
        pages = [
            {
                "pdf_page_no": i,
                "printed_page_label": str(i - 5) if i > 5 else None,
                "text": (
                    "Restated Consolidated Financial Information Revenue from Operations"
                    if i == 94
                    else f"Page body {i}"
                ),
            }
            for i in range(1, 555)
        ]
        repo.bulk_insert(doc.id, pages)
        stored = repo.list_pages(doc.id)
        assert len(stored) == 554
        assert stored[0].pdf_page_no == 1
        assert stored[-1].pdf_page_no == 554


def test_5_3_t2_page_out_of_range_raises_not_found():
    with pg_session() as session:
        doc = _seed_doc(session)
        repo = PageRepository(session)
        repo.bulk_insert(doc.id, [{"pdf_page_no": i, "text": f"Page {i}"} for i in range(1, 5)])

        with pytest.raises(NotFound):
            repo.get_page(doc.id, 0)
        with pytest.raises(NotFound):
            repo.get_page(doc.id, 555)


def test_5_3_t3_search_text_ilike_returns_expected_pages():
    with pg_session() as session:
        doc = _seed_doc(session)
        repo = PageRepository(session)
        repo.bulk_insert(
            doc.id,
            [
                {"pdf_page_no": 10, "text": "Capital Structure"},
                {
                    "pdf_page_no": 94,
                    "text": "Section: Restated Consolidated Financial Information (FY26)",
                },
                {
                    "pdf_page_no": 250,
                    "text": "RESTATED CONSOLIDATED FINANCIAL INFORMATION annexure",
                },
            ],
        )
        matches = repo.search_text(doc.id, "Restated Consolidated Financial Information")
        assert matches == [94, 250]
