"""Funding, allotment and return working in the reference's worksheet layout."""
from decimal import Decimal
from datetime import date
from openpyxl.styles import Font, PatternFill
from openpyxl.workbook.defined_name import DefinedName
from .common import get

INPUTS = ("proposed_amount","price","lot_size","bid_margin_pct","fd_placement_pct","current_account_pct",
          "fd_rate","treps_rate","funding_days","current_account_days","gmp","gmp_timestamp",
          "annualisation_days","subscription_multiple","current_account_rate",
          "expected_oversubscription_low","expected_oversubscription_high")

def write_ipo_working_model(ws, case):
    ws["A1"] = "IPO funding and allotment working"
    for col, label in enumerate(("Application", "No. of shares", "Amount (INR crore)", "Bid margin", "Issue price"),1):
        ws.cell(2,col,label)
    ws["G2"], ws["H2"] = "Supporting inputs", "Value / status"
    for row,key in enumerate(INPUTS,3):
        value = get(case,key)
        if not isinstance(value,(str,int,float,Decimal,date)) or value == "":
            value = "Pending"
        ws.cell(row,7, "Bid price (assumed where noted)" if key == "price" else key.replace("_"," ").capitalize())
        cell = ws.cell(row,8,value)
        ws.cell(row,9,get(case,"_source_notes",{}).get(key,"Recorded input" if value != "Pending" else "Input required"))
        cell.fill = PatternFill("solid",fgColor="FCE4D6" if value=="Pending" else "FFF2CC")
        ws.parent.defined_names.add(DefinedName("w_"+key,attr_text="'"+ws.title+"'!$H$"+str(row)))
    def formula(address, expr, *keys):
        refs=",".join("w_"+k for k in keys)
        ws[address] = '=IF(COUNT('+refs+')='+str(len(keys))+','+expr+',"Pending")'
    def market_formula(address, expr, *keys):
        refs=",".join("w_"+k for k in keys)
        ws[address] = '=IF(AND(COUNT('+refs+')='+str(len(keys))+',w_gmp_timestamp<>"Pending",w_gmp_timestamp<>""),'+expr+',"Pending")'
    labels = {3:"Application",4:"Cost of borrowing through TREPS",5:"Less: bank FD interest",6:"Net cost of funds",
        8:"Time to listing",9:"Number of days",11:"Cost of funds",12:"Placement in fixed deposit",
        13:"Current account",14:"Total placement",16:"Bid margin outlay",17:"Total outlay",
        19:"Expected pro rata allotment",20:"Subscription multiple (illustrative)",
        22:"Number of times",24:"Pro rata allotment (shares)",25:"Pro rata allotment (INR crore)",
        26:"Expected listing premium (INR/share)",27:"Profit per share",29:"Expected listing price",
        30:"Issue price per share",33:"Expected return",34:"On pro rata allotment",36:"Cost of funds",
        38:"Expected return net of cost",40:"Annualised return",47:"Illustrative subscription scenarios"}
    for r,label in labels.items(): ws.cell(r,1,label)
    formula("E3","w_price","price")
    formula("B3","IF(AND(w_price>0,w_lot_size>0),INT(w_proposed_amount*10000000/w_price/w_lot_size)*w_lot_size,0)",
            "proposed_amount","price","lot_size")
    ws["C3"] = '=IF(COUNT(B3,E3)=2,B3*E3/10000000,"Pending")'
    formula("D3","w_bid_margin_pct/100","bid_margin_pct")
    ws["D3"].number_format="0.00%"
    formula("C4","w_proposed_amount*w_treps_rate*w_funding_days/36500","proposed_amount","treps_rate","funding_days")
    formula("C5","w_proposed_amount*w_fd_placement_pct*w_fd_rate*w_funding_days/3650000",
            "proposed_amount","fd_placement_pct","fd_rate","funding_days")
    ws["A7"] = "Less: current-account interest"
    formula("C7","w_proposed_amount*w_current_account_pct*w_current_account_rate*w_current_account_days/3650000",
            "proposed_amount","current_account_pct","current_account_rate","current_account_days")
    ws["C6"] = '=IF(AND(COUNT(C4:C5,C7,w_fd_placement_pct,w_current_account_pct)=5,w_fd_placement_pct+w_current_account_pct=100),C4-C5-C7,"Pending")'
    formula("B9","w_funding_days","funding_days")
    formula("C12","w_proposed_amount*w_fd_placement_pct/100","proposed_amount","fd_placement_pct")
    formula("C13","w_proposed_amount*w_current_account_pct/100","proposed_amount","current_account_pct")
    ws["C14"] = '=IF(COUNT(C12:C13)=2,SUM(C12:C13),"Pending")'
    ws["C16"] = '=IF(COUNT(C3,D3)=2,C3*D3,"Pending")'
    ws["C17"] = '=IF(COUNT(C3,C16)=2,C3+C16,"Pending")'
    ws["B22"] = '=IF(COUNT(w_subscription_multiple)=1,w_subscription_multiple,IF(COUNT(w_expected_oversubscription_low)=1,w_expected_oversubscription_low,"Pending"))'
    ws["B25"] = '=IF(AND(COUNT(C3,B22)=2,B22>0),C3/B22,"Pending")'
    ws["B24"] = '=IF(AND(COUNT(B25,E3)=2,E3>0),B25*10000000/E3,"Pending")'
    market_formula("B26","w_gmp","gmp")
    ws["B27"] = '=IF(COUNT(B26)=1,B26,"Pending")'
    ws["B30"] = '=IF(COUNT(E3)=1,E3,"Pending")'
    ws["B29"] = '=IF(COUNT(B26,B30)=2,B26+B30,"Pending")'
    ws["B34"] = '=IF(AND(COUNT(B25,B26,B30)=3,B30>0),B25*B26/B30,"Pending")'
    ws["B36"] = '=IF(COUNT(C6)=1,C6,"Pending")'
    ws["B38"] = '=IF(COUNT(B34,B36)=2,B34-B36,"Pending")'
    ws["B40"] = '=IF(AND(COUNT(B38,w_proposed_amount,w_annualisation_days)=3,w_proposed_amount>0,w_annualisation_days>0),B38/w_proposed_amount*365/w_annualisation_days,"Pending")'
    ws["B40"].number_format="0.00%"
    ws["A42"]="Allotment is a pro rata estimate. Rates are entered in percentage points."
    ws["A43"]="GMP requires a timestamped snapshot and is not a reliable forecast."
    for col,label in enumerate(("Subscription multiple","Allotment (INR crore)","Gross return","Net return","Annualised return"),1):
        ws.cell(48,col,label)
    multiples=get(case,"subscription_multiples") or [
        get(case,"expected_oversubscription_low"), get(case,"expected_oversubscription_high")]
    for r,multiple in enumerate(multiples,49):
        if not isinstance(multiple,(int,float,Decimal)) or multiple<=0:
            continue
        ws.cell(r,1,multiple)
        ws.cell(r,2,'=IF(AND(COUNT(C3,A'+str(r)+')=2,A'+str(r)+'>0),C3/A'+str(r)+',"Pending")')
        ws.cell(r,3,'=IF(AND(COUNT(B'+str(r)+',B26,B30)=3,B30>0),B'+str(r)+'*B26/B30,"Pending")')
        ws.cell(r,4,'=IF(COUNT(C'+str(r)+',C6)=2,C'+str(r)+'-C6,"Pending")')
        ws.cell(r,5,'=IF(AND(COUNT(D'+str(r)+',w_proposed_amount,w_annualisation_days)=3,w_proposed_amount>0,w_annualisation_days>0),D'+str(r)+'/w_proposed_amount*365/w_annualisation_days,"Pending")')
        ws.cell(r,5).number_format="0.00%"
    ws["A47"]="Illustrative subscription scenarios"
    for r in (1,2,8,11,19,33,47,48):
        for c in range(1,6):
            cell=ws.cell(r,c)
            cell.fill=PatternFill("solid",fgColor="17365D")
            cell.font=Font(bold=True,color="FFFFFF")
    ws.sheet_view.showGridLines=False
    ws.print_options.horizontalCentered=True
    ws.sheet_properties.pageSetUpPr.fitToPage=True
    ws.page_setup.fitToWidth=1
    ws.page_setup.fitToHeight=0
    ws.page_setup.orientation="landscape"
