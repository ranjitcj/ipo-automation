from decimal import Decimal
from functools import lru_cache
from pathlib import Path
import logging

import yaml

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _scores():
    path = Path(__file__).resolve().parents[2] / "config_data" / "extraction_confidence.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if data["schema_version"] != 1:
        raise ValueError("Unsupported confidence configuration")
    return {k: Decimal(str(v)) for k, v in data.items() if k != "schema_version"}


def score_confidence(route_agreement: bool | None, arithmetic_ok: bool | None = None,
                     source_rank: int = 0, ocr_used: bool = False) -> Decimal:
    scores = _scores()
    if route_agreement is False:
        score = scores["conflict"]
    elif route_agreement is True:
        score = scores["agreement_arithmetic_ok"] if arithmetic_ok is True else scores["agreement"]
    elif route_agreement is None:
        score = scores["single_route"]
    else:
        logger.warning("Unknown confidence combination")
        score = scores["conflict"]
    if source_rank > 0:
        score -= scores["lower_source_penalty"]
    if ocr_used:
        score = min(score, scores["ocr_cap"])
    return max(Decimal("0"), min(Decimal("1"), score))
