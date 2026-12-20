"""
Exposure limits evaluation for UC2 (Unit 4, function 4.12).

Tests internal and regulatory exposure limits on application amount basis and
also reports the post-allotment view. Current exposure comes from the
ExposureSummary (never from the reference working, which is kept only as a
reconciliation item).
"""

from decimal import Decimal
from typing import Any

from app.core.enums import ComplianceStatus
from app.core.exceptions import ValidationFailed
from app.modules.policy.exposure_loader import check_net_worth_vs_derived
from app.modules.policy.models import (
    ComplianceTest,
    EvaluationContext,
    InputLineage,
    PolicyRule,
)
from app.modules.policy.rule_engine import evaluate_rule, find_rule


_HUNDRED = Decimal("100")
_THIN_HEADROOM_CRORE = Decimal("25")
_THIN_HEADROOM_RATIO = Decimal("0.01")


def _default_limit_rules(regime: str) -> dict[str, PolicyRule]:
    is_sme = regime == "SME"
    internal_single_pct = Decimal("1.5") if is_sme else Decimal("10")
    internal_agg_pct = Decimal("1.5") if is_sme else Decimal("15")
    prefix = regime.lower()
    page_int = 42 if is_sme else 40
    page_reg = 42 if is_sme else 39

    return {
        "internal_single_ipo_limit": PolicyRule(
            rule_id=f"{prefix}_internal_single_ipo_limit",
            rule_name="Internal Single IPO Exposure Limit",
            clause_ref=f"Equity - {'SME IPO, Internal Limits' if is_sme else 'IPO/FPO/OFS/QIB, Other limits'}, p.{page_int}",
            policy_page=page_int,
            operator="<=",
            threshold=internal_single_pct,
            unit="percent",
            required_inputs=("proposed_amount", "net_worth"),
            applies_to=(regime,),
        ),
        "internal_aggregate_limit": PolicyRule(
            rule_id=f"{prefix}_internal_aggregate_limit",
            rule_name="Internal Aggregate Equity Exposure Limit",
            clause_ref=f"Equity - {'SME IPO, Internal Limits' if is_sme else 'IPO/FPO/OFS/QIB, Other limits'}, p.{page_int}",
            policy_page=page_int,
            operator="<=",
            threshold=internal_agg_pct,
            unit="percent",
            required_inputs=("proposed_amount", "current_exposure", "net_worth"),
            applies_to=(regime,),
        ),
        "regulatory_single_entity_limit": PolicyRule(
            rule_id=f"{prefix}_regulatory_single_entity_limit",
            rule_name="Regulatory Single Entity Exposure Limit",
            clause_ref=f"Equity - {'SME IPO' if is_sme else 'IPO/FPO/OFS/QIB'}, Regulatory Limits, p.{page_reg}",
            policy_page=page_reg,
            operator="<=",
            threshold=Decimal("10"),
            unit="percent",
            required_inputs=("proposed_amount", "paid_up_capital_and_reserves"),
            applies_to=(regime,),
        ),
        "regulatory_aggregate_limit": PolicyRule(
            rule_id=f"{prefix}_regulatory_aggregate_limit",
            rule_name="Regulatory Aggregate Equity Exposure Limit",
            clause_ref=f"Equity - {'SME IPO' if is_sme else 'IPO/FPO/OFS/QIB'}, Regulatory Limits, p.{page_reg}",
            policy_page=page_reg,
            operator="<=",
            threshold=Decimal("20"),
            unit="percent",
            required_inputs=(
                "proposed_amount",
                "current_exposure",
                "paid_up_capital_and_reserves",
            ),
            applies_to=(regime,),
        ),
        "regulatory_cme_limit": PolicyRule(
            rule_id=f"{prefix}_regulatory_cme_limit",
            rule_name="Regulatory Capital Market Exposure Limit",
            clause_ref="Capital Market Exposure Ceiling, RBI Prudential Limits, p.25",
            policy_page=25,
            operator="<=",
            threshold=Decimal("40"),
            unit="percent",
            required_inputs=("proposed_amount", "current_exposure", "net_worth"),
            applies_to=(regime,),
        ),
        "annual_ipo_limit": PolicyRule(
            rule_id=f"{prefix}_annual_ipo_limit",
            rule_name="Annual IPO Investment Envelope Limit",
            clause_ref=f"Data Document 4.5 / Equity - {'SME IPO' if is_sme else 'IPO/FPO/OFS/QIB'}, Annual Limit, p.{page_int}",
            policy_page=page_int,
            operator="<=",
            threshold=Decimal("0"),
            unit="INR crore",
            required_inputs=("annual_ipo_envelope", "annual_utilised", "proposed_amount"),
            applies_to=(regime,),
        ),
    }


