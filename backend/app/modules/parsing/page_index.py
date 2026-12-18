"""Build and reuse the immutable page index for one document (Unit 7.6)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from sqlalchemy.orm import Session

from app.core.exceptions import ExtractionError
from app.core.logging import get_logger
from app.db.repositories.document_repo import DocumentRepository
from app.db.repositories.page_repo import PageRepository
from app.modules.parsing.ocr import OcrResult, ocr_page as default_ocr_page
from app.modules.parsing.pdf_text import extract_page_texts, find_scanned_pages


logger = get_logger(__name__)

OcrFn = Callable[..., OcrResult]


@dataclass(frozen=True)
class PageIndexSummary:
    pages: int
    ocr_pages: int
    status: str


def build_page_index(
    session: Session,
    document_id: str,
    *,
    ocr_page: OcrFn | None = None,
    min_chars: int = 40,
) -> PageIndexSummary:
    """Index every page. A second call returns the stored pages and does not insert again.

    OCR is deferred, so a scanned page is stored with ocr_failed and the summary is PARTIAL.
    Counts are logged; page text is not.
    """
    pages = PageRepository(session)
    existing = pages.list_pages(document_id)
    if existing:
        return _summary(existing)

    document = DocumentRepository(session).get(document_id)
    extracted = extract_page_texts(document)
    scanned = set(find_scanned_pages(extracted, min_chars))
    recognise = ocr_page or default_ocr_page
    rows: list[dict] = []
    for page in extracted:
        text = page.text
        ocr_used = False
        ocr_failed = False
        ocr_confidence = None
        if page.pdf_page_no in scanned:
            try:
                recognised = recognise(document, page.pdf_page_no)
            except ExtractionError:
                ocr_failed = True
            else:
                text = recognised.text or text
                ocr_used = True
                ocr_confidence = recognised.mean_conf
        rows.append(
            {
                "pdf_page_no": page.pdf_page_no,
                "printed_page_label": page.printed_page_label,
                "text": text,
                "char_count": len(text),
                "has_text_layer": page.has_text_layer,
                "ocr_used": ocr_used,
                "ocr_failed": ocr_failed,
                "ocr_confidence": ocr_confidence,
            }
        )
    stored = pages.bulk_insert(document_id, rows)
    summary = _summary(stored)
    logger.info(
        "page index built pages=%s ocr_pages=%s status=%s",
        summary.pages,
        summary.ocr_pages,
        summary.status,
    )
    return summary


def _summary(stored) -> PageIndexSummary:
    ocr_pages = sum(1 for page in stored if page.ocr_used or page.ocr_failed)
    status = "PARTIAL" if any(page.ocr_failed for page in stored) else "COMPLETE"
    return PageIndexSummary(pages=len(stored), ocr_pages=ocr_pages, status=status)
