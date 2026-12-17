"""Unit tests for 4.3 check_issuer_rating (checks/rating.py)."""

from datetime import date

from app.core.enums import ComplianceStatus
from app.modules.policy.checks.rating import check_issuer_rating
from app.modules.policy.models import EvaluationContext, RatingRecord


def test_4_3_t1_bbb_plus_stable_issuer_rating_passes():
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        rating=RatingRecord(
            agency="Crisil",
            rating="BBB+",
            outlook="Stable",
            action="Assigned",
            rating_date=date(2026, 9, 15),
            rating_kind="issuer",
            source_document_id="crisil_rr_1",
            source_page=1,
            licensed=True,
        ),
    )
    res = check_issuer_rating(ctx)
    assert res.status == ComplianceStatus.PASS
    assert res.details["exportable"] is False
    assert "LICENSED_NO_EXPORT" in res.flags


def test_4_3_t2_bbb_minus_stable_boundary_passes():
    ctx = EvaluationContext(
        case_id="C1",
        policy_version_confirmed=True,
        rating=RatingRecord(
            agency="ICRA",
            rating="BBB-",
            outlook="Stable",
            action="Reaffirmed",
            rating_kind="issuer",
            source_page=2,
        ),
    )
    res = check_issuer_rating(ctx)
    assert res.status == ComplianceStatus.PASS


def test_4_3_t3_bbb_minus_negative_fails():
    ctx = EvaluationContext(
        case_id="C1",
        policy_version_confirmed=True,
        rating=RatingRecord(
            agency="ICRA",
            rating="BBB-",
            outlook="Negative",
            action="Reaffirmed",
            rating_kind="issuer",
        ),
    )
    res = check_issuer_rating(ctx)
    assert res.status == ComplianceStatus.FAIL
    assert res.raises_policy_breach is True


def test_4_3_t4_bb_plus_stable_fails():
    ctx = EvaluationContext(
        case_id="C1",
        policy_version_confirmed=True,
        rating=RatingRecord(
            agency="CARE",
            rating="BB+",
            outlook="Stable",
            action="Assigned",
            rating_kind="issuer",
        ),
    )
    res = check_issuer_rating(ctx)
    assert res.status == ComplianceStatus.FAIL


def test_4_3_t5_rating_kind_unstated_returns_manual_review_with_quote():
    ctx = EvaluationContext(
        case_id="C1",
        policy_version_confirmed=True,
        rating=RatingRecord(
            agency="Crisil",
            rating="BBB+",
            outlook="Stable",
            rating_kind=None,
            quoted_text="Crisil BBB+/Stable assigned to bank facilities / entity",
        ),
    )
    res = check_issuer_rating(ctx)
    assert res.status == ComplianceStatus.MANUAL_REVIEW
    assert "Crisil BBB+/Stable" in res.reason


def test_4_3_t6_rating_document_absent_blocks():
    ctx = EvaluationContext(
        case_id="C1",
        policy_version_confirmed=True,
        rating=None,
    )
    res = check_issuer_rating(ctx)
    assert res.status == ComplianceStatus.BLOCKED


def test_4_3_unparseable_rating_returns_manual_review():
    ctx = EvaluationContext(
        case_id="C1",
        policy_version_confirmed=True,
        rating=RatingRecord(raw_text="Rating under watch", licensed=True),
    )
    res = check_issuer_rating(ctx)
    assert res.status == ComplianceStatus.MANUAL_REVIEW
