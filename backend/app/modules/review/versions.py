"""Version lifecycle and appraisal snapshots."""
from sqlalchemy import select
from app.core.exceptions import Conflict, ValidationFailed, NotFound
from app.db.models.case import CaseModel
from app.db.models.review import CaseVersionModel, AppraisalSnapshotModel
from app.db.models.document import DocumentModel
from app.db.models.field import ExtractedFieldModel
from app.db.models.output import GeneratedOutputModel
from app.db.models.exception import ExceptionModel
from app.db.repositories.audit_repo import AuditRepository


def approve_case(case_id, reviewer, version, *, session, formula_version, policy_hash,
                 template_version, model_versions, acknowledgements=None):
    case = session.get(CaseModel, case_id)
    if not case:
        raise NotFound("Case not found")
    if case.current_version != version or case.approval_status == "APPROVED":
        raise Conflict("Version unavailable for approval")
    acknowledgements = acknowledgements or {}
    blockers = [e.id for e in session.scalars(select(ExceptionModel).where(
        ExceptionModel.case_id == case_id, ExceptionModel.status == "OPEN"))
        if ((e.type == "MISSING_FIELD" and (e.severity == "CRITICAL" or e.materiality == "CRITICAL"))
            or (e.type == "CONFLICT" and (e.severity == "HIGH" or e.materiality == "HIGH")))
        and not str(acknowledgements.get(e.id, "")).strip()]
    if blockers:
        raise Conflict("Approval requires individual acknowledgements", {"exceptions": blockers})
    if not all([formula_version, policy_hash, template_version, model_versions]):
        raise ValidationFailed("Snapshot version metadata required")
    from app.modules.workflow.document_lifecycle import active_documents
    docs = {d.id: d.sha256 for d in active_documents(session, case_id, session.scalars(
        select(DocumentModel).where(DocumentModel.case_id == case_id)))}
    fields = {f.id: {"run_id": f.run_id, "status": f.validation_status} for f in session.scalars(
        select(ExtractedFieldModel).where(ExtractedFieldModel.case_id == case_id))}
    outputs = {o.id: o.sha256 for o in session.scalars(select(GeneratedOutputModel).where(
        GeneratedOutputModel.case_id == case_id, GeneratedOutputModel.version_no == version))}
    snap = AppraisalSnapshotModel(case_id=case_id, version_no=version, source_file_hashes_json=docs,
        field_versions_json=fields, formula_catalogue_version=formula_version, policy_content_hash=policy_hash,
        template_version=template_version, model_versions_json=model_versions, output_hashes_json=outputs,
        approved_by=reviewer)
    session.add(snap)
    case.approval_status = "APPROVED"
    v = session.scalars(select(CaseVersionModel).where(CaseVersionModel.case_id == case_id,
        CaseVersionModel.version_no == version)).first()
    if v:
        v.locked = True
    session.flush()
    AuditRepository(session).append(case_id=case_id, actor=reviewer, action="CASE_APPROVED",
        entity="snapshot", entity_id=snap.id, after={"version": version, "acknowledgements": acknowledgements}, version=version)
    return snap


def regenerate_outputs(case_id, reason, *, session, reviewer, run_pipeline=None):
    if not isinstance(reason, str) or not reason.strip():
        raise ValidationFailed("Regeneration reason required")
    case = session.get(CaseModel, case_id)
    if not case:
        raise NotFound("Case not found")
    old = case.current_version
    case.current_version = old + 1
    case.approval_status = "DRAFT"
    session.add(CaseVersionModel(case_id=case_id, version_no=old + 1, reason=reason, created_by=reviewer))
    session.flush()
    if run_pipeline is None:
        from app.modules.review.pipeline import generate_case
        outputs, diff = generate_case(case_id, old + 1, session=session)
    else:
        outputs, diff = run_pipeline(case_id, old + 1)
    AuditRepository(session).append(case_id=case_id, actor=reviewer, action="CASE_REGENERATED",
        entity="case", entity_id=case_id, before={"version": old},
        after={"version": old + 1, "outputs": outputs, "diff": diff}, reason=reason, version=old + 1)
    return old + 1, outputs, diff
