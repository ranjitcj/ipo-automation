from .common import table, item_rows
def write_anchor(ws, rows):
    table(ws, ["category","investors","schemes","shares","percent"], item_rows(rows, ["category","investors","schemes","shares","percent"]))
