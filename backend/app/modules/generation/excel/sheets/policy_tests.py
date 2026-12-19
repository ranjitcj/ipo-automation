from .common import table, item_rows
def write_policy_tests(ws, tests):
    table(ws, ["Rule","Clause","Policy page","Threshold","Actual","Status","Reason"],
          item_rows(tests,["rule_id","clause_ref","policy_page","threshold_text","actual_text","status","reason"]))
def write_limits(ws, tests):
    table(ws, ["Limit","Clause","Threshold","Actual","Status","As on","Source"],
          item_rows(tests,["rule_id","clause_ref","threshold_text","actual_text","status","as_on","source"]))
