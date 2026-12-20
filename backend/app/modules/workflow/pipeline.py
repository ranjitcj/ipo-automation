"""Resumable case processing with persisted stage outcomes."""
from uuid import uuid4
from time import perf_counter
from app.core.logging import get_logger
from app.core.clock import utc_now
from app.core.exceptions import Conflict, NotFound, ValidationFailed
from app.db.models.case import CaseModel, PipelineRunModel
from sqlalchemy import select
from .stages import RUNNERS

logger = get_logger(__name__)

STAGES = ("INGEST","PARSE","EXTRACT","VALIDATE","CALCULATE","POLICY","REG_CHECK","GENERATE","REVIEW")
DEPENDENCIES = {"INGEST":(), "PARSE":("INGEST",), "EXTRACT":("PARSE",),
    "VALIDATE":("EXTRACT",), "CALCULATE":("VALIDATE",), "POLICY":(), "REG_CHECK":(), "GENERATE":(), "REVIEW":()}


def create_run(case_id, from_stage=None, *, session):
    case = session.scalar(select(CaseModel).where(CaseModel.id == case_id).with_for_update())
    if not case:
        raise NotFound("Case not found")
    if from_stage and from_stage not in STAGES:
        raise ValidationFailed("Unknown stage")
    active = session.scalars(select(PipelineRunModel).where(PipelineRunModel.case_id == case_id,
                             PipelineRunModel.status.in_(("PENDING","RUNNING")))).first()
    if active:
        raise Conflict("A pipeline run is already active")
    # A completed output set is immutable. Reprocessing starts a new appraisal version.
    from app.db.models.output import GeneratedOutputModel
    from app.db.models.review import CaseVersionModel
    from app.db.repositories.audit_repo import AuditRepository
    existing = session.scalars(select(GeneratedOutputModel.id).where(
        GeneratedOutputModel.case_id == case_id,
        GeneratedOutputModel.version_no == case.current_version).limit(1)).first()
    if existing or case.approval_status == "APPROVED":
        old = case.current_version
        case.current_version = old + 1
        case.approval_status = "DRAFT"
        session.add(CaseVersionModel(case_id=case_id, version_no=old + 1,
            reason="New processing run", created_by="system"))
        session.flush()
        AuditRepository(session).append(case_id=case_id, actor="system", action="CASE_VERSION_CREATED",
            entity="case", entity_id=case_id, before={"version": old},
            after={"version": old + 1}, reason="New processing run", version=old + 1)
    run = PipelineRunModel(case_id=case_id, from_stage=from_stage, status="PENDING",
                           stage_statuses={s:{"status":"PENDING"} for s in STAGES})
    session.add(run)
    session.flush()
    return run


def execute_run(run_id, *, session, runners=None, commit=False):
    run = session.get(PipelineRunModel, run_id)
    if not run:
        raise NotFound("Run not found")
    runners = runners or RUNNERS
    start = STAGES.index(run.from_stage) if run.from_stage else 0
    states = dict(run.stage_statuses)
    run.status = "RUNNING"
    def persist():
        run.stage_statuses = dict(states)
        session.flush()
        if commit:
            session.commit()
    persist()
    failed = set()
    for stage in STAGES[start:]:
        if stage == "REVIEW":
            states[stage] = {"status":"PENDING","messages":["Human review required"]}
            continue
        if any(d in failed for d in DEPENDENCIES[stage]):
            states[stage] = {"status":"BLOCKED","messages":["Dependency failed"]}
            failed.add(stage)
            persist()
            continue
        started = perf_counter()
        started_at = utc_now().isoformat()
        states[stage] = {"status":"RUNNING", "started_at":started_at}
        persist()
        logger.info("Case %s run %s stage %s started", run.case_id, run.id, stage)
        try:
            with session.begin_nested():
                result = runners[stage](run.case_id, session=session)
                states[stage] = {"status":result.status,"counts":result.counts,"messages":result.messages,
                                 "started_at":started_at, "elapsed_seconds":round(perf_counter()-started, 2)}
                if result.status == "BLOCKED":
                    failed.add(stage)
        except Exception as exc:
            error_id = str(uuid4())
            states[stage] = {"status":"FAILED","error_id":error_id,"error_type":type(exc).__name__,
                             "started_at":started_at, "elapsed_seconds":round(perf_counter()-started, 2)}
            logger.warning("Case %s run %s stage %s failed type=%s error_id=%s",
                           run.case_id, run.id, stage, type(exc).__name__, error_id)
            run.error_id = error_id
            failed.add(stage)
        persist()
        logger.info("Case %s run %s stage %s finished status=%s elapsed_seconds=%s",
                    run.case_id, run.id, stage, states[stage]["status"], states[stage]["elapsed_seconds"])
    statuses = [v["status"] for k,v in states.items() if k != "REVIEW"]
    run.status = "FAILED" if "FAILED" in statuses else "BLOCKED" if "BLOCKED" in statuses else (
        "DONE_WITH_EXCEPTIONS" if "DONE_WITH_EXCEPTIONS" in statuses else "DONE")
    run.completed_at = utc_now()
    persist()
    logger.info("Case %s run %s finished status=%s", run.case_id, run.id, run.status)
    return run


def run_pipeline(case_id, from_stage=None, *, session, runners=None):
    run = create_run(case_id, from_stage, session=session)
    return execute_run(run.id, session=session, runners=runners)
