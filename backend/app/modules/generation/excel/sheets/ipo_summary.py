"""Reference-aligned IPO summary. Editable inputs are kept beside the summary."""
from datetime import date
from decimal import Decimal
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.workbook.defined_name import DefinedName
from .common import get

PENDING = "Pending"

def put_input(ws, address, key, case):
    value = get(case, key)
    if not isinstance(value, (str, int, float, Decimal, date)) or value == "":
        value = PENDING
    cell = ws[address]
    cell.value = value
    note = get(case, "_source_notes", {}).get(key, "Recorded input" if value != PENDING else "Input required")
    ws.cell(cell.row, cell.column + 1, note)
    cell.fill = PatternFill("solid", fgColor="FFF2CC" if value != PENDING else "FCE4D6")
    if isinstance(value, date):
        cell.number_format = "dd-mmm-yyyy"
    elif isinstance(value, (int, float, Decimal)):
        cell.number_format = '#,##0.00;[Red](#,##0.00);0'
    ws.parent.defined_names.add(DefinedName("s_" + key, attr_text="'" + ws.title + "'!$" + cell.column_letter + "$" + str(cell.row)))

def guarded(expr, *keys):
    refs = ",".join("s_" + k for k in keys)
    return '=IF(COUNT(' + refs + ')=' + str(len(keys)) + ',' + expr + ',"Pending")'

