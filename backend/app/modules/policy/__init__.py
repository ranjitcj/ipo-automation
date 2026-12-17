"""UC2 Policy rule engine package (Unit 4)."""

from app.core.exceptions import PolicyError
from app.modules.policy.approval_route import resolve_approval_route
from app.modules.policy.checks import (
    check_allotment_concentration,
    check_bank_holding,
    check_free_float,
    check_issuer_rating,
    check_post_issue_market_cap,
    check_profitability,
    check_stop_loss,
    evaluate_manual_conditions,
)
from app.modules.policy.exposure_loader import (
    OfficeDocument,
    OfficeDocumentReader,
    OfficeSlide,
    OfficeTable,
    check_net_worth_vs_derived,
    parse_exposure_summary,
)
from app.modules.policy.limits import evaluate_limits
from app.modules.policy.loader import load_policy
from app.modules.policy.models import (
    ApprovalRoute,
    ComplianceTest,
    EvaluationContext,
    ExposureSummary,
    InputLineage,
    ManualConditionResolution,
    PolicyRule,
    PolicySummary,
    PolicyVersion,
    RatingRecord,
)
from app.modules.policy.rule_engine import (
    ComplianceRepository,
    InMemoryComplianceRepository,
    evaluate_all,
    evaluate_rule,
)

__all__ = [
    "ApprovalRoute",
    "ComplianceRepository",
    "ComplianceTest",
    "EvaluationContext",
    "ExposureSummary",
    "InMemoryComplianceRepository",
    "InputLineage",
    "ManualConditionResolution",
    "OfficeDocument",
    "OfficeDocumentReader",
    "OfficeSlide",
    "OfficeTable",
    "PolicyError",
    "PolicyRule",
    "PolicySummary",
    "PolicyVersion",
    "RatingRecord",
    "check_allotment_concentration",
    "check_bank_holding",
    "check_free_float",
    "check_issuer_rating",
    "check_net_worth_vs_derived",
    "check_post_issue_market_cap",
    "check_profitability",
    "check_stop_loss",
    "evaluate_all",
    "evaluate_limits",
    "evaluate_manual_conditions",
    "evaluate_rule",
    "load_policy",
    "parse_exposure_summary",
    "resolve_approval_route",
]
