"""Read explicit four-column consolidated summary tables from text-layer PDFs."""
import re
from app.core.numeric import parse_indian_number
from app.core.exceptions import InvalidNumber, PlaceholderValue
from app.modules.extraction.evidence import printed_unit
from app.modules.extraction.models import Candidate

LABELS = {
    "revenue_from_operations": "revenue from operations",
    "total_income": "total income",
    "profit_after_tax": "restated profit for the year, net of tax",
    "cash_flow_from_operations": "net cash from operating activities",
    "closing_net_worth": "total equity",
    "rhp_diluted_eps": "diluted earnings per share",
}
NUMBER = re.compile(r"^\(?-?\d[\d,]*(?:\.\d+)?\)?$")

def summary_candidate(task, pages):
    label = LABELS.get(task.field.field_key)
    if not label or not task.period:
        return None
    hits = []
    for page in pages:
        text = page.text
        if "summary of restated consolidated statement of" not in text.casefold():
            continue
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        for i, line in enumerate(lines):
            if not line.casefold().startswith(label):
                continue
            if task.field.field_key == "closing_net_worth" and line.casefold() != label:
                continue
            header = " ".join(lines[:i])
            if not re.search(r"June\s+30", header, re.I) or not re.search(r"March\s+31", header, re.I):
                continue
            years = re.findall(r"\b20\d{2}\b", header)
            if len(years) != 4:
                continue
            periods = [f"3M Jun-{years[0][-2:]}"] + [f"FY{y[-2:]}" for y in years[1:]]
            if task.period not in periods:
                continue
            values = []
            for value in lines[i+1:]:
                if not NUMBER.fullmatch(value):
                    break
                values.append(value)
                if len(values) == 4:
                    break
            unit = printed_unit(text.replace("\u20b9", "INR"), task.field.unit)
            if len(values) != 4 or unit is None:
                continue
            try:
                value = parse_indian_number(values[periods.index(task.period)])
            except (InvalidNumber, PlaceholderValue):
                continue
            hits.append(Candidate(value,unit,task.period,task.basis,task.document_id,page.pdf_page_no,
                                  line + " | " + values[periods.index(task.period)],"B","summary_text"))
    return hits[0] if len(hits) == 1 else None

def kpi_candidate(task, pages):
    """Read the issuer column of a dated RHP KPI comparison table."""
    if task.field.field_key != "ebitda" or not task.period:
        return None
    hits = []
    for page in pages:
        text = page.text
        if "key performance indicators" not in text.casefold() or not re.search(r"Our\s+Company", text, re.I):
            continue
        date = re.search(r"As at and for the period ended\s+(June 30|March 31),\s*(20\d{2})", text, re.I)
        if not date:
            continue
        period = ("3M Jun-" if date.group(1).casefold().startswith("june") else "FY") + date.group(2)[-2:]
        if period != task.period:
            continue
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        for i, line in enumerate(lines[:-2]):
            if line.casefold() != "ebitda":
                continue
            unit = printed_unit(lines[i + 1].replace(chr(8377), "INR"), task.field.unit)
            if unit is None or not NUMBER.fullmatch(lines[i + 2]):
                continue
            value = parse_indian_number(lines[i + 2])
            hits.append(Candidate(value, unit, task.period, task.basis, task.document_id,
                                  page.pdf_page_no, "EBITDA | " + lines[i + 2], "B", "issuer_kpi"))
    return hits[0] if len(hits) == 1 else None

def offer_shares_candidate(task, pages):
    """Read explicitly stated shares outstanding both before and after an offer."""
    if task.field.field_key not in {"pre_issue_equity_shares", "post_issue_equity_shares"} or task.period:
        return None
    hits = []
    for page in pages:
        match = re.search(
            r"Equity Shares outstanding prior to and after the Offer\s*\(as\s+at the date of this Red Herring Prospectus\)\s*([0-9][0-9,]*)\s+Equity Shares",
            page.text, re.I)
        if match:
            hits.append(Candidate(parse_indian_number(match.group(1)), "shares", task.period,
                task.basis, task.document_id, page.pdf_page_no,
                "Equity Shares outstanding prior to and after the Offer: " + match.group(1), "B", "offer_shares"))
    return hits[0] if len(hits) == 1 else None

