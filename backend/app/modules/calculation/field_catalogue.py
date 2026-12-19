"""
Field catalogue loader and cross-catalogue key validator (R-7).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

import yaml

from app.core.exceptions import CatalogueError
from app.core.units import SUPPORTED_UNITS


ALLOWED_FIELD_CATEGORIES = frozenset(
    {
        "issuer_and_issue",
        "financial",
        "valuation_and_market",
        "anchor",
        "policy_and_compliance",
    }
)
ALLOWED_ORIGINS = frozenset({"EXTRACTED", "CALCULATED", "REVIEWER_INPUT", "POLICY"})
ALLOWED_CRITICALITY = frozenset({"CRITICAL", "NON_CRITICAL"})
FIELD_CATALOGUE_UNITS = frozenset(SUPPORTED_UNITS) | frozenset(
    {"text", "date", "rating", "boolean"}
)


@dataclass(frozen=True)
class FieldCatalogEntry:
    field_key: str
    label: str
    category: str
    unit: str
    origin: str
    criticality: str
    section: str = ""
    dimensions: tuple[str, ...] = ()
    period_required: bool = False
    basis_required: bool = False
    preferred_sources: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    data_doc_verified: bool = False
    section_hint: str = ""
    route: str = ""
    plausibility_bounds: tuple[str | None, str | None] = (None, None)
    source_ranks: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class FieldCatalogue:
    fields: Mapping[str, FieldCatalogEntry]
    old_to_new_key_map: Mapping[str, Mapping[str, Any]]
    version: str
    source_status: str = "partially_unverified_pending_data_doc"

    def __post_init__(self) -> None:
        object.__setattr__(self, "fields", MappingProxyType(dict(self.fields)))
        object.__setattr__(
            self,
            "old_to_new_key_map",
            MappingProxyType(dict(self.old_to_new_key_map)),
        )

    def resolve_key(self, key: str) -> str | None:
        """Return canonical field_key for a canonical key or mapped legacy key."""
        if key in self.fields:
            return key
        mapped = self.old_to_new_key_map.get(key)
        if mapped is not None:
            return mapped.get("field_key")
        return None

    def has_key(self, key: str) -> bool:
        return self.resolve_key(key) is not None


def load_field_catalogue(path: str | Path) -> FieldCatalogue:
    """Load and validate field_catalogue.yaml."""
    catalogue_path = Path(path)
    if not catalogue_path.exists():
        raise CatalogueError(f"Field catalogue file not found: {catalogue_path}")

    try:
        raw = yaml.safe_load(catalogue_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise CatalogueError(f"Invalid YAML in {catalogue_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise CatalogueError("Field catalogue YAML must be a mapping")
    if raw.get("schema_version") != 1:
        raise CatalogueError("Unsupported field catalogue schema_version")

    raw_fields = raw.get("fields")
    if not isinstance(raw_fields, list) or not raw_fields:
        raise CatalogueError("Field catalogue must contain a non-empty fields list")

    fields: dict[str, FieldCatalogEntry] = {}
    for entry_raw in raw_fields:
        if not isinstance(entry_raw, dict):
            raise CatalogueError("Each field entry must be a mapping")

        key = entry_raw.get("field_key")
        if not isinstance(key, str) or not key.strip():
            raise CatalogueError("Each field entry requires a non-empty field_key")
        if key in fields:
            raise CatalogueError(f"Duplicate field_key in field catalogue: {key!r}")

        category = entry_raw.get("category")
        if category not in ALLOWED_FIELD_CATEGORIES:
            raise CatalogueError(
                f"Unknown category {category!r} for field {key!r}"
            )

        unit = entry_raw.get("unit")
        if not isinstance(unit, str) or unit not in FIELD_CATALOGUE_UNITS:
            raise CatalogueError(f"Unknown or missing unit {unit!r} for field {key!r}")

        origin = entry_raw.get("origin", "EXTRACTED")
        if origin not in ALLOWED_ORIGINS:
            raise CatalogueError(f"Invalid origin {origin!r} for field {key!r}")

        criticality = entry_raw.get("criticality", "NON_CRITICAL")
        if criticality not in ALLOWED_CRITICALITY:
            raise CatalogueError(
                f"Invalid criticality {criticality!r} for field {key!r}"
            )

        preferred = tuple(entry_raw.get("preferred_sources") or ())
        if criticality == "CRITICAL" and not preferred:
            raise CatalogueError(
                f"CRITICAL field {key!r} must declare preferred_sources"
            )

        aliases = tuple(
            a.strip().lower()
            for a in (entry_raw.get("aliases") or ())
            if isinstance(a, str) and a.strip()
        )
        dimensions = tuple(entry_raw.get("dimensions") or ())

        bounds = entry_raw.get("plausibility_bounds") or [None, None]
        if not isinstance(bounds, (list, tuple)) or len(bounds) != 2:
            raise CatalogueError(f"Invalid plausibility bounds for field {key!r}")
        from decimal import Decimal, InvalidOperation
        try:
            lo, hi = (Decimal(str(v)) if v is not None else None for v in bounds)
            if lo is not None and hi is not None and lo > hi:
                raise CatalogueError(f"Reversed plausibility bounds for field {key!r}")
        except InvalidOperation as exc:
            raise CatalogueError(f"Invalid plausibility bounds for field {key!r}") from exc

        fields[key] = FieldCatalogEntry(
            field_key=key,
            label=str(entry_raw.get("label") or key),
            category=category,
            unit=unit,
            origin=origin,
            criticality=criticality,
            section=str(entry_raw.get("section") or ""),
            dimensions=dimensions,
            period_required=bool(entry_raw.get("period_required", False)),
            basis_required=bool(entry_raw.get("basis_required", False)),
            preferred_sources=preferred,
            aliases=aliases,
            data_doc_verified=bool(entry_raw.get("data_doc_verified", False)),
            section_hint=str(entry_raw.get("section_hint") or ""),
            route=str(entry_raw.get("route") or ""),
            plausibility_bounds=tuple(entry_raw.get("plausibility_bounds") or (None, None)),
            source_ranks=tuple((str(k), int(v)) for k, v in (entry_raw.get("source_ranks") or {}).items()),
        )

    old_map_raw = raw.get("old_to_new_key_map") or {}
    if not isinstance(old_map_raw, dict):
        raise CatalogueError("old_to_new_key_map must be a mapping")
    old_map: dict[str, Mapping[str, Any]] = {}
    for old_key, target in old_map_raw.items():
        if not isinstance(target, dict) or not isinstance(target.get("field_key"), str):
            raise CatalogueError(
                f"Invalid old_to_new_key_map target for {old_key!r}"
            )
        target_key = target["field_key"]
        if target_key not in fields:
            raise CatalogueError(
                f"old_to_new_key_map[{old_key!r}] points to unknown field_key {target_key!r}"
            )
        old_map[str(old_key)] = MappingProxyType(dict(target))

    canonical_digest = json.dumps(
        {
            "catalogue": raw,
            "old_to_new_key_map": {k: dict(v) for k, v in sorted(old_map.items())},
        },
        sort_keys=True, default=str,
    )
    version = hashlib.sha256(canonical_digest.encode("utf-8")).hexdigest()

    return FieldCatalogue(
        fields=fields,
        old_to_new_key_map=old_map,
        version=version,
        source_status=str(
            raw.get("source_status", "partially_unverified_pending_data_doc")
        ),
    )


def validate_catalogue_references(
    field_catalogue: FieldCatalogue,
    formula_catalogue: Any = None,
    policy_version: Any = None,
) -> None:
    """
    Validate that every external field_key used in formula_catalogue.yaml and
    policy rules exists in field_catalogue (or resolves via old_to_new_key_map).
    Raises CatalogueError if any unknown key is referenced.
    """
    if formula_catalogue is not None:
        formula_ids = set(formula_catalogue.formulas.keys())
        for formula in formula_catalogue.formulas.values():
            for formula_input in formula.inputs:
                fk = formula_input.field_key
                if fk in formula_ids:
                    continue
                if not field_catalogue.has_key(fk):
                    raise CatalogueError(
                        f"Formula {formula.formula_id!r} references unknown field_key {fk!r}"
                    )

    if policy_version is not None:
        formula_ids = (
            set(formula_catalogue.formulas.keys())
            if formula_catalogue is not None
            else set()
        )
        for regime_rules in policy_version.rule_sets.values():
            rules_iter = (
                regime_rules.values()
                if isinstance(regime_rules, Mapping)
                else regime_rules
            )
            for rule in rules_iter:
                for req_key in rule.required_inputs:
                    if req_key in formula_ids:
                        continue
                    if not field_catalogue.has_key(req_key):
                        raise CatalogueError(
                            f"Policy rule {rule.rule_id!r} references unknown key {req_key!r}"
                        )
