from .common import get
from app.modules.generation.excel.styles import style_cell
def write_financials(ws, fields):
    periods = ["FY24","FY25","FY26","3M Jun-26"]
    ws.append(["Financials", *periods])
    ws.cell(1,5).comment = __import__("openpyxl").comments.Comment("Interim period is non-comparable", "Source")
    values={(get(f,"field_key"),get(f,"period")):f for f in fields}
    for key in ("revenue_from_operations","total_income","ebitda","profit_after_tax","closing_net_worth",
                "trade_receivables","inventories","trade_payables","cash_flow_from_operations",
                "bad_debts_written_off","warranty_write_back","export_share"):
        ws.append([key])
        for col,p in enumerate(periods,2):
            f=values.get((key,p))
            c=ws.cell(ws.max_row,col,get(f,"value") if f else "Not available")
            style_cell(c,"fact" if f and c.value is not None else "unavailable",
                       f"Source {get(f,'document_id')}, page {get(f,'page')}" if f else None)
