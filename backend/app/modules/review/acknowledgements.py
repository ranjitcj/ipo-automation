"""Version-scoped reviewer notes, retained in the audit history."""
from app.core.exceptions import Conflict, ValidationFailed
from app.db.repositories.audit_repo import AuditRepository
from app.modules.review.service import editable


def saved_notes(case_id, version, *, session):
    for event in reversed(AuditRepository(session).list_by_case(case_id)):
        if event.version == version and event.action in {"ACKNOWLEDGEMENTS_SAVED", "CASE_APPROVED"}:
            return dict((event.after or {}).get("acknowledgements") or {})
    return {}


def save_notes(case_id, version, reviewer, notes, *, session):
    from sqlalchemy import select
    from app.db.models.exception import ExceptionModel
    case = editable(case_id, session)
    if case.current_version != version:
        raise Conflict("This draft has changed. Reload the review.")
    if not reviewer.strip():
        raise ValidationFailed("Reviewer name required")
    allowed = {e.id for e in session.scalars(select(ExceptionModel).where(
        ExceptionModel.case_id == case_id, ExceptionModel.status == "OPEN"))
        if (e.type == "MISSING_FIELD" and (e.severity == "CRITICAL" or e.materiality == "CRITICAL"))
        or (e.type == "CONFLICT" and (e.severity == "HIGH" or e.materiality == "HIGH"))}
    if set(notes) - allowed:
        raise ValidationFailed("Some exceptions have changed. Reload the review.")
    cleaned = {k: v.strip() for k, v in notes.items() if v.strip()}
    AuditRepository(session).append(case_id=case_id, actor=reviewer, action="ACKNOWLEDGEMENTS_SAVED",
        entity="case", entity_id=case_id, after={"acknowledgements": cleaned}, version=version)
    return {"acknowledgements": cleaned}