def _build_post_allotment_view(
    context: EvaluationContext,
    proposed_amount: Decimal,
    current_exposure: Decimal | None,
    limit_amount: Decimal,
    is_aggregate: bool,
) -> list[dict[str, Any]]:
    multiples = context.get_reviewer_input("oversubscription_multiples")
    if not multiples:
        return []
    view: list[dict[str, Any]] = []
    base = current_exposure if (is_aggregate and current_exposure is not None) else Decimal("0")
    for mult in multiples:
        m_dec = Decimal(mult)
        if m_dec <= Decimal("0"):
            continue
        expected_allot = proposed_amount / m_dec
        total_post = base + expected_allot
        view.append(
            {
                "multiple": m_dec,
                "expected_allotment": expected_allot,
                "total_post_allotment": total_post,
                "headroom": limit_amount - total_post,
                "utilisation_percent": (total_post / limit_amount) * _HUNDRED
                if limit_amount > Decimal("0")
                else None,
            }
        )
    return view


def evaluate_limits(
    context: EvaluationContext,
    proposed_amount: Decimal | None = None,
) -> list[ComplianceTest]:
    """
    Evaluate internal and regulatory exposure limits on application amount.

    Also computes the post-allotment view, records exposure as-on date, keeps
    reference working exposure (e.g. 2,345.66 cr) strictly as a reconciliation
    item, and flags thin headroom and net-worth vs derived-net-worth conflicts.
    """

    if proposed_amount is None:
        proposed_amount = context.get_reviewer_input("proposed_amount")

    if proposed_amount is not None:
        if isinstance(proposed_amount, float):
            raise TypeError("proposed_amount must be Decimal, not float")
        if not isinstance(proposed_amount, Decimal):
            raise TypeError("proposed_amount must be Decimal")
        if not proposed_amount.is_finite() or proposed_amount < Decimal("0"):
            raise ValidationFailed("proposed_amount cannot be negative")

    defaults = _default_limit_rules(context.regime)
    limit_specs = (
        ("internal_single_ipo_limit", "net_worth", False),
        ("internal_aggregate_limit", "net_worth", True),
        ("regulatory_single_entity_limit", "paid_up_capital_and_reserves", False),
        ("regulatory_aggregate_limit", "paid_up_capital_and_reserves", True),
        ("regulatory_cme_limit", "net_worth", True),
    )

    net_worth_res = context.resolve_input("net_worth")
    puc_res = context.resolve_input("paid_up_capital_and_reserves")
    exposure_res = context.resolve_input("current_exposure")

    nw_conflict: dict[str, Any] | None = None
    if (
        context.exposure is not None
        and net_worth_res.status == "OK"
        and net_worth_res.value is not None
    ):
        nw_conflict = check_net_worth_vs_derived(
            context.exposure, Decimal(net_worth_res.value)
        )

    results: list[ComplianceTest] = []

    for suffix, base_key, is_aggregate in limit_specs:
        rule = (
            find_rule(context.policy_version, context.regime, suffix)
            or defaults[suffix]
        )

        if not context.policy_version_confirmed or rule.definition_status != "confirmed":
            results.append(evaluate_rule(rule, context, actual_override=None))
            continue

        # Each aggregate has a different population. A capital-market total cannot
        # substitute for Mainboard or regulatory equity exposure.
        exposure_key = {"internal_aggregate_limit": "internal_mainboard_exposure" if context.regime == "MAINBOARD" else "internal_sme_exposure",
                        "regulatory_aggregate_limit": "regulatory_equity_exposure",
                        "regulatory_cme_limit": "current_exposure"}.get(suffix, "current_exposure")
        exposure_res = context.resolve_input(exposure_key)
        base_res = net_worth_res if base_key == "net_worth" else puc_res
        missing: list[str] = []
        if proposed_amount is None:
            missing.append("proposed_amount")
        if base_res.status != "OK" or base_res.value is None:
            missing.append(base_key)
        if is_aggregate and (
            exposure_res.status != "OK" or exposure_res.value is None
        ):
            missing.append(exposure_key)

        if missing:
            results.append(
                ComplianceTest(
                    case_id=context.case_id,
                    rule_id=rule.rule_id,
                    clause_ref=rule.clause_ref,
                    policy_page=rule.policy_page,
                    threshold=rule.threshold,
                    actual=None,
                    status=ComplianceStatus.BLOCKED,
                    reason="Missing required inputs: " + ", ".join(missing),
                )
            )
            continue

        base_amount = Decimal(base_res.value)
        limit_pct = Decimal(rule.threshold or Decimal("0"))
        limit_amount = base_amount * limit_pct / _HUNDRED

        current_exp = (
            Decimal(exposure_res.value)
            if (is_aggregate and exposure_res.value is not None)
            else Decimal("0")
        )
        total_exposure = (
            current_exp + proposed_amount if is_aggregate else proposed_amount
        )

        headroom = limit_amount - total_exposure
        utilisation_pct = (
            (total_exposure / limit_amount) * _HUNDRED
            if limit_amount > Decimal("0")
            else Decimal("0")
        )

        amount_rule = PolicyRule(
            rule_id=rule.rule_id,
            rule_name=rule.rule_name,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            operator="<=",
            threshold=limit_amount,
            unit="INR crore",
            required_inputs=rule.required_inputs,
            definition_status=rule.definition_status,
            applies_to=rule.applies_to,
        )
        eval_res = evaluate_rule(
            amount_rule, context, actual_override=total_exposure
        )

        flags: list[str] = []
        if eval_res.status == ComplianceStatus.FAIL:
            flags.append("POLICY_BREACH")
        elif headroom >= Decimal("0") and (
            headroom <= _THIN_HEADROOM_CRORE
            or (
                limit_amount > Decimal("0")
                and headroom / limit_amount <= _THIN_HEADROOM_RATIO
            )
        ):
            flags.append("THIN_HEADROOM")

        if base_key == "net_worth" and nw_conflict is not None:
            flags.append("NET_WORTH_DERIVED_CONFLICT")

        lineage_items: list[InputLineage] = [
            InputLineage(
                key="proposed_amount",
                value=proposed_amount,
                source="reviewer",
                unit="INR crore",
            )
        ]
        if base_res.lineage is not None:
            lineage_items.append(base_res.lineage)
        if is_aggregate and exposure_res.lineage is not None:
            lineage_items.append(exposure_res.lineage)

        post_allotment_view = _build_post_allotment_view(
            context=context,
            proposed_amount=proposed_amount,
            current_exposure=current_exp if is_aggregate else None,
            limit_amount=limit_amount,
            is_aggregate=is_aggregate,
        )

        details: dict[str, Any] = {
            "basis": "application_amount",
            "exposure_scope": exposure_key if is_aggregate else "single issue",
            "limit_percent": limit_pct,
            "base_key": base_key,
            "base_amount": base_amount,
            "limit_amount": limit_amount,
            "current_exposure": current_exp if is_aggregate else None,
            "proposed_amount": proposed_amount,
            "total_exposure": total_exposure,
            "utilisation_percent": utilisation_pct,
            "headroom": headroom,
            "post_allotment_view": tuple(post_allotment_view),
            "exposure_as_on_date": (
                (context.get_reviewer_input("input_evidence", {}).get(exposure_key, {}).get("as_of")
                 if exposure_res.lineage and exposure_res.lineage.source == "reviewer" else None)
                or (context.exposure.as_on_date.isoformat() if exposure_key == "current_exposure" and context.exposure else None)
            ) if is_aggregate else None,
            "reconciliation_reference_exposure": context.reference_exposure
            if is_aggregate
            else None,
        }
        if base_key == "net_worth" and nw_conflict is not None:
            details["net_worth_conflict_reason"] = nw_conflict["reason"]
            details["derived_net_worth"] = nw_conflict["derived_net_worth"]

        results.append(
            ComplianceTest(
                case_id=context.case_id,
                rule_id=rule.rule_id,
                clause_ref=rule.clause_ref,
                policy_page=rule.policy_page,
                threshold=limit_amount,
                actual=total_exposure,
                status=eval_res.status,
                reason=eval_res.reason,
                input_lineage=tuple(lineage_items),
                flags=tuple(flags),
                details=details,
                raises_policy_breach=(eval_res.status == ComplianceStatus.FAIL),
            )
        )

    results.append(
        _evaluate_annual_ipo_limit(
            context=context,
            proposed_amount=proposed_amount,
            default_rule=defaults["annual_ipo_limit"],
        )
    )

    return results


