"""Inspect reference-only files and reconcile them without changing system facts."""
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import re
from uuid import uuid4

from sqlalchemy import select

from app.core.numeric import parse_indian_number
from app.core.periods import parse_period, UnparseablePeriod
from app.core.units import normalize_unit
from app.db.models.document import DocumentModel
from app.db.models.metric import CalculatedMetricModel
from app.db.models.reference import ReferenceReconciliationModel
from app.modules.exception_report.service import ExceptionWriter
from app.modules.validation.reference_reader import (
    ReferenceBlock, ReferenceCell, ReferenceLocation, read_reference,
)
from app.modules.validation.repository import load_evidence


@dataclass(frozen=True)
class SourceDefect:
    code: str
    document_id: str
    location: ReferenceLocation
    message: str
    related: tuple[ReferenceLocation, ...] = ()


@dataclass(frozen=True)
class ReferenceValue:
    metric: str
    period: str
    value: Decimal
    unit: str
    location: ReferenceLocation
    kind: str


@dataclass(frozen=True)
class ReconItem:
    metric: str
    period: str
    system: Decimal | None
    reference: Decimal | None
    difference: Decimal | None
    status: str
    unit: str | None
    reference_unit: str | None
    system_refs: tuple[dict, ...]
    reference_refs: tuple[ReferenceLocation, ...]
    reference_validated: bool = False


# Aliases identify labels only. Values from these files never enter the field repository.
_SPECS = {
    "pat_margin": ("percent", ("PAT margin", "profit after tax margin")),
    "ebitda_margin": ("percent", ("EBITDA margin",)),
    "eps_pat_over_post_issue_shares": ("rupees_per_share",
        ("diluted EPS", "diluted earnings per share", "earnings per share", "EPS")),
    "closing_net_worth": ("INR crore", ("total equity", "net worth")),
    "price_to_book": ("ratio", ("price to book", "price-to-book", "P/B", "P/BV")),
    "current_exposure": ("INR crore", ("current capital market exposure",
        "current capital-market exposure", "capital market exposure", "current exposure")),
    "nav_per_share": ("rupees_per_share", ("NAV per share", "book value per share", "NAV")),
    "pe_working_basis": ("ratio", ("P/E", "price to earnings", "price-to-earnings")),
}
_PERIOD = re.compile(r"\b(?:Q[1-4]\s*FY\s*(?:20)?\d{2}|FY\s*(?:20)?\d{2}|"
                     r"[1-9]\s*M\s*[A-Za-z]{3,9}[- ]\d{2,4})\b", re.I)
_NUM = re.compile(r"(?<![\w.,])\(?[+-]?\d[\d,]*(?:\.\d+)?\)?(?:\s*[%xX])?(?![\w.,])")
_CELL_NUM = re.compile(r"^\s*(?:INR|Rs\.?|₹)?\s*(\(?[+-]?\d[\d,]*(?:\.\d+)?\)?)"
                       r"\s*(?:%|x|X|crores?|lakhs?|million)?\s*$", re.I)
_ROLE = r"(?:independent director|non.executive director|executive director|managing director|whole.time director|chairperson|chairman|director)"
_NAME_ROLE = re.compile(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})\s*(?:[-–—,:|]|\bis\b)\s*(" + _ROLE + r")\b", re.I)
_TOLERANCE = Decimal("0.01")


def _norm(text):
    return " ".join(re.findall(r"[a-z0-9]+", str(text).casefold()))


def _period(text):
    match = _PERIOD.search(text or "")
    return match.group().strip() if match else ""


def _period_id(label):
    if not label:
        return None
    try:
        p = parse_period(label)
        return (p.kind, p.end_date, p.months)
    except UnparseablePeriod:
        return label.casefold()


def _number(text):
    m = _CELL_NUM.fullmatch(text or "")
    if not m:
        return None
    try:
        value = parse_indian_number(m[1])
        return value if isinstance(value, Decimal) else None
    except ValueError:
        return None


def _numbers(text):
    text = _PERIOD.sub(" ", text)
    result = []
    for m in _NUM.finditer(text):
        value = _number(m.group().strip())
        if value is not None:
            result.append(value)
    return result


def _specs(extra=()):
    specs = dict(_SPECS)
    for key in extra:
        if key not in specs:
            specs[key] = (None, (key.replace("_", " "),))
    return specs


