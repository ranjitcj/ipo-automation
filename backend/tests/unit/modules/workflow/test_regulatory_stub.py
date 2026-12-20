from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from app.db.base import Base
from app.db.models.case import CaseModel
from app.db.models.exception import ExceptionModel
from app.modules.workflow.regulatory import regulatory_check, REGULATORY_MESSAGE

def test_regulatory_check_is_unverified_and_deduplicated():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        case = CaseModel(id="c", issuer_name="Test", issue_type="IPO", structure="OFS",
                         automated_conclusion_allowed=True)
        db.add(case)
        db.flush()
        first = regulatory_check("c", session=db)
        second = regulatory_check("c", session=db)
        assert first == second == {"status": "UNVERIFIED", "message": REGULATORY_MESSAGE}
        assert not case.automated_conclusion_allowed
        assert len(list(db.scalars(select(ExceptionModel).where(ExceptionModel.type == "REG_UNCERTAINTY")))) == 1
    engine.dispose()
