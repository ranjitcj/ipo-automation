from pathlib import Path
from decimal import Decimal
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db.base import Base
from app.db.models import CaseModel
from app.db.models.field import ExtractedFieldModel
from app.core.exceptions import ValidationFailed, Conflict
from app.modules.review.service import submit_correction, set_case_inputs, add_comment
from app.modules.review.versions import approve_case, regenerate_outputs

@pytest.fixture
def db():
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        s.add(CaseModel(id="c",issuer_name="Test",issue_type="IPO",structure="OFS"))
        s.flush()
        s.add(ExtractedFieldModel(id="f",case_id="c",field_key="revenue_from_operations",
              value_numeric=Decimal(100),unit="INR crore",period_label="FY26",basis="consolidated",
              route="ROUTE_A",run_id="r"))
        s.flush()
        yield s
    engine.dispose()

def test_correction_preserves_original(db):
    override, _ = submit_correction("f","120","INR crore","Corrected source reading","reviewer",session=db)
    assert override.new_value_numeric == 120
    assert db.get(ExtractedFieldModel,"f").value_numeric == 100
    assert db.get(CaseModel,"c").current_version == 2

def test_short_reason_and_locked_case(db):
    with pytest.raises(ValidationFailed):
        submit_correction("f","120","INR crore","ok","reviewer",session=db)
    db.get(CaseModel,"c").approval_status="APPROVED"
    with pytest.raises(Conflict):
        submit_correction("f","120","INR crore","Corrected source reading","reviewer",session=db)

def test_input_validation_and_comment(db):
    with pytest.raises(ValidationFailed):
        set_case_inputs("c",{"fd_rate":{"value":150,"unit":"percent"}},"reviewer",session=db)
    with pytest.raises(ValidationFailed):
        set_case_inputs("c",{"expected_oversubscription_low":{"value":0,"unit":"times"}},"reviewer",session=db)
    rows=set_case_inputs("c",{"proposed_amount":{"value":595,"unit":"INR crore"}},"reviewer",session=db)
    assert rows[0].value_numeric == 595
    add_comment("field","f","Check source page","reviewer",case_id="c",session=db)
    assert db.get(ExtractedFieldModel,"f").value_numeric == 100

def test_approval_and_regeneration(db):
    snap=approve_case("c","reviewer",1,session=db,formula_version="f",policy_hash="p",
                      template_version="t",model_versions={"model":"none"})
    assert snap.version_no == 1
    with pytest.raises(ValidationFailed):
        regenerate_outputs("c","",session=db,reviewer="r",run_pipeline=lambda *a: ([],{}))
    assert regenerate_outputs("c","Updated inputs",session=db,reviewer="r",
                              run_pipeline=lambda *a: (["new"],{}))[0] == 2

def test_real_regeneration_creates_new_workbook(db, tmp_path, monkeypatch):
    from app.modules.review import pipeline
    from app.db.models.output import GeneratedOutputModel
    from sqlalchemy import select
    original = pipeline.generate_case
    monkeypatch.setattr(pipeline, "generate_case", lambda c, v, *, session:
                        original(c, v, session=session, output_root=tmp_path))
    version, ids, diff = regenerate_outputs("c", "Revised case data", session=db, reviewer="r")
    assert version == 2 and ids
    output = db.get(GeneratedOutputModel, ids[0])
    assert output.version_no == 2
    assert Path(output.file_path).exists()