def ofs_only_cover_shares(text):
    """Read the cover's fresh-issue N/A and adjacent OFS share count together."""
    if not all(re.search(pattern, text, re.I) for pattern in
               (r"RED\s+HERRING\s+PROSPECTUS", r"FRESH\s+ISSUE\s+SIZE", r"OFFER\s+FOR\s+SALE\s+SIZE")):
        return None
    match = re.search(r"Not\s+applicable\s+Up\s+to\s+([0-9][0-9,]*)\s+Equity\s+Shares", text, re.I)
    return parse_indian_number(match.group(1)) if match else None

def additional_rhp_candidate(task, pages):
    """Read explicitly labelled offer, promoter and NAV disclosures."""
    key = task.field.field_key
    allowed = {"issuer_name", "issue_type", "public_offer_shares", "promoter_holding_shares",
               "book_value_per_share", "total_debt", "cash_and_cash_equivalents"}
    if key not in allowed:
        return None
    hits = []
    for page in pages:
        text = page.text
        value = unit = excerpt = None
        if key == "public_offer_shares" and page.pdf_page_no == 1 and ofs_only_cover_shares(text) is not None:
            return Candidate(ofs_only_cover_shares(text), "shares", task.period, task.basis,
                             task.document_id, 1, "Cover: no fresh issue; offer for sale share count", "B", "explicit_rhp_disclosure")
        elif key == "issue_type" and page.pdf_page_no == 1 and ofs_only_cover_shares(text) is not None:
            return Candidate("OFS", "text", task.period, task.basis, task.document_id, 1,
                             "Cover: no fresh issue; offer for sale", "B", "explicit_rhp_disclosure")
        elif key in {"issuer_name", "issue_type"} and page.pdf_page_no == 1:
            if "RED HERRING PROSPECTUS" not in text.upper() or "CORPORATE IDENTITY NUMBER" not in text.upper():
                continue
            if key == "issuer_name":
                cover = re.split(r"CORPORATE IDENTITY NUMBER", text, maxsplit=1, flags=re.I)[0]
                names = [line.strip() for line in cover.splitlines()
                         if re.fullmatch(r"[A-Z][A-Z0-9 &.,'-]+(?:LIMITED|LTD[.]?)", line.strip())]
                if len(names) == 1:
                    value, unit, excerpt = names[0], "text", names[0]
            elif re.search(r"Offer\s+for\s+Sale\s+Not\s+applicable", text, re.I):
                value, unit, excerpt = "OFS", "text", "Offer for Sale; fresh issue not applicable"
        elif key == "public_offer_shares":
            match = re.search(r"Offer for Sale\s*\(2\)\s+Up to\s+([0-9][0-9,]*)\s+Equity Shares", text, re.I)
            if match:
                value, unit, excerpt = parse_indian_number(match.group(1)), "shares", match.group(0)
        elif key == "promoter_holding_shares":
            if "shareholding of our promoters" not in text.casefold() or "Promoters (A)" not in text:
                continue
            match = re.search(r"Total\s*\(A\)\s*([0-9][0-9,]*)", text, re.I)
            if match:
                value, unit, excerpt = parse_indian_number(match.group(1)), "shares", match.group(0)
        elif key == "cash_and_cash_equivalents":
            if ("credit risk" not in text.casefold() or
                "bank balances other than above" not in text.casefold() or
                "million of indian rupees" not in text.casefold()):
                continue
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            positions = [i for i, line in enumerate(lines) if line.casefold() == "cash and cash equivalents"]
            dates = re.findall(r"\b\d{2}-[A-Za-z]{3}-\d{2}\b", " ".join(lines[:positions[0]])) if len(positions) == 1 else []
            if len(dates) != 4:
                continue
            from datetime import datetime
            try:
                dates = [datetime.strptime(d, "%d-%b-%y") for d in dates]
            except ValueError:
                continue
            periods = [("3M Jun-" if d.month == 6 else "FY") + str(d.year)[-2:] for d in dates]
            raw = lines[positions[0] + 1:positions[0] + 5]
            if task.period not in periods or len(raw) != 4 or not all(NUMBER.fullmatch(n) for n in raw):
                continue
            number = raw[periods.index(task.period)]
            value, unit, excerpt = parse_indian_number(number), "INR million", "Cash and cash equivalents | " + number
        elif key == "total_debt":
            if "summary of restated consolidated statement of assets and liabilities" not in text.casefold():
                continue
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            def borrowing_row(label):
                positions = [i for i, line in enumerate(lines) if line.lstrip("- ").casefold() == label]
                if len(positions) != 1:
                    return None
                raw = lines[positions[0] + 1:positions[0] + 5]
                if len(raw) != 4 or not all(n == "-" or NUMBER.fullmatch(n) for n in raw):
                    return None
                return [0 if n == "-" else parse_indian_number(n) for n in raw]
            long_term = borrowing_row("long term borrowings")
            short_term = borrowing_row("short term borrowings")
            years = re.findall(r"\b20\d{2}\b", " ".join(lines[:15]))
            if not long_term or not short_term or len(years) != 4:
                continue
            periods = ["3M Jun-" + years[0][-2:]] + ["FY" + y[-2:] for y in years[1:]]
            unit = printed_unit(text.replace(chr(8377), "INR"), task.field.unit)
            if task.period not in periods or unit is None:
                continue
            i = periods.index(task.period)
            value, excerpt = long_term[i] + short_term[i], "Long-term + short-term borrowings"
        elif key == "book_value_per_share":
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            labels = [i for i, line in enumerate(lines)
                      if re.match(r"Net Asset Value per Equity Share\s*\(in ", line, re.I)]
            if len(labels) != 1:
                continue
            i = labels[0]
            header = " ".join(lines[:i])
            if not re.search(r"June\s+30", header, re.I) or not re.search(r"March\s+31", header, re.I):
                continue
            years = re.findall(r"\b20\d{2}\b", header)
            if len(years) < 4 or i + 4 >= len(lines):
                continue
            years = years[-4:]
            periods = ["3M Jun-" + years[0][-2:]] + ["FY" + y[-2:] for y in years[1:]]
            numbers = lines[i+1:i+5]
            if task.period not in periods or not all(NUMBER.fullmatch(n) for n in numbers):
                continue
            raw = numbers[periods.index(task.period)]
            value, unit, excerpt = parse_indian_number(raw), "rupees_per_share", lines[i] + " | " + raw
        if value is not None:
            hits.append(Candidate(value, unit, task.period, task.basis, task.document_id,
                                  page.pdf_page_no, excerpt, "B", "explicit_rhp_disclosure"))
    return hits[0] if len(hits) == 1 else None


