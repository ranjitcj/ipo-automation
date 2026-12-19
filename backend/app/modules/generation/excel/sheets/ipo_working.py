from openpyxl.workbook.defined_name import DefinedName
from app.modules.generation.excel.styles import style_cell
from .common import get

INPUTS = ("proposed_amount","price","fd_placement_pct","current_account_pct","fd_rate","treps_rate",
          "funding_days","current_account_days","gmp","annualisation_days")

def write_ipo_working_model(ws, case):
    ws.append(["Funding and return model", "Value"])
    for key in INPUTS:
        value = get(case,key)
        ws.append([key, value if value is not None else "BLOCKED: missing "+key])
        style_cell(ws.cell(ws.max_row,2), "reviewer" if value is not None else "unavailable")
        name = "'" + ws.title + "'!$B$" + str(ws.max_row)
        ws.parent.defined_names.add(DefinedName("w_"+key, attr_text=name))
    def formula(label, expr, keys):
        ws.append([label, "="+expr if all(get(case,k) is not None for k in keys) else "BLOCKED: missing input"])
        style_cell(ws.cell(ws.max_row,2), "calculation" if ws.cell(ws.max_row,2).data_type=="f" else "unavailable")
        return ws.max_row
    formula("Applied shares","IFERROR(w_proposed_amount*10000000/w_price,NA())",("proposed_amount","price"))
    cost = formula("Funding cost (crore)",
      "w_proposed_amount*(w_fd_placement_pct*w_fd_rate*w_funding_days+w_current_account_pct*w_treps_rate*w_current_account_days)/36500",
      ("proposed_amount","fd_placement_pct","fd_rate","funding_days","current_account_pct","treps_rate","current_account_days"))
    ws.append(["Subscription multiple","Allotment (crore)","Gross return (crore)","Net return (crore)","Annualised %"])
    for multiple in get(case,"subscription_multiples",[]) or []:
        ws.append([multiple])
        r=ws.max_row
        if multiple > 0 and get(case,"proposed_amount") is not None:
            ws.cell(r,2,"=w_proposed_amount/A"+str(r))
        else:
            ws.cell(r,2,"BLOCKED")
        if multiple > 0 and all(get(case,k) is not None for k in ("proposed_amount","price","gmp")):
            ws.cell(r,3,"=IFERROR(B"+str(r)+"*w_gmp/w_price,NA())")
        else:
            ws.cell(r,3,"BLOCKED")
        ws.cell(r,4,"=C"+str(r)+"-B"+str(cost) if ws.cell(r,3).data_type=="f" and ws.cell(cost,2).data_type=="f" else "BLOCKED")
        ws.cell(r,5,"=IFERROR(D"+str(r)+"/w_proposed_amount*365/w_annualisation_days*100,NA())"
                if ws.cell(r,4).data_type=="f" and get(case,"annualisation_days") is not None else "BLOCKED")
    ws.append(["Scenario amount (crore)","Subscription multiple","Expected allotment (crore)"])
    for amount, multiple in get(case,"scenarios",[]) or []:
        ws.append([amount,multiple])
        r=ws.max_row
        ws.cell(r,3,"=A"+str(r)+"/B"+str(r) if multiple > 0 else "BLOCKED")
