from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re

@dataclass(frozen=True)
class GuardResult:
    ok: bool
    offending: tuple

def number_guard(text, allowed_facts):
    allowed = []
    for fact in allowed_facts:
        try:
            allowed.append(Decimal(str(getattr(fact,"value",fact)).replace(",","")))
        except InvalidOperation:
            continue
        period = getattr(fact,"period","")
        allowed.extend(Decimal(n) for n in re.findall(r"\d+",str(period)))
    bad = []
    for match in re.finditer(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", text):
        n = Decimal(match.group().replace(",",""))
        if not any(abs(n-a) <= Decimal(".005") for a in allowed):
            bad.append(match.group())
    return GuardResult(not bad, tuple(bad))
