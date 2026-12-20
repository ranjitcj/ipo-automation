"""Review corrections to document metadata without replacing source files."""
from datetime import date, datetime, timezone
from types import SimpleNamespace
from sqlalchemy import select
from app.db.models.audit import AuditEventModel
from app.core.exceptions import NotFound, ValidationFailed
from app.db.models.document import DocumentModel
from app.db.models.review import CaseVersionModel
from app.db.repositories.audit_repo import AuditRepository
from app.modules.review.service import editable, rationale
from app.modules.ingestion.snapshots import _validate_retrieved_at, MARKET_DATA_DOC_TYPES

def effective_document(document, session):
    """Present the latest reviewed metadata while keeping the source record immutable."""
    event = session.scalars(select(AuditEventModel).where(
        AuditEventModel.case_id == document.case_id, AuditEventModel.entity == "document",
        AuditEventModel.entity_id == document.id, AuditEventModel.action == "DOCUMENT_DETAILS_CORRECTED"
    ).order_by(AuditEventModel.seq.desc()).limit(1)).first()
    if event is None or not event.after:
        return document
    values = {column.key: getattr(document, column.key) for column in DocumentModel.__table__.columns}
    details = event.after
    for key in ("source_owner", "confidentiality", "source_label", "source_url_text"):
        if key in details:
            values[key] = details[key]
    if details.get("version_date"):
        values["version_date"] = date.fromisoformat(details["version_date"])
    if "retrieved_at" in details:
        values["retrieved_at"] = datetime.fromisoformat(details["retrieved_at"]) if details["retrieved_at"] else None
    return SimpleNamespace(**values)

def correct_document_details(document_id, body, *, session):
    document = session.get(DocumentModel, document_id)
    if document is None:
        raise NotFound("Document not found")
    from app.modules.workflow.document_lifecycle import removed_document_ids
    if document.id in removed_document_ids(session, document.case_id):
        raise ValidationFailed("Restore the document before editing its details")
    case = editable(document.case_id, session)
    reason = rationale(body.reason)
    if not body.reviewer.strip():
        raise ValidationFailed("Reviewer name is required")
    if document.doc_type in MARKET_DATA_DOC_TYPES:
        _validate_retrieved_at(body.retrieved_at)
        if not body.source_label or not body.source_label.strip():
            raise ValidationFailed("Source label is required for snapshots")
    elif body.retrieved_at is not None:
        raise ValidationFailed("Retrieval time is only available for snapshot documents")

    def timestamp(value):
        if value is None:
            return None
        return (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value).isoformat()

    current = effective_document(document, session)
    before = {"version_date": current.version_date.isoformat(), "source_owner": current.source_owner,
              "confidentiality": current.confidentiality, "retrieved_at": timestamp(current.retrieved_at),
              "source_label": current.source_label, "source_url_text": current.source_url_text}
    after = {"version_date": body.version_date.isoformat(), "source_owner": body.source_owner,
             "confidentiality": body.confidentiality, "retrieved_at": timestamp(body.retrieved_at),
             "source_label": body.source_label.strip() if body.source_label else None,
             "source_url_text": body.source_url_text.strip() if body.source_url_text else None}
    if before == after:
        return current
    case.current_version += 1
    case.automated_conclusion_allowed = False
    session.add(CaseVersionModel(case_id=case.id, version_no=case.current_version,
                                 reason=reason, created_by=body.reviewer.strip()))
    AuditRepository(session).append(case_id=case.id, actor=body.reviewer.strip(),
        action="DOCUMENT_DETAILS_CORRECTED", entity="document", entity_id=document.id,
        before=before, after=after, reason=reason, version=case.current_version)
    return effective_document(document, session)
