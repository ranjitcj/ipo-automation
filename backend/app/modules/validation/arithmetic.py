from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from app.core.periods import parse_period, periods_comparable, PeriodKind, UnparseablePeriod
from app.core.units import normalize_unit
from app.modules.validation.config import load_rules


@dataclass(frozen=True)
class ArithmeticFinding:
    name: str
    period: str
    basis: str
    status: str
    left: Decimal | None = None
    right: Decimal | None = None
    unit: str | None = None
    formula: str = ""


@dataclass(frozen=True)
class PeriodFlag:
    field_key: str
    periods: tuple[str, ...]
    flag: str


def arithmetic_findings(evidence, *, rules=None):
    rules = rules or load_rules()
    groups = defaultdict(lambda: defaultdict(list))
    for e in evidence:
        groups[(e.period, e.basis)][e.field_key].append(e)
    result = []
    tolerance = Decimal(rules["arithmetic_tolerance"])
    for (period, basis), fields in groups.items():
        for rule in rules["arithmetic"]:
            keys = [rule["total"], *rule["components"]]
            if not any(k in fields for k in keys):
                continue
            formula = rule["total"] + " = " + " + ".join(rule["components"])
            def unique(key, unit=None):
                values = set()
                for e in fields.get(key, []):
                    if isinstance(e.value, Decimal):
                        try:
                            values.add(normalize_unit(e.value, e.unit, unit) if unit else (e.value, e.unit))
                        except ValueError:
                            return None
                return next(iter(values)) if len(values) == 1 else None
            total = unique(keys[0])
            if total is None:
                result.append(ArithmeticFinding(rule["name"], period, basis, "NOT_CHECKABLE", formula=formula))
                continue
            left, unit = total
            components = [unique(k, unit) for k in keys[1:]]
            if any(v is None for v in components):
                result.append(ArithmeticFinding(rule["name"], period, basis, "NOT_CHECKABLE", formula=formula))
                continue
            right = sum(components, Decimal(0))
            if abs(left - right) > tolerance:
                result.append(ArithmeticFinding(rule["name"], period, basis, "FAIL", left, right, unit, formula))
    return result


def period_flags(evidence):
    by_key = defaultdict(list)
    for e in evidence:
        if e.value is not None:
            by_key[e.field_key].append(e)
    flags = []
    for key, entries in by_key.items():
        labels = tuple(sorted({e.period for e in entries}))
        if len({e.basis for e in entries}) > 1:
            flags.append(PeriodFlag(key, labels, "BASIS_CHANGE"))
        parsed = []
        for label in labels:
            try:
                parsed.append(parse_period(label))
            except UnparseablePeriod:
                pass
        if any(p.kind == PeriodKind.INTERIM for p in parsed) and any(p.kind == PeriodKind.ANNUAL for p in parsed):
            flags.append(PeriodFlag(key, labels, "INTERIM"))
    return flags


def check_arithmetic(case_id, *, session, rules=None):
    from app.modules.validation.repository import load_evidence
    return arithmetic_findings(load_evidence(session, case_id), rules=rules)


def check_period_consistency(case_id, *, session):
    from app.modules.validation.repository import load_evidence
    return period_flags(load_evidence(session, case_id))


def comparable(a, b):
    try:
        return periods_comparable(parse_period(a), parse_period(b))
    except UnparseablePeriod:
        return False