def write_ipo_summary(ws, case):
    labels = {1:"IPO Summary", 2:"Company", 3:"Symbol", 5:"Issue size at cap (INR crore)",
        6:"Fresh issue at cap (INR crore)", 7:"OFS at cap (INR crore)", 8:"Employee discount (INR/share)",
        10:"Issue opening day", 11:"Issue closing day", 12:"Allotment / refund date",
        13:"Listing date", 14:"Days money blocked", 15:"Listing exchanges", 17:"Pricing",
        18:"Lower band (INR/share)", 19:"Upper band (INR/share)", 20:"Diluted EPS (latest full year)",
        21:"P/E at upper band", 22:"P/E at lower band", 23:"Face value (INR/share)",
        24:"Lot size (shares)", 25:"GMP (INR/share, snapshot only)", 26:"Price to book at cap",
        28:"Offer allocation at upper band", 29:"Issue size (shares)", 30:"QIB", 31:"Anchor",
        32:"Non-institutional", 33:"Non-institutional large", 34:"Non-institutional small",
        35:"Retail", 36:"Employee reservation", 37:"Shareholder reservation",
        39:"Pre-issue equity shares", 40:"Post-issue equity shares", 41:"Market cap upper (crore)", 42:"Market cap lower (crore)",
        43:"Full book shares after anchor", 45:"Application / shareholding", 46:"Promoter holding",
        47:"Public holding", 52:"Investment policy guidelines", 53:"See Policy_Tests for rule results",
        54:"Profitability", 55:"Maximum holding of equity shares", 56:"Free float", 57:"Regulatory checks",
        59:"Issuer rating", 60:"Rating outlook", 62:"Shareholding", 63:"Promoter pre-issue shares",
        64:"Promoter post-issue shares", 66:"Public pre-issue shares", 67:"Public post-issue shares",
        71:"Limits and exposure", 72:"See Limits_Exposure for current limits", 79:"Current exposure",
        80:"See Limits_Exposure for scope and period"}
    for row, label in labels.items():
        ws.cell(row,1,label)
    mapped = {"B2":"issuer_name","B3":"symbol","B8":"employee_discount","B10":"opening_date",
        "B11":"closing_date","B12":"allotment_date","B13":"listing_date","B15":"listing_exchanges",
        "B18":"price_lower","B19":"price_upper","B20":"eps","B23":"face_value","B24":"lot_size",
        "B39":"pre_issue_equity_shares","B40":"post_issue_shares",
        "B59":"issuer_rating","B60":"issuer_rating_outlook","B63":"promoter_holding_shares",
        "B64":"post_promoter_holding_shares","B66":"public_holding_shares","B67":"post_public_holding_shares"}
    extras = ("fresh_shares","ofs_shares","employee_shares","book_value_per_share","gmp_timestamp",
              "qib_shares","anchor_shares","nii_shares","nii_large_shares","nii_small_shares",
              "retail_shares","shareholder_shares","fresh_issue_amount","ofs_amount","total_issue_size","gmp")
    ws["C1"], ws["D2"], ws["E2"], ws["F2"] = "Source / status", "Supporting inputs", "Value", "Source / status"
    for i,key in enumerate(extras,3):
        ws.cell(i,4,key.replace("_"," ").capitalize())
        mapped["E"+str(i)] = key
    ws["C1"] = "Source / status"
    for address,key in mapped.items():
        put_input(ws,address,key,case)
    formulas = {
      "B5":guarded('(s_fresh_shares+s_ofs_shares)*s_price_upper/10000000-s_employee_shares*s_employee_discount/10000000',
                   "fresh_shares","ofs_shares","price_upper","employee_shares","employee_discount"),
      "B6":guarded("s_fresh_shares*s_price_upper/10000000","fresh_shares","price_upper"),
      "B7":guarded("(s_ofs_shares*s_price_upper-s_employee_shares*s_employee_discount)/10000000",
                   "ofs_shares","employee_shares","employee_discount","price_upper"),
      "B14":guarded("s_allotment_date-s_closing_date","allotment_date","closing_date"),
      "B21":'=IF(COUNT(s_price_upper,s_eps)=2,IF(s_eps>0,s_price_upper/s_eps,"Pending"),"Pending")',
      "B22":'=IF(COUNT(s_price_lower,s_eps)=2,IF(s_eps>0,s_price_lower/s_eps,"Pending"),"Pending")',
      "B25":'=IF(AND(COUNT(s_gmp)=1,s_gmp_timestamp<>"Pending",s_gmp_timestamp<>""),s_gmp,"Pending")',
      "B26":'=IF(COUNT(s_price_upper,s_book_value_per_share)=2,IF(s_book_value_per_share>0,s_price_upper/s_book_value_per_share,"Pending"),"Pending")',
      "B29":guarded("s_fresh_shares+s_ofs_shares","fresh_shares","ofs_shares"),
      "B30":guarded("s_qib_shares","qib_shares"), "B31":guarded("s_anchor_shares","anchor_shares"),
      "B32":guarded("s_nii_shares","nii_shares"), "B33":guarded("s_nii_large_shares","nii_large_shares"),
      "B34":guarded("s_nii_small_shares","nii_small_shares"), "B35":guarded("s_retail_shares","retail_shares"),
      "B36":guarded("s_employee_shares","employee_shares"), "B37":guarded("s_shareholder_shares","shareholder_shares"),
      "B41":guarded("s_post_issue_shares*s_price_upper/10000000","post_issue_shares","price_upper"),
      "B42":guarded("s_post_issue_shares*s_price_lower/10000000","post_issue_shares","price_lower"),
      "B43":guarded("s_fresh_shares+s_ofs_shares-s_anchor_shares","fresh_shares","ofs_shares","anchor_shares")}
    # An employee discount can be attributed to OFS only for a confirmed pure OFS.
    formulas["B7"] = '=IF(COUNT(s_fresh_shares,s_ofs_shares,s_employee_shares,s_employee_discount,s_price_upper)=5,IF(s_fresh_shares=0,(s_ofs_shares*s_price_upper-s_employee_shares*s_employee_discount)/10000000,"Pending allocation"),"Pending")'
    for addr,formula in formulas.items():
        ws[addr] = formula
        ws[addr].number_format = '#,##0.00;[Red](#,##0.00);0'
    for row in (1,17,28,45,52,62,71,79):
        for col in range(1,6):
            c=ws.cell(row,col)
            c.fill=PatternFill("solid",fgColor="17365D")
            c.font=Font(bold=True,color="FFFFFF")
    ws["A81"] = "Draft values may include unverified extraction. See Extracted_Data for source pages."
    ws.sheet_view.showGridLines=False
    ws.print_options.horizontalCentered=True
    ws.sheet_properties.pageSetUpPr.fitToPage=True
    ws.page_setup.fitToWidth=1
    ws.page_setup.fitToHeight=0
    ws.page_setup.orientation="landscape"
