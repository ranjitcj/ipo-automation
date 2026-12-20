"""Read allocation tables and listed-peer ratios from PDF text pages."""
import re
from decimal import Decimal

from app.core.numeric import parse_indian_number

NUM = r"[0-9][0-9,]*(?:\.\d+)?"
ROW = re.compile(
    rf"(?m)^[ \t]*(\d+)\.[ \t]*(.*?)\n[ \t]*({NUM})[ \t]*\n"
    rf"[ \t]*({NUM})%[ \t]*\n[ \t]*({NUM})[ \t]*\n[ \t]*({NUM})[ \t]*(?:\n|$)",
    re.S,
)


def allocation_rows(pages):
    """Read numbered rows, retaining page citations and checking each amount."""
    rows = []
    for page, text in pages:
        for m in ROW.finditer(text):
            name = " ".join(m.group(2).split())
            # A row must start at its numbered entry, without intervening headers.
            if not name or len(name) > 250 or re.search(r"(?m)^\s*\d+\.", m.group(2)):
                continue
            shares, pct, price, amount = map(parse_indian_number, m.groups()[2:])
            if shares <= 0 or price <= 0 or shares * price != amount:
                continue
            rows.append(dict(number=int(m.group(1)), name=name, shares=shares,
                             price=price, amount=amount, page=page))
    return rows


def anchor_tables(pages, top_n=5):
    """Use the first table for ranking and the disclosed category tables for totals."""
    if top_n < 1:
        raise ValueError("top_n must be positive")
    pages = list(pages)
    full = "\n".join(text for _, text in pages)
    first_total = re.search(r"(?m)^[ \t]*TOTAL[ \t]*$", full)
    mf_start = full.find("Set forth below is the scheme-wise details")
    if not first_total or mf_start < 0:
        raise ValueError("Anchor category headings missing")
    life_start = full.find("Out of the total allocation of", mf_start)
    end = full.find("All capitalized terms", life_start)
    if life_start < 0 or end < 0:
        raise ValueError("Anchor category headings incomplete")
    def section_rows(start, stop):
        result, offset = [], 0
        for page, text in pages:
            lo, hi = max(start - offset, 0), min(stop - offset, len(text))
            if hi > lo:
                result.extend(allocation_rows([(page, text[lo:hi])]))
            offset += len(text) + 1
        return result
    main = section_rows(0, first_total.start())
    mf = section_rows(mf_start, life_start)
    life = section_rows(life_start, end)
    if not main or not mf or not life:
        raise ValueError("Incomplete anchor allocation tables")
    total = sum(r["shares"] for r in main)
    if [r["number"] for r in main] != list(range(1, len(main) + 1)):
        raise ValueError("Anchor investor rows are incomplete")
    stated = re.search(r"(?m)^[ \t]*TOTAL[ \t]*\n[ \t]*([0-9][0-9,]*)", full)
    if not stated or total != parse_indian_number(stated.group(1)):
        raise ValueError("Anchor shares do not reconcile to stated total")
    mf_total = sum(r["shares"] for r in mf)
    life_total = sum(r["shares"] for r in life)
    if mf_total + life_total > total:
        raise ValueError("Category allocations exceed anchor total")
    # Cross-check repeated category totals against the main table by amount.
    from collections import Counter
    main_amounts = Counter(r["amount"] for r in main)
    category_amounts = Counter(r["amount"] for r in mf + life)
    if category_amounts - main_amounts:
        raise ValueError("Category rows do not reconcile with main allocations")
    ranked = sorted(main, key=lambda r: (-r["amount"], r["number"]))
    n = min(top_n, len(ranked))
    return {
        "total_shares": total,
        "categories": {"domestic_mutual_funds": mf_total, "life_insurance": life_total,
                       "other": total - mf_total - life_total},
        "top_n": n, "top_n_amount_inr": sum(r["amount"] for r in ranked[:n]),
        "ranked": ranked, "pages": sorted({r["page"] for r in main + mf + life}),
    }


def listed_peers(pages):
    """Read the listed-peer comparison, preserving NA and the closing-price date."""
    matches = []
    pattern = re.compile(
        rf"(?m)^([^\n]+(?:\n[^\n]+){{0,5}}?)\n(Standalone|Consolidated)\s*\n"
        rf"\s*({NUM})\s*\n\s*({NUM})\s*\n\s*({NUM}|NA)\s*\n"
        rf"\s*({NUM}|NA)\s*\n\s*({NUM}|NA)\s*\n\s*({NUM}|NA)\s*\n"
        rf"\s*({NUM}|NA)\s*\n\s*({NUM}|NA)"
    )
    for page, text in pages:
        if "Comparison of accounting ratios with listed industry peers" not in text:
            continue
        table = text.split("Comparison of accounting ratios with listed industry peers", 1)[1].split("Source:", 1)[0]
        date = re.search(r"Closing\s+price\s+as\s+on\s+([A-Za-z]+\s+\d{1,2},\s*\d{4})", table, re.I)
        year = re.search(r"Financial Year ending March 31,\s*(\d{4})", text, re.I)
        if not date or not year:
            continue
        for m in pattern.finditer(table):
            name = " ".join(m.group(1).split())
            if name == "Our Company" or not name.endswith(("Limited", "Ltd.")):
                continue
            vals = [None if v == "NA" else parse_indian_number(v) for v in m.groups()[2:]]
            revenue, face, price, pe, basic, diluted, ronw, nav = vals
            matches.append(dict(name=name, basis=m.group(2), revenue_inr_million=revenue,
                face_value=face, closing_price=price, pe=pe, basic_eps=basic,
                diluted_eps=diluted, ronw_percent=ronw, nav=nav,
                price_date=" ".join(date.group(1).split()), financial_period="FY" + year.group(1)[-2:], page=page))
    if not matches or len({r["name"] for r in matches}) != len(matches):
        raise ValueError("Listed peer table missing or ambiguous")
    return matches
