"""Read explicitly labelled NSE subscription tables from indexed page text."""
import re
from decimal import Decimal

from app.core.numeric import parse_indian_number

_LABEL = re.compile(r"^(Qualified Institutional Buyers(?:\s*\(QIBs?\))?|Non Institutional Investors(?:\s*\(NIIs?\))?|Retail Individual Investors(?:\s*\(RIIs?\))?|Employees|Total)\s*(.*)$", re.I)
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_HEADER = re.compile(r"NO\s+OF\s+SHARES\s+(?:OFFERED|BID\s+FOR)|NO\s+OF\s+TIMES\s+OF\s+TOTAL", re.I)


def subscription_rows(pages):
    """Return only rows whose offered, bid and multiple figures reconcile.

    Pages must contain an NSE bid-table heading. OCR errors and incomplete
    rows are left for review rather than inferred from adjacent categories.
    """
    pages = list(pages)
    if not any(_HEADER.search(" ".join(text.split())) for _, text in pages):
        return []
    result = []
    names = ("QIB", "NII", "RII", "EMPLOYEE", "TOTAL")
    for page, text in pages:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        for i, line in enumerate(lines):
            match = _LABEL.fullmatch(line)
            if not match:
                continue
            label, tail = match.groups()
            category = next((name for name, prefix in zip(names, (
                "qualified institutional", "non institutional", "retail individual",
                "employees", "total")) if label.casefold().startswith(prefix)), None)
            if not category:
                continue
            parts = [tail]
            for following in lines[i+1:i+5]:
                if not re.fullmatch(r"[\d, .xX|]+", following):
                    break
                parts.append(following)
            raw = " ".join(parts)
            values = _NUMBER.findall(raw)
            if len(values) != 3:
                continue
            offered, bids, multiple = map(parse_indian_number, values)
            if offered <= 0 or bids < 0 or multiple < 0:
                continue
            # Published multiples are rounded to two decimals.
            if abs(bids / offered - multiple) > Decimal("0.01"):
                continue
            result.append(dict(category=category, offered=offered, bids=bids,
                               multiple=multiple, page=page, excerpt=line + " " + raw))
    if len({row["category"] for row in result}) != len(result):
        return []
    return result
