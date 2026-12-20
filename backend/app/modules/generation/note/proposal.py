from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN

@dataclass(frozen=True)
class ProposalRow:
    label: str
    value: object
    tag: str

def build_proposal_block(inputs):
    d = lambda k: Decimal(str(inputs[k])) if inputs.get(k) is not None else None
    amount, price, lot = d("proposed_amount"), d("price"), d("lot_size")
    low, high = d("expected_oversubscription_low"), d("expected_oversubscription_high")
    rows = [ProposalRow("Proposed amount", amount if amount is not None else "Reviewer input required","REVIEWER INPUT")]
    if amount is not None and low and high and low > 0 and high > 0:
        rows.extend([ProposalRow("Expected allotment low (crore)", amount/high,"CALC"),
                     ProposalRow("Expected allotment high (crore)", amount/low,"CALC")])
    if price and price > 0:
        rows.append(ProposalRow("Stop loss per share",price*Decimal(".05"),"CALC"))
    if amount is not None and price and lot and price > 0 and lot > 0:
        qty = (amount*10000000/price/lot).to_integral_value(rounding=ROUND_DOWN)*lot
        rows.append(ProposalRow("Maximum quantity",qty,"CALC"))
    if inputs.get("gmp_timestamp") and inputs.get("gmp") is not None:
        rows.append(ProposalRow("GMP, unofficial and volatile; not for reliance",
                                inputs["gmp"],"MARKET SNAPSHOT"))
    else:
        rows.append(ProposalRow("GMP","Timestamp missing or value unavailable","STATUS"))
    return rows
