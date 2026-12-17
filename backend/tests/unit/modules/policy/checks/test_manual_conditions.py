"""Unit tests for 4.10 evaluate_manual_conditions (checks/manual_conditions.py)."""

from decimal import Decimal

from app.core.enums import ComplianceStatus
from app.modules.policy.checks.manual_conditions import evaluate_manual_conditions
from app.modules.policy.loader import load_policy
from app.modules.policy.models import (
    EvaluationContext,
    ManualConditionResolution,
)
from app.modules.policy.rule_engine import evaluate_all
from tests.fixtures.policy_fixture import write_locked_policy_fixture


def test_4_10_t1_all_manual_items_listed_with_prompts(tmp_path):
    policy = load_policy(write_locked_policy_fixture(tmp_path))
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version=policy,
        policy_version_confirmed=True,
    )
    rows = evaluate_manual_conditions(ctx)

    assert len(rows) == 11
    rule_ids = {r.rule_id for r in rows}
    assert "mainboard_manual_track_record" in rule_ids
    assert "mainboard_manual_rbi_defaulter_list" in rule_ids
    assert "mainboard_manual_ic_approval" in rule_ids
    for row in rows:
        assert row.status == ComplianceStatus.MANUAL_REVIEW
        assert row.details["prompt"]


def test_4_10_t2_reviewer_resolution_updates_status_and_lineage(tmp_path):
    policy = load_policy(write_locked_policy_fixture(tmp_path))
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version=policy,
        policy_version_confirmed=True,
        manual_resolutions={
            "mainboard_manual_track_record": ManualConditionResolution(
                rule_id="mainboard_manual_track_record",
                status=ComplianceStatus.PASS,
                note="Incorporated in 2012 (> 5 years track record)",
                source="RHP p.145",
                reviewer_id="reviewer_1",
            )
        },
    )
    rows = {r.rule_id: r for r in evaluate_manual_conditions(ctx)}
    resolved = rows["mainboard_manual_track_record"]
    assert resolved.status == ComplianceStatus.PASS
    assert "2012" in resolved.reason
    assert resolved.input_lineage[0].source == "reviewer:RHP p.145"


def test_4_10_t3_unresolved_item_keeps_automated_conclusion_blocked(tmp_path):
    policy = load_policy(write_locked_policy_fixture(tmp_path))
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version=policy,
        policy_version_confirmed=True,
    )
    summary = evaluate_all("TONBO", context=ctx, policy=policy)
    assert summary.automated_conclusion_allowed is False


def test_4_10_t4_sme_years_differ_from_mainboard(tmp_path):
    policy = load_policy(write_locked_policy_fixture(tmp_path))
    sme_ctx = EvaluationContext(
        case_id="SME",
        regime="SME",
        policy_version=policy,
        policy_version_confirmed=True,
    )
    sme_rows = {r.rule_id: r for r in evaluate_manual_conditions(sme_ctx)}
    assert sme_rows["sme_manual_track_record"].threshold == Decimal("2")
    assert sme_rows["sme_manual_no_default"].threshold == Decimal("2")
