"""Rubric measurements. Ground truth must be independently cited."""
from dataclasses import dataclass
from decimal import Decimal
from app.core.units import normalize_unit

@dataclass(frozen=True)
class Accuracy:
    total: int
    correct: int
    critical_total: int
    critical_correct: int
    misses: tuple
    @property
    def percent(self):
        return Decimal(100)*self.correct/self.total if self.total else None
    @property
    def critical_percent(self):
        return Decimal(100)*self.critical_correct/self.critical_total if self.critical_total else None

def extraction_accuracy(truth, extracted, critical_keys):
    actual={(r["field_key"],r["period"]):r for r in extracted}
    misses=[]
    correct=critical_total=critical_correct=0
    for t in truth:
        critical=t.field_key in critical_keys
        critical_total+=critical
        r=actual.get((t.field_key,t.period))
        ok=False
        if r and r.get("value") is not None:
            try:
                if isinstance(t.value, str):
                    value = " ".join(str(r["value"]).split()).casefold()
                    matches = r["unit"] == t.unit and value == " ".join(t.value.split()).casefold()
                else:
                    value=normalize_unit(Decimal(str(r["value"])),r["unit"],t.unit)
                    matches = value == t.value
                ok=matches and r.get("page")==t.page and r.get("file")==t.file
            except (ValueError, ArithmeticError, KeyError):
                pass
        correct+=ok
        critical_correct+=bool(ok and critical)
        if not ok:
            misses.append((t.field_key,t.period,r))
    return Accuracy(len(truth),correct,critical_total,critical_correct,tuple(misses))

def untraced_facts(facts):
    return [f for f in facts if f.tag in {"FACT","CALC","REVIEWER"} and
            (not f.source or not __import__("re").search(r"p\.\s*\d+",f.source))]

def metric_mismatches(actual, expected, tolerance=Decimal(".01")):
    return [(key,actual.get(key),value) for key,value in expected.items()
            if actual.get(key) is None or abs(actual[key]-value)>tolerance]


def structured_accuracy(expected, rows):
    """Compare dimensioned outputs with independently transcribed source values."""
    import json
    actual = {(r["field_key"], r["file"], r["page"]): r for r in rows}
    def matches(want, got):
        if isinstance(want, dict):
            return isinstance(got, dict) and all(k in got and matches(v, got[k]) for k, v in want.items())
        if isinstance(want, list):
            return isinstance(got, list) and len(want) == len(got) and all(matches(a, b) for a, b in zip(want, got))
        if isinstance(want, str):
            try:
                return Decimal(want) == Decimal(str(got))
            except (ArithmeticError, ValueError):
                return want == got
        return want == got
    passed, misses = [], []
    for key, item in expected.items():
        row = actual.get((key, item["file"], item["page"]))
        try:
            ok = row is not None and matches(item["expected"], json.loads(row["value"]))
        except (TypeError, ValueError):
            ok = False
        (passed if ok else misses).append(key)
    return {"total": len(expected), "correct": len(passed), "passed": passed, "misses": misses}


def mandatory_measurement(truth, scalar_result, structured_result):
    """Report measured accuracy and unresolved catalogue slots separately."""
    from tests.fixtures.tonbo.applicability import applicability_report
    verified = [(key, "N/A") for key in structured_result["passed"]]
    inventory = applicability_report(truth, structured_verified=verified)
    applicable = inventory["total_slots"] - inventory["counts"].get("NOT_APPLICABLE", 0)
    unresolved = inventory["unresolved_slots"]
    measured = scalar_result.total + structured_result["total"]
    correct = scalar_result.correct + structured_result["correct"]
    return {"scope": "all extracted catalogue field-period slots",
            "applicable_slots": applicable, "verified_slots": inventory["verified_slots"],
            "unresolved_slots": unresolved, "counts": inventory["counts"],
            "measured_values": measured, "correct_values": correct,
            "measured_accuracy_percent": str(Decimal(100) * correct / measured) if measured else None,
            "full_accuracy_percent": str(Decimal(100) * correct / measured)
                if measured and not unresolved else None}
