"""Queue draft regeneration and publish progress through pipeline runs."""
import logging
from time import perf_counter
from uuid import uuid4

from sqlalchemy import select
from app.core.clock import utc_now
from app.core.exceptions import Conflict, NotFound, ValidationFailed
from app.database import SessionLocal
from app.db.models.case import CaseModel, PipelineRunModel
from app.db.models.review import CaseVersionModel
from app.db.repositories.audit_repo import AuditRepository

logger = logging.getLogger(__name__)


def queue_regeneration(case_id, reason, reviewer, *, session):
    if not reason.strip() or not reviewer.strip():
        raise ValidationFailed("Reviewer and regeneration reason required")
    case = session.scalar(select(CaseModel).where(CaseModel.id == case_id).with_for_update())
    if not case:
        raise NotFound("Case not found")
    active = session.scalars(select(PipelineRunModel).where(
        PipelineRunModel.case_id == case_id, PipelineRunModel.status.in_(("PENDING", "RUNNING")))).first()
    if active:
        raise Conflict("A pipeline run is already active")
    old = case.current_version
    case.current_version = old + 1
    case.approval_status = "DRAFT"
    session.add(CaseVersionModel(case_id=case_id, version_no=old + 1, reason=reason, created_by=reviewer))
    run = PipelineRunModel(case_id=case_id, from_stage="GENERATE", status="PENDING",
        stage_statuses={"GENERATE": {"status": "PENDING"}, "REVIEW": {"status": "PENDING"}})
    session.add(run)
    session.flush()
    AuditRepository(session).append(case_id=case_id, actor=reviewer, action="REGENERATION_QUEUED",
        entity="case", entity_id=case_id, before={"version": old},
        after={"version": old + 1, "run_id": run.id}, reason=reason, version=old + 1)
    return run


def regenerate_background(run_id, version, reviewer, reason):
    started = perf_counter()
    try:
        with SessionLocal() as session:
            run = session.get(PipelineRunModel, run_id)
            if not run or run.status != "PENDING":
                return
            run.status = "RUNNING"
            run.stage_statuses = {"GENERATE": {"status": "RUNNING"}, "REVIEW": {"status": "PENDING"}}
            case_id = run.case_id
            session.commit()
        with SessionLocal() as session:
            from app.modules.review.pipeline import generate_case
            outputs, diff = generate_case(case_id, version, session=session)
            AuditRepository(session).append(case_id=case_id, actor=reviewer, action="CASE_REGENERATED",
                entity="case", entity_id=case_id, after={"version": version, "outputs": outputs, "diff": diff},
                reason=reason, version=version)
            run = session.get(PipelineRunModel, run_id)
            run.status = "DONE_WITH_EXCEPTIONS" if diff else "DONE"
            run.completed_at = utc_now()
            run.stage_statuses = {"GENERATE": {"status": run.status, "elapsed_seconds": round(perf_counter()-started, 2)},
                                  "REVIEW": {"status": "PENDING"}}
            session.commit()
    except Exception as exc:
        error_id = str(uuid4())
        logger.exception("Regeneration failed run=%s error_id=%s", run_id, error_id)
        with SessionLocal() as session:
            run = session.get(PipelineRunModel, run_id)
            if run:
                run.status = "FAILED"
                run.error_id = error_id
                run.completed_at = utc_now()
                run.stage_statuses = {"GENERATE": {"status": "FAILED", "error_id": error_id,
                    "error_type": type(exc).__name__}, "REVIEW": {"status": "PENDING"}}
                session.commit()
