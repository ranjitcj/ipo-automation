from functools import lru_cache
from pathlib import Path

import yaml

DEFAULT_RULES = Path(__file__).resolve().parents[2] / "config_data" / "validation_rules.yaml"


@lru_cache(maxsize=8)
def load_rules(path=DEFAULT_RULES):
    rules = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(rules, dict) or rules.get("schema_version") != 1:
        raise ValueError("Unsupported validation rules")
    return rules
