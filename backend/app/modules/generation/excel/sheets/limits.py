from .common import table, item_rows
def write_limits_exposure(ws, rows):
    table(ws, ["rule_id","threshold","actual","headroom","as_on","source"], item_rows(rows, ["rule_id","threshold","actual","headroom","as_on","source"]))
