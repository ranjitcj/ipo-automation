"""Extract corporate governance disclosures from a prospectus text layer."""
import re


def _clean(text):
    return " ".join(text.split())


def _name_key(text):
    return _clean(text).casefold().replace("\u2019", "'")


def governance_disclosures(pages):
    """Return cited draft board, promoter and office disclosures from numbered pages.

    Pages are (PDF page number, text) pairs. Ambiguous tables are left for review.
    """
    pages = sorted(pages)
    if not pages:
        return {}
    result = {"directors": [], "promoters": [], "offices": {}}
    cover = next((text for no, text in pages if no == 1), "")
    if re.search(r"RED\s+HERRING\s+PROSPECTUS", cover, re.I):
        m = re.search(r"OUR\s+PROMOTERS\s*:\s*([^\n]+)", cover, re.I)
        if m:
            names = re.split(r",\s*|\s+AND\s+", m.group(1), flags=re.I)
            result["promoters"] = [_clean(n) for n in names if _clean(n)]
        if re.search(r"REGISTERED\s+OFFICE\s+CORPORATE\s+OFFICE", cover, re.I):
            addresses = re.findall(r"No\.?\s*\d+[^\n]*(?:\n[^\n]*){0,12}?Karnataka,?\s+India", cover, re.I)
            if len(addresses) == 2:
                result["offices"] = dict(zip(("Registered office", "Corporate office"), map(_clean, addresses)))
    section = []
    active = False
    for no, text in pages:
        if re.search(r"(?im)^\s*OUR MANAGEMENT\s*$", text):
            active = True
        if active:
            section.append((no, text))
            if re.search(r"Brief profiles of our Directors", text, re.I):
                break
    if not section:
        return result
    for no, text in section:
        for m in re.finditer(r"(?m)^\s*\d{1,2}\.\s*\n\s*([^\n]{3,100})\s*\n\s*Designation:\s*(.*?)\s*Address:", text, re.S):
            name, role = _clean(m.group(1)), _clean(m.group(2))
            if len(role) <= 140:
                result["directors"].append({"name": name, "role": role, "page": no,
                    "promoter": _name_key(name) in {_name_key(n) for n in result["promoters"]},
                    "qualifications": [], "experience": []})
    # Biographies are bounded by the profiles heading and the next section.
    bio_pages = []
    in_bio = False
    for no, text in pages:
        match = re.search(r"Brief profiles of our Directors", text, re.I)
        if match:
            in_bio = True
            text = text[match.end():]
        if in_bio:
            end = re.search(r"Relationship between Directors, Key Managerial Personnel", text, re.I)
            bio_pages.append((no, text[:end.start()] if end else text))
            if end:
                break
    for director in result["directors"]:
        name = director["name"]
        for no, text in bio_pages:
            normal = _clean(text)
            match = re.search(re.escape(name) + r"\s+(?:is|has|holds)\b", normal, re.I)
            if not match:
                continue
            body = normal[match.end():]
            ends = [m.start() for d in result["directors"] if d["name"] != name
                    for m in [re.search(re.escape(d["name"]) + r"\s+(?:is|has|holds)\b", body, re.I)] if m]
            body = body[:min(ends)] if ends else body
            for sentence in re.split(r"(?<=[.!?])\s+", body):
                if re.search(r"\b(holds|degree|qualified chartered accountant|passed the final examination)\b", sentence, re.I):
                    director["qualifications"].append((sentence.strip(), no))
                elif re.search(r"\b(years of experience|previously associated)\b", sentence, re.I):
                    director["experience"].append((sentence.strip(), no))
            break
    return result