def _evaluate_annual_ipo_limit(
    context: EvaluationContext,
    proposed_amount: Decimal | None,
    default_rule: PolicyRule,
) -> ComplianceTest:
    """
    Evaluate Data Document 4.5 Annual IPO Limit with before/after/headroom (R-6).
    Never defaults annual_ipo_envelope or annual_utilised when missing.
    """
    rule = (
        find_rule(context.policy_version, context.regime, "annual_ipo_limit")
        or default_rule
    )
    if not context.policy_version_confirmed or rule.definition_status != "confirmed":
        return evaluate_rule(rule, context, actual_override=None)

    env_res = context.resolve_input("annual_ipo_envelope")
    util_res = context.resolve_input("annual_utilised")

    missing: list[str] = []
    if env_res.status != "OK" or env_res.value is None:
        missing.append("annual_ipo_envelope")
    if util_res.status != "OK" or util_res.value is None:
        missing.append("annual_utilised")
    if proposed_amount is None:
        missing.append("proposed_amount")

    if missing:
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold="reviewer_input: annual_ipo_envelope",
            actual=None,
            status=ComplianceStatus.BLOCKED,
            reason="Missing required inputs: " + ", ".join(missing),
        )

    envelope = Decimal(env_res.value)
    before = Decimal(util_res.value)
    if envelope < Decimal("0") or before < Decimal("0"):
        raise ValidationFailed("Annual IPO envelope and utilised amounts must be non-negative")

    after = before + proposed_amount
    headroom = envelope - after

    envelope_rule = PolicyRule(
        rule_id=rule.rule_id,
        rule_name=rule.rule_name,
        clause_ref=rule.clause_ref,
        policy_page=rule.policy_page,
        operator="<=",
        threshold=envelope,
        unit="INR crore",
        required_inputs=rule.required_inputs,
        definition_status=rule.definition_status,
        applies_to=rule.applies_to,
    )
    eval_res = evaluate_rule(envelope_rule, context, actual_override=after)

    flags: list[str] = []
    if eval_res.status == ComplianceStatus.FAIL:
        flags.append("POLICY_BREACH")
    elif headroom >= Decimal("0") and (
        headroom <= _THIN_HEADROOM_CRORE
        or (envelope > Decimal("0") and headroom / envelope <= _THIN_HEADROOM_RATIO)
    ):
        flags.append("THIN_HEADROOM")

    lineage_items: list[InputLineage] = []
    if env_res.lineage is not None:
        lineage_items.append(env_res.lineage)
    if util_res.lineage is not None:
        lineage_items.append(util_res.lineage)
    lineage_items.append(
        InputLineage(
            key="proposed_amount",
            value=proposed_amount,
            source="reviewer",
            unit="INR crore",
        )
    )

    details: dict[str, Any] = {
        "envelope": envelope,
        "before": before,
        "proposed_amount": proposed_amount,
        "after": after,
        "headroom": headroom,
        "utilisation_percent": (
            (after / envelope) * _HUNDRED if envelope > Decimal("0") else Decimal("0")
        ),
    }

    return ComplianceTest(
        case_id=context.case_id,
        rule_id=rule.rule_id,
        clause_ref=rule.clause_ref,
        policy_page=rule.policy_page,
        threshold=envelope,
        actual=after,
        status=eval_res.status,
        reason=eval_res.reason,
        input_lineage=tuple(lineage_items),
        flags=tuple(flags),
        details=details,
        raises_policy_breach=(eval_res.status == ComplianceStatus.FAIL),
    )
