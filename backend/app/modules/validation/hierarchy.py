from functools import lru_cache

from app.modules.validation.config import load_rules


class UnknownDocumentType(ValueError):
    pass


@lru_cache(maxsize=1)
def _catalogue():
    from app.modules.calculation.field_catalogue import load_field_catalogue
    from app.modules.extraction.planner import DEFAULT_CATALOGUE
    return load_field_catalogue(DEFAULT_CATALOGUE)


def rank_source(document_type, *, field_key=None, rules=None, catalogue=None):
    rules = rules or load_rules()
    name = document_type.upper().replace(" ", "_").replace("-", "_")
    name = {"NSE": "NSE_ISSUE_INFO", "PREVIOUS_NOTE": "PREVIOUS_NOTE"}.get(name, name)
    definition = (catalogue or _catalogue()).fields.get(field_key) if field_key else None
    overrides = dict(definition.source_ranks) if definition else {}
    overrides = {**rules.get("field_source_ranks", {}).get(field_key, {}), **overrides}
    rank = overrides.get(name, rules["source_ranks"].get(name))
    if rank is None:
        raise UnknownDocumentType(document_type)
    return int(rank)
