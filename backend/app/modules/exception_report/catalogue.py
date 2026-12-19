"""Supplementary Unit 10 financial fields, separate from the canonical catalogue."""
from hashlib import sha256
from pathlib import Path

from app.modules.calculation.field_catalogue import FieldCatalogue, load_field_catalogue


def load_reporting_catalogue(canonical_path):
    canonical = load_field_catalogue(canonical_path)
    extra = load_field_catalogue(Path(__file__).resolve().parents[2] / "config_data" / "unit10_fields.yaml")
    if set(canonical.fields) & set(extra.fields):
        raise ValueError("Duplicate supplementary reporting field")
    return FieldCatalogue({**canonical.fields, **extra.fields}, canonical.old_to_new_key_map,
        sha256((canonical.version + extra.version).encode()).hexdigest(), canonical.source_status)