def fresh_issue_candidate(task, pages):
    """Infer zero fresh issuance only from an explicitly OFS-only RHP cover."""
    if task.field.field_key != "fresh_issue_amount" or task.period:
        return None
    for page in pages:
        text = page.text
        if (page.pdf_page_no == 1 and "RED HERRING PROSPECTUS" in text.upper()
            and re.search(r"FRESH\s+ISSUE\s+SIZE", text, re.I)
            and ofs_only_cover_shares(text) is not None):
            from decimal import Decimal
            return Candidate(Decimal("0"), "INR crore", task.period, task.basis,
                             task.document_id, page.pdf_page_no,
                             "Fresh issue size: Not applicable (OFS only)", "B", "explicit_no_fresh_issue")
    return None


def financial_note_candidate(task, pages):
    """Read dated balance-sheet rows and the top-ten customer disclosure."""
    key = task.field.field_key
    if key == "average_net_worth" and task.period:
        periods = ("3M Jun-26", "FY26", "FY25", "FY24")
        if task.period not in periods:
            return None
        hits = []
        number = r"([0-9][0-9,]*(?:\.[0-9]+)?)"
        for page in pages:
            if "Reconciliation for Restated Return on Net Worth" not in page.text and "Average Shareholders" not in page.text:
                continue
            match = re.search(r"Average Shareholders[’'] Fund \(I\)\s+" + r"\s+".join([number] * 4), page.text)
            if match and all(y in page.text for y in ("2026", "2025", "2024")):
                raw = match.groups()[periods.index(task.period)]
                hits.append(Candidate(parse_indian_number(raw), "INR million", task.period, task.basis,
                    task.document_id, page.pdf_page_no, match.group(0), "B", "reported_average_fund"))
        return hits[0] if len(hits) == 1 else None
    key = task.field.field_key
    labels = {"inventories": "Inventories", "trade_receivables": "Trade Receivables",
              "trade_payables": "Trade Payables"}
    if key not in {*labels, "top10_customer_revenue"} or not task.period:
        return None
    periods = ("3M Jun-26", "FY26", "FY25", "FY24")
    if task.period not in periods:
        return None
    hits = []
    number = r"([0-9][0-9,]*(?:\.[0-9]+)?)"
    for page in pages:
        text = page.text
        if key == "trade_payables":
            if "Total Current Assets" not in " ".join(text.split()) or "Trade Payables (E)" not in text:
                continue
            match = re.search(r"Trade Payables \(E\)\s+" + r"\s+".join([number] * 4), text)
            if not match or not all(x in text for x in ("2026", "2025", "2024")):
                continue
            raw = match.groups()[periods.index(task.period)]
            hits.append(Candidate(parse_indian_number(raw), "INR million", task.period, task.basis,
                                  task.document_id, page.pdf_page_no, match.group(0), "B", "financial_disclosure"))
            continue
        if key in labels:
            if "RESTATED CONSOLIDATED STATEMENT OF ASSETS AND LIABILITIES" not in text.upper():
                continue
            if not all(x in text for x in ("2026", "2025", "2024", "Million of Indian Rupees")):
                continue
            match = re.search(r"(?im)^" + labels[key] + r"\s+\d+\s+" +
                              r"\s+".join([number] * 4), text)
            if not match:
                continue
            raw = match.groups()[periods.index(task.period)]
        else:
            if not all(x in text for x in ("Top", "customers", "Fiscal 2026", "Fiscal 2025", "Fiscal 2024")):
                continue
            match = re.search(r"Top\s+10\s+customers\s+" +
                              r"\s+".join([number] * 8), text, re.I)
            if not match:
                continue
            raw = match.groups()[periods.index(task.period) * 2]
        hits.append(Candidate(parse_indian_number(raw), "INR million", task.period, task.basis,
                              task.document_id, page.pdf_page_no, match.group(0), "B", "financial_disclosure"))
    return hits[0] if len(hits) == 1 else None


def offer_contacts_candidate(task, pages):
    """Read named intermediaries from the labelled RHP contact blocks."""
    key = task.field.field_key
    if key not in {"lead_managers", "registrar"} or task.period:
        return None
    for page in pages:
        text = page.text
        if page.pdf_page_no != 2 or "BOOK RUNNING LEAD MANAGERS" not in text:
            continue
        if key == "lead_managers":
            block = text.split("TELEPHONE AND E-MAIL", 1)[-1].split("REGISTRAR TO THE OFFER", 1)[0]
        else:
            block = text.split("REGISTRAR TO THE OFFER", 1)[-1].split("BID/OFFER PERIOD", 1)[0]
        names = [line.strip() for line in block.splitlines()
                 if re.fullmatch(r"[A-Za-z][A-Za-z &().-]+ Limited", line.strip())]
        if names and (key != "registrar" or len(names) == 1):
            return Candidate(" / ".join(names), "text", task.period, task.basis,
                             task.document_id, page.pdf_page_no, " / ".join(names), "B", "offer_contacts")
    return None
