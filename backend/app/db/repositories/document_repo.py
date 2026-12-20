"""DocumentRepository implementation for immutable document records (Unit 5, 5.2)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import Conflict, NotFound
from app.db.models.case import CaseModel
from app.db.models.document import DocumentModel, QuarantinedSheetModel


class DocumentRepository:
    """Immutable CRUD-less (append + read) repository for ingested documents."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        *,
        case_id: str,
        document_uid: str,
        version_no: int,
        file_name: str,
        doc_type: str,
        version_date: date,
        source_owner: str,
        confidentiality: str,
        license_restricted: bool,
        reference_only: bool,
        sha256: str,
        size: int,
        storage_path: str,
        scan_status: str = "NOT_SCANNED",
        document_kind: str | None = None,
        ingested_at: datetime | None = None,
        retrieved_at: datetime | None = None,
        source_label: str | None = None,
        source_url_text: str | None = None,
        document_id: str | None = None,
    ) -> DocumentModel:
        if self._session.get(CaseModel, case_id) is None:
            raise NotFound(f"Case not found: {case_id}")

        kwargs = {
            "case_id": case_id,
            "document_uid": document_uid,
            "version_no": version_no,
            "file_name": file_name,
            "doc_type": doc_type,
            "document_kind": document_kind,
            "version_date": version_date,
            "source_owner": source_owner,
            "confidentiality": confidentiality,
            "license_restricted": license_restricted,
            "reference_only": reference_only,
            "sha256": sha256,
            "size": size,
            "storage_path": storage_path,
            "scan_status": scan_status,
            "retrieved_at": retrieved_at,
            "source_label": source_label,
            "source_url_text": source_url_text,
        }
        if ingested_at is not None:
            kwargs["ingested_at"] = ingested_at
        if document_id is not None:
            kwargs["id"] = document_id

        doc = DocumentModel(**kwargs)
        self._session.add(doc)
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            raise Conflict(
                f"Document with sha256 {sha256} already exists in case {case_id}"
            ) from exc
        return doc

    def get(self, document_id: str) -> DocumentModel:
        doc = self._session.get(DocumentModel, document_id)
        if doc is None:
            raise NotFound(f"Document not found: {document_id}")
        return doc

    def get_by_checksum(self, case_id: str, sha256: str) -> DocumentModel | None:
        stmt = select(DocumentModel).where(
            DocumentModel.case_id == case_id,
            DocumentModel.sha256 == sha256,
        )
        return self._session.scalars(stmt).first()

    def get_latest_by_type_and_name(
        self,
        case_id: str,
        doc_type: str,
        file_name: str,
    ) -> DocumentModel | None:
        stmt = (
            select(DocumentModel)
            .where(
                DocumentModel.case_id == case_id,
                DocumentModel.doc_type == doc_type,
                DocumentModel.file_name == file_name,
            )
            .order_by(DocumentModel.version_no.desc())
            .limit(1)
        )
        return self._session.scalars(stmt).first()

    def list_by_case(
        self,
        case_id: str,
        *,
        doc_type: str | None = None,
        allowed_confidentialities: Iterable[str] | None = None,
    ) -> list[DocumentModel]:
        stmt = select(DocumentModel).where(DocumentModel.case_id == case_id)
        if doc_type is not None:
            stmt = stmt.where(DocumentModel.doc_type == doc_type)
        if allowed_confidentialities is not None:
            allowed = tuple(allowed_confidentialities)
            if not allowed:
                return []
            stmt = stmt.where(DocumentModel.confidentiality.in_(allowed))
        stmt = stmt.order_by(DocumentModel.ingested_at.asc(), DocumentModel.version_no.asc())
        from app.modules.workflow.document_lifecycle import active_documents
        return active_documents(self._session, case_id, self._session.scalars(stmt).all())

    def add_quarantined_sheet(
        self,
        document_id: str,
        sheet_name: str,
        reason: str,
        reviewer: str | None = None,
        confirmed: bool = False,
    ) -> QuarantinedSheetModel:
        self.get(document_id)
        rec = QuarantinedSheetModel(
            document_id=document_id,
            sheet_name=sheet_name,
            reason=reason,
            reviewer=reviewer,
            confirmed=confirmed,
        )
        self._session.add(rec)
        self._session.flush()
        return rec

    def get_quarantined_sheet(
        self,
        document_id: str,
        sheet_name: str,
    ) -> QuarantinedSheetModel | None:
        stmt = (
            select(QuarantinedSheetModel)
            .where(
                QuarantinedSheetModel.document_id == document_id,
                QuarantinedSheetModel.sheet_name == sheet_name,
            )
            .order_by(QuarantinedSheetModel.created_at.desc())
            .limit(1)
        )
        return self._session.scalars(stmt).first()

    def list_quarantined_sheets(self, document_id: str) -> list[QuarantinedSheetModel]:
        self.get(document_id)
        stmt = (
            select(QuarantinedSheetModel)
            .where(QuarantinedSheetModel.document_id == document_id)
            .order_by(QuarantinedSheetModel.created_at.asc())
        )
        return list(self._session.scalars(stmt).all())

    def confirm_quarantined_sheet(
        self,
        document_id: str,
        sheet_name: str,
        reviewer: str,
    ) -> QuarantinedSheetModel:
        rec = self.get_quarantined_sheet(document_id, sheet_name)
        if rec is None:
            raise NotFound(
                f"Quarantined sheet {sheet_name!r} not found for document {document_id}"
            )
        rec.confirmed = True
        rec.reviewer = reviewer
        self._session.flush()
        return rec
