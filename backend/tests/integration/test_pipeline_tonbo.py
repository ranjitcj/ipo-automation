"""Unit 15.4 and 15.5 financial scenario and document-trap checks."""
from decimal import Decimal
from pathlib import Path
import json

from app.modules.policy.loader import load_policy
from app.modules.policy.rule_engine import evaluate_all
from tests.fixtures.tonbo.policy_scenarios import tonbo_policy_context

POLICY = Path(__file__).resolve().parents[2] / "app/config_data/policy/au_bank_v1.yaml"


def results(multiple="25", **kwargs):
    context = tonbo_policy_context(Decimal(multiple), **kwargs)
    policy = load_policy(POLICY, allow_draft=True)
    return {r.rule_id: r for r in evaluate_all(context.case_id, context=context,
        policy=policy, allow_demo_unverified=True).results}


def test_policy_expected_statuses():
    expected = json.loads((Path(__file__).resolve().parents[1] /
        "fixtures/tonbo/expected_policy_statuses.json").read_text(encoding="utf-8"))
    actual = results()
    for rule, status in expected.items():
        row = actual[rule]
        assert row.details.get("provisional_status", row.status.value) == status, (rule, row.reason)
        assert row.status.value not in {"PASS", "FAIL", "CONDITIONAL"}
    assert actual["mainboard_free_float"].details["policy_basis_status"] == "BLOCKED"
    issuer = results(issuer_rating=True)["mainboard_issuer_rating"]
    assert issuer.status.value == "MANUAL_REVIEW"
    assert issuer.details["provisional_status"] == "PASS"


def test_missing_reviewer_inputs_are_blocked():
    actual = results(inputs=False)
    for rule in ("mainboard_bank_holding", "mainboard_allotment_concentration"):
        assert actual[rule].status.value == "BLOCKED"
        assert "proposed_amount" in actual[rule].reason
        assert "oversubscription_multiples" in actual[rule].reason


def test_concentration_and_holding_boundaries():
    for multiple, expected in (("11.9", "PASS"), ("11.8", "FAIL")):
        row = results(multiple)["mainboard_allotment_concentration"]
        assert row.status.value == "MANUAL_REVIEW"
        assert row.details["provisional_status"] == expected
    for multiple, expected in (("15", "PASS"), ("14", "FAIL")):
        row = results(multiple)["mainboard_bank_holding"]
        assert row.status.value == "MANUAL_REVIEW"
        assert row.details["provisional_status"] == expected


def test_financial_traps_do_not_silently_become_facts():
    from types import SimpleNamespace
    from app.core.numeric import is_placeholder
    from app.modules.validation.conflicts import conflicts_for
    from app.modules.validation.models import Evidence
    from app.modules.validation.service import metric_definition_findings
    from app.modules.calculation.engine import calculate_metric
    from app.modules.calculation.resolver import EffectiveFieldValue
    from app.modules.calculation.catalogue import load_formula_catalogue
    from tests.fixtures.tonbo.synthetic_unverified import FY26, TonboFieldReader

    def e(key, value, source):
        return Evidence(key, "FY26", "consolidated", Decimal(value), "INR crore", source)
    conflicts = conflicts_for([e("finance_costs", "106.16", "RHP"),
                               e("finance_costs", "43.66", "NSE_ISSUE_INFO")])
    assert len(conflicts) == 1 and conflicts[0].field_key == "finance_costs"
    assert is_placeholder("[●]")
    bad_margin = SimpleNamespace(id="m", formula_id="pat_margin", result=Decimal("13.75"),
        period_label="FY26", inputs_json=[
            {"field_key": "profit_after_tax", "value": "50.88", "unit": "INR crore"},
            {"field_key": "total_income", "value": "370.04", "unit": "INR crore"}])
    assert metric_definition_findings([bad_margin])[0].type == "UNSUPPORTED_CALC"
    reader = TonboFieldReader(overrides={("rhp_diluted_eps", 0): EffectiveFieldValue(
        "rhp_diluted_eps", Decimal("-3.20"), "rupees_per_share", FY26, "negative-eps")})
    catalogue = load_formula_catalogue(Path(__file__).resolve().parents[2] / "app/config_data/formula_catalogue.yaml")
    assert calculate_metric(catalogue, "pe_rhp_diluted_basis", "fixture", FY26, reader).status == "BLOCKED"
    from app.modules.validation.reference import scan_reference, compare_reference
    from app.modules.validation.reference_reader import ReferenceBlock, ReferenceCell, ReferenceLocation
    expected = json.loads((Path(__file__).resolve().parents[1] /
        "fixtures/tonbo/expected_exceptions.json").read_text(encoding="utf-8"))
    cell = ReferenceCell("=#REF!", ReferenceLocation("ref", "working.xlsx", "Working!C4"))
    defects = scan_reference([ReferenceBlock("Working", "table", ((cell,),))])
    assert defects[0].code == expected["reference_ref_error"]
    missing = compare_reference("issue_price", "FY26", Decimal("700"), None, "INR")
    assert missing.status == expected["missing_price"]
    exposure = compare_reference("current_exposure", "2026-09-30", Decimal("902.71"),
                                 Decimal("2345.66"), "INR crore", reference_unit="INR crore")
    assert exposure.status != "MATCH" and expected["exposure"] == "RECONCILIATION"
    assert expected["finance_costs"] == "CONFLICT" and conflicts
