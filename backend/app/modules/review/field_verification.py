"""Append reviewer confirmations without changing extracted evidence."""
from decimal import Decimal
from uuid import uuid4
from sqlalchemy import select
from app.core.exceptions import Conflict, NotFound, ValidationFailed
from app.db.models.field import ExtractedFieldModel
from app.db.models.review import CaseVersionModel
from app.db.repositories.audit_repo import AuditRepository


def signature(row):
    value = row.value_numeric if row.value_numeric is not None else row.value_text
    return (row.field_key, row.period_label, row.basis, row.document_id, row.page_no, row.unit, value)


def current_confirmations(session, case_id, field_key=None):
    filters = [ExtractedFieldModel.case_id == case_id, ExtractedFieldModel.superseded.is_(False)]
    if field_key is not None:
        filters.append(ExtractedFieldModel.field_key == field_key)
    rows = list(session.scalars(select(ExtractedFieldModel).where(*filters).order_by(ExtractedFieldModel.created_at.desc(), ExtractedFieldModel.id.desc())))
    latest = {}
    for row in rows:
        if row.route != "VALIDATION":
            latest.setdefault((row.field_key, row.period_label, row.basis, row.document_id), row)
    confirmed = {}
    for row in rows:
        if row.route != "VALIDATION" or not row.run_id.startswith("review-"):
            continue
        raw = latest.get((row.field_key, row.period_label, row.basis, row.document_id))
        if raw and raw.validation_status == "extracted_unverified" and signature(raw) == signature(row) and raw.excerpt == row.excerpt:
            confirmed.setdefault(signature(row), row)
    return confirmed


def verify_field(field_id, reviewer, reason, *, session):
    from app.modules.review.service import editable, rationale
    from app.modules.validation.repository import load_evidence
    from app.modules.workflow.document_lifecycle import removed_document_ids
    reason = rationale(reason)
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValidationFailed("Reviewer name required")
    field = session.get(ExtractedFieldModel, field_id)
    if field is None:
        raise NotFound("Field not found")
    case = editable(field.case_id, session)
    if field.superseded or field.validation_status != "extracted_unverified" or field.route == "VALIDATION":
        raise Conflict("Only current unverified extracted fields can be confirmed")
    value = field.value_numeric if field.value_numeric is not None else field.value_text
    if value is None or not field.document_id or not field.page_no or not (field.excerpt or "").strip():
        raise ValidationFailed("A value and cited source page are required")
    if field.document_id in removed_document_ids(session, field.case_id):
        raise Conflict("The source document has been removed")
    entries = [e for e in load_evidence(session, field.case_id) if
               (e.field_key, e.period, e.basis) == (field.field_key, field.period_label, field.basis)]
    if not any(e.field_id == field.id for e in entries):
        raise Conflict("This extraction is no longer current")
    if any(e.status == "conflict" or (e.value is not None and (e.value != value or e.unit != field.unit))
           for e in entries):
        raise Conflict("Resolve conflicting source values before confirming this field")
    if signature(field) in current_confirmations(session, case.id):
        raise Conflict("This field has already been confirmed")
    case.current_version += 1
    session.add(CaseVersionModel(case_id=case.id, version_no=case.current_version,
                                 reason=reason, created_by=reviewer.strip()))
    copy = ExtractedFieldModel(case_id=case.id, field_key=field.field_key,
        value_numeric=field.value_numeric, value_text=field.value_text, unit=field.unit,
        period_label=field.period_label, basis=field.basis, document_id=field.document_id,
        page_no=field.page_no, excerpt=field.excerpt, route="VALIDATION",
        confidence=field.confidence, validation_status="verified", run_id="review-" + str(uuid4()))
    session.add(copy)
    session.flush()
    AuditRepository(session).append(case_id=case.id, actor=reviewer.strip(), action="FIELD_VERIFIED",
        entity="field", entity_id=field.id, before={"status": field.validation_status, "value": str(value)},
        after={"status": "verified", "verified_field_id": copy.id, "value": str(value), "unit": field.unit,
               "source_file": field.document_id, "page": field.page_no}, reason=reason, version=case.current_version)
    from app.modules.review.pipeline import recalculate
    deltas = recalculate(case.id, field.field_key, session=session)
    from app.modules.exception_report.service import auto_close_if_cleared
    auto_close_if_cleared(case.id, session=session)
    return copy, deltas


def undo_verification(field_id, reviewer, *, session):
    from app.modules.review.service import editable
    from app.modules.review.pipeline import recalculate
    from app.modules.exception_report.service import auto_close_if_cleared
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValidationFailed("Reviewer name required")
    field = session.get(ExtractedFieldModel, field_id)
    if field is None:
        raise NotFound("Field not found")
    case = editable(field.case_id, session)
    if field.route != "VALIDATION" or not field.run_id.startswith("review-") or field.superseded:
        raise Conflict("Only a current reviewer verification can be undone")
    if field.id not in {r.id for r in current_confirmations(session, case.id).values()}:
        raise Conflict("This verification is no longer current")
    field.superseded = True
    case.current_version += 1
    reason = "Reviewer undid field verification."
    session.add(CaseVersionModel(case_id=case.id, version_no=case.current_version,
                                 reason=reason, created_by=reviewer.strip()))
    AuditRepository(session).append(case_id=case.id, actor=reviewer.strip(), action="FIELD_VERIFICATION_UNDONE",
        entity="field", entity_id=field.id, before={"status": "verified"},
        after={"status": "extracted_unverified", "source_file": field.document_id, "page": field.page_no},
        reason=reason, version=case.current_version)
    # Restore low-confidence warnings that were closed by this confirmation.
    from app.db.models.exception import ExceptionModel
    from app.modules.validation.repository import load_evidence
    evidence = [e for e in load_evidence(session, case.id)
                if (e.field_key, e.period) == (field.field_key, field.period_label) and e.value is not None]
    if any(e.status == "extracted_unverified" and e.confidence < Decimal("0.90") for e in evidence):
        warnings = session.scalars(select(ExceptionModel).where(
            ExceptionModel.case_id == case.id, ExceptionModel.field_key == field.field_key,
            ExceptionModel.period_label == field.period_label, ExceptionModel.type == "LOW_CONFIDENCE",
            ExceptionModel.status == "AUTO_CLOSED"))
        for warning in warnings:
            warning.status = "OPEN"
            AuditRepository(session).append(case_id=case.id, actor=reviewer.strip(),
                action="EXCEPTION_REOPENED", entity="exception", entity_id=warning.id,
                after={"status": "OPEN"}, reason=reason, version=case.current_version)
    deltas = recalculate(case.id, field.field_key, session=session)
    auto_close_if_cleared(case.id, session=session)
    return case, deltas
