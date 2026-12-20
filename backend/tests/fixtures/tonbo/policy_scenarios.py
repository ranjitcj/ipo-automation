"""Illustrative Tonbo policy scenarios using explicitly assumed reviewer inputs."""
from datetime import date
from decimal import Decimal

from app.core.periods import parse_period
from app.modules.calculation.resolver import EffectiveFieldValue
from app.modules.policy.models import EvaluationContext, RatingRecord


def tonbo_policy_context(multiple=Decimal("25"), *, inputs=True, issuer_rating=False):
    fy = parse_period("FY26")
    fields = {}
    def add(key, value, unit, period=fy, label=None):
        fields[label or key] = EffectiveFieldValue(key, Decimal(value), unit, period,
            "fixture-" + key, "synthetic-scenario", 1)
    for year, pat in (("FY24", "68.543"), ("FY25", "72.757"), ("FY26", "50.880")):
        add("profit_after_tax", pat, "INR crore", parse_period(year), "pat_" + year.lower())
    add("price_band_lower", "665", "INR")
    add("price_band_upper", "700", "INR")
    add("post_issue_equity_shares", "57282100", "shares")
    add("public_offer_shares", "12174046", "shares")
    add("promoter_holding_shares", "9982600", "shares")
    add("lot_size", "21", "count")
    reviewer = {"proposed_amount": Decimal("595"), "oversubscription_multiples": [multiple],
                "tech_led": False} if inputs else {}
    return EvaluationContext(case_id="tonbo-scenario", regime="MAINBOARD",
        policy_version_confirmed=True, reference_date=date(2026, 10, 20),
        fields=fields, field_history=tuple(fields.values()), reviewer_inputs=reviewer,
        rating=RatingRecord(agency="CRISIL", rating="BBB+", outlook="Stable",
            rating_kind="issuer" if issuer_rating else "facility",
            source_document_id="rating-rationale", source_page=1))
