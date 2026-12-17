"""Unit tests for 4.1 load_policy (backend/app/modules/policy/loader.py)."""

from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from app.core.exceptions import PolicyError
from app.modules.policy.loader import load_policy
from tests.fixtures.policy_fixture import (
    PROD_POLICY_PATH,
    write_locked_policy_fixture,
)


def _base_policy_dict(status: str = "locked") -> dict:
    return {
        "schema_version": 1,
        "policy_id": "TEST_POLICY",
        "bank": "AU Small Finance Bank",
        "version_label": "v1-test",
        "version_date": "2026-12-14",
        "status": status,
        "transcribed_by": "user_a",
        "verified_by": "user_b" if status in {"verified", "locked"} else None,
        "source_document_id": "policy_extract_13pp",
        "rating_scale": ["AAA", "AA+", "BBB+", "BBB", "BBB-", "BB+", "D"],
        "approval_routes": {
            "MAINBOARD": {
                "committee_name": "IPO Committee",
                "committee_composition": ["Head of Treasury"],
                "recommending_body": "IPO Committee",
                "approving_authority": "CFO",
                "fallback_authority": "Any two IC members",
                "delegated_authority_summary": "Max 15% of net worth",
                "max_limit_percent_of_net_worth": "15",
                "clause_ref": "Delegated Authority, p.45",
                "policy_page": 45,
                "workflow_text": "IPO Committee recommends to CFO.",
            },
            "SME": {
                "committee_name": "SME IPO Committee",
                "committee_composition": ["Head of Treasury"],
                "recommending_body": "SME IPO Committee",
                "approving_authority": "CFO",
                "fallback_authority": "Any two IC members",
                "delegated_authority_summary": "Max 15% of net worth",
                "max_limit_percent_of_net_worth": "15",
                "clause_ref": "SME Delegated Authority, p.45",
                "policy_page": 45,
                "workflow_text": "SME IPO Committee recommends to CFO.",
            },
        },
        "rule_sets": {
            "MAINBOARD": [
                {
                    "rule_id": "mainboard_market_cap",
                    "clause_ref": "Equity - IPO, Market Cap, p.38",
                    "policy_page": 38,
                    "operator": ">=",
                    "threshold": "2000",
                    "unit": "INR crore",
                    "required_inputs": ["post_offer_market_cap"],
                    "definition_status": "confirmed",
                }
            ],
            "SME": [
                {
                    "rule_id": "sme_free_float",
                    "clause_ref": "Equity - SME IPO, Free Float, p.41",
                    "policy_page": 41,
                    "operator": ">=",
                    "threshold": "20",
                    "unit": "percent",
                    "required_inputs": ["free_float_policy_basis"],
                    "definition_status": "confirmed",
                },
                {
                    "rule_id": "sme_bank_holding",
                    "clause_ref": "Equity - SME IPO, Holding Limit, p.42",
                    "policy_page": 42,
                    "operator": "<",
                    "threshold": "5",
                    "unit": "percent",
                    "required_inputs": ["bank_holding"],
                    "definition_status": "confirmed",
                },
            ],
        },
    }


def _write_yaml(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "policy.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def test_4_1_t1_valid_locked_policy_loads_and_has_stable_hash(tmp_path):
    path = _write_yaml(tmp_path, _base_policy_dict(status="locked"))
    first = load_policy(path)
    second = load_policy(path)

    assert first.status == "locked"
    assert first.content_hash == second.content_hash
    assert len(first.content_hash) == 64
    assert "MAINBOARD" in first.rule_sets
    assert "SME" in first.rule_sets


def test_4_1_t2_transcribed_status_rejected_without_allow_draft(tmp_path):
    path = _write_yaml(tmp_path, _base_policy_dict(status="transcribed"))

    with pytest.raises(PolicyError, match="not locked"):
        load_policy(path)

    draft = load_policy(path, allow_draft=True)
    assert draft.status == "transcribed"


def test_4_1_t3_rule_without_clause_ref_or_page_raises_policy_error(tmp_path):
    data_no_clause = _base_policy_dict()
    del data_no_clause["rule_sets"]["MAINBOARD"][0]["clause_ref"]
    path1 = _write_yaml(tmp_path, data_no_clause)
    with pytest.raises(PolicyError, match="clause_ref"):
        load_policy(path1)

    data_no_page = _base_policy_dict()
    data_no_page["rule_sets"]["MAINBOARD"][0]["clause_ref"] = "Equity - IPO, Market Cap"
    del data_no_page["rule_sets"]["MAINBOARD"][0]["policy_page"]
    path2 = tmp_path / "policy_no_page.yaml"
    path2.write_text(yaml.safe_dump(data_no_page, sort_keys=False), encoding="utf-8")
    with pytest.raises(PolicyError, match="printed policy page"):
        load_policy(path2)


def test_4_1_t4_duplicate_rule_id_raises_policy_error(tmp_path):
    data = _base_policy_dict()
    dup_rule = dict(data["rule_sets"]["MAINBOARD"][0])
    data["rule_sets"]["MAINBOARD"].append(dup_rule)
    path = _write_yaml(tmp_path, data)

    with pytest.raises(PolicyError, match="Duplicate rule_id"):
        load_policy(path)


def test_4_1_t5_locked_fixture_has_sme_thresholds_and_all_clause_refs(tmp_path):
    locked_fixture = write_locked_policy_fixture(tmp_path)
    policy = load_policy(locked_fixture)
    assert policy.status == "locked"
    assert policy.transcribed_by == "fixture_transcriber"
    assert policy.verified_by == "fixture_verifier"
    assert policy.verified_by != policy.transcribed_by

    sme = policy.rule_sets["SME"]
    assert sme["sme_bank_holding"].threshold == Decimal("5")
    assert sme["sme_free_float"].threshold == Decimal("20")
    assert sme["sme_internal_single_ipo_limit"].threshold == Decimal("1.5")
    assert sme["sme_internal_aggregate_limit"].threshold == Decimal("1.5")

    for regime in ("MAINBOARD", "SME"):
        for rule in policy.rule_sets[regime].values():
            assert rule.clause_ref.strip()
            assert rule.policy_page > 0


def test_r4_production_policy_default_load_rejected_until_verified():
    with pytest.raises(PolicyError, match="not locked"):
        load_policy(PROD_POLICY_PATH)

    draft = load_policy(PROD_POLICY_PATH, allow_draft=True)
    assert draft.status == "transcribed"
    assert draft.verified_by is None


def test_r4_locked_policy_with_same_transcriber_and_verifier_rejected(tmp_path):
    data = _base_policy_dict(status="locked")
    data["transcribed_by"] = "same_person"
    data["verified_by"] = "same_person"
    path = _write_yaml(tmp_path, data)

    with pytest.raises(PolicyError, match="distinct"):
        load_policy(path)
