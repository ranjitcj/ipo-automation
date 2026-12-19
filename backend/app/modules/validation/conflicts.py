from collections import defaultdict
from decimal import Decimal

from app.core.units import normalize_unit
from app.modules.validation.config import load_rules
from app.modules.validation.hierarchy import rank_source, UnknownDocumentType
from app.modules.validation.models import Conflict


def _rank(source, rules, catalogue=None):
    try:
        return rank_source(source.document_type, field_key=source.field_key, rules=rules, catalogue=catalogue)
    except UnknownDocumentType:
        return None


def _different(a, b, rules):
    if a.value is None or b.value is None:
        return False, None
    if not isinstance(a.value, Decimal) or not isinstance(b.value, Decimal):
        return str(a.value).strip().casefold() != str(b.value).strip().casefold(), None
    try:
        bv = normalize_unit(b.value, b.unit, a.unit)
    except ValueError:
        return True, None
    gap = abs(a.value - bv)
    scale = max(abs(a.value), abs(bv))
    relative = gap / scale if scale else Decimal(0)
    pa = a.precision if a.precision is not None else max(0, -a.value.as_tuple().exponent)
    pb = b.precision if b.precision is not None else max(0, -b.value.as_tuple().exponent)
    # One displayed increment, in the first source's unit.
    step_a = Decimal(1).scaleb(-pa)
    step_b = normalize_unit(Decimal(1).scaleb(-pb), b.unit, a.unit)
    tolerance = max(scale * Decimal(rules["relative_tolerance"]),
                    max(step_a, step_b) * Decimal(rules["precision_tolerance"]))
    return gap > tolerance, relative


def conflicts_for(evidence, *, rules=None, catalogue=None):
    rules = rules or load_rules()
    groups = defaultdict(list)
    for item in evidence:
        if item.value is not None:
            groups[(item.field_key, item.period, item.basis)].append(item)
    results = []
    for (key, period, basis), sources in groups.items():
        # Both independent routes from the same document are evidence too.
        gaps = []
        conflict = False
        for i, a in enumerate(sources):
            for b in sources[i+1:]:
                different, gap = _different(a, b, rules)
                conflict |= different
                if different and gap is not None:
                    gaps.append(gap)
        if conflict:
            ranks = tuple(_rank(s, rules, catalogue) for s in sources)
            best = min((r for r in ranks if r is not None), default=None)
            preferred = [s for s, r in zip(sources, ranks) if r == best] if best is not None else []
            ids = {s.document_id for s in preferred}
            suggestion = next(iter(ids)) if len(ids) == 1 and len({(s.value, s.unit) for s in preferred}) == 1 else None
            results.append(Conflict(key, period, basis, tuple(sources), ranks, suggestion,
                                    max(gaps) if gaps else None))
    return results


def detect_conflicts(case_id, *, session, rules=None):
    from app.modules.validation.repository import load_evidence
    return conflicts_for(load_evidence(session, case_id), rules=rules)
