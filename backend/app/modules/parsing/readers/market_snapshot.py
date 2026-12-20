"""Read historical IPO Matrix GMP rows from a saved market snapshot."""
import re
from datetime import datetime
from decimal import Decimal

_URL = re.compile(r"https?://(?:www\.)?ipomatrix\.com/ipo/[^\s]+", re.I)
_DAY = re.compile(r"\d{2}-\d{2}-\d{4}")
_MONEY = re.compile(r"₹\s*(-?[\d,]+(?:\.\d+)?)")
_UPDATED = re.compile(r"\d{2}-[A-Za-z]{3}-\d{4}\s+\d{1,2}:\d{2}")


def read_ipomatrix_gmp(pages):
    """Return the latest dated historical observation, preserving its citation."""
    observations = []
    for page, text in pages:
        url = _URL.search(text)
        if not url or "IPO GMP Trend" not in text or "GMP Date" not in text:
            continue
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        for i, line in enumerate(lines):
            if not _DAY.fullmatch(line):
                continue
            block = []
            for following in lines[i+1:i+11]:
                if _DAY.fullmatch(following):
                    break
                block.append(following)
                if _UPDATED.fullmatch(following):
                    break
            if not block or not _UPDATED.fullmatch(block[-1]):
                continue
            amounts = [_MONEY.fullmatch(v) for v in block]
            amounts = [m for m in amounts if m]
            if len(amounts) != 3:
                continue
            try:
                day = datetime.strptime(line, "%d-%m-%Y").date()
                updated = datetime.strptime(block[-1], "%d-%b-%Y %H:%M")
                price = Decimal(amounts[0].group(1).replace(",", ""))
                gmp = Decimal(amounts[1].group(1).replace(",", ""))
            except ValueError:
                continue
            if updated.date() != day or price <= 0:
                continue
            observations.append((updated, gmp, page, url.group(0), " ".join([line, *block])))
    if not observations:
        return None
    latest = max(row[0] for row in observations)
    matches = [row for row in observations if row[0] == latest]
    if len({row[1] for row in matches}) != 1:
        return None
    return matches[0]


def issuer_matches(url, issuer_name):
    from urllib.parse import urlparse
    words = re.findall(r"[a-z0-9]+", issuer_name.casefold())
    while words and words[-1] in {"limited", "ltd", "private", "pvt"}:
        words.pop()
    parts = urlparse(url).path.strip("/").split("/")
    return bool(words and len(parts) >= 2 and parts[0].casefold() == "ipo"
                and parts[1].casefold().startswith("-".join(words) + "-"))
