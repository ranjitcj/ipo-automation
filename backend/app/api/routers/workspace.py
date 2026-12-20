"""Thin routes for case documents, evidence, results and review."""
from datetime import datetime
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile, Response
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app.api.schemas import CaseOut
from app.api.schemas.workspace import (DocumentOut, UploadOut, FieldOut, EvidenceOut, MetricOut,
    PolicyOut, ExceptionOut, FlagOut, AnchorOut, ReconOut, Correction, FieldVerification, VerificationUndo, Resolution, CommentIn,
    InputsIn, InputsResult, ApprovalIn, AcknowledgementsIn, RegenerateIn, OutputOut, VersionOut, InputOut, SnapshotOut, DocumentDetailsCorrection, DocumentLifecycleIn)
from app.modules.workflow import workspace as ws
from app.db.models.document import DocumentModel
from app.db.models.metric import CalculatedMetricModel
from app.db.models.policy import ComplianceTestModel
from app.db.models.reference import ReferenceReconciliationModel
from app.db.models.override import CaseInputModel
from app.db.models.output import GeneratedOutputModel
from app.db.models.review import CaseVersionModel
from app.db.models.exception import ExceptionModel

router = APIRouter(tags=["case workspace"])

@router.get("/narrative/config")
def narrative_config():
    from app.modules.generation.note.ai_sections import ai_configuration
    return ai_configuration()

@router.get("/cases", response_model=list[CaseOut])
def list_cases(db: Session = Depends(get_db)):
    return ws.list_cases(session=db)

@router.get("/cases/{case_id}/documents", response_model=list[DocumentOut])
def documents(case_id: str, include_removed: bool = False, db: Session = Depends(get_db)):
    from app.modules.workflow.document_lifecycle import removed_document_ids, document_view
    removed = removed_document_ids(db, case_id)
    return [document_view(d, db, d.id in removed) for d in
            ws.list_records(case_id, DocumentModel, session=db, order=(DocumentModel.ingested_at,))
            if include_removed or d.id not in removed]

@router.post("/documents/{document_id}/remove", response_model=DocumentOut)
def remove_document(document_id: str, body: DocumentLifecycleIn, db: Session = Depends(get_db)):
    from app.modules.workflow.document_lifecycle import set_document_removed
    return set_document_removed(document_id, body, session=db, removed=True)

@router.post("/documents/{document_id}/restore", response_model=DocumentOut)
def restore_document(document_id: str, body: DocumentLifecycleIn, db: Session = Depends(get_db)):
    from app.modules.workflow.document_lifecycle import set_document_removed
    return set_document_removed(document_id, body, session=db, removed=False)

@router.patch("/documents/{document_id}/details", response_model=DocumentOut)
def correct_document_details(document_id: str, body: DocumentDetailsCorrection, db: Session = Depends(get_db)):
    from app.modules.workflow.document_details import correct_document_details as correct
    return correct(document_id, body, session=db)

@router.post("/cases/{case_id}/documents", response_model=UploadOut, status_code=201)
def upload(case_id: str, response: Response, file: UploadFile = File(...), metadata: str = Form(...),
           actor: str = Form(...), db: Session = Depends(get_db)):
    result = ws.upload_document(case_id, file, metadata, actor, session=db)
    if result.duplicate:
        response.status_code = 200
    return {"document": result.document, "duplicate": result.duplicate}

@router.post("/cases/{case_id}/snapshots", response_model=UploadOut, status_code=201)
def snapshot(case_id: str, response: Response, file: UploadFile = File(...), metadata: str = Form(...),
             actor: str = Form(...), source_label: str = Form(...), retrieved_at: datetime = Form(...),
             source_url: str | None = Form(None), db: Session = Depends(get_db)):
    result = ws.upload_document(case_id, file, metadata, actor, session=db, snapshot=True,
        retrieved_at=retrieved_at, source_label=source_label, source_url=source_url)
    if result.duplicate:
        response.status_code = 200
    return {"document": result.document, "duplicate": result.duplicate}

@router.get("/cases/{case_id}/fields", response_model=list[FieldOut])
def fields(case_id: str, category: str | None = None, status: str | None = None,
           critical: bool | None = None, db: Session = Depends(get_db)):
    return ws.fields(case_id, session=db, category=category, status=status, critical=critical)

@router.get("/fields/{field_id}/evidence", response_model=EvidenceOut)
def evidence(field_id: str, db: Session = Depends(get_db)):
    return ws.evidence(field_id, session=db)

@router.get("/fields/{field_id}/page-image")
def page_image(field_id: str, db: Session = Depends(get_db)):
    return FileResponse(ws.page_image(field_id, session=db), media_type="image/png")

