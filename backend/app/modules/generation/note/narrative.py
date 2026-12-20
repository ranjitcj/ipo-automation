from dataclasses import dataclass
from .number_guard import number_guard

@dataclass(frozen=True)
class NarrativeBlock:
    text: str
    tag: str
    prompt_version: str = "deterministic_v1"
    model_version: str = "none"

def generate_narrative(payload, *, client=None, model_version="none"):
    fallback = NarrativeBlock("", "FACT")
    if not client or not payload.plan.narrative or payload.plan.binding in {"policy","limits"}:
        return fallback
    # Only public facts are eligible for external generation.
    facts = tuple(f for f in payload.facts if f.tag == "FACT" and f.source.startswith("RHP "))
    if not facts:
        return fallback
    for _ in range(2):
        try:
            text = client(facts)
        except Exception:
            return NarrativeBlock("", "LOW_CONFIDENCE")
        if number_guard(text, facts).ok:
            return NarrativeBlock(text, "AI", "grounded_v1", model_version)
    return NarrativeBlock("", "LOW_CONFIDENCE")
