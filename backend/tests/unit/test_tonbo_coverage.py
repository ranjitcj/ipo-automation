from decimal import Decimal
from tests.fixtures.tonbo.verified_loader import VerifiedFieldTruth
from tests.fixtures.tonbo.coverage import mandatory_coverage

def test_coverage_distinguishes_sample_from_complete_catalogue(tmp_path):
    catalogue = tmp_path / "catalogue.yaml"
    catalogue.write_text("fields:\n  - {field_key: a, criticality: CRITICAL, origin: EXTRACTED}\n"
                         "  - {field_key: b, criticality: CRITICAL, origin: EXTRACTED}\n"
                         "  - {field_key: c, criticality: CRITICAL, origin: CALCULATED}\n", encoding="utf-8")
    truth = [VerifiedFieldTruth("a", Decimal(1), "INR crore", "FY26", "RHP.pdf", 1)]
    report = mandatory_coverage(truth, catalogue)
    assert report["missing_keys"] == ["b"]
    assert report["key_coverage_percent"] == 50


def test_approved_findings_preserve_scope_and_calculation():
    import json
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "fixtures/tonbo/approved_findings.json"
    findings = json.loads(path.read_text(encoding="utf-8"))
    a = findings["amount_scenarios"]
    for price, expected in (("floor_inr", "floor_crore"), ("cap_inr", "cap_crore")):
        amount = (Decimal(a["maximum_offer_shares"]) * Decimal(a[price])
                  - Decimal(a["employee_shares_assumed"]) * Decimal(a["employee_discount_inr"])) / Decimal(10000000)
        assert amount == Decimal(a[expected])
    assert findings["rating"]["scope"] == "bank loan facilities"
    assert findings["rating"]["issuer_specific_rating_verified"] is False
    assert findings["lock_in"]["total_post_offer_locked_shares"] is None


def test_15_1_matching_value_and_citation():
    from tests.fixtures.tonbo.rubric import extraction_accuracy
    truth = [VerifiedFieldTruth("revenue_from_operations", Decimal("3626.48"), "INR million",
                                "FY26", "Tonbo RHP.pdf", 94)]
    actual = [{"field_key": "revenue_from_operations", "value": "3626.48", "unit": "INR million",
               "period": "FY26", "file": "Tonbo RHP.pdf", "page": 94}]
    report = extraction_accuracy(truth, actual, {"revenue_from_operations"})
    assert report.percent == 100
    assert report.critical_percent == 100
    assert report.misses == ()


def test_15_1_equivalent_monetary_units_match():
    from tests.fixtures.tonbo.rubric import extraction_accuracy
    truth = [VerifiedFieldTruth("revenue_from_operations", Decimal("3626.48"), "INR million",
                                "FY26", "Tonbo RHP.pdf", 94)]
    actual = [{"field_key": "revenue_from_operations", "value": "362.648", "unit": "INR crore",
               "period": "FY26", "file": "Tonbo RHP.pdf", "page": 94}]
    assert extraction_accuracy(truth, actual, {"revenue_from_operations"}).percent == 100


def test_15_1_wrong_value_period_or_source_is_reported():
    from tests.fixtures.tonbo.rubric import extraction_accuracy
    truth = [VerifiedFieldTruth("profit_after_tax", Decimal("508.80"), "INR million",
                                "FY26", "Tonbo RHP.pdf", 94)]
    correct = {"field_key": "profit_after_tax", "value": "508.80", "unit": "INR million",
               "period": "FY26", "file": "Tonbo RHP.pdf", "page": 94}
    for change in ({"value": "509"}, {"period": "FY25"}, {"file": "Other.pdf"}, {"page": 95}):
        report = extraction_accuracy(truth, [{**correct, **change}], {"profit_after_tax"})
        assert report.percent == 0
        assert report.critical_percent == 0
        assert report.misses[0][:2] == ("profit_after_tax", "FY26")


