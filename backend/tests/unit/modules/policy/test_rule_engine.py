"""Unit & integration tests for 4.2 evaluate_rule and 4.14 evaluate_all."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import yaml

from app.core.enums import ComplianceStatus
from app.core.periods import parse_period
from app.modules.calculation.resolver import EffectiveFieldValue
from app.modules.policy.loader import load_policy
from app.modules.policy.models import (
    EvaluationContext,
    ExposureSummary,
    PolicyRule,
    RatingRecord,
)
from app.modules.policy.rule_engine import (
    InMemoryComplianceRepository,
    evaluate_all,
    evaluate_rule,
)
from tests.fixtures.policy_fixture import (
    PROD_POLICY_PATH,
    write_locked_policy_fixture,
)

FY26 = parse_period("FY26")
FY25 = parse_period("FY25")
FY24 = parse_period("FY24")


def _field(key: str, value: Decimal, unit: str = "INR crore", period=FY26) -> EffectiveFieldValue:
    return EffectiveFieldValue(
        field_key=key,
        value=value,
        unit=unit,
        period=period,
        field_id=f"id_{key}",
        source_file_id="tonbo_rhp_v1",
        source_page=20,
        validation_status="verified",
    )


def _tonbo_context(include_reviewer_inputs: bool = True) -> EvaluationContext:
    fields = {
        "price_band_lower": _field("price_band_lower", Decimal("665"), "INR"),
        "price_band_upper": _field("price_band_upper", Decimal("700"), "INR"),
        "issue_price": _field("issue_price", Decimal("700"), "INR"),
        "lot_size": _field("lot_size", Decimal("21"), "count"),
        "post_issue_equity_shares": _field("post_issue_equity_shares", Decimal("57282100"), "shares"),
        "public_offer_shares": _field("public_offer_shares", Decimal("12172446"), "shares"),
        "promoter_holding_shares": _field("promoter_holding_shares", Decimal("32000000"), "shares"),
        "lock_in_shares": _field("lock_in_shares", Decimal("13109654"), "shares"),
        "pat_fy24": _field("pat_fy24", Decimal("68.54"), "INR crore", FY24),
        "pat_fy25": _field("pat_fy25", Decimal("72.75"), "INR crore", FY25),
        "pat_fy26": _field("pat_fy26", Decimal("50.88"), "INR crore", FY26),
    }
    reviewer_inputs = (
        {
            "proposed_amount": Decimal("595"),
            "oversubscription_multiples": [Decimal("25"), Decimal("50")],
            "net_worth": Decimal("19626.95"),
            "paid_up_capital_and_reserves": Decimal("19973"),
            "existing_group_allotment": Decimal("0"),
        }
        if include_reviewer_inputs
        else {}
    )
    if reviewer_inputs:
        reviewer_inputs["input_evidence"] = {
            k: {"value": v, "verified": True, "source": "test approved evidence", "as_of": "2026-09-30", "reason": "Verified test fixture"}
            for k, v in reviewer_inputs.items()
        }
    return EvaluationContext(
        case_id="TONBO-REF-2026",
        regime="MAINBOARD",
        policy_version_confirmed=True,
        fields=fields,
        reviewer_inputs=reviewer_inputs,
        rating=RatingRecord(
            agency="Crisil",
            rating="BBB+",
            outlook="Stable",
            action="Assigned",
            rating_kind="issuer",
            source_document_id="crisil_rr_2026",
            source_page=1,
            licensed=True,
        ),
        exposure=ExposureSummary(
            document_id="exp_slide_2026",
            exposure_details="Capital market exposure",
            current_exposure=Decimal("902.71"),
            as_on_date=date(2026, 9, 30),
            regulatory_limit_percent=Decimal("40"),
            internal_limit_percent=Decimal("15"),
            limit_utilisation_percent=Decimal("4.41"),
            derived_net_worth=Decimal("20469.6145"),
        ),
        reference_exposure=Decimal("2345.66"),
    )


# =========================================================
# 4.2 evaluate_rule()
# =========================================================


def test_4_2_t1_actual_above_threshold_ge_passes():
    rule = PolicyRule(
        rule_id="mcap",
        clause_ref="Market Cap, p.38",
        policy_page=38,
        operator=">=",
        threshold=Decimal("2000"),
        unit="INR crore",
        required_inputs=("post_offer_market_cap",),
    )
    ctx = EvaluationContext(
        case_id="C1",
        policy_version_confirmed=True,
        fields={"post_offer_market_cap": _field("post_offer_market_cap", Decimal("4009.75"))},
    )
    res = evaluate_rule(rule, ctx)
    assert res.status == ComplianceStatus.PASS


def test_4_2_t2_strict_less_than_equal_boundary_fails():
    rule = PolicyRule(
        rule_id="holding",
        clause_ref="Holding Limit, p.39",
        policy_page=39,
        operator="<",
        threshold=Decimal("1"),
        unit="percent",
        required_inputs=("holding_pct",),
    )
    ctx = EvaluationContext(
        case_id="C1",
        policy_version_confirmed=True,
        fields={"holding_pct": _field("holding_pct", Decimal("1.00"), "percent")},
    )
    res = evaluate_rule(rule, ctx)
    assert res.status == ComplianceStatus.FAIL


def test_4_2_t3_inclusive_le_equal_boundary_passes():
    rule = PolicyRule(
        rule_id="conc",
        clause_ref="Other limits, p.40",
        policy_page=40,
        operator="<=",
        threshold=Decimal("50"),
        unit="INR crore",
        required_inputs=("allotment",),
    )
    ctx = EvaluationContext(
        case_id="C1",
        policy_version_confirmed=True,
        fields={"allotment": _field("allotment", Decimal("50.00"))},
    )
    res = evaluate_rule(rule, ctx)
    assert res.status == ComplianceStatus.PASS


def test_4_2_t4_policy_version_not_confirmed_blocks():
    rule = PolicyRule(
        rule_id="mcap",
        clause_ref="Market Cap, p.38",
        policy_page=38,
        operator=">=",
        threshold=Decimal("2000"),
        unit="INR crore",
        required_inputs=("post_offer_market_cap",),
    )
    ctx = EvaluationContext(
        case_id="C1",
        policy_version_confirmed=False,
        fields={"post_offer_market_cap": _field("post_offer_market_cap", Decimal("4009.75"))},
    )
    res = evaluate_rule(rule, ctx)
    assert res.status == ComplianceStatus.BLOCKED
    assert "not confirmed" in res.reason


def test_4_2_t5_missing_input_blocks_naming_input():
    rule = PolicyRule(
        rule_id="mcap",
        clause_ref="Market Cap, p.38",
        policy_page=38,
        operator=">=",
        threshold=Decimal("2000"),
        unit="INR crore",
        required_inputs=("post_offer_market_cap",),
    )
    ctx = EvaluationContext(case_id="C1", policy_version_confirmed=True)
    res = evaluate_rule(rule, ctx)
    assert res.status == ComplianceStatus.BLOCKED
    assert "post_offer_market_cap" in res.reason


def test_4_2_pending_definition_blocks():
    rule = PolicyRule(
        rule_id="mcap",
        clause_ref="Market Cap, p.38",
        policy_page=38,
        operator=">=",
        threshold=Decimal("2000"),
        unit="INR crore",
        required_inputs=("post_offer_market_cap",),
        definition_status="pending",
    )
    ctx = EvaluationContext(
        case_id="C1",
        policy_version_confirmed=True,
        fields={"post_offer_market_cap": _field("post_offer_market_cap", Decimal("4009.75"))},
    )
    res = evaluate_rule(rule, ctx)
    assert res.status == ComplianceStatus.BLOCKED
    assert "pending" in res.reason


# =========================================================
# 4.14 evaluate_all()
# =========================================================


def test_4_14_t1_tonbo_with_inputs_set(tmp_path):
    repo = InMemoryComplianceRepository()
    summary = evaluate_all(
        case_id="TONBO-REF-2026",
        context=_tonbo_context(include_reviewer_inputs=True),
        policy_path=write_locked_policy_fixture(tmp_path),
        repository=repo,
    )
    by_id = {r.rule_id: r for r in summary.results}

    assert by_id["mainboard_issuer_rating"].status == ComplianceStatus.PASS
    assert by_id["mainboard_market_cap"].status == ComplianceStatus.PASS
    assert by_id["mainboard_profitability"].status == ComplianceStatus.PASS
    assert by_id["mainboard_free_float"].status == ComplianceStatus.PASS
    assert by_id["mainboard_bank_holding"].status == ComplianceStatus.PASS
    assert by_id["mainboard_allotment_concentration"].status == ComplianceStatus.PASS
    assert by_id["mainboard_stop_loss"].status == ComplianceStatus.CONDITIONAL
    assert by_id["mainboard_manual_rbi_defaulter_list"].status == ComplianceStatus.MANUAL_REVIEW
    assert summary.automated_conclusion_allowed is False
    assert summary.policy_unverified is False
    assert summary.approval_route is not None
    assert summary.approval_route.committee_name == "IPO Committee"
    assert len(repo.get_runs("TONBO-REF-2026")) == 1
    from dataclasses import replace
    ctx = _tonbo_context()
    evidence = {k: {**v, "verified": False} for k, v in ctx.reviewer_inputs["input_evidence"].items()}
    pending = evaluate_all(ctx.case_id, context=replace(ctx, reviewer_inputs={**ctx.reviewer_inputs,
        "input_evidence": evidence}), policy_path=write_locked_policy_fixture(tmp_path))
    single = next(r for r in pending.results if r.rule_id == "mainboard_internal_single_ipo_limit")
    assert single.status == ComplianceStatus.MANUAL_REVIEW
    assert single.details["provisional_status"] == "PASS"


def test_4_14_t2_inputs_absent_blocks_holding_concentration_limits(tmp_path):
    summary = evaluate_all(
        case_id="TONBO-REF-2026",
        context=_tonbo_context(include_reviewer_inputs=False),
        policy_path=write_locked_policy_fixture(tmp_path),
    )
    by_id = {r.rule_id: r for r in summary.results}

    assert by_id["mainboard_bank_holding"].status == ComplianceStatus.BLOCKED
    assert "proposed_amount" in by_id["mainboard_bank_holding"].reason
    assert by_id["mainboard_allotment_concentration"].status == ComplianceStatus.BLOCKED
    assert by_id["mainboard_internal_single_ipo_limit"].status == ComplianceStatus.BLOCKED
    assert "proposed_amount" in by_id["mainboard_internal_single_ipo_limit"].reason
    assert summary.automated_conclusion_allowed is False


def test_4_14_t3_draft_policy_blocks_all(tmp_path):
    raw = yaml.safe_load(PROD_POLICY_PATH.read_text(encoding="utf-8"))
    raw["status"] = "transcribed"
    draft_path = tmp_path / "draft_policy.yaml"
    draft_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    summary = evaluate_all(
        case_id="TONBO-REF-2026",
        context=_tonbo_context(include_reviewer_inputs=True),
        policy_path=draft_path,
    )
    assert summary.automated_conclusion_allowed is False
    assert all(r.status == ComplianceStatus.BLOCKED for r in summary.results)


def test_4_14_t4_any_blocked_or_manual_review_disables_automated_conclusion(tmp_path):
    ctx = _tonbo_context(include_reviewer_inputs=True)
    summary = evaluate_all(
        case_id="TONBO-REF-2026",
        context=ctx,
        policy_path=write_locked_policy_fixture(tmp_path),
    )
    assert summary.counts_by_status["MANUAL_REVIEW"] > 0
    from dataclasses import replace
    from app.modules.policy.rule_engine import _qualify_result
    unverified = _qualify_result(next(r for r in summary.results if r.status == ComplianceStatus.PASS),
        replace(ctx, reviewer_inputs={}), True)
    assert unverified.status == ComplianceStatus.MANUAL_REVIEW
    assert unverified.details["provisional_status"] == "PASS"
    assert all(r.status not in {ComplianceStatus.PASS, ComplianceStatus.FAIL, ComplianceStatus.CONDITIONAL}
               for r in evaluate_all("TONBO-REF-2026", context=ctx, policy_path=PROD_POLICY_PATH,
                                     allow_demo_unverified=True).results)
    assert summary.automated_conclusion_allowed is False


def test_4_14_sme_regime_evaluates_end_to_end(tmp_path):
    ctx = EvaluationContext(
        case_id="SME-CASE-1",
        regime="SME",
        policy_version_confirmed=True,
        fields={
            "price_band_lower": _field("price_band_lower", Decimal("100"), "INR"),
            "price_band_upper": _field("price_band_upper", Decimal("105"), "INR"),
            "issue_price": _field("issue_price", Decimal("105"), "INR"),
            "lot_size": _field("lot_size", Decimal("1000"), "count"),
            "post_issue_equity_shares": _field("post_issue_equity_shares", Decimal("10000000"), "shares"),
            "public_offer_shares": _field("public_offer_shares", Decimal("2500000"), "shares"),
            "promoter_holding_shares": _field("promoter_holding_shares", Decimal("6000000"), "shares"),
            "lock_in_shares": _field("lock_in_shares", Decimal("1500000"), "shares"),
            "pat_fy25": _field("pat_fy25", Decimal("12.00"), "INR crore", FY25),
            "pat_fy26": _field("pat_fy26", Decimal("15.00"), "INR crore", FY26),
        },
        reviewer_inputs={
            "proposed_amount": Decimal("25"),
            "oversubscription_multiples": [Decimal("10")],
            "net_worth": Decimal("19626.95"),
            "paid_up_capital_and_reserves": Decimal("19973"),
        },
        rating=RatingRecord(
            agency="Crisil",
            rating="BBB",
            outlook="Stable",
            action="Assigned",
            rating_kind="issuer",
        ),
        exposure=ExposureSummary(
            document_id="exp_slide_2026",
            exposure_details="Capital market exposure",
            current_exposure=Decimal("100"),
            as_on_date=date(2026, 9, 30),
            regulatory_limit_percent=Decimal("40"),
            internal_limit_percent=Decimal("15"),
            limit_utilisation_percent=Decimal("4.41"),
            derived_net_worth=Decimal("20469.61"),
        ),
    )
    summary = evaluate_all(
        "SME-CASE-1",
        context=ctx,
        policy_path=write_locked_policy_fixture(tmp_path),
    )
    by_id = {r.rule_id: r for r in summary.results}
    assert by_id["sme_free_float"].status == ComplianceStatus.PASS
    assert by_id["sme_bank_holding"].status == ComplianceStatus.MANUAL_REVIEW
    assert summary.approval_route.committee_name == "SME IPO Committee"


def test_r4_demo_unverified_mode_labels_every_row_and_blocks_conclusion():
    summary = evaluate_all(
        case_id="TONBO-REF-2026",
        context=_tonbo_context(include_reviewer_inputs=True),
        policy_path=PROD_POLICY_PATH,
        allow_demo_unverified=True,
    )
    assert summary.policy_unverified is True
    assert summary.policy_label == "policy unverified"
    assert summary.automated_conclusion_allowed is False
    assert len(summary.results) > 0
    for row in summary.results:
        assert "policy unverified" in row.flags
        assert row.details.get("policy_label") == "policy unverified"
        assert "policy unverified" in row.reason.lower()
