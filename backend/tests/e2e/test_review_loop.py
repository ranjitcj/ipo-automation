from decimal import Decimal
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db.base import Base
from app.db.models.case import CaseModel
from app.db.models.field import ExtractedFieldModel
from app.modules.review.service import submit_correction
from app.modules.review.versions import approve_case, regenerate_outputs
from app.modules.review import pipeline

def test_correction_approval_and_regeneration_preserve_original(tmp_path, monkeypatch):
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(CaseModel(id="c",issuer_name="Synthetic review",issue_type="IPO",structure="OFS"))
        db.flush()
        db.add(ExtractedFieldModel(id="f",case_id="c",field_key="revenue_from_operations",
            value_numeric=Decimal(100),unit="INR crore",period_label="FY26",basis="consolidated",
            route="VALIDATION",validation_status="verified",run_id="fixture"))
        db.flush()
        override, deltas=submit_correction("f",120,"INR crore","Corrected synthetic figure","reviewer",session=db)
        case=db.get(CaseModel,"c")
        approve_case("c","reviewer",case.current_version,session=db,formula_version="fixture",
            policy_hash="fixture",template_version="fixture",model_versions={"narrative":"deterministic"})
        original=pipeline.generate_case
        monkeypatch.setattr(pipeline,"generate_case",lambda c,v,*,session: original(c,v,session=session,output_root=tmp_path))
        version,outputs,diff=regenerate_outputs("c","New draft requested",session=db,reviewer="reviewer")
        assert version==3 and outputs
        assert db.get(ExtractedFieldModel,"f").value_numeric==100
        assert override.new_value_numeric==120
    engine.dispose()


def test_correction_recalculates_dependent_financial_metrics():
    from sqlalchemy import select
    from app.db.models.metric import CalculatedMetricModel
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(CaseModel(id="review", issuer_name="Synthetic review", issue_type="IPO", structure="OFS"))
        db.flush()
        for key, value in (("revenue_from_operations", 100), ("profit_after_tax", 10)):
            db.add(ExtractedFieldModel(id=key, case_id="review", field_key=key,
                value_numeric=Decimal(value), unit="INR crore", period_label="FY26",
                basis="consolidated", route="VALIDATION", validation_status="verified", run_id="fixture"))
        db.flush()
        pipeline.recalculate("review", "initial", session=db)
        override, deltas = submit_correction("profit_after_tax", 15, "INR crore",
            "Corrected synthetic profit", "reviewer", session=db)
        assert any(d.formula_id == "pat_margin" and d.before == Decimal("10")
                   and d.after == Decimal("15") for d in deltas)
        assert db.get(ExtractedFieldModel, "profit_after_tax").value_numeric == 10
        assert override.new_value_numeric == 15
    engine.dispose()
