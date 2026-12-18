"""Load stored page text, or the PDF text layer when the index is empty."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.models.document import DocumentModel
from app.db.repositories.document_repo import DocumentRepository
from app.db.repositories.page_repo import PageRepository
from app.modules.parsing.pdf_text import extract_page_texts


def load_page_texts(session: Session, document_id: str) -> list[tuple[int, str]]:
    document = DocumentRepository(session).get(document_id)
    indexed = PageRepository(session).list_pages(document_id)
    if indexed:
        return [(page.pdf_page_no, page.text) for page in indexed]
    return [(page.pdf_page_no, page.text) for page in extract_page_texts(document)]


def load_document(session: Session, document_id: str) -> DocumentModel:
    return DocumentRepository(session).get(document_id)
