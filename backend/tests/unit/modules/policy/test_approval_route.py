"""Unit tests for 4.13 resolve_approval_route (approval_route.py)."""

from app.modules.policy.approval_route import resolve_approval_route
from app.modules.policy.loader import load_policy
from tests.fixtures.policy_fixture import write_locked_policy_fixture


def test_4_13_t1_mainboard_approval_route(tmp_path):
    policy = load_policy(write_locked_policy_fixture(tmp_path))
    route = resolve_approval_route(policy, "MAINBOARD")

    assert route.status == "RESOLVED"
    assert route.committee_name == "IPO Committee"
    assert route.approving_authority == "CFO"
    assert "Any two IC members" in route.fallback_authority
    assert "Head of Treasury and Financial Markets" in route.committee_composition
    assert route.policy_page == 45


def test_4_13_t2_sme_approval_route(tmp_path):
    policy = load_policy(write_locked_policy_fixture(tmp_path))
    route = resolve_approval_route(policy, "SME")

    assert route.status == "RESOLVED"
    assert route.committee_name == "SME IPO Committee"
    assert route.approving_authority == "CFO"
    assert "15 percent of net worth" in route.delegated_authority_summary


def test_4_13_t3_output_never_sets_approval_status(tmp_path):
    policy = load_policy(write_locked_policy_fixture(tmp_path))
    route = resolve_approval_route(policy, "MAINBOARD")

    assert not hasattr(route, "approved")
    assert not hasattr(route, "approval_status")
    assert not hasattr(route, "decision")


def test_4_13_missing_regime_returns_blocked(tmp_path):
    policy = load_policy(write_locked_policy_fixture(tmp_path))
    route = resolve_approval_route(policy, "QIB_UNKNOWN")
    assert route.status == "BLOCKED"
