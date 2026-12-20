"""Placeholder for external regulatory evaluation pending approved rules."""
from app.db.models.case import CaseModel
from app.modules.exception_report.service import raise_exception

REGULATORY_MESSAGE = "External regulatory compliance is not evaluated in this prototype. No approved regulatory rules loaded."

def regulatory_check(case_id, *, session):
    case = session.get(CaseModel, case_id)
    if case is None:
        from app.core.exceptions import NotFound
        raise NotFound("Case not found")
    case.automated_conclusion_allowed = False
    raise_exception(case_id, "REG_UNCERTAINTY", "HIGH", "external_regulatory_compliance",
        "N/A", {"status": "UNVERIFIED"}, [], session=session, message=REGULATORY_MESSAGE)
    return {"status": "UNVERIFIED", "message": REGULATORY_MESSAGE}
