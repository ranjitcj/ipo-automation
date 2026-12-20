from .common import table, item_rows
def write_cover(ws, rows):
    table(ws, ["case_id","version","status","created_at","automated_conclusion_allowed","issuer_name"], item_rows(rows, ["case_id","version","status","created_at","automated_conclusion_allowed","issuer_name"]))
