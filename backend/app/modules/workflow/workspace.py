"""Application services for the case workspace."""
import json
import re
from pathlib import Path
from sqlalchemy import select
from app.core.exceptions import NotFound, ValidationFailed
from app.db.repositories.case_repo import CaseRepository
from app.db.models.document import DocumentModel
from app.db.models.field import ExtractedFieldModel, FieldCandidateModel
from app.db.models.metric import CalculatedMetricModel
from app.db.models.policy import ComplianceTestModel
from app.db.models.exception import ExceptionModel
from app.db.models.reference import ReferenceReconciliationModel
from app.db.models.override import CaseInputModel
from app.db.models.output import GeneratedOutputModel
from app.db.models.review import CaseVersionModel

def list_cases(*, session):
    from app.modules.workflow.cases import case_status
    # Historical PostgreSQL tests used this explicit identifier format.
    # Keep their records intact while excluding them from the workspace library.
    legacy_test_id = re.compile(r"^\d+_\d+_T\d+-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
    return [case_status(c.id, session=session) for c in CaseRepository(session).list_cases()
            if not legacy_test_id.fullmatch(c.id)]

def require_case(case_id, session):
    return CaseRepository(session).get(case_id)

def list_records(case_id, model, *, session, filters=(), order=()):
    require_case(case_id, session)
    stmt = select(model).where(model.case_id == case_id, *filters)
    if order:
        stmt = stmt.order_by(*order)
    return list(session.scalars(stmt))

def fields(case_id, *, session, category=None, status=None, critical=None):
    from app.modules.calculation.field_catalogue import load_field_catalogue
    from app.modules.review.pipeline import FIELDS
    filters = [ExtractedFieldModel.superseded.is_(False)]
    if status:
        filters.append(ExtractedFieldModel.validation_status == status)
    rows = list_records(case_id, ExtractedFieldModel, session=session, filters=filters,
                        order=(ExtractedFieldModel.field_key, ExtractedFieldModel.period_label))
    from app.modules.workflow.document_lifecycle import removed_document_ids
    removed = removed_document_ids(session, case_id)
    rows = [r for r in rows if r.document_id not in removed]
    from app.modules.review.field_verification import current_confirmations, signature
    confirmed = current_confirmations(session, case_id)
    # Present the confirmed copy in place of its unchanged extraction.
    rows = [r for r in rows if not (r.route != "VALIDATION" and signature(r) in confirmed)
            and not (r.route == "VALIDATION" and r.run_id.startswith("review-")
                     and signature(r) not in confirmed)]
    if category is not None or critical is not None:
        catalogue = load_field_catalogue(FIELDS)
        def include(row):
            spec = catalogue.fields.get(row.field_key)
            return spec is not None and (category is None or spec.category == category) and (
                critical is None or (spec.criticality == "CRITICAL") == critical)
        rows = [r for r in rows if include(r)]
    return rows

def evidence(field_id, *, session):
    row = session.get(ExtractedFieldModel, field_id)
    if not row:
        raise NotFound("Field not found")
    candidate = session.scalars(select(FieldCandidateModel).where(FieldCandidateModel.field_id == field_id,
        FieldCandidateModel.document_id == row.document_id, FieldCandidateModel.page_no == row.page_no)).first()
    doc = session.get(DocumentModel, row.document_id) if row.document_id else None
    image_url = f"/api/v1/fields/{field_id}/page-image" if doc and row.page_no and doc.document_kind in {"pdf_text", "pdf_scanned"} else None
    return {"field": row, "excerpt": row.excerpt, "bbox": candidate.bbox if candidate else None,
            "image_url": image_url}

def page_image(field_id, *, session):
    from app.modules.parsing.ocr import render_page_image
    row = session.get(ExtractedFieldModel, field_id)
    if not row or not row.document_id or not row.page_no:
        raise NotFound("Cited page not found")
    doc = session.get(DocumentModel, row.document_id)
    if not doc or doc.document_kind not in {"pdf_text", "pdf_scanned"}:
        raise NotFound("PDF page not found")
    return render_page_image(doc, row.page_no, 120)

def upload_document(case_id, upload, metadata, actor, *, session, snapshot=False,
                    retrieved_at=None, source_label=None, source_url=None):
    require_case(case_id, session)
    try:
        meta = json.loads(metadata)
    except (ValueError, TypeError):
        raise ValidationFailed("Metadata must be a JSON object") from None
    if not isinstance(meta, dict):
        raise ValidationFailed("Metadata must be a JSON object")
    if snapshot:
        from app.modules.ingestion.snapshots import register_snapshot
        return register_snapshot(session, case_id, upload, source_label, retrieved_at, actor,
                                 source_url_text=source_url, metadata=meta)
    from app.modules.ingestion.service import register_document
    return register_document(session, case_id, upload, meta, actor)

def get_output(output_id, *, session):
    row = session.get(GeneratedOutputModel, output_id)
    if not row or not Path(row.file_path).is_file():
        raise NotFound("Output file not found")
    return row

def exception_list(case_id, *, session, severity=None, kind=None):
    filters = []
    if severity:
        filters.append(ExceptionModel.severity == severity)
    if kind:
        filters.append(ExceptionModel.type == kind)
    rows = list_records(case_id, ExceptionModel, session=session, filters=filters)
    rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    return sorted(rows, key=lambda r: (rank.get(r.severity or r.materiality, 4), r.type, r.id))

def update_inputs(case_id, inputs, reviewer, *, session):
    from app.modules.review.service import set_case_inputs
    from app.modules.review.pipeline import recalculate
    from app.modules.workflow.stages import policy_stage
    from app.modules.workflow.regulatory import regulatory_check
    old = list_records(case_id, CalculatedMetricModel, session=session,
                       order=(CalculatedMetricModel.version, CalculatedMetricModel.computed_at))
    statuses = {(m.formula_id, m.period_label): m.status for m in old}
    rows = set_case_inputs(case_id, inputs, reviewer, session=session)
    if not rows:
        return {"inputs": [], "unblocked": []}
    _, metrics = recalculate(case_id, "reviewer_inputs", session=session, include_metrics=True)
    policy_stage(case_id, session=session)
    regulatory_check(case_id, session=session)
    unblocked = sorted({m.formula_id for m in metrics if m.status != "BLOCKED"
                        and statuses.get((m.formula_id, m.period.label)) == "BLOCKED"})
    return {"inputs": rows, "unblocked": unblocked}
