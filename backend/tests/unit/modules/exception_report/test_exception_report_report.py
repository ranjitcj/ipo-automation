from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db.base import Base
from app.db.models import CaseModel
from app.modules.exception_report.service import raise_exception
from app.modules.exception_report.report import build_exception_report


def test_report_groups_and_orders():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(CaseModel(id="case", issuer_name="Test", issue_type="IPO", structure="MAINBOARD"))
        db.flush()
        for kind, field, severity in [("MISSING_FIELD", "z", "LOW"),
                ("POLICY_BREACH", "p", "HIGH"), ("MISSING_FIELD", "a", "CRITICAL")]:
            raise_exception("case", kind, severity, field, "FY26", {},
                [{"document_id": "d", "page": 2, "value": 12}], session=db)
        report = build_exception_report("case", 1, session=db)
        assert [s.type for s in report.sections] == ["MISSING_FIELD", "POLICY_BREACH"]
        assert [r.field_key for r in report.sections[0].rows] == ["a", "z"]
        assert report.sections[0].rows[0].values == (12,)
    engine.dispose()
