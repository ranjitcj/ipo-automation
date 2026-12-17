"""
Shared enumerations for UC2 IPO Note and Investment Working Automation.

Defines the canonical string enums listed in Section 1 conventions.
"""

from enum import Enum


class ConfidentialityLevel(str, Enum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    RESTRICTED = "RESTRICTED"


class FieldValidationStatus(str, Enum):
    EXTRACTED_UNVERIFIED = "extracted_unverified"
    VERIFIED = "verified"
    CONFLICT = "conflict"
    LOW_CONFIDENCE = "low_confidence"
    NOT_AVAILABLE = "not_available"
    NOT_YET_DETERMINED = "not_yet_determined"
    OVERRIDDEN = "overridden"


class ComplianceStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    CONDITIONAL = "CONDITIONAL"
    MANUAL_REVIEW = "MANUAL_REVIEW"
    BLOCKED = "BLOCKED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    UNVERIFIED = "UNVERIFIED"


class ExceptionType(str, Enum):
    MISSING_FIELD = "MISSING_FIELD"
    CONFLICT = "CONFLICT"
    STALE_DATA = "STALE_DATA"
    UNSUPPORTED_CALC = "UNSUPPORTED_CALC"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    POLICY_BREACH = "POLICY_BREACH"
    PLAUSIBILITY = "PLAUSIBILITY"
    SOURCE_QUALITY = "SOURCE_QUALITY"
    REG_UNCERTAINTY = "REG_UNCERTAINTY"
    REGULATORY_BREACH = "REGULATORY_BREACH"
    REG_SOURCE_STALE = "REG_SOURCE_STALE"


class MissingFieldSeverity(str, Enum):
    CRITICAL = "CRITICAL"
    NON_CRITICAL = "NON_CRITICAL"


class ConflictMateriality(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class CalculationReasonCode(str, Enum):
    DIV_ZERO = "DIV_ZERO"
    NEG_DENOM = "NEG_DENOM"
    NON_COMPARABLE_PERIOD = "NON_COMPARABLE_PERIOD"
    MISSING_INPUT = "MISSING_INPUT"
    BLOCKED_INPUT = "BLOCKED_INPUT"
    NOT_MEANINGFUL = "NOT_MEANINGFUL"
    INTERIM_NOT_ANNUALISED = "INTERIM_NOT_ANNUALISED"


class MetricStatus(str, Enum):
    CALCULATED = "CALCULATED"
    CALCULATED_LOW_CONFIDENCE = "CALCULATED_LOW_CONFIDENCE"
    BLOCKED = "BLOCKED"


class ReconciliationStatus(str, Enum):
    MATCH = "MATCH"
    MISMATCH = "MISMATCH"
    NOT_COMPARABLE = "NOT_COMPARABLE"
    BLOCKED = "BLOCKED"
