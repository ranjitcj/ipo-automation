from pathlib import Path

import pytest
import yaml

from app.core.exceptions import CatalogueError
from app.modules.extraction.catalogue import load_field_catalogue
from app.modules.extraction.planner import DEFAULT_CATALOGUE
from app.modules.extraction.evidence import printed_unit


def test_catalogue_metadata_and_hash(tmp_path):
    raw = yaml.safe_load(DEFAULT_CATALOGUE.read_text(encoding="utf-8"))
    path = tmp_path / "catalogue.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    first = load_field_catalogue(path)
    assert len(first.fields) == 56
    assert first.fields["revenue_from_operations"].section_hint
    raw["fields"][0]["label"] += " changed"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    assert first.version != load_field_catalogue(path).version


@pytest.mark.parametrize("change", ["duplicate", "unit", "category", "source"])
def test_invalid_catalogue(tmp_path, change):
    raw = yaml.safe_load(DEFAULT_CATALOGUE.read_text(encoding="utf-8"))
    if change == "duplicate":
        raw["fields"].append(dict(raw["fields"][0]))
    elif change == "unit":
        raw["fields"][0].pop("unit")
    elif change == "category":
        raw["fields"][0]["category"] = "unknown"
    else:
        raw["fields"][0]["criticality"] = "CRITICAL"
        raw["fields"][0]["preferred_sources"] = []
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(CatalogueError):
        load_field_catalogue(path)


def test_printed_units_are_preserved():
    assert printed_unit("Amounts in INR million", "INR crore") == "INR million"
    assert printed_unit("INR crore / INR million", "INR crore") is None
