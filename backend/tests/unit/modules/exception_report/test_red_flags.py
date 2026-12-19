from decimal import Decimal as D
from app.modules.exception_report.red_flags import Signal, evaluate_rules, load_rules
from app.modules.exception_report.questions import generate_management_questions


def test_cash_flow_and_missing_inputs():
    rule = [r for r in load_rules() if r["id"] == "cash_flow_pat"]
    refs = ({"document_id": "doc", "page": 2},)
    signals = {("cash_flow_from_operations", "FY26"): Signal(D(-2), "INR crore", "FY26", refs),
               ("profit_after_tax", "FY26"): Signal(D(1), "INR crore", "FY26", refs)}
    flags = evaluate_rules(signals, rule)
    assert flags[0].status == "FLAGGED"
    assert generate_management_questions(flags)[0].source_page == "2"
    signals[("cash_flow_from_operations", "FY26")] = Signal(D(2), "INR crore", "FY26", refs)
    assert evaluate_rules(signals, rule)[0].status == "CLEAR"
    del signals[("profit_after_tax", "FY26")]
    flag = evaluate_rules(signals, rule)[0]
    assert flag.status == "NOT_EVALUATED" and "profit_after_tax" in flag.description


def test_questions_are_cited_deduplicated_and_capped():
    from app.modules.exception_report.red_flags import RedFlag
    flags = [RedFlag("cash_flow_pat", "FLAGGED", "Cash flow", "Review", D(-1), "INR crore",
             "FY" + str(i), ({"document_id": "doc", "page": i + 1},)) for i in range(12)]
    assert len(generate_management_questions(flags + flags)) == 10
    assert len(generate_management_questions(flags[:2])) == 2
    assert all(q.source_page for q in generate_management_questions(flags))
