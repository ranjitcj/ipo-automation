import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db.base import Base
from app.db.models import CaseModel
from app.core.exceptions import Conflict
from app.modules.workflow.pipeline import run_pipeline, create_run, STAGES
from app.modules.workflow.stages import StageResult

@pytest.fixture
def db():
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        s.add(CaseModel(id="c",issuer_name="Test",issue_type="IPO",structure="OFS"))
        s.flush()
        yield s
    engine.dispose()

def test_resume_and_preserve_runs(db):
    calls=[]
    def run(stage):
        def fn(case_id, *, session):
            calls.append(stage)
            return StageResult(counts={"items":1})
        return fn
    runners={s:run(s) for s in STAGES if s!="REVIEW"}
    first=run_pipeline("c",session=db,runners=runners)
    assert first.status=="DONE"
    calls.clear()
    second=run_pipeline("c","CALCULATE",session=db,runners=runners)
    assert first.id!=second.id
    assert calls==["CALCULATE","POLICY","REG_CHECK","GENERATE"]
    from app.db.models.output import GeneratedOutputModel
    db.add(GeneratedOutputModel(case_id="c", version_no=1, output_type="DOCX",
        file_path="fixture.docx", sha256="a" * 64))
    db.flush()
    next_run = create_run("c", session=db)
    assert next_run.status == "PENDING"
    assert db.get(CaseModel, "c").current_version == 2
    from app.db.models.review import CaseVersionModel
    from sqlalchemy import select
    assert db.scalar(select(CaseVersionModel).where(CaseVersionModel.case_id == "c",
        CaseVersionModel.version_no == 2)) is not None

def test_failure_blocks_dependents_but_runs_independent(db):
    calls=[]
    def fail(*a,**kw):
        raise ValueError("fixture failure")
    def ok(case_id, *, session):
        calls.append(True)
        return StageResult()
    runners={s:ok for s in STAGES if s!="REVIEW"}
    runners["EXTRACT"]=fail
    run=run_pipeline("c",session=db,runners=runners)
    assert run.status=="FAILED"
    assert run.stage_statuses["EXTRACT"]["status"]=="FAILED"
    assert run.stage_statuses["VALIDATE"]["status"]=="BLOCKED"
    assert run.stage_statuses["POLICY"]["status"]=="DONE"

def test_active_run_conflict(db):
    create_run("c",session=db)
    with pytest.raises(Conflict):
        create_run("c",session=db)

def test_policy_uses_case_periods_and_reference_date(db, monkeypatch):
    from datetime import date
    from types import SimpleNamespace
    from app.db.models import ExtractedFieldModel
    from app.modules.workflow.stages import policy_stage
    case = db.get(CaseModel, "c")
    case.reference_date = date(2031, 1, 15)
    for label in ("FY30", "FY29", "N/A"):
        db.add(ExtractedFieldModel(case_id="c", field_key="profit_after_tax",
            value_numeric=100, unit="INR crore", period_label=label, run_id="fixture"))
    db.flush()
    seen = {}
    def compute(case_id, catalogue, reader, periods):
        seen["periods"] = [p.label for p in periods]
        return []
    def evaluate(case_id, *, context, **kwargs):
        seen["reference_date"] = context.reference_date
        return SimpleNamespace(results=(), counts_by_status={}, automated_conclusion_allowed=False)
    monkeypatch.setattr("app.modules.calculation.engine.compute_all", compute)
    monkeypatch.setattr("app.modules.policy.rule_engine.evaluate_all", evaluate)
    monkeypatch.setattr("app.db.repositories.compliance_repo.ComplianceRepository.save_batch",
                        lambda *args, **kwargs: None)
    policy_stage("c", session=db)
    assert seen["periods"] == ["FY30", "FY29"]
    assert seen["reference_date"] == date(2031, 1, 15)
    from app.modules.workflow.policy_confirmation import transaction_needs_review
    db.add(ExtractedFieldModel(case_id="c", field_key="issue_dates", value_text="2000-10-15/2000-10-19",
                               unit="date", period_label="N/A", run_id="dates"))
    db.flush()
    assert transaction_needs_review(db, "c", {})
    assert transaction_needs_review(db, "c", {"transaction_review": {
        "purpose": "PRE_ISSUE_PROPOSAL", "amount_basis": "APPLICATION", "reason": "Pre-issue proposal under review"}})
    assert not transaction_needs_review(db, "c", {"transaction_review": {
        "purpose": "RETROSPECTIVE", "amount_basis": "APPLICATION", "reason": "Review of the historical offer"}})
    assert transaction_needs_review(db, "c", {"transaction_review": {
        "purpose": "RETROSPECTIVE", "amount_basis": "FINAL_EXPOSURE", "reason": "Review of the historical holding"}})
    from app.modules.workflow.policy_confirmation import load_rating_record
    db.add(ExtractedFieldModel(case_id="c", field_key="bank_facility_rating", value_text="Crisil BBB+",
        unit="text", period_label="N/A", document_id="rating-source", page_no=1, run_id="rating"))
    db.add(ExtractedFieldModel(case_id="c", field_key="bank_facility_rating_outlook", value_text="Stable",
        unit="text", period_label="N/A", document_id="rating-source", page_no=1, run_id="rating"))
    db.flush()
    rating = load_rating_record(db, "c")
    assert rating.rating_kind == "facility" and rating.outlook == "Stable" and rating.source_page == 1
