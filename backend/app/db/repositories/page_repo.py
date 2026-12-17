"""PageRepository implementation for immutable parsed pages (Unit 5, 5.3)."""

from __future__ import annotations

from decimal import Decimal
from typing import Iterable, Mapping, Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import Conflict, NotFound
from app.db.models.document import DocumentModel
from app.db.models.page import DocumentPageModel


class PageRepository:
    """Append-and-query repository for document_pages."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def bulk_insert(
        self,
        document_id: str,
        pages: Iterable[Mapping[str, Any]],
    ) -> list[DocumentPageModel]:
        if self._session.get(DocumentModel, document_id) is None:
            raise NotFound(f"Document not found: {document_id}")

        models: list[DocumentPageModel] = []
        for page in pages:
            ocr_conf = page.get("ocr_confidence")
            if isinstance(ocr_conf, float):
                raise TypeError("ocr_confidence must be Decimal, not float")
            text_val = str(page.get("text") or "")
            models.append(
                DocumentPageModel(
                    document_id=document_id,
                    pdf_page_no=int(page["pdf_page_no"]),
                    printed_page_label=page.get("printed_page_label"),
                    text=text_val,
                    char_count=int(page.get("char_count", len(text_val))),
                    has_text_layer=bool(page.get("has_text_layer", bool(text_val.strip()))),
                    ocr_used=bool(page.get("ocr_used", False)),
                    ocr_failed=bool(page.get("ocr_failed", False)),
                    ocr_confidence=ocr_conf,
                    image_path=page.get("image_path"),
                )
            )

        self._session.add_all(models)
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            raise Conflict(
                f"Duplicate page number for document {document_id}"
            ) from exc
        return models

    def get_page(self, document_id: str, page_no: int) -> DocumentPageModel:
        if page_no <= 0:
            raise NotFound(f"Page {page_no} out of range for document {document_id}")

        stmt = select(DocumentPageModel).where(
            DocumentPageModel.document_id == document_id,
            DocumentPageModel.pdf_page_no == page_no,
        )
        row = self._session.scalars(stmt).first()
        if row is None:
            raise NotFound(f"Page {page_no} not found for document {document_id}")
        return row

    def list_pages(self, document_id: str) -> list[DocumentPageModel]:
        stmt = (
            select(DocumentPageModel)
            .where(DocumentPageModel.document_id == document_id)
            .order_by(DocumentPageModel.pdf_page_no.asc())
        )
        return list(self._session.scalars(stmt).all())

    def search_text(self, document_id: str, keyword: str) -> list[int]:
        if not keyword or not keyword.strip():
            return []
        pattern = f"%{keyword.strip()}%"
        stmt = (
            select(DocumentPageModel.pdf_page_no)
            .where(
                DocumentPageModel.document_id == document_id,
                DocumentPageModel.text.ilike(pattern),
            )
            .order_by(DocumentPageModel.pdf_page_no.asc())
        )
        return list(self._session.scalars(stmt).all())
