"""Sheet quarantine management for Excel workbooks (Unit 6.7)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.exceptions import ValidationFailed
from app.db.models.document import DocumentModel, QuarantinedSheetModel
from app.db.repositories.audit_repo import AuditRepository
from app.db.repositories.document_repo import DocumentRepository
from app.modules.ingestion.service import DocumentKind


def quarantine_sheet(
    session: Session,
    document_id: str,
    sheet_name: str,
    reason: str,
    reviewer: str,
    *,
    confirmed: bool = False,
    document_repository: DocumentRepository | None = None,
    audit_repository: AuditRepository | None = None,
) -> QuarantinedSheetModel:
    """Quarantine a suspicious or unverified worksheet on an Excel document.

    Validates non-empty inputs, verifies the document is an Excel workbook,
    records the quarantine idempotently, and appends an immutable audit event.
    """
    doc_id = _require_text(document_id, "document_id")
    cleaned_sheet = _require_text(sheet_name, "sheet_name")
    cleaned_reason = _require_text(reason, "reason")
    cleaned_reviewer = _require_text(reviewer, "reviewer")

    documents = document_repository or DocumentRepository(session)
    audit = audit_repository or AuditRepository(session)

    document = documents.get(doc_id)
    _ensure_excel_document(document)

    existing = documents.get_quarantined_sheet(doc_id, cleaned_sheet)
    if existing is not None:
        if confirmed and not existing.confirmed:
            updated = documents.confirm_quarantined_sheet(
                doc_id, cleaned_sheet, cleaned_reviewer
            )
            audit.append(
                case_id=document.case_id,
                actor=cleaned_reviewer,
                action="SHEET_QUARANTINE_CONFIRMED",
                entity="quarantined_sheet",
                entity_id=updated.id,
                before={"confirmed": False},
                after={
                    "document_id": doc_id,
                    "sheet_name": cleaned_sheet,
                    "confirmed": True,
                },
                reason=cleaned_reason,
                version=document.version_no,
            )
            return updated
        return existing

    record = documents.add_quarantined_sheet(
        document_id=doc_id,
        sheet_name=cleaned_sheet,
        reason=cleaned_reason,
        reviewer=cleaned_reviewer,
        confirmed=bool(confirmed),
    )
    audit.append(
        case_id=document.case_id,
        actor=cleaned_reviewer,
        action="SHEET_QUARANTINED",
        entity="quarantined_sheet",
        entity_id=record.id,
        after={
            "document_id": doc_id,
            "sheet_name": cleaned_sheet,
            "reason": cleaned_reason,
            "reviewer": cleaned_reviewer,
            "confirmed": bool(confirmed),
        },
        reason=cleaned_reason,
        version=document.version_no,
    )
    return record


def confirm_quarantined_sheet(
    session: Session,
    document_id: str,
    sheet_name: str,
    reviewer: str,
    *,
    reason: str = "Sheet quarantine confirmed",
    document_repository: DocumentRepository | None = None,
    audit_repository: AuditRepository | None = None,
) -> QuarantinedSheetModel:
    """Confirm an existing sheet quarantine and record an audit event."""
    doc_id = _require_text(document_id, "document_id")
    cleaned_sheet = _require_text(sheet_name, "sheet_name")
    cleaned_reviewer = _require_text(reviewer, "reviewer")
    cleaned_reason = _require_text(reason, "reason")

    documents = document_repository or DocumentRepository(session)
    audit = audit_repository or AuditRepository(session)

    document = documents.get(doc_id)
    updated = documents.confirm_quarantined_sheet(
        doc_id, cleaned_sheet, cleaned_reviewer
    )
    audit.append(
        case_id=document.case_id,
        actor=cleaned_reviewer,
        action="SHEET_QUARANTINE_CONFIRMED",
        entity="quarantined_sheet",
        entity_id=updated.id,
        after={
            "document_id": doc_id,
            "sheet_name": cleaned_sheet,
            "reviewer": cleaned_reviewer,
            "confirmed": True,
        },
        reason=cleaned_reason,
        version=document.version_no,
    )
    return updated


def list_quarantined_sheets(
    session: Session,
    document_id: str,
    *,
    document_repository: DocumentRepository | None = None,
) -> list[QuarantinedSheetModel]:
    """List quarantined sheet records for a document in creation order."""
    doc_id = _require_text(document_id, "document_id")
    documents = document_repository or DocumentRepository(session)
    return documents.list_quarantined_sheets(doc_id)


def quarantined_sheet_names(
    session: Session,
    document_id: str,
    *,
    document_repository: DocumentRepository | None = None,
) -> set[str]:
    """Return the set of sheet names quarantined for a document."""
    return {
        row.sheet_name
        for row in list_quarantined_sheets(
            session, document_id, document_repository=document_repository
        )
    }


def _require_text(value: str, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationFailed(
            message="Sheet quarantine validation failed",
            details={"errors": [{"field": field, "message": f"{field} is required"}]},
        )
    return value.strip()


def _ensure_excel_document(document: DocumentModel) -> None:
    kind = getattr(document, "document_kind", None)
    if kind is not None:
        if kind != DocumentKind.XLSX.value:
            raise ValidationFailed(
                message="Sheet quarantine only applies to Excel workbooks",
                details={
                    "errors": [
                        {
                            "field": "document_id",
                            "message": f"Document kind {kind!r} does not support sheet quarantine",
                        }
                    ]
                },
            )
        return
    file_name = str(getattr(document, "file_name", "") or "")
    ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if ext != "xlsx":
        raise ValidationFailed(
            message="Sheet quarantine only applies to Excel workbooks",
            details={
                "errors": [
                    {
                        "field": "document_id",
                        "message": f"Document extension .{ext or '(none)'} does not support sheet quarantine",
                    }
                ]
            },
        )