@router.get("/cases/{case_id}/metrics", response_model=list[MetricOut])
def metrics(case_id: str, db: Session = Depends(get_db)):
    return ws.list_records(case_id, CalculatedMetricModel, session=db,
                           order=(CalculatedMetricModel.version, CalculatedMetricModel.computed_at))

@router.get("/cases/{case_id}/policy-tests", response_model=list[PolicyOut])
def policy_tests(case_id: str, db: Session = Depends(get_db)):
    return ws.list_records(case_id, ComplianceTestModel, session=db,
                           order=(ComplianceTestModel.version, ComplianceTestModel.rule_id))

@router.get("/cases/{case_id}/exceptions", response_model=list[ExceptionOut])
def exceptions(case_id: str, severity: str | None = None, kind: str | None = None,
               db: Session = Depends(get_db)):
    return ws.exception_list(case_id, session=db, severity=severity, kind=kind)

@router.get("/cases/{case_id}/red-flags", response_model=list[FlagOut])
def red_flags(case_id: str, db: Session = Depends(get_db)):
    from app.modules.exception_report.red_flags import evaluate_red_flags
    ws.require_case(case_id, db)
    return evaluate_red_flags(case_id, session=db)

@router.get("/cases/{case_id}/anchor", response_model=AnchorOut)
def anchor(case_id: str, db: Session = Depends(get_db)):
    from app.modules.exception_report.anchor_panel import compute_anchor_panel
    ws.require_case(case_id, db)
    return compute_anchor_panel(case_id, session=db)

@router.get("/cases/{case_id}/reconciliation", response_model=list[ReconOut])
def reconciliation(case_id: str, db: Session = Depends(get_db)):
    return ws.list_records(case_id, ReferenceReconciliationModel, session=db,
                           order=(ReferenceReconciliationModel.created_at,))

@router.get("/cases/{case_id}/reference-defects", response_model=list[ExceptionOut])
def reference_defects(case_id: str, db: Session = Depends(get_db)):
    return ws.exception_list(case_id, session=db, kind="SOURCE_QUALITY")

@router.post("/fields/{field_id}/verify")
def verify(field_id: str, body: FieldVerification, db: Session = Depends(get_db)):
    from app.modules.review.field_verification import verify_field
    field, deltas = verify_field(field_id, body.reviewer, body.reason, session=db)
    case = ws.require_case(field.case_id, db)
    return {"field_id": field.id, "status": field.validation_status, "version": case.current_version,
            "deltas": deltas}


@router.post("/fields/{field_id}/undo-verification")
def undo_field_verification(field_id: str, body: VerificationUndo, db: Session = Depends(get_db)):
    from app.modules.review.field_verification import undo_verification
    case, deltas = undo_verification(field_id, body.reviewer, session=db)
    return {"status": "extracted_unverified", "version": case.current_version, "deltas": deltas}


@router.post("/fields/{field_id}/correct")
def correct(field_id: str, body: Correction, db: Session = Depends(get_db)):
    from app.modules.review.service import submit_correction
    from app.db.models.field import ExtractedFieldModel
    override, deltas = submit_correction(field_id, body.new_value, body.unit, body.reason,
                                          body.reviewer, session=db)
    field = db.get(ExtractedFieldModel, field_id)
    case = ws.require_case(field.case_id, db)
    return {"override_id": override.id, "version": case.current_version, "deltas": deltas}

@router.post("/exceptions/{exception_id}/resolve")
def resolve(exception_id: str, body: Resolution, db: Session = Depends(get_db)):
    from app.modules.review.service import resolve_conflict
    from app.db.models.exception import ExceptionModel
    row = resolve_conflict(exception_id, body.selected_value, body.selected_source, body.reason,
                           body.reviewer, session=db, manual=body.manual)
    exc = db.get(ExceptionModel, exception_id)
    return {"resolution_id": row.id, "version": ws.require_case(exc.case_id, db).current_version}

@router.post("/comments", status_code=201)
def comment(body: CommentIn, db: Session = Depends(get_db)):
    from app.modules.review.service import add_comment
    row = add_comment(body.entity, body.entity_id, body.text, body.reviewer, case_id=body.case_id, session=db)
    return {"id": row.id}

@router.put("/cases/{case_id}/inputs", response_model=InputsResult)
def set_inputs(case_id: str, body: InputsIn, db: Session = Depends(get_db)):
    return ws.update_inputs(case_id, body.inputs, body.reviewer, session=db)

@router.get("/cases/{case_id}/inputs", response_model=list[InputOut])
def inputs(case_id: str, db: Session = Depends(get_db)):
    return ws.list_records(case_id, CaseInputModel, session=db,
                           order=(CaseInputModel.version, CaseInputModel.created_at))

