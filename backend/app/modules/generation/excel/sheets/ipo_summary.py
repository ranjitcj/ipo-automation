from openpyxl.workbook.defined_name import DefinedName
from app.modules.generation.excel.styles import style_cell
from .common import get

INPUTS = ("price_lower", "price_upper", "fresh_shares", "ofs_shares", "employee_shares",
          "employee_discount", "post_issue_shares", "closing_date", "allotment_date",
          "eps", "book_value_per_share", "gmp", "gmp_timestamp")

def write_ipo_summary(ws, case):
    ws.append(["IPO Summary", "Value"])
    for key in INPUTS:
        ws.append([key, get(case, key) if get(case, key) is not None else "BLOCKED: missing " + key])
        c = ws.cell(ws.max_row, 2)
        style_cell(c, "unavailable" if get(case, key) is None else "fact")
        ws.parent.defined_names.add(DefinedName("s_" + key, attr_text="'" + ws.title + "'!$B$" + str(ws.max_row)))
    formulas = {
      "Issue size upper (crore)": "(s_fresh_shares*s_price_upper+s_ofs_shares*s_price_upper-s_employee_shares*s_employee_discount)/10000000",
      "Market cap lower (crore)": "s_post_issue_shares*s_price_lower/10000000",
      "Market cap upper (crore)": "s_post_issue_shares*s_price_upper/10000000",
      "Days money blocked": "s_allotment_date-s_closing_date",
      "PE lower": "s_price_lower/s_eps", "PE upper": "s_price_upper/s_eps",
      "Price/book upper": "s_price_upper/s_book_value_per_share"}
    deps = [("fresh_shares","ofs_shares","price_upper","employee_shares","employee_discount"),
            ("post_issue_shares","price_lower"),("post_issue_shares","price_upper"),
            ("allotment_date","closing_date"),("price_lower","eps"),("price_upper","eps"),
            ("price_upper","book_value_per_share")]
    for (label, formula), required in zip(formulas.items(), deps):
        ws.append([label, "="+formula if all(get(case,k) is not None for k in required)
                   else "BLOCKED: missing input"])
        style_cell(ws.cell(ws.max_row,2), "calculation" if ws.cell(ws.max_row,2).data_type=="f" else "unavailable")
    ws.append(["GMP", get(case,"gmp") if get(case,"gmp_timestamp") else "BLOCKED: timestamp required"])
    ws.append(["GMP is a non-reliance market snapshot", get(case,"gmp_timestamp")])
    write_category_split(ws, case)

def write_category_split(ws, case):
    """Append category allocations using named share inputs."""
    from openpyxl.workbook.defined_name import DefinedName
    ws.append(["Category at upper band", "Shares", "Amount (crore)"])
    for key, label in (("qib_anchor_shares","QIB anchor"), ("qib_remainder_shares","QIB remainder"),
        ("nii_small_shares","Non-institutional small"), ("nii_large_shares","Non-institutional large"),
        ("retail_shares","Retail"), ("employee_shares","Employee"), ("shareholder_shares","Shareholder")):
        value = get(case, key)
        ws.append([label, value if value is not None else "BLOCKED: missing " + key])
        row = ws.max_row
        name = "s_" + key
        if name not in ws.parent.defined_names:
            ws.parent.defined_names.add(DefinedName(name, attr_text="'" + ws.title + "'!$B$" + str(row)))
        if value is None or get(case,"price_upper") is None:
            ws.cell(row,3,"BLOCKED: missing input")
        elif key == "employee_shares":
            ws.cell(row,3, "=IFERROR(" + name + "*(s_price_upper-s_employee_discount)/10000000,NA())"
                    if get(case,"employee_discount") is not None else "BLOCKED: employee discount")
        else:
            ws.cell(row,3, "=" + name + "*s_price_upper/10000000")
    ws.append(["Shareholding", "Pre-issue", "Post-issue"])
    for key, label in (("promoter_holding_shares","Promoter"),("public_holding_shares","Public")):
        pre, post = get(case,key), get(case,"post_"+key)
        ws.append([label, pre if pre is not None else "BLOCKED", post if post is not None else "BLOCKED"])
