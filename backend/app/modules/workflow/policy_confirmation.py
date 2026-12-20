"""Interpret a reviewer confirmation for the current policy version."""
from app.modules.policy.loader import load_policy
from app.modules.policy.rule_engine import _DEFAULT_POLICY_PATH

def current_policy_hash():
    return load_policy(_DEFAULT_POLICY_PATH, allow_draft=True).content_hash

def policy_is_confirmed(inputs):
    decision = inputs.get("policy_version_confirmed")
    return (isinstance(decision, dict) and decision.get("confirmed") is True
            and decision.get("policy_hash") == current_policy_hash()
            and isinstance(decision.get("review_note"), str)
            and len(decision["review_note"].strip()) >= 10)


def transaction_needs_review(session, case_id, inputs):
    """A pre-issue proposal cannot be treated as current after the offer closes."""
    import re
    from datetime import date
    from sqlalchemy import select
    from app.db.models.field import ExtractedFieldModel
    decision = inputs.get("transaction_review")
    if not isinstance(decision, dict) or decision.get("purpose") not in {
        "PRE_ISSUE_PROPOSAL", "RETROSPECTIVE", "POST_LISTING_HOLDING"
    } or len(str(decision.get("reason", "")).strip()) < 10:
        return True
    # The current limit calculations use application amounts. Other bases require review.
    if decision.get("amount_basis") != "APPLICATION":
        return True
    if decision["purpose"] != "PRE_ISSUE_PROPOSAL":
        return False
    rows = session.scalars(select(ExtractedFieldModel).where(
        ExtractedFieldModel.case_id == case_id, ExtractedFieldModel.field_key == "issue_dates",
        ExtractedFieldModel.superseded.is_(False)))
    dates = []
    for row in rows:
        for token in re.findall(r"\b\d{4}-\d{2}-\d{2}\b", row.value_text or ""):
            try:
                dates.append(date.fromisoformat(token))
            except ValueError:
                pass
    return not dates or max(dates) < date.today()


def load_rating_record(session, case_id):
    """Preserve the scope of the rating actually found in the source."""
    from sqlalchemy import select
    from app.db.models.field import ExtractedFieldModel
    from app.modules.policy.models import RatingRecord
    keys = ("issuer_rating", "issuer_rating_outlook", "bank_facility_rating", "bank_facility_rating_outlook")
    rows = session.scalars(select(ExtractedFieldModel).where(
        ExtractedFieldModel.case_id == case_id, ExtractedFieldModel.field_key.in_(keys),
        ExtractedFieldModel.superseded.is_(False)).order_by(ExtractedFieldModel.created_at.desc()))
    found = {}
    for row in rows:
        if row.value_text and row.document_id and row.page_no:
            found.setdefault(row.field_key, row)
    # An issuer label extracted from a reference note cannot establish issuer scope.
    facility = found.get("bank_facility_rating")
    if facility:
        outlook = found.get("bank_facility_rating_outlook")
        if outlook and outlook.document_id != facility.document_id:
            outlook = None
        return RatingRecord(agency="CRISIL" if "crisil" in facility.value_text.lower() else "",
            rating=facility.value_text, outlook=outlook.value_text if outlook else "",
            rating_kind="facility", source_document_id=facility.document_id,
            source_page=facility.page_no, licensed=True)
    return None
