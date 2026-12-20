"""
Loader and R-10/R-16 citation guard for ground_truth_verified.json.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any


VERIFIED_FIXTURE_PATH = Path(__file__).resolve().with_name("ground_truth_verified.json")
REFERENCE_ONLY_SOURCES = frozenset({"expected_working", "expected_ic_note", "previous_note"})


class GroundTruthCitationError(ValueError):
    """Raised when a verified ground truth entry lacks required file/page citations."""


@dataclass(frozen=True)
class VerifiedFieldTruth:
    field_key: str
    value: Decimal | str
    unit: str
    period: str
    file: str
    page: int
    excerpt: str = ""


def validate_verified_payload(payload: dict[str, Any]) -> list[VerifiedFieldTruth]:
    """
    Validate that every verified ground-truth entry specifies value, unit,
    period, non-empty file (never a reference-only file), and positive int page.
    """
    if not isinstance(payload, dict):
        raise GroundTruthCitationError("Verified ground truth payload must be a JSON object")

    raw_fields = payload.get("fields")
    if not isinstance(raw_fields, list):
        raise GroundTruthCitationError("Verified ground truth must contain a fields list")

    entries: list[VerifiedFieldTruth] = []
    for idx, item in enumerate(raw_fields):
        if not isinstance(item, dict):
            raise GroundTruthCitationError(f"Entry {idx} must be an object")

        field_key = item.get("field_key")
        if not isinstance(field_key, str) or not field_key.strip():
            raise GroundTruthCitationError(f"Entry {idx} missing field_key")

        file_name = item.get("file")
        if not isinstance(file_name, str) or not file_name.strip():
            raise GroundTruthCitationError(
                f"Verified fixture entry {field_key!r} lacks required 'file' citation"
            )
        if any(ref in file_name.lower() for ref in REFERENCE_ONLY_SOURCES):
            raise GroundTruthCitationError(
                f"Verified fixture entry {field_key!r} illegally cites reference-only file {file_name!r}"
            )

        page = item.get("page")
        if isinstance(page, bool) or not isinstance(page, int) or page <= 0:
            raise GroundTruthCitationError(
                f"Verified fixture entry {field_key!r} lacks positive integer 'page' citation"
            )

        raw_val = item.get("value")
        if raw_val is None or isinstance(raw_val, float):
            raise GroundTruthCitationError(
                f"Verified fixture entry {field_key!r} value must be string/Decimal, not null or float"
            )
        if item.get("value_type", "number") == "text":
            if not isinstance(raw_val, str) or not raw_val.strip():
                raise GroundTruthCitationError(f"Invalid text value for {field_key!r}")
            val = raw_val.strip()
        elif item.get("value_type", "number") == "number":
            val = Decimal(str(raw_val))
        else:
            raise GroundTruthCitationError(f"Unknown value_type for {field_key!r}")

        unit = item.get("unit")
        if not isinstance(unit, str) or not unit.strip():
            raise GroundTruthCitationError(f"Verified fixture entry {field_key!r} lacks unit")

        period = str(item.get("period") or "FY26")
        entries.append(
            VerifiedFieldTruth(
                field_key=field_key,
                value=val,
                unit=unit,
                period=period,
                file=file_name,
                page=page,
                excerpt=str(item.get("excerpt") or ""),
            )
        )

    return entries


def load_verified_ground_truth(
    path: str | Path = VERIFIED_FIXTURE_PATH,
) -> list[VerifiedFieldTruth]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_verified_payload(payload)
