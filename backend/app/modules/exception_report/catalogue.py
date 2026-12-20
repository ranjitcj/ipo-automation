"""Supplementary financial fields, separate from the canonical catalogue."""
from hashlib import sha256
from pathlib import Path

from app.modules.calculation.field_catalogue import FieldCatalogue, load_field_catalogue


def load_reporting_catalogue(canonical_path):
    canonical = load_field_catalogue(canonical_path)
    root = Path(__file__).resolve().parents[2] / "config_data"
    extras = [load_field_catalogue(root / name)
              for name in ("unit10_fields.yaml", "offer_term_fields.yaml")]
    fields = dict(canonical.fields)
    versions = [canonical.version]
    for extra in extras:
        if set(fields) & set(extra.fields):
            raise ValueError("Duplicate supplementary reporting field")
        fields.update(extra.fields)
        versions.append(extra.version)
    return FieldCatalogue(fields, canonical.old_to_new_key_map,
        sha256("".join(versions).encode()).hexdigest(), canonical.source_status)
