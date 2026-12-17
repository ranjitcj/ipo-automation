"""
Policy YAML configuration loader for UC2 (Unit 4, function 4.1).

Loads and validates versioned Investment Policy YAML files into immutable
PolicyVersion objects with deterministic SHA-256 content hashes.
"""

import json
import re
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from typing import Any

import yaml

from app.core.exceptions import PolicyError
from app.core.hashing import sha256_text
from app.core.numeric import to_decimal
from app.modules.policy.models import (
    ALLOWED_DEFINITION_STATUSES,
    ALLOWED_OPERATORS,
    ALLOWED_POLICY_STATUSES,
    ALLOWED_REGIMES,
    ApprovalRoute,
    POLICY_UNITS,
    PolicyRule,
    PolicyVersion,
)


_PAGE_REF_RE = re.compile(r"\bpp?\.?\s*(\d+)(?:\s*-\s*\d+)?\b", re.IGNORECASE)


def _require_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise PolicyError(f"{label} must be a YAML mapping")
    return value


def _require_str(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PolicyError(f"{label} must be a non-empty string")
    return value.strip()


def _parse_threshold(
    raw_threshold: Any,
    operator: str,
    unit: str,
    rule_id: str,
) -> Decimal | str | None:
    if raw_threshold is None:
        return None

    if isinstance(raw_threshold, float):
        raise PolicyError(
            f"Rule {rule_id!r} threshold must be string/Decimal, not float"
        )

    if unit == "rating":
        return _require_str(raw_threshold, f"Rule {rule_id!r} threshold")

    if operator in {"MANUAL"} and isinstance(raw_threshold, str) and not raw_threshold.strip().lstrip("-").replace(".", "", 1).isdigit():
        return raw_threshold.strip()

    try:
        return to_decimal(raw_threshold)
    except (TypeError, ValueError) as exc:
        raise PolicyError(
            f"Invalid threshold in rule {rule_id!r}: {raw_threshold!r}"
        ) from exc


def _extract_policy_page(raw_rule: dict[str, Any], clause_ref: str, rule_id: str) -> int:
    raw_page = raw_rule.get("policy_page")
    if raw_page is not None:
        if isinstance(raw_page, bool) or not isinstance(raw_page, int) or raw_page <= 0:
            raise PolicyError(
                f"Rule {rule_id!r} policy_page must be a positive integer"
            )
        return raw_page

    match = _PAGE_REF_RE.search(clause_ref)
    if match:
        page_num = int(match.group(1))
        if page_num > 0:
            return page_num

    raise PolicyError(
        f"Rule {rule_id!r} must specify a valid printed policy page"
    )


def _parse_rule(raw_rule: Any, regime: str) -> PolicyRule:
    raw = _require_mapping(raw_rule, f"Rule in {regime}")

    rule_id = _require_str(raw.get("rule_id"), "rule_id")

    raw_clause_ref = raw.get("clause_ref")
    if not isinstance(raw_clause_ref, str) or not raw_clause_ref.strip():
        raise PolicyError(
            f"Rule {rule_id!r} is missing required clause_ref"
        )
    clause_ref = raw_clause_ref.strip()

    policy_page = _extract_policy_page(raw, clause_ref, rule_id)

    operator = _require_str(raw.get("operator"), f"Rule {rule_id!r} operator")
    if operator not in ALLOWED_OPERATORS:
        raise PolicyError(
            f"Rule {rule_id!r} has unsupported operator: {operator!r}"
        )

    unit = raw.get("unit")
    if unit is None:
        if operator == "MANUAL":
            unit = "boolean"
        else:
            raise PolicyError(f"Rule {rule_id!r} is missing unit")
    elif not isinstance(unit, str) or unit not in POLICY_UNITS:
        raise PolicyError(f"Rule {rule_id!r} has unknown unit: {unit!r}")

    threshold = _parse_threshold(
        raw.get("threshold"),
        operator=operator,
        unit=unit,
        rule_id=rule_id,
    )

    if operator not in {"MANUAL", "CONDITIONAL"} and threshold is None:
        raise PolicyError(
            f"Rule {rule_id!r} with operator {operator!r} requires a threshold"
        )

    raw_inputs = raw.get("required_inputs", [])
    if not isinstance(raw_inputs, list):
        raise PolicyError(
            f"Rule {rule_id!r} required_inputs must be a list"
        )
    required_inputs = tuple(
        _require_str(item, f"Rule {rule_id!r} required_input")
        for item in raw_inputs
    )

    definition_status = raw.get("definition_status", "confirmed")
    if definition_status not in ALLOWED_DEFINITION_STATUSES:
        raise PolicyError(
            f"Rule {rule_id!r} has invalid definition_status: {definition_status!r}"
        )

    applies_to_raw = raw.get("applies_to", [regime])
    if not isinstance(applies_to_raw, list) or not applies_to_raw:
        raise PolicyError(
            f"Rule {rule_id!r} applies_to must be a non-empty list"
        )
    applies_to = tuple(applies_to_raw)
    for item in applies_to:
        if item not in ALLOWED_REGIMES:
            raise PolicyError(
                f"Rule {rule_id!r} has unsupported regime in applies_to: {item!r}"
            )

    conditional_outcome = raw.get("conditional_outcome")
    if conditional_outcome is not None and not isinstance(conditional_outcome, str):
        raise PolicyError(
            f"Rule {rule_id!r} conditional_outcome must be a string"
        )

    parameters_raw = raw.get("parameters") or {}
    if not isinstance(parameters_raw, dict):
        raise PolicyError(
            f"Rule {rule_id!r} parameters must be a mapping"
        )

    try:
        return PolicyRule(
            rule_id=rule_id,
            rule_name=str(raw.get("rule_name", rule_id)),
            clause_ref=clause_ref,
            policy_page=policy_page,
            operator=operator,
            threshold=threshold,
            unit=unit,
            required_inputs=required_inputs,
            definition_status=definition_status,
            applies_to=applies_to,
            conditional_outcome=conditional_outcome,
            description=str(raw.get("description", "")),
            prompt=str(raw.get("prompt", "")),
            parameters=MappingProxyType(dict(parameters_raw)),
        )
    except (TypeError, ValueError) as exc:
        raise PolicyError(f"Invalid rule {rule_id!r}: {exc}") from exc


def _parse_approval_route(raw_route: Any, regime: str) -> ApprovalRoute:
    raw = _require_mapping(raw_route, f"Approval route for {regime}")

    composition_raw = raw.get("committee_composition", [])
    if not isinstance(composition_raw, list) or not composition_raw:
        raise PolicyError(
            f"Approval route {regime} requires non-empty committee_composition"
        )

    max_pct_raw = raw.get("max_limit_percent_of_net_worth")
    if isinstance(max_pct_raw, float):
        raise PolicyError("max_limit_percent_of_net_worth must not be float")
    max_pct = (
        to_decimal(max_pct_raw) if max_pct_raw is not None else None
    )

    clause_ref = _require_str(
        raw.get("clause_ref"),
        f"Approval route {regime} clause_ref",
    )
    policy_page = _extract_policy_page(raw, clause_ref, f"approval_route_{regime}")

    return ApprovalRoute(
        regime=regime,
        status="RESOLVED",
        committee_name=_require_str(
            raw.get("committee_name"),
            f"Approval route {regime} committee_name",
        ),
        committee_composition=tuple(
            _require_str(member, "committee_composition member")
            for member in composition_raw
        ),
        recommending_body=_require_str(
            raw.get("recommending_body"),
            f"Approval route {regime} recommending_body",
        ),
        approving_authority=_require_str(
            raw.get("approving_authority"),
            f"Approval route {regime} approving_authority",
        ),
        fallback_authority=_require_str(
            raw.get("fallback_authority"),
            f"Approval route {regime} fallback_authority",
        ),
        delegated_authority_summary=_require_str(
            raw.get("delegated_authority_summary"),
            f"Approval route {regime} delegated_authority_summary",
        ),
        max_limit_percent_of_net_worth=max_pct,
        clause_ref=clause_ref,
        policy_page=policy_page,
        workflow_text=_require_str(
            raw.get("workflow_text"),
            f"Approval route {regime} workflow_text",
        ),
    )


def load_policy(
    path: str | Path,
    allow_draft: bool = False,
) -> PolicyVersion:
    """
    Load and validate a versioned Investment Policy YAML file.

    Args:
        path: Path to the policy YAML file.
        allow_draft: When False (default), only status == 'locked' is accepted.

    Returns:
        PolicyVersion with MAINBOARD and SME rule sets and SHA-256 content hash.

    Raises:
        PolicyError: On missing file, schema errors, missing clause_ref/page,
            duplicate rule_id, or non-locked status when allow_draft is False.
    """

    policy_path = Path(path)
    if not policy_path.is_file():
        raise PolicyError(f"Policy file not found: {policy_path}")

    try:
        with policy_path.open("r", encoding="utf-8") as handle:
            raw_doc = yaml.safe_load(handle)
    except yaml.YAMLError as exc:
        raise PolicyError(f"Invalid policy YAML: {exc}") from exc

    doc = _require_mapping(raw_doc, "Policy document")

    if doc.get("schema_version") != 1:
        raise PolicyError("Unsupported policy schema_version")

    policy_id = _require_str(doc.get("policy_id"), "policy_id")
    bank = _require_str(doc.get("bank"), "bank")
    version_label = _require_str(doc.get("version_label"), "version_label")

    raw_date = doc.get("version_date")
    if raw_date is None:
        raise PolicyError("version_date is required")
    version_date = str(raw_date).strip()
    if not version_date:
        raise PolicyError("version_date must be non-empty")

    status = _require_str(doc.get("status"), "status")
    if status not in ALLOWED_POLICY_STATUSES:
        raise PolicyError(f"Invalid policy status: {status!r}")

    if status != "locked" and not allow_draft:
        raise PolicyError(
            f"Policy status {status!r} is not locked; set allow_draft=True for tests only"
        )

    transcribed_by = _require_str(doc.get("transcribed_by"), "transcribed_by")
    verified_by = doc.get("verified_by")
    if status in {"verified", "locked"}:
        verified_by = _require_str(verified_by, "verified_by")
        if verified_by.casefold() == transcribed_by.casefold():
            raise PolicyError(
                "verified_by must be a second person distinct from transcribed_by"
            )
    elif verified_by is not None:
        verified_by = str(verified_by).strip() or None

    source_document_id = _require_str(
        doc.get("source_document_id"), "source_document_id"
    )

    raw_scale = doc.get("rating_scale")
    if not isinstance(raw_scale, list) or not raw_scale:
        raise PolicyError("rating_scale must be a non-empty list")
    rating_scale = tuple(
        _require_str(item, "rating_scale entry") for item in raw_scale
    )

    raw_rule_sets = _require_mapping(doc.get("rule_sets"), "rule_sets")
    for required_regime in ("MAINBOARD", "SME"):
        if required_regime not in raw_rule_sets:
            raise PolicyError(f"Missing required rule set: {required_regime}")

    seen_rule_ids: set[str] = set()
    parsed_rule_sets: dict[str, Mapping[str, PolicyRule]] = {}

    for regime, raw_rules in raw_rule_sets.items():
        if regime not in ALLOWED_REGIMES:
            raise PolicyError(f"Unsupported rule set regime: {regime!r}")

        if not isinstance(raw_rules, list) or not raw_rules:
            raise PolicyError(
                f"Rule set {regime!r} must be a non-empty list"
            )

        regime_rules: dict[str, PolicyRule] = {}
        for raw_rule in raw_rules:
            rule = _parse_rule(raw_rule, regime)
            if rule.rule_id in seen_rule_ids:
                raise PolicyError(f"Duplicate rule_id: {rule.rule_id}")
            seen_rule_ids.add(rule.rule_id)
            regime_rules[rule.rule_id] = rule

        parsed_rule_sets[regime] = MappingProxyType(regime_rules)

    raw_routes = doc.get("approval_routes", {})
    approval_routes: dict[str, ApprovalRoute] = {}
    if raw_routes:
        routes_map = _require_mapping(raw_routes, "approval_routes")
        for regime, raw_route in routes_map.items():
            if regime not in ALLOWED_REGIMES:
                raise PolicyError(f"Unsupported approval route regime: {regime!r}")
            approval_routes[regime] = _parse_approval_route(raw_route, regime)

    canonical_payload = json.dumps(
        doc,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    content_hash = sha256_text(canonical_payload)

    return PolicyVersion(
        policy_id=policy_id,
        bank=bank,
        version_label=version_label,
        version_date=version_date,
        status=status,
        transcribed_by=transcribed_by,
        verified_by=verified_by,
        source_document_id=source_document_id,
        content_hash=content_hash,
        rating_scale=rating_scale,
        rule_sets=parsed_rule_sets,
        approval_routes=approval_routes,
    )
