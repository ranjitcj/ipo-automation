"""Case and run application services."""
from datetime import timezone
from sqlalchemy import select
from app.core.exceptions import NotFound
from app.db.repositories.case_repo import CaseRepository
from app.db.models.case import PipelineRunModel
from .pipeline import create_run, execute_run
from app.database import SessionLocal

def create_case(data, *, session):
    from app.db.models.review import CaseVersionModel
    case = CaseRepository(session).create(issuer_name=data.issuer_name, issue_type=data.issue_type,
        structure=data.structure, regime=data.regime, reference_date=data.reference_date)
    session.add(CaseVersionModel(case_id=case.id, version_no=case.current_version,
                                 reason="Case created", created_by="system"))
    session.flush()
    return case

def case_status(case_id, *, session):
    case = CaseRepository(session).get(case_id)
    runs = list(session.scalars(select(PipelineRunModel).where(PipelineRunModel.case_id == case_id)
                                .order_by(PipelineRunModel.started_at.desc())))
    created_at = case.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return {"id":case.id, "issuer_name":case.issuer_name, "issue_type":case.issue_type,
        "reference_date":case.reference_date, "created_at":created_at,
        "structure":case.structure, "regime":case.regime, "current_version":case.current_version,
        "approval_status":case.approval_status, "automated_conclusion_allowed":case.automated_conclusion_allowed,
        "latest_run":runs[0].id if runs else None}

def queue_run(case_id, stage, *, session):
    return create_run(case_id, stage, session=session)

def get_run(case_id, run_id, *, session):
    run = session.get(PipelineRunModel, run_id)
    if not run or run.case_id != case_id:
        raise NotFound("Run not found")
    return run

def run_background(run_id):
    with SessionLocal() as session:
        execute_run(run_id, session=session, commit=True)
