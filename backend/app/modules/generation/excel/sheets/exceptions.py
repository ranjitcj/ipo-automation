from .common import table, item_rows
def write_exceptions(ws, rows):
    table(ws, ["type","field_key","period_label","severity","message","source_refs_json","status"], item_rows(rows, ["type","field_key","period_label","severity","message","source_refs_json","status"]))
