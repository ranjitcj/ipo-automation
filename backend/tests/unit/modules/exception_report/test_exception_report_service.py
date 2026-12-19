import pytest
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import CaseModel
from app.db.models.audit import AuditEventModel
from app.db.models.exception import ExceptionModel
from app.core.exceptions import ValidationFailed
from app.modules.exception_report.service import raise_exception, auto_close_if_cleared


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(CaseModel(id="case", issuer_name="Test", issue_type="IPO", structure="MAINBOARD"))
        session.flush()
        yield session
    engine.dispose()


def raise_item(db, details=None, kind="CONFLICT"):
    return raise_exception("case", kind, "HIGH", "revenue", "FY26", details or {"value": 1},
                           [{"document_id": "doc", "page": 3}], session=db)


def test_dedupe_and_audit(db):
    a = raise_item(db)
    assert raise_item(db).id == a.id
    assert db.scalar(select(func.count()).select_from(ExceptionModel)) == 1
    assert db.scalar(select(func.count()).select_from(AuditEventModel).where(
        AuditEventModel.action == "EXCEPTION_RAISED")) == 1


def test_resolved_reopens_only_when_inputs_change(db):
    row = raise_item(db)
    row.status = "RESOLVED"
    assert raise_item(db).status == "RESOLVED"
    assert raise_item(db, {"value": 2}).status == "OPEN"


def test_unknown_type(db):
    with pytest.raises(ValidationFailed):
        raise_item(db, kind="UNKNOWN")


def test_conflicts_are_never_auto_closed(db):
    row = raise_item(db)
    assert auto_close_if_cleared("case", session=db) == []
    assert row.status == "OPEN"

def test_missing_field_closes_when_evidence_arrives(db):
    from app.db.models.field import ExtractedFieldModel
    missing = raise_item(db, kind="MISSING_FIELD")
    db.add(ExtractedFieldModel(case_id="case", field_key="revenue", period_label="FY26",
        basis="consolidated", value_numeric=12, unit="INR crore", confidence=1,
        validation_status="verified", route="ROUTE_A", run_id="run"))
    db.flush()
    assert [r.id for r in auto_close_if_cleared("case", session=db)] == [missing.id]
    assert missing.status == "AUTO_CLOSED"
    assert missing.details_json["auto_close_reason"]


def test_conflict_remains_open_with_matching_evidence(db):
    from app.db.models.field import ExtractedFieldModel
    conflict = raise_item(db)
    db.add(ExtractedFieldModel(case_id="case", field_key="revenue", period_label="FY26",
        basis="consolidated", value_numeric=12, unit="INR crore", confidence=1,
        validation_status="verified", route="ROUTE_A", run_id="run"))
    db.flush()
    assert auto_close_if_cleared("case", session=db) == []
    assert conflict.status == "OPEN"
