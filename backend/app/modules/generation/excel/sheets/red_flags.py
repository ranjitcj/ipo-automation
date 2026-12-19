from .common import table, item_rows
def write_red_flags(ws, rows):
    table(ws, ["rule_id","status","title","description","value","unit","period","source_refs"], item_rows(rows, ["rule_id","status","title","description","value","unit","period","source_refs"]))
