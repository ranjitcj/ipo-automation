"""
Profitability track record check for UC2 (Unit 4, function 4.5 + R-5).

MAINBOARD: restated PAT > 0 for the latest 3 completed annual financial years
ending on or before the case reference date (2 years if tech_led=True).
SME: restated PAT > 0 for the latest 2 completed annual financial years.
Interim / stub periods are excluded from the annual test and flagged.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.core.enums import ComplianceStatus
from app.core.periods import PeriodKind
from app.core.units import normalize_unit
from app.modules.calculation.resolver import EffectiveFieldValue
from app.modules.policy.models import (
    ComplianceTest,
    EvaluationContext,
    InputLineage,
    PolicyRule,
)
from app.modules.policy.rule_engine import evaluate_rule, find_rule


_DEFAULT_PROFITABILITY_RULES = {
    "MAINBOARD": PolicyRule(
        rule_id="mainboard_profitability",
        rule_name="Profitability Track Record",
        clause_ref="Equity - IPO/FPO/OFS/QIB, Profitability, p.38",
        policy_page=38,
        operator=">",
        threshold=Decimal("0"),
        unit="INR crore",
        required_inputs=("profit_after_tax",),
        definition_status="confirmed",
        applies_to=("MAINBOARD",),
        parameters={"required_years": 3, "tech_led_years": 2},
    ),
    "SME": PolicyRule(
        rule_id="sme_profitability",
        rule_name="SME Profitability Track Record",
        clause_ref="Equity - SME IPO, Profitability, p.41",
        policy_page=41,
        operator=">",
        threshold=Decimal("0"),
        unit="INR crore",
        required_inputs=("profit_after_tax",),
        definition_status="confirmed",
        applies_to=("SME",),
        parameters={"required_years": 2, "tech_led_years": 2},
    ),
}

_MISSING_STATUSES = frozenset({"not_available", "not_yet_determined"})
_CONFLICT_STATUSES = frozenset({"conflict"})


def _fy_label(end_year: int) -> str:
    return f"FY{end_year % 100:02d}"


def _latest_completed_fy_end_year(reference_date: date) -> int:
    # Indian FY ends 31 March. Completed FY on reference_date is current year if >= 31 Mar.
    if (reference_date.month, reference_date.day) >= (3, 31):
        return reference_date.year
    return reference_date.year - 1


def _collect_pat_records(context: EvaluationContext) -> list[EffectiveFieldValue]:
    seen_ids: set[tuple[str, str, str | None]] = set()
    collected: list[EffectiveFieldValue] = []

    def _maybe_add(rec: EffectiveFieldValue, map_key: str | None = None) -> None:
        is_pat = (
            rec.field_key == "profit_after_tax"
            or rec.field_key.startswith("pat_")
            or (map_key is not None and (map_key == "profit_after_tax" or map_key.startswith("pat_")))
        )
        if not is_pat:
            return
        dedupe = (rec.field_key, rec.period.label, rec.field_id)
        if dedupe in seen_ids:
            return
        seen_ids.add(dedupe)
        collected.append(rec)

    for rec in context.field_history:
        _maybe_add(rec)
    for k, rec in context.fields.items():
        _maybe_add(rec, map_key=k)

    return collected


def _evaluate_dynamic_years(
    target_years: list[int],
    annual_by_year: dict[int, EffectiveFieldValue],
    pat_rule: PolicyRule,
    context: EvaluationContext,
) -> tuple[ComplianceStatus, dict[str, Decimal | None], list[str], list[InputLineage]]:
    actuals: dict[str, Decimal | None] = {}
    missing: list[str] = []
    failed_years: list[str] = []
    lineage: list[InputLineage] = []

    for end_year in target_years:
        label = _fy_label(end_year)
        rec = annual_by_year.get(end_year)
        if (
            rec is None
            or rec.value is None
            or rec.validation_status in _MISSING_STATUSES
            or rec.validation_status in _CONFLICT_STATUSES
        ):
            actuals[label] = None
            missing.append(label)
            continue

        val = normalize_unit(rec.value, rec.unit, "INR crore")
        actuals[label] = val
        lineage.append(
            InputLineage(
                key="profit_after_tax",
                value=val,
                source="extracted",
                unit="INR crore",
                field_id=rec.field_id,
                source_file_id=rec.source_file_id,
                source_page=rec.source_page,
                validation_status=rec.validation_status,
            )
        )

        res = evaluate_rule(pat_rule, context, actual_override=val)
        if res.status != ComplianceStatus.PASS:
            failed_years.append(label)

    if missing:
        return ComplianceStatus.BLOCKED, actuals, missing, lineage
    if failed_years:
        return ComplianceStatus.FAIL, actuals, failed_years, lineage
    return ComplianceStatus.PASS, actuals, [], lineage


def check_profitability(context: EvaluationContext) -> ComplianceTest:
    """
    Check restated PAT > 0 across the latest N completed annual financial years
    ending on or before context.reference_date (R-5).
    """

    rule = (
        find_rule(context.policy_version, context.regime, "profitability")
        or _DEFAULT_PROFITABILITY_RULES[context.regime]
    )

    if not context.policy_version_confirmed or rule.definition_status != "confirmed":
        return evaluate_rule(rule, context, actual_override=None)

    pat_single_rule = PolicyRule(
        rule_id=rule.rule_id,
        rule_name=rule.rule_name,
        clause_ref=rule.clause_ref,
        policy_page=rule.policy_page,
        operator=">",
        threshold=Decimal("0"),
        unit="INR crore",
        required_inputs=(),
        definition_status=rule.definition_status,
        applies_to=rule.applies_to,
    )

    flags: list[str] = []
    if context.flags.get("non_restated"):
        flags.append("NON_RESTATED_FIGURES")
    if context.flags.get("basis_change_standalone_to_consolidated"):
        flags.append("BASIS_CHANGE_STANDALONE_TO_CONSOLIDATED")

    pat_records = _collect_pat_records(context)

    annual_by_year: dict[int, EffectiveFieldValue] = {}
    interim_records: list[EffectiveFieldValue] = []

    for rec in pat_records:
        if rec.period.kind == PeriodKind.INTERIM or rec.field_key == "pat_stub":
            interim_records.append(rec)
            continue

        if rec.period.kind == PeriodKind.ANNUAL:
            if (
                context.reference_date is not None
                and rec.period.end_date > context.reference_date
            ):
                # Completed fiscal years ending after the reference date are excluded.
                continue
            end_year = rec.period.end_date.year
            existing = annual_by_year.get(end_year)
            # Prefer valid non-missing record if multiple keys map to the same FY.
            if existing is None or (
                existing.value is None and rec.value is not None
            ):
                annual_by_year[end_year] = rec

    if interim_records:
        flags.append("INTERIM_PERIOD_EXCLUDED")
        if any(
            isinstance(r.value, Decimal) and r.value < Decimal("0")
            for r in interim_records
        ):
            flags.append("STUB_LOSS")
    elif context.flags.get("stub_loss"):
        flags.append("STUB_LOSS")

    if context.flags.get("non_restated"):
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold="> 0 (restated)",
            actual=None,
            status=ComplianceStatus.BLOCKED,
            reason="Restated financial figures required; non-restated figures supplied",
            flags=tuple(flags),
        )

    params = dict(rule.parameters) if rule.parameters else {}
    default_three = int(params.get("required_years", 2 if context.regime == "SME" else 3))
    default_two = int(params.get("tech_led_years", 2))

    tech_led = bool(context.get_reviewer_input("tech_led", False))
    required_years = (
        default_two if (context.regime == "SME" or tech_led) else default_three
    )

    valid_annual_years = sorted(
        yr
        for yr, rec in annual_by_year.items()
        if rec.value is not None
        and rec.validation_status not in _MISSING_STATUSES
        and rec.validation_status not in _CONFLICT_STATUSES
    )

    if context.reference_date is not None:
        anchor_end_year = _latest_completed_fy_end_year(context.reference_date)
    elif valid_annual_years:
        anchor_end_year = max(valid_annual_years)
    elif annual_by_year:
        anchor_end_year = max(annual_by_year.keys())
    else:
        anchor_end_year = 2026

    three_year_targets = [
        anchor_end_year - offset for offset in range(max(default_three, 3) - 1, -1, -1)
    ][-3:]
    two_year_targets = [
        anchor_end_year - offset for offset in range(default_two - 1, -1, -1)
    ]

    status_3y, actuals_3y, issues_3y, lineage_3y = _evaluate_dynamic_years(
        three_year_targets, annual_by_year, pat_single_rule, context
    )
    status_2y, actuals_2y, issues_2y, lineage_2y = _evaluate_dynamic_years(
        two_year_targets, annual_by_year, pat_single_rule, context
    )

    if required_years == 2:
        governing_status = status_2y
        governing_issues = issues_2y
        governing_lineage = tuple(lineage_2y)
        governing_actuals = actuals_2y
    else:
        governing_status = status_3y
        governing_issues = issues_3y
        governing_lineage = tuple(lineage_3y)
        governing_actuals = actuals_3y

    details = {
        "regime": context.regime,
        "tech_led": tech_led,
        "required_years": required_years,
        "reference_date": (
            context.reference_date.isoformat() if context.reference_date else None
        ),
        "three_year_test": {
            "years": [_fy_label(y) for y in three_year_targets],
            "status": status_3y.value,
            "actuals": actuals_3y,
            "issues": issues_3y,
        },
        "two_year_test": {
            "years": [_fy_label(y) for y in two_year_targets],
            "status": status_2y.value,
            "actuals": actuals_2y,
            "issues": issues_2y,
        },
        "excluded_interim_periods": tuple(r.period.label for r in interim_records),
        "restated_only": True,
        "stub_loss_flagged": "STUB_LOSS" in flags,
        "interim_excluded_flagged": "INTERIM_PERIOD_EXCLUDED" in flags,
        "basis_change_flagged": "BASIS_CHANGE_STANDALONE_TO_CONSOLIDATED" in flags,
    }

    if governing_status == ComplianceStatus.BLOCKED:
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=f"> 0 for {required_years} years",
            actual=governing_actuals,
            status=ComplianceStatus.BLOCKED,
            reason="Missing restated PAT for year(s): " + ", ".join(governing_issues),
            input_lineage=governing_lineage,
            flags=tuple(flags),
            details=details,
        )

    if governing_status == ComplianceStatus.FAIL:
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=f"> 0 for {required_years} years",
            actual=governing_actuals,
            status=ComplianceStatus.FAIL,
            reason=(
                f"Profitability failed under {required_years}-year test in: "
                + ", ".join(governing_issues)
            ),
            input_lineage=governing_lineage,
            flags=tuple(flags + ["POLICY_BREACH"]),
            details=details,
            raises_policy_breach=True,
        )

    return ComplianceTest(
        case_id=context.case_id,
        rule_id=rule.rule_id,
        clause_ref=rule.clause_ref,
        policy_page=rule.policy_page,
        threshold=f"> 0 for {required_years} years",
        actual=governing_actuals,
        status=ComplianceStatus.PASS,
        reason=f"Restated PAT > 0 for all {required_years} required years",
        input_lineage=governing_lineage,
        flags=tuple(flags),
        details=details,
    )