@router.post("/cases/{case_id}/approve", response_model=SnapshotOut)
def approve(case_id: str, body: ApprovalIn, db: Session = Depends(get_db)):
    from app.modules.review.versions import approve_case
    return approve_case(case_id, body.reviewer, body.version, session=db,
        formula_version=body.formula_version, policy_hash=body.policy_hash,
        template_version=body.template_version, model_versions=body.model_versions,
        acknowledgements=body.acknowledgements)

@router.post("/cases/{case_id}/outputs/queue", status_code=202)
def queue_outputs(case_id: str, body: RegenerateIn, background: BackgroundTasks, db: Session = Depends(get_db)):
    from app.modules.workflow.async_generation import queue_regeneration, regenerate_background
    run = queue_regeneration(case_id, body.reason, body.reviewer, session=db)
    result = {"id": run.id, "case_id": case_id, "status": run.status, "stage_statuses": run.stage_statuses}
    version = ws.require_case(case_id, db).current_version
    db.commit()
    background.add_task(regenerate_background, result["id"], version, body.reviewer, body.reason)
    return result

@router.post("/cases/{case_id}/outputs/generate")
def generate(case_id: str, body: RegenerateIn, db: Session = Depends(get_db)):
    from app.modules.review.versions import regenerate_outputs
    version, outputs, diff = regenerate_outputs(case_id, body.reason, session=db, reviewer=body.reviewer)
    return {"version": version, "outputs": outputs, "diff": diff}

@router.get("/cases/{case_id}/outputs", response_model=list[OutputOut])
def outputs(case_id: str, db: Session = Depends(get_db)):
    return ws.list_records(case_id, GeneratedOutputModel, session=db,
                           order=(GeneratedOutputModel.version_no, GeneratedOutputModel.created_at))

@router.get("/outputs/{output_id}/download")
def download(output_id: str, db: Session = Depends(get_db)):
    from pathlib import Path
    row = ws.get_output(output_id, session=db)
    return FileResponse(row.file_path, filename=Path(row.file_path).name)

@router.get("/cases/{case_id}/versions", response_model=list[VersionOut])
def versions(case_id: str, db: Session = Depends(get_db)):
    return ws.list_records(case_id, CaseVersionModel, session=db, order=(CaseVersionModel.version_no,))

@router.put("/cases/{case_id}/acknowledgements")
def save_acknowledgements(case_id: str, body: AcknowledgementsIn, db: Session = Depends(get_db)):
    from app.modules.review.acknowledgements import save_notes
    return save_notes(case_id, body.version, body.reviewer, body.acknowledgements, session=db)

@router.get("/cases/{case_id}/review-context")
def review_context(case_id: str, db: Session = Depends(get_db)):
    from app.modules.review.pipeline import CATALOGUE
    from app.modules.calculation.catalogue import load_formula_catalogue
    from app.modules.policy.rule_engine import _DEFAULT_POLICY_PATH
    from app.modules.policy.loader import load_policy
    from app.modules.workflow.policy_confirmation import current_policy_hash
    from app.modules.generation.note.template import load_template
    case = ws.require_case(case_id, db)
    from app.modules.review.acknowledgements import saved_notes
    exceptions = ws.exception_list(case_id, session=db)
    blockers = [e.id for e in exceptions if e.status == "OPEN" and (
        (e.type == "MISSING_FIELD" and (e.severity == "CRITICAL" or e.materiality == "CRITICAL"))
        or (e.type == "CONFLICT" and (e.severity == "HIGH" or e.materiality == "HIGH")))]
    by_id = {e.id: e for e in exceptions}
    items = [{"id": key, "type": by_id[key].type, "field_key": by_id[key].field_key,
              "period": by_id[key].period_label, "message": by_id[key].message,
              "severity": by_id[key].severity or by_id[key].materiality} for key in blockers]
    return {"policy_status": load_policy(_DEFAULT_POLICY_PATH, allow_draft=True).status,
            "formula_version": load_formula_catalogue(CATALOGUE).version,
            "policy_hash": current_policy_hash(),
            "template_version": load_template().version,
            "model_versions": {"narrative": "deterministic_v1"},
            "acknowledgement_ids": blockers, "acknowledgement_items": items,
            "saved_acknowledgements": {k: v for k, v in saved_notes(case_id, case.current_version, session=db).items()
                                       if k in blockers}}

@router.get("/cases/{case_id}/review-history")
def review_history(case_id: str, db: Session = Depends(get_db)):
    from app.db.repositories.audit_repo import AuditRepository
    ws.require_case(case_id, db)
    return [{"sequence": e.seq, "actor": e.actor, "action": e.action, "entity": e.entity,
             "before": e.before, "after": e.after, "reason": e.reason, "version": e.version,
             "created_at": e.created_at} for e in AuditRepository(db).list_by_case(case_id)]
