"""Optional provider-injected LLM route for public RHP pages."""
import json
import logging
import re
import unicodedata
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from app.core.numeric import parse_indian_number
from app.modules.extraction.models import Candidate

logger = logging.getLogger(__name__)
PROMPT_VERSION = "field_v1"
PROMPT_PATH = Path(__file__).parent / "prompts" / (PROMPT_VERSION + ".txt")


class LLMResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: str
    unit: str
    period: str
    basis: str
    page: int
    excerpt: str


def verify_excerpt_in_page(excerpt: str, page_text: str) -> bool:
    def normalise(text):
        text = unicodedata.normalize("NFKC", text).casefold().translate(str.maketrans("–—−", "---"))
        return " ".join(text.split())
    quote = normalise(excerpt)
    return bool(quote and quote in normalise(page_text))


def route_b_extract(task, page_texts, *, llm_enabled=False, client=None, document_type=None):
    if not llm_enabled or client is None or task.field.origin != "EXTRACTED" or document_type != "RHP":
        return None
    pages = {n: text for n, text in page_texts if n in task.page_range}
    if not pages:
        return None
    prompt = PROMPT_PATH.read_text(encoding="utf-8").format(
        field=json.dumps({"key": task.field.field_key, "label": task.field.label,
                          "unit": task.field.unit, "period": task.period, "basis": task.basis}),
        pages="\n".join(f"Page {n}:\n{text}" for n, text in pages.items()))
    for _ in range(2):
        try:
            response = client(prompt=prompt, temperature=0)
            raw = response if isinstance(response, str) else response["content"]
            result = LLMResult.model_validate_json(raw)
            if result.page not in pages or not verify_excerpt_in_page(result.excerpt, pages[result.page]):
                continue
            if result.period != task.period or result.basis != task.basis or result.unit != task.field.unit:
                continue
            value = parse_indian_number(result.value)
            if not isinstance(value, Decimal):
                continue
            tokens = re.findall(r"(?<![\w.])[(-]?\d[\d,]*(?:\.\d+)?\)?", result.excerpt)
            supported = False
            for token in tokens:
                try:
                    supported |= parse_indian_number(token) == value
                except Exception:
                    pass
            if not supported:
                continue
            logger.info("LLM extraction accepted prompt_version=%s", PROMPT_VERSION)
            return Candidate(value, result.unit, result.period, result.basis, task.document_id,
                             result.page, result.excerpt, "B", "llm")
        except (ValidationError, ValueError, KeyError, TypeError):
            continue
        except Exception:
            logger.warning("LLM extraction provider or parsing failure")
            continue
    return None
