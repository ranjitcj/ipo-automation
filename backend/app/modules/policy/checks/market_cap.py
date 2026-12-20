"""
Post-issue market capitalisation check for UC2 (Unit 4, function 4.4).

Tests post-issue market cap >= INR 2,000 crore at both floor and cap prices.
"""

from datetime import timedelta
from decimal import Decimal

from app.core.clock import utc_now
from app.core.enums import ComplianceStatus
from app.core.units import normalize_unit
from app.modules.policy.models import (
    ComplianceTest,
    EvaluationContext,
    InputLineage,
    PolicyRule,
)
from app.modules.policy.rule_engine import evaluate_rule, find_rule


_MISSING_PRICE_BAND_STATUSES = frozenset({"not_yet_determined", "not_available"})

_DEFAULT_MARKET_CAP_RULE = PolicyRule(
    rule_id="mainboard_market_cap",
    rule_name="Minimum Post-Issue Market Capitalisation",
    clause_ref="Equity - IPO/FPO/OFS/QIB, Market Capitalisation, p.38",
    policy_page=38,
    operator=">=",
    threshold=Decimal("2000"),
    unit="INR crore",
    required_inputs=("post_offer_market_cap_floor", "post_offer_market_cap_cap"),
    definition_status="confirmed",
    applies_to=("MAINBOARD",),
)


def _resolve_mcap(
    context: EvaluationContext,
    metric_key: str,
    price_field_key: str,
) -> tuple[Decimal | None, InputLineage | None]:
    metric = context.get_metric(metric_key)
    if metric is not None and metric.status != "BLOCKED" and metric.result is not None:
        mcap_cr = normalize_unit(metric.result, metric.unit, "INR crore")
        return mcap_cr, InputLineage(
            key=metric_key,
            value=mcap_cr,
            source="calculated",
            unit="INR crore",
        )

    price_rec = context.get_field(price_field_key)
    shares_rec = context.get_field("post_issue_equity_shares")
    if (
        price_rec is not None
        and shares_rec is not None
        and price_rec.value is not None
        and shares_rec.value is not None
        and price_rec.validation_status not in {"not_available", "not_yet_determined", "conflict"}
        and shares_rec.validation_status not in {"not_available", "not_yet_determined", "conflict"}
    ):
        mcap_cr = normalize_unit(
            price_rec.value * shares_rec.value,
            "INR",
            "INR crore",
        )
        return mcap_cr, InputLineage(
            key=metric_key,
            value=mcap_cr,
            source="calculated",
            unit="INR crore",
            field_id=price_rec.field_id,
            source_file_id=price_rec.source_file_id,
            source_page=price_rec.source_page,
            validation_status="verified" if all(r.validation_status in {"verified", "overridden"}
                for r in (price_rec, shares_rec)) else "extracted_unverified",
        )

    return None, None


def _is_snapshot_stale(context: EvaluationContext) -> bool:
    if context.price_snapshot_is_stale:
        return True
    if context.price_snapshot_timestamp is None:
        return False
    ref_time = context.as_of or utc_now()
    return (ref_time - context.price_snapshot_timestamp) > timedelta(
        hours=context.snapshot_max_age_hours
    )


def check_post_issue_market_cap(context: EvaluationContext) -> ComplianceTest:
    """
    Evaluate post-issue market capitalisation >= INR 2,000 crore at floor and cap.

    - Both pass -> PASS
    - One passes, one fails -> CONDITIONAL naming the price
    - Both fail -> FAIL
    - Price band not determined -> BLOCKED
    - Stale price snapshot -> STALE flag and retrieval timestamp attached
    """

    rule = (
        find_rule(context.policy_version, context.regime, "market_cap")
        or _DEFAULT_MARKET_CAP_RULE
    )

    if not context.policy_version_confirmed or rule.definition_status != "confirmed":
        return evaluate_rule(rule, context, actual_override=None)

    stale = _is_snapshot_stale(context)
    flags: list[str] = ["STALE"] if stale else []

    if context.price_band_status in _MISSING_PRICE_BAND_STATUSES:
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=rule.threshold,
            actual=None,
            status=ComplianceStatus.BLOCKED,
            reason=f"Price band status is {context.price_band_status}",
            flags=tuple(flags),
            details={
                "price_band_status": context.price_band_status,
                "snapshot_timestamp": context.price_snapshot_timestamp.isoformat()
                if context.price_snapshot_timestamp
                else None,
                "is_stale": stale,
            },
        )

    floor_mcap, floor_lineage = _resolve_mcap(
        context, "post_offer_market_cap_floor", "price_band_lower"
    )
    cap_mcap, cap_lineage = _resolve_mcap(
        context, "post_offer_market_cap_cap", "price_band_upper"
    )

    if floor_mcap is None or cap_mcap is None:
        missing = []
        if floor_mcap is None:
            missing.append("post_offer_market_cap_floor")
        if cap_mcap is None:
            missing.append("post_offer_market_cap_cap")
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=rule.threshold,
            actual=None,
            status=ComplianceStatus.BLOCKED,
            reason="Missing market capitalisation inputs: " + ", ".join(missing),
            flags=tuple(flags),
            details={
                "snapshot_timestamp": context.price_snapshot_timestamp.isoformat()
                if context.price_snapshot_timestamp
                else None,
                "is_stale": stale,
            },
        )

    lineage = tuple(item for item in (floor_lineage, cap_lineage) if item is not None)
    floor_eval = evaluate_rule(rule, context, actual_override=floor_mcap)
    cap_eval = evaluate_rule(rule, context, actual_override=cap_mcap)

    floor_pass = floor_eval.status == ComplianceStatus.PASS
    cap_pass = cap_eval.status == ComplianceStatus.PASS

    actuals = {"floor": floor_mcap, "cap": cap_mcap}
    details = {
        "floor_market_cap": floor_mcap,
        "cap_market_cap": cap_mcap,
        "floor_status": floor_eval.status.value,
        "cap_status": cap_eval.status.value,
        "snapshot_timestamp": context.price_snapshot_timestamp.isoformat()
        if context.price_snapshot_timestamp
        else None,
        "is_stale": stale,
    }

    if floor_pass and cap_pass:
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=rule.threshold,
            actual=actuals,
            status=ComplianceStatus.PASS,
            reason=(
                f"Both floor ({floor_mcap} cr) and cap ({cap_mcap} cr) "
                f"meet >= {rule.threshold} cr"
            ),
            input_lineage=lineage,
            flags=tuple(flags),
            details=details,
        )

    if floor_pass or cap_pass:
        failing_band = "cap" if floor_pass else "floor"
        failing_val = cap_mcap if floor_pass else floor_mcap
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=rule.threshold,
            actual=actuals,
            status=ComplianceStatus.CONDITIONAL,
            reason=(
                f"Conditional: {failing_band} price market cap ({failing_val} cr) "
                f"is below {rule.threshold} cr while other band passes"
            ),
            input_lineage=lineage,
            flags=tuple(flags),
            details=details,
        )

    return ComplianceTest(
        case_id=context.case_id,
        rule_id=rule.rule_id,
        clause_ref=rule.clause_ref,
        policy_page=rule.policy_page,
        threshold=rule.threshold,
        actual=actuals,
        status=ComplianceStatus.FAIL,
        reason=(
            f"Both floor ({floor_mcap} cr) and cap ({cap_mcap} cr) "
            f"below {rule.threshold} cr"
        ),
        input_lineage=lineage,
        flags=tuple(flags + ["POLICY_BREACH"]),
        details=details,
        raises_policy_breach=True,
    )