def test_15_1_missing_extraction_counts_as_miss():
    from tests.fixtures.tonbo.rubric import extraction_accuracy
    truth = [VerifiedFieldTruth("profit_after_tax", Decimal("508.80"), "INR million",
                                "FY26", "Tonbo RHP.pdf", 94)]
    report = extraction_accuracy(truth, [], {"profit_after_tax"})
    assert report.total == 1 and report.correct == 0
    assert report.misses == (("profit_after_tax", "FY26", None),)


def test_applicability_reports_unverified_periods_without_inventing_values():
    from tests.fixtures.tonbo.applicability import applicability_report
    from tests.fixtures.tonbo.verified_loader import load_verified_ground_truth
    report = applicability_report(load_verified_ground_truth())
    rows = {(r["field_key"], r["period"]): r for r in report["entries"]}
    assert rows["revenue_from_operations", "FY26"]["status"] == "VERIFIED"
    assert rows["issuer_rating", "N/A"]["status"] == "MANUAL_REVIEW"
    assert rows["objects_of_the_offer", "N/A"]["status"] == "NOT_APPLICABLE"
    assert rows["lock_in_shares", "N/A"]["status"] == "PENDING"
    assert report["unresolved_slots"] > 0
    assert sum(report["counts"].values()) == report["total_slots"]


def test_applicability_rejects_unknown_or_unexplained_decisions(tmp_path):
    import json
    import pytest
    from tests.fixtures.tonbo.applicability import applicability_report
    catalogue = tmp_path / "catalogue.yaml"
    catalogue.write_text("fields: [{field_key: a, origin: EXTRACTED, criticality: CRITICAL}]", encoding="utf-8")
    register = tmp_path / "register.json"
    for decision in ({"other": {"status": "PENDING", "reason": "missing"}}, {"a": {"status": "PENDING"}}):
        register.write_text(json.dumps(decision), encoding="utf-8")
        with pytest.raises(ValueError):
            applicability_report([], catalogue, register)


def test_anchor_allocation_rows_reject_inconsistent_amounts():
    from app.modules.parsing.readers.anchor_tables import allocation_rows
    page = "1. Fund A\n100\n50.00%\n700.00\n70,000.00\n2. Fund B\n100\n50.00%\n700.00\n69,000.00\n"
    rows = allocation_rows([(2, page)])
    assert len(rows) == 1
    assert rows[0]["shares"] == 100 and rows[0]["page"] == 2


def test_structured_accuracy_requires_values_and_citations():
    import json
    from tests.fixtures.tonbo.rubric import structured_accuracy
    expected = {"categories": {"file": "letter.pdf", "page": 1,
                               "expected": {"shares": {"mf": "100"}}}}
    row = {"field_key": "categories", "file": "letter.pdf", "page": 1,
           "value": json.dumps({"shares": {"mf": "100.00"}})}
    assert structured_accuracy(expected, [row])["correct"] == 1
    assert structured_accuracy(expected, [{**row, "page": 2}])["misses"] == ["categories"]
    assert structured_accuracy(expected, [{**row, "value": '{"shares": {"mf": "99"}}'}])["correct"] == 0


def test_mandatory_measurement_distinguishes_pending_slots():
    from tests.fixtures.tonbo.rubric import extraction_accuracy, mandatory_measurement
    truth = [VerifiedFieldTruth("revenue_from_operations", Decimal("10"), "INR million",
                                "FY26", "rhp.pdf", 2)]
    actual = [{"field_key": "revenue_from_operations", "period": "FY26", "value": "10",
               "unit": "INR million", "file": "rhp.pdf", "page": 2}]
    report = mandatory_measurement(truth, extraction_accuracy(truth, actual, set()),
                                   {"total": 0, "correct": 0, "passed": [], "misses": []})
    assert report["measured_accuracy_percent"] == "100"
    assert report["unresolved_slots"] > 0
    assert report["full_accuracy_percent"] is None
