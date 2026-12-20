"""Read current evidence per field and document without mixing historical runs."""
import re
from decimal import Decimal

from sqlalchemy import select

from app.core.numeric import parse_indian_number

from app.db.models.document import DocumentModel
from app.db.models.field import ExtractedFieldModel, FieldCandidateModel
from app.modules.validation.models import Evidence


def _precision(value, excerpt):
    if not isinstance(value, Decimal):
        return None
    for token in re.findall(r"(?<![\w.])[(-]?\d[\d,]*(?:\.\d+)?\)?", excerpt or ""):
        try:
            parsed = parse_indian_number(token)
            if parsed == value:
                return max(0, -parsed.as_tuple().exponent)
        except ValueError:
            continue
    return max(0, -value.normalize().as_tuple().exponent)


def load_evidence(session, case_id):
    rows = list(session.scalars(select(ExtractedFieldModel).where(
        ExtractedFieldModel.case_id == case_id,
        ExtractedFieldModel.route != "VALIDATION",
        ExtractedFieldModel.superseded.is_(False),
    ).order_by(ExtractedFieldModel.created_at, ExtractedFieldModel.id)))
    if not rows:
        return []
    from app.modules.workflow.document_lifecycle import active_documents
    docs = active_documents(session, case_id, session.scalars(
        select(DocumentModel).where(DocumentModel.case_id == case_id)))
    doc_types = {d.id: d.doc_type for d in docs}
    latest_docs = {}
    for d in docs:
        uid = d.document_uid
        if uid not in latest_docs or d.version_no > latest_docs[uid].version_no:
            latest_docs[uid] = d
    active_ids = {d.id for d in latest_docs.values() if not d.reference_only}
    latest_runs = {}
    for row in rows:
        key = (row.field_key, row.period_label, row.basis, row.document_id)
        latest_runs[key] = row.run_id
    rows = [r for r in rows if latest_runs[(r.field_key, r.period_label, r.basis, r.document_id)] == r.run_id
            and (r.document_id is None or r.document_id in active_ids)]
    candidates = list(session.scalars(select(FieldCandidateModel).where(
        FieldCandidateModel.case_id == case_id)))
    from app.modules.review.field_verification import current_confirmations, signature
    confirmations = current_confirmations(session, case_id)
    result = []
    for row in rows:
        def evidence(value, unit, doc, page, excerpt, confidence):
            return Evidence(row.field_key, row.period_label, row.basis, value, unit,
                            doc_types.get(doc, "UNKNOWN"), doc, page, row.id, excerpt,
                            confidence, "verified" if signature(row) in confirmations else row.validation_status,
                            _precision(value, excerpt))
        if row.value_numeric is not None or row.value_text is not None:
            result.append(evidence(row.value_numeric if row.value_numeric is not None else row.value_text,
                                   row.unit, row.document_id, row.page_no, row.excerpt, row.confidence))
        if row.validation_status == "conflict":
            for c in candidates:
                if c.field_id == row.id and c.run_id == row.run_id:
                    result.append(evidence(c.value_numeric if c.value_numeric is not None else c.value_text,
                                           c.unit, c.document_id, c.page_no, c.excerpt, c.confidence))
    return result
