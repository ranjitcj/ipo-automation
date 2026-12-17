"""Unit tests for R-7 field_catalogue.yaml and cross-catalogue validation."""

from pathlib import Path

import pytest
import yaml

from app.config import get_settings
from app.core.exceptions import CatalogueError
from app.modules.calculation.catalogue import load_formula_catalogue
from app.modules.calculation.field_catalogue import (
    load_field_catalogue,
    validate_catalogue_references,
)
from app.modules.policy.loader import load_policy


PROD_CONFIG_DIR = Path(__file__).resolve().parents[4] / "app" / "config_data"
PROD_FIELD_CAT = PROD_CONFIG_DIR / "field_catalogue.yaml"
PROD_FORMULA_CAT = PROD_CONFIG_DIR / "formula_catalogue.yaml"
PROD_POLICY_YAML = PROD_CONFIG_DIR / "policy" / "au_bank_v1.yaml"


def test_r7_prod_field_catalogue_has_56_fields_across_data_doc_sections():
    cat = load_field_catalogue(PROD_FIELD_CAT)
    assert len(cat.fields) == 56
    counts_by_sec = {}
    for entry in cat.fields.values():
        counts_by_sec[entry.section] = counts_by_sec.get(entry.section, 0) + 1
    assert counts_by_sec == {
        "4.1": 15,
        "4.2": 13,
        "4.3": 9,
        "4.4": 9,
        "4.5": 10,
    }


def test_r7_every_formula_and_policy_field_key_exists_in_field_catalogue():
    settings = get_settings()
    field_cat = load_field_catalogue(settings.catalogue_dir / "field_catalogue.yaml")
    formula_cat = load_formula_catalogue(settings.catalogue_dir / "formula_catalogue.yaml")
    policy = load_policy(PROD_POLICY_YAML, allow_draft=True)

    validate_catalogue_references(
        field_catalogue=field_cat,
        formula_catalogue=formula_cat,
        policy_version=policy,
    )


def test_r7_unknown_key_in_formula_or_policy_raises_catalogue_error(tmp_path):
    field_cat = load_field_catalogue(PROD_FIELD_CAT)

    bad_formula_yaml = tmp_path / "bad_formula.yaml"
    bad_formula_yaml.write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "formulas": [
                    {
                        "formula_id": "bad_calc",
                        "expression": "x + 1",
                        "inputs": [{"input_name": "x", "field_key": "nonexistent_field"}],
                        "result_unit": "ratio",
                        "display_places": 2,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    bad_formula_cat = load_formula_catalogue(bad_formula_yaml)
    with pytest.raises(CatalogueError, match="nonexistent_field"):
        validate_catalogue_references(field_cat, formula_catalogue=bad_formula_cat)


def test_r7_duplicate_key_in_field_catalogue_raises_catalogue_error(tmp_path):
    raw = yaml.safe_load(PROD_FIELD_CAT.read_text(encoding="utf-8"))
    raw["fields"].append(dict(raw["fields"][0]))
    dup_path = tmp_path / "dup_field_catalogue.yaml"
    dup_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    with pytest.raises(CatalogueError, match="Duplicate field_key"):
        load_field_catalogue(dup_path)
