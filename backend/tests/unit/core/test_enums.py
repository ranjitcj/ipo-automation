"""Unit tests for shared core enumerations (R-17)."""

from app.core.enums import ComplianceStatus, ExceptionType


def test_r17_exception_type_includes_regulatory_members():
    assert ExceptionType.REG_UNCERTAINTY.value == "REG_UNCERTAINTY"
    assert ExceptionType.REGULATORY_BREACH.value == "REGULATORY_BREACH"
    assert ExceptionType.REG_SOURCE_STALE.value == "REG_SOURCE_STALE"


def test_r17_compliance_status_includes_not_applicable_and_unverified():
    assert ComplianceStatus.NOT_APPLICABLE.value == "NOT_APPLICABLE"
    assert ComplianceStatus.UNVERIFIED.value == "UNVERIFIED"
