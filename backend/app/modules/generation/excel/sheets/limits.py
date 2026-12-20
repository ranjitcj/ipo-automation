from .common import table, item_rows

def write_limits(ws, rows):
    table(ws, ["Limit","Clause","Threshold","Actual","Status","As on","Source"],
          item_rows(rows, ["rule_id","clause_ref","threshold_text","actual_text","status","as_on","source"]))

def write_limit_preview(ws, rows, inputs):
    table(ws, ["Limit","Policy clause","Percent","Base (INR crore)","Existing (INR crore)",
        "Proposal (INR crore)","Limit (INR crore)","Combined (INR crore)","Headroom (INR crore)",
        "Review status","Missing inputs","Exposure scope"],
        ([r["rule"],r["clause"],r["percent"],r["base"],r["existing"],r["proposal"],r["limit"],
          r["combined"],r["headroom"],r["status"],r["missing"],r["exposure_key"]] for r in rows))
    ws.append(["Illustrative only. Confirm the policy and dated inputs before a compliance decision."])
