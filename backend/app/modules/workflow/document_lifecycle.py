"""Remove documents from a case while retaining the original evidence and history."""
from types import SimpleNamespace
from sqlalchemy import select
from app.db.models.audit import AuditEventModel
from app.db.models.document import DocumentModel
from app.db.models.case import PipelineRunModel
from app.db.models.review import CaseVersionModel
from app.db.repositories.audit_repo import AuditRepository
from app.core.exceptions import NotFound, Conflict, ValidationFailed
from app.modules.review.service import editable, rationale

def removed_document_ids(session, case_id):
    cache_key = ("removed_documents", case_id)
    if cache_key in session.info:
        return session.info[cache_key]
    events = session.scalars(select(AuditEventModel).where(
        AuditEventModel.case_id == case_id, AuditEventModel.entity == "document",
        AuditEventModel.action.in_(("DOCUMENT_REMOVED", "DOCUMENT_RESTORED"))
    ).order_by(AuditEventModel.seq))
    removed = set()
    for event in events:
        if event.action == "DOCUMENT_REMOVED":
            removed.add(event.entity_id)
        else:
            removed.discard(event.entity_id)
    session.info[cache_key] = removed
    return removed

def active_documents(session, case_id, documents):
    removed = removed_document_ids(session, case_id)
    return [d for d in documents if d.id not in removed]

def document_view(document, session, removed=False):
    from app.modules.workflow.document_details import effective_document
    effective = effective_document(document, session)
    values = {column.key: getattr(effective, column.key) for column in DocumentModel.__table__.columns}
    return SimpleNamespace(**values, removed=removed)

def set_document_removed(document_id, body, *, session, removed):
    document = session.get(DocumentModel, document_id)
    if document is None:
        raise NotFound("Document not found")
    case = editable(document.case_id, session)
    reason = rationale(body.reason)
    if not body.reviewer.strip():
        raise ValidationFailed("Reviewer name is required")
    active_run = session.scalars(select(PipelineRunModel).where(
        PipelineRunModel.case_id == case.id, PipelineRunModel.status.in_(("PENDING", "RUNNING"))
    )).first()
    if active_run:
        raise Conflict("Wait for case processing to finish before changing documents")
    was_removed = document.id in removed_document_ids(session, case.id)
    if was_removed == removed:
        return document_view(document, session, removed)
    case.current_version += 1
    case.automated_conclusion_allowed = False
    session.add(CaseVersionModel(case_id=case.id, version_no=case.current_version,
                                 reason=reason, created_by=body.reviewer.strip()))
    AuditRepository(session).append(case_id=case.id, actor=body.reviewer.strip(),
        action="DOCUMENT_REMOVED" if removed else "DOCUMENT_RESTORED", entity="document",
        entity_id=document.id, before={"removed": was_removed}, after={"removed": removed,
        "file_name": document.file_name}, reason=reason, version=case.current_version)
    session.info.pop(("removed_documents", case.id), None)
    return document_view(document, session, removed)
