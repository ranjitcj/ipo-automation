from .common import table, item_rows
def write_calculations(ws, metrics):
    table(ws, ["Metric","Period","Value","Formula text","Inputs / lineage","Unit","Status","Reason"],
          item_rows(metrics, ["formula_id","period_label","result","formula_text","inputs_json","unit","status","reason_code"]))
