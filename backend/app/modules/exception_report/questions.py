"""Deterministic, cited management questions derived from review prompts."""
from dataclasses import dataclass
from app.modules.exception_report.red_flags import load_rules, _cited


@dataclass(frozen=True)
class Question:
    text: str
    source_page: str
    source_refs: tuple[dict, ...] = ()


def generate_management_questions(red_flags):
    templates = {r["id"]: r["question"] for r in load_rules()}
    questions, seen = [], set()
    for flag in red_flags:
        key = (flag.rule_id, flag.period)
        refs = tuple(r for r in flag.source_refs if _cited(r))
        if flag.status != "FLAGGED" or key in seen or not refs or flag.rule_id not in templates:
            continue
        seen.add(key)
        ref = refs[0]
        page = str(ref.get("location") or ref.get("page") or ref.get("source_page"))
        questions.append(Question(templates[flag.rule_id], page, refs))
        if len(questions) == 10:
            break
    return questions