def _label(text, specs):
    matches = []
    for key, (_, aliases) in specs.items():
        for alias in aliases:
            m = re.search(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", text, re.I)
            if m:
                prefix = text[:m.start()].casefold().strip()
                suffix = text[m.end():].casefold().strip()
                if alias == "net worth" and (prefix.endswith(("average", "return on", "bank"))
                                              or suffix.startswith("per share")):
                    continue
                if alias == "total equity" and suffix.startswith("shares"):
                    continue
                matches.append((len(alias), m.start(), m.end(), key))
    if not matches:
        return None
    # Prefer the longest label, and reject a cell containing two separate metric labels.
    matches.sort(reverse=True)
    _, start, end, key = matches[0]
    if any(k != key and (e <= start or s >= end) for _, s, e, k in matches[1:]):
        return None
    return key, end


def _unit(text, default):
    if default in {"percent", "ratio", "rupees_per_share"}:
        return default
    m = re.search(r"(?:INR|Rs\.?|₹)\s*(?:in\s*)?(crores?|lakhs?|million|thousands?)\b",
                  text or "", re.I)
    if m:
        word = m[1].casefold().rstrip("s")
        return "INR " + word
    return default


def reference_values(blocks, *, metric_keys=()):
    specs = _specs(metric_keys)
    found = []
    for block in blocks:
        column_periods = {}
        block_period = _period(block.name)
        for row in block.rows:
            if not row:
                continue
            labelled = [(i, cell, _label(cell.text, specs)) for i, cell in enumerate(row)]
            labelled = [(i, cell, match) for i, cell, match in labelled if match]
            if not labelled:
                headers = {i: _period(c.text) for i, c in enumerate(row) if _period(c.text)}
                if headers:
                    column_periods = headers
                continue
            for i, cell, (key, end) in labelled:
                default = specs[key][0]
                tail = cell.text[end:]
                inline = _numbers(tail)
                period = _period(cell.text) or block_period
                unit = _unit(cell.text + " " + block.name, default)
                if len(inline) == 1:
                    found.append(ReferenceValue(key, period, inline[0], unit or "",
                                                cell.location, "narrative"))
                elif not inline:
                    for j in range(i + 1, len(row)):
                        value = _number(row[j].text)
                        if value is not None:
                            found.append(ReferenceValue(key, column_periods.get(j) or period,
                                value, _unit(row[j].text + " " + cell.text + " " + block.name, default) or "",
                                row[j].location, "table"))
                        elif _label(row[j].text, specs):
                            break
    return tuple(dict.fromkeys(found))


def _duplicate_columns(block):
    result = []
    for i, row in enumerate(block.rows):
        headers = [_norm(c.text) for c in row]
        eps = next((j for j, h in enumerate(headers) if h == "eps" or h.startswith(("eps ", "earnings per share"))), None)
        ronw = next((j for j, h in enumerate(headers) if h == "ronw" or h.startswith(("ronw ", "return on net worth"))), None)
        if eps is None or ronw is None:
            continue
        pairs = []
        for data in block.rows[i + 1:]:
            if len(data) <= max(eps, ronw) or not any(c.text for c in data):
                break
            a, b = _number(data[eps].text), _number(data[ronw].text)
            if a is None or b is None:
                break
            pairs.append((a, b, data[eps].location, data[ronw].location))
        if len(pairs) >= 2 and all(a == b for a, b, _, _ in pairs):
            result.append(("DUPLICATE_COLUMN", pairs[0][3],
                "RoNW equals EPS for every peer row",
                tuple(loc for _, _, a, b in pairs for loc in (a, b))))
    return result


def _reference_price_band(blocks):
    for block in blocks:
        for row in block.rows:
            text = " ".join(c.text for c in row)
            m = re.search(r"\bprice\s*band\b[^\d]{0,25}(\d{2,4}(?:\.\d+)?)\s*[-??to]+\s*(\d{2,4}(?:\.\d+)?)", text, re.I)
            if m:
                return (Decimal(m[1]), Decimal(m[2]))
    return ()


def scan_reference(blocks, *, known_prices=()):
    defects = []
    known_prices = tuple(known_prices)
    if len(known_prices) < 2:
        band = _reference_price_band(blocks)
        if band and (not known_prices or min(band) <= known_prices[0] <= max(band)):
            known_prices = band
    def add(code, loc, message, related=()):
        defects.append(SourceDefect(code, loc.document_id, loc, message, tuple(related)))

    for block in blocks:
        for row in block.rows:
            for cell in row:
                if "#REF!" in (cell.raw + " " + cell.text).upper():
                    add("REF_ERROR", cell.location, "Spreadsheet reference error (#REF!)")
                # Price-labelled QIB/full-book captions can retain a prior issue's price.
                patterns = (
                    r"(?<![\d.,])(?:₹\s*|Rs\.?\s*|INR\s*)?(\d{2,4}(?:\.\d+)?)\s*[-:–]?\s*(?:QIB|full[\s-]*book)\b",
                    r"\b(?:QIB|full[\s-]*book)\s*(?:at|@|price\s*[:=]?)\s*(?:₹|Rs\.?|INR)?\s*(\d{2,4}(?:\.\d+)?)\b",
                )
                prices = tuple(known_prices)
                if len(prices) >= 2:
                    for pattern in patterns:
                        for m in re.finditer(pattern, cell.text, re.I):
                            v = Decimal(m[1])
                            if v < min(prices) - _TOLERANCE or v > max(prices) + _TOLERANCE:
                                add("STALE_LABEL", cell.location,
                                    "QIB/full-book caption is outside the current price band")
        for code, loc, message, related in _duplicate_columns(block):
            add(code, loc, message, related)
    values = reference_values(blocks)
    pe = [v for v in values if v.metric == "pe_working_basis"]
    for i, a in enumerate(pe):
        for b in pe[i + 1:]:
            if (a.kind != b.kind and a.location != b.location
                and (not a.period or not b.period or _period_id(a.period) == _period_id(b.period))
                and abs(a.value - b.value) > _TOLERANCE):
                add("INCONSISTENT_PE", a.location, "P/E narrative and table disagree", (b.location,))
    roles = defaultdict(list)
    for block in blocks:
        for row in block.rows:
            for cell in row:
                for m in _NAME_ROLE.finditer(cell.text):
                    roles[_norm(m[1])].append((_norm(m[2]), cell.location))
            if len(row) >= 2 and re.fullmatch(_ROLE, row[1].text, re.I):
                roles[_norm(row[0].text)].append((_norm(row[1].text), row[1].location))
    for name, entries in roles.items():
        if not name:
            continue
        for i, (role, loc) in enumerate(entries):
            for other, other_loc in entries[i + 1:]:
                if role != other and loc != other_loc:
                    add("DIRECTOR_DESIGNATION", loc, "Different director designations for " + name, (other_loc,))
    return tuple(dict.fromkeys(defects))


def _documents(session, case_id):
    docs = session.scalars(select(DocumentModel).where(
        DocumentModel.case_id == case_id, DocumentModel.reference_only.is_(True)))
    from app.modules.workflow.document_lifecycle import active_documents
    docs = active_documents(session, case_id, docs)
    allowed = {"EXPECTED_WORKING", "EXPECTED_IC_NOTE", "IC_NOTE", "PREVIOUS_NOTE"}
    return [d for d in docs if d.doc_type.upper() in allowed or
            re.search(r"\b(?:working|ic[\s_-]*note)\b", d.file_name.replace("_", " "), re.I)]


def _read_documents(session, case_id):
    data, failures = {}, []
    for doc in _documents(session, case_id):
        try:
            data[doc.id] = (doc, read_reference(doc, session))
        except Exception as exc:
            loc = ReferenceLocation(doc.id, doc.file_name, "document")
            failures.append(SourceDefect("UNREADABLE_REFERENCE", doc.id, loc,
                "Reference file could not be read (" + type(exc).__name__ + ")"))
            data[doc.id] = (doc, ())
    return data, failures


def _known_prices(session, case_id):
    values = defaultdict(set)
    for e in load_evidence(session, case_id):
        if (e.field_key in {"issue_price", "price_band_lower", "price_band_upper"}
            and isinstance(e.value, Decimal) and e.unit in {"rupees_per_share", "INR"}
            and e.status not in {"conflict", "not_available"}):
            values[e.field_key].add(e.value)
    lower, upper = values["price_band_lower"], values["price_band_upper"]
    if len(lower) == len(upper) == 1:
        return tuple(lower | upper)
    price = values["issue_price"]
    return tuple(price) if len(price) == 1 else ()


def detect_reference_defects(case_id, *, session, persist=True):
    data, defects = _read_documents(session, case_id)
    prices = _known_prices(session, case_id)
    for _, blocks in data.values():
        defects.extend(scan_reference(blocks, known_prices=prices))
    if persist:
        repo = ExceptionWriter(session)
        for d in defects:
            identity = sha256((d.code + "|" + d.location.location).encode()).hexdigest()[:20]
            repo.upsert(case_id=case_id, type="SOURCE_QUALITY",
                field_key=f"reference:{d.document_id}:{identity}", period_label="REFERENCE",
                message="Reference file quality: " + d.message, materiality="MEDIUM",
                details={"category": "reference file quality", "code": d.code},
                source_refs=[d.location.as_dict(), *(r.as_dict() for r in d.related)])
    return defects


def compare_reference(metric, period, system, reference, unit, system_refs=(), reference_refs=(),
                      *, reference_unit=None, reference_validated=False, tolerance=_TOLERANCE):
    diff = None
    status = "NOT_COMPARABLE"
    if system is not None and reference is not None and unit and reference_unit:
        try:
            normalized = normalize_unit(reference, reference_unit, unit)
            diff = system - normalized
            status = "MATCH" if abs(diff) <= tolerance else "REVIEW_REQUIRED"
        except ValueError:
            pass
    return ReconItem(metric, period, system, reference, diff, status, unit, reference_unit,
                     tuple(system_refs), tuple(reference_refs), reference_validated)


def _system_values(session, case_id):
    values = {}
    metrics = list(session.scalars(select(CalculatedMetricModel).where(
        CalculatedMetricModel.case_id == case_id).order_by(
            CalculatedMetricModel.computed_at, CalculatedMetricModel.version, CalculatedMetricModel.id)))
    metric_groups = defaultdict(list)
    for m in metrics:
        key = (m.formula_id, _period_id(m.period_label))
        metric_groups[key].append(m)
    for key, group in metric_groups.items():
        latest = group[-1]
        current = [m for m in group if m.run_id == latest.run_id]
        distinct = {(m.result, m.unit) for m in current if m.status != "BLOCKED" and m.result is not None}
        value, unit = next(iter(distinct)) if len(distinct) == 1 and all(m.status != "BLOCKED" for m in current) else (None, None)
        values[key] = (latest.period_label, value, unit,
                      tuple({"metric_id": m.id, "run_id": m.run_id} for m in current))
    grouped = defaultdict(list)
    for e in load_evidence(session, case_id):
        if e.field_key in {"closing_net_worth", "current_exposure"}:
            grouped[(e.field_key, _period_id(e.period))].append(e)
    for (key, period), entries in grouped.items():
        vals = {(e.value, e.unit) for e in entries if isinstance(e.value, Decimal)}
        refs = tuple({"field_id": e.field_id, "document_id": e.document_id, "page": e.page}
                     for e in entries)
        value, unit = next(iter(vals)) if len(vals) == 1 and all(e.status != "conflict" for e in entries) else (None, None)
        values.setdefault((key, period), (entries[0].period, value, unit, refs))
    return values


def reconcile_with_validated_working(case_id, *, session, validated_document_ids=(),
                                     persist=True, run_id=None):
    data, _ = _read_documents(session, case_id)
    if not data:
        return []
    system = _system_values(session, case_id)
    validated = set(validated_document_ids)
    items = []
    for doc_id, (_, blocks) in data.items():
        refs = reference_values(blocks, metric_keys=[key for key, _ in system])
        seen = set()
        for ref in refs:
            candidates = [(k, v) for k, v in system.items() if k[0] == ref.metric and
                          (not ref.period or k[1] == _period_id(ref.period))]
            # A missing period is usable only when the system has one matching period.
            matched = candidates[0][1] if len(candidates) == 1 else None
            period = matched[0] if matched else (ref.period or "N/A")
            key = (ref.metric, _period_id(period))
            seen.add(key)
            items.append(compare_reference(ref.metric, period, matched[1] if matched else None,
                ref.value, matched[2] if matched else None, matched[3] if matched else (),
                (ref.location,), reference_unit=ref.unit,
                reference_validated=doc_id in validated))
        for key, (period, value, unit, refs_system) in system.items():
            if key not in seen:
                items.append(compare_reference(key[0], period, value, None, unit, refs_system,
                    reference_validated=doc_id in validated))
        # Missing-reference rows still retain the document citation for persistence.
        for i, item in enumerate(items):
            if not item.reference_refs:
                from dataclasses import replace
                doc = data[doc_id][0]
                items[i] = replace(item, reference_refs=(ReferenceLocation(doc_id, doc.file_name, "document"),))
    if persist:
        run_id = run_id or str(uuid4())
        for item in items:
            session.add(ReferenceReconciliationModel(case_id=case_id, run_id=run_id,
                reference_document_id=item.reference_refs[0].document_id,
                metric=item.metric, period_label=item.period, system_value=item.system,
                reference_value=item.reference, difference=item.difference, unit=item.unit,
                reference_unit=item.reference_unit, status=item.status,
                reference_validated=item.reference_validated, system_refs=list(item.system_refs),
                reference_refs=[r.as_dict() for r in item.reference_refs]))
        session.flush()
    return items
