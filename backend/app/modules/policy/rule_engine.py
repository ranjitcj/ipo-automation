"""
Policy rule engine and orchestrator for UC2 (Unit 4, functions 4.2 and 4.14).

Evaluates versioned Investment Policy rules with strict Decimal comparisons
and returns auditable ComplianceTest and PolicySummary records. Never emits
an overall approve/reject decision.
"""

from collections import Counter
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from app.core.enums import ComplianceStatus
from app.core.exceptions import PolicyError
from app.core.numeric import to_decimal
from app.modules.policy.loader import load_policy
from app.modules.policy.models import (
    ComplianceTest,
    EvaluationContext,
    InputLineage,
    PolicyRule,
    PolicySummary,
    PolicyVersion,
)


_UNSET = object()

_DEFAULT_POLICY_PATH = (
    Path(__file__).resolve().parents[2]
    / "config_data"
    / "policy"
    / "au_bank_v1.yaml"
)

_WORST_STATUS_ORDER: dict[ComplianceStatus, int] = {
    ComplianceStatus.FAIL: 5,
    ComplianceStatus.BLOCKED: 4,
    ComplianceStatus.MANUAL_REVIEW: 3,
    ComplianceStatus.UNVERIFIED: 3,
    ComplianceStatus.CONDITIONAL: 2,
    ComplianceStatus.PASS: 1,
    ComplianceStatus.NOT_APPLICABLE: 0,
}


def worst_status(statuses: Sequence[ComplianceStatus]) -> ComplianceStatus:
    """Return the most severe ComplianceStatus in a sequence."""

    if not statuses:
        return ComplianceStatus.BLOCKED
    return max(statuses, key=lambda s: _WORST_STATUS_ORDER[s])


def find_rule(
    policy: PolicyVersion | None,
    regime: str,
    suffix: str,
) -> PolicyRule | None:
    """Find a rule in policy.rule_sets[regime] by exact id or suffix."""

    if policy is None:
        return None
    rules = policy.rule_sets.get(regime, {})
    if suffix in rules:
        return rules[suffix]
    prefixed = f"{regime.lower()}_{suffix}"
    if prefixed in rules:
        return rules[prefixed]
    for rule_id, rule in rules.items():
        if rule_id.endswith(suffix):
            return rule
    return None


@runtime_checkable
class ComplianceRepository(Protocol):
    """Persistence contract for ComplianceTest records (implemented in Unit 5)."""

    def save(self, test: ComplianceTest) -> None:
        """Persist a single ComplianceTest record."""
        ...

    def save_batch(self, case_id: str, tests: Sequence[ComplianceTest]) -> int:
        """Persist all ComplianceTest records for an evaluation run."""
        ...


class InMemoryComplianceRepository:
    """In-memory ComplianceRepository for Unit 4 testing."""

    def __init__(self) -> None:
        self._records: list[ComplianceTest] = []
        self._runs: dict[str, list[tuple[ComplianceTest, ...]]] = {}

    def save(self, test: ComplianceTest) -> None:
        if not isinstance(test, ComplianceTest):
            raise TypeError("test must be a ComplianceTest instance")
        self._records.append(test)

    def save_batch(self, case_id: str, tests: Sequence[ComplianceTest]) -> int:
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError("case_id cannot be empty")
        snapshot = tuple(tests)
        runs = self._runs.setdefault(case_id, [])
        runs.append(snapshot)
        return len(runs)

    @property
    def saved_tests(self) -> tuple[ComplianceTest, ...]:
        return tuple(self._records)

    def get_runs(self, case_id: str) -> tuple[tuple[ComplianceTest, ...], ...]:
        return tuple(self._runs.get(case_id, ()))


def _compare_decimal(actual: Decimal, operator: str, threshold: Decimal) -> bool:
    if isinstance(actual, float) or isinstance(threshold, float):
        raise TypeError("Float values are not permitted in policy evaluation")
    if not isinstance(actual, Decimal):
        actual = to_decimal(actual)
    if not isinstance(threshold, Decimal):
        threshold = to_decimal(threshold)

    if operator == ">=":
        return actual >= threshold
    if operator == "<=":
        return actual <= threshold
    if operator == ">":
        return actual > threshold
    if operator == "<":
        return actual < threshold
    if operator == "==":
        return actual == threshold
    raise ValueError(f"Unsupported numeric operator: {operator!r}")


# =========================================================
# 4.2 evaluate_rule()
# =========================================================


def evaluate_rule(
    rule: PolicyRule,
    context: EvaluationContext,
    actual_override: Any = _UNSET,
    lineage_override: tuple[InputLineage, ...] | None = None,
    details_override: dict[str, Any] | None = None,
    flags_override: tuple[str, ...] = (),
) -> ComplianceTest:
    """
    Evaluate one PolicyRule against an EvaluationContext.

    Step 1: Verify reviewer policy_version_confirmed and confirmed definition_status.
    Step 2: Resolve required_inputs (missing or conflict -> BLOCKED naming them).
    Step 3: Apply strict Decimal operator against rule.threshold.
    Step 4: Map outcome to ComplianceStatus and return ComplianceTest.
    """

    if not isinstance(rule, PolicyRule):
        raise TypeError("rule must be a PolicyRule")
    if not isinstance(context, EvaluationContext):
        raise TypeError("context must be an EvaluationContext")

    base_lineage = lineage_override if lineage_override is not None else ()
    base_details = details_override or {}

    # Step 1: policy confirmation & rule definition confirmation
    if not context.policy_version_confirmed:
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=rule.threshold,
            actual=None,
            status=ComplianceStatus.BLOCKED,
            reason="Policy version not confirmed by reviewer",
            input_lineage=base_lineage,
            flags=flags_override,
            details=base_details,
        )

    if rule.definition_status != "confirmed":
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=rule.threshold,
            actual=None,
            status=ComplianceStatus.BLOCKED,
            reason=f"Rule definition pending confirmation: {rule.rule_id}",
            input_lineage=base_lineage,
            flags=flags_override,
            details=base_details,
        )

    # Step 2: resolve required inputs if actual_override was not supplied
    resolved_lineage: list[InputLineage] = list(base_lineage)
    resolved_values: list[Any] = []

    if actual_override is _UNSET:
        missing_inputs: list[str] = []
        conflict_inputs: list[str] = []

        for key in rule.required_inputs:
            resolved = context.resolve_input(key)
            if resolved.status == "CONFLICT":
                conflict_inputs.append(key)
            elif resolved.status == "MISSING":
                missing_inputs.append(key)
            else:
                resolved_values.append(resolved.value)
                if resolved.lineage is not None:
                    resolved_lineage.append(resolved.lineage)

        if conflict_inputs:
            return ComplianceTest(
                case_id=context.case_id,
                rule_id=rule.rule_id,
                clause_ref=rule.clause_ref,
                policy_page=rule.policy_page,
                threshold=rule.threshold,
                actual=None,
                status=ComplianceStatus.BLOCKED,
                reason=(
                    "Unresolved conflict on required inputs: "
                    + ", ".join(conflict_inputs)
                ),
                input_lineage=tuple(resolved_lineage),
                flags=flags_override,
                details=base_details,
            )

        if missing_inputs:
            return ComplianceTest(
                case_id=context.case_id,
                rule_id=rule.rule_id,
                clause_ref=rule.clause_ref,
                policy_page=rule.policy_page,
                threshold=rule.threshold,
                actual=None,
                status=ComplianceStatus.BLOCKED,
                reason="Missing required inputs: " + ", ".join(missing_inputs),
                input_lineage=tuple(resolved_lineage),
                flags=flags_override,
                details=base_details,
            )

    # Handle MANUAL rules
    if rule.operator == "MANUAL":
        resolution = context.manual_resolutions.get(rule.rule_id)
        if resolution is not None:
            return ComplianceTest(
                case_id=context.case_id,
                rule_id=rule.rule_id,
                clause_ref=rule.clause_ref,
                policy_page=rule.policy_page,
                threshold=rule.threshold,
                actual=resolution.status.value,
                status=resolution.status,
                reason=resolution.note,
                input_lineage=(
                    InputLineage(
                        key=rule.rule_id,
                        value=resolution.status.value,
                        source=f"reviewer:{resolution.source}",
                        timestamp=resolution.reviewed_at,
                    ),
                ),
                flags=flags_override,
                details={
                    **base_details,
                    "prompt": rule.prompt,
                    "reviewer_id": resolution.reviewer_id,
                    "evidence_source": resolution.source,
                },
                raises_policy_breach=(resolution.status == ComplianceStatus.FAIL),
            )

        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=rule.threshold,
            actual=None,
            status=ComplianceStatus.MANUAL_REVIEW,
            reason=rule.prompt or rule.description or "Manual verification required",
            input_lineage=tuple(resolved_lineage),
            flags=flags_override,
            details={**base_details, "prompt": rule.prompt},
        )

    # Determine actual value
    if actual_override is not _UNSET:
        actual = actual_override
    elif len(resolved_values) == 1:
        actual = resolved_values[0]
    elif resolved_values:
        actual = resolved_values[0]
    else:
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=rule.threshold,
            actual=None,
            status=ComplianceStatus.BLOCKED,
            reason=f"No input value available for rule {rule.rule_id}",
            input_lineage=tuple(resolved_lineage),
            flags=flags_override,
            details=base_details,
        )

    if rule.operator == "CONDITIONAL":
        outcome = (
            ComplianceStatus(rule.conditional_outcome)
            if rule.conditional_outcome
            else ComplianceStatus.CONDITIONAL
        )
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=rule.threshold,
            actual=actual,
            status=outcome,
            reason=rule.description,
            input_lineage=tuple(resolved_lineage),
            flags=flags_override,
            details=base_details,
        )

    # Step 3 & 4: strict Decimal comparison
    if rule.threshold is None or not isinstance(rule.threshold, Decimal):
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=rule.threshold,
            actual=actual,
            status=ComplianceStatus.BLOCKED,
            reason=f"Numeric threshold missing for rule {rule.rule_id}",
            input_lineage=tuple(resolved_lineage),
            flags=flags_override,
            details=base_details,
        )

    if not isinstance(actual, Decimal):
        if isinstance(actual, float):
            raise TypeError("Float values are not permitted in policy evaluation")
        actual = to_decimal(actual)

    passed = _compare_decimal(actual, rule.operator, rule.threshold)

    if passed:
        status = ComplianceStatus.PASS
        reason = (
            f"Actual {actual} {rule.operator} threshold {rule.threshold}"
        )
    else:
        status = (
            ComplianceStatus(rule.conditional_outcome)
            if rule.conditional_outcome
            else ComplianceStatus.FAIL
        )
        reason = (
            f"Actual {actual} failed {rule.operator} threshold {rule.threshold}"
        )

    return ComplianceTest(
        case_id=context.case_id,
        rule_id=rule.rule_id,
        clause_ref=rule.clause_ref,
        policy_page=rule.policy_page,
        threshold=rule.threshold,
        actual=actual,
        status=status,
        reason=reason,
        input_lineage=tuple(resolved_lineage),
        flags=flags_override,
        details=base_details,
        raises_policy_breach=(status == ComplianceStatus.FAIL),
    )


# =========================================================
# 4.14 evaluate_all()
# =========================================================


def _blocked_summary_no_locked_policy(
    case_id: str,
    regime: str,
    reason: str,
    policy_version_confirmed: bool,
    repository: ComplianceRepository | None,
) -> PolicySummary:
    rule_ids = [
        ("issuer_rating", "Credit Rating, p.38", 38),
        ("market_cap", "Market Capitalisation, p.38", 38),
        ("profitability", "Profitability, p.38", 38),
        ("free_float", "Free Float, p.38", 38),
        ("bank_holding", "Holding Limit, p.39", 39),
        ("allotment_concentration", "Other limits, p.40", 40),
        ("stop_loss", "Stop-Loss Policy, p.46", 46),
        ("internal_single_ipo_limit", "Other limits, p.40", 40),
        ("internal_aggregate_limit", "Other limits, p.40", 40),
        ("regulatory_single_entity_limit", "Regulatory Limits, p.39", 39),
        ("regulatory_aggregate_limit", "Regulatory Limits, p.39", 39),
        ("regulatory_cme_limit", "Capital Market Exposure Ceiling, p.25", 25),
    ]
    blocked_tests = tuple(
        ComplianceTest(
            case_id=case_id,
            rule_id=f"{regime.lower()}_{rid}",
            clause_ref=clause,
            policy_page=page,
            threshold=None,
            actual=None,
            status=ComplianceStatus.BLOCKED,
            reason=reason,
        )
        for rid, clause, page in rule_ids
    )
    if repository is not None:
        repository.save_batch(case_id, blocked_tests)

    counts = {s.value: 0 for s in ComplianceStatus}
    counts[ComplianceStatus.BLOCKED.value] = len(blocked_tests)

    return PolicySummary(
        case_id=case_id,
        regime=regime,
        policy_id="UNLOADED",
        policy_version_label="UNLOADED",
        policy_content_hash="",
        policy_version_confirmed=policy_version_confirmed,
        automated_conclusion_allowed=False,
        counts_by_status=counts,
        results=blocked_tests,
        approval_route=None,
        exceptions=(),
    )


def _qualify_result(test: ComplianceTest, ctx: EvaluationContext, policy_unverified: bool) -> ComplianceTest:
    """Keep provisional arithmetic visible without presenting it as a compliance decision."""
    from dataclasses import replace
    unverified = []
    evidence = ctx.get_reviewer_input("input_evidence", {})
    evidence = evidence if isinstance(evidence, dict) else {}
    def same_value(a, b):
        if isinstance(a, (list, tuple)) or isinstance(b, (list, tuple)):
            return isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b) and all(same_value(x, y) for x, y in zip(a, b))
        try:
            return Decimal(str(a)) == Decimal(str(b))
        except (ValueError, ArithmeticError):
            return a == b
    def documented(key):
        entry = evidence.get(key)
        return (isinstance(entry, dict) and entry.get("verified") is True
                and all(str(entry.get(k) or "").strip() for k in ("source", "as_of", "reason"))
                and same_value(entry.get("value"), ctx.reviewer_inputs.get(key)))
    def verified_metric(key):
        metric = ctx.metrics.get(key)
        return bool(metric and metric.status == "CALCULATED" and metric.inputs and
                    all(i.validation_status in {"verified", "overridden", "reviewer"} for i in metric.inputs))
    for item in test.input_lineage:
        if item.validation_status and item.validation_status not in {"verified", "overridden", "reviewer"}:
            unverified.append(item.key)
        if item.source == "reviewer" and not documented(item.key):
            unverified.append(item.key)
        if item.source == "calculated" and not verified_metric(item.key) and item.validation_status != "verified":
            unverified.append(item.key)
    if any(flag in test.flags for flag in ("STALE", "NET_WORTH_DERIVED_CONFLICT", "EXISTING_GROUP_ALLOTMENT_DEFAULTED_TO_ZERO")):
        unverified.append("conflicting or stale inputs")
    if ctx.flags.get("transaction_review_required"):
        unverified.append("transaction purpose or amount basis")
    if not policy_unverified and not unverified:
        return test
    details = dict(test.details)
    details["provisional_status"] = test.status.value
    details["evidence_pending"] = ", ".join(dict.fromkeys(unverified))
    if policy_unverified:
        details["policy_label"] = "policy unverified"
    original_flags = tuple("PROVISIONAL_BREACH" if f == "POLICY_BREACH" else f for f in test.flags)
    flags = tuple(dict.fromkeys((*original_flags, *(("policy unverified",) if policy_unverified else ()),
                                 *(("EVIDENCE_UNVERIFIED",) if unverified else ()))))
    status = test.status
    if status in {ComplianceStatus.PASS, ComplianceStatus.FAIL, ComplianceStatus.CONDITIONAL}:
        status = ComplianceStatus.MANUAL_REVIEW
    reason = "Provisional calculation — " + ("policy unverified; confirmation pending" if policy_unverified else "source verification pending")
    if unverified:
        reason += "; review " + ", ".join(dict.fromkeys(unverified))
    if test.reason:
        reason += ". " + test.reason
    return replace(test, status=status, reason=reason, flags=flags, details=details, raises_policy_breach=False)


def evaluate_all(
    case_id: str,
    context: EvaluationContext | None = None,
    policy: PolicyVersion | None = None,
    policy_path: str | Path | None = None,
    repository: ComplianceRepository | None = None,
    allow_demo_unverified: bool = False,
) -> PolicySummary:
    """
    Run all policy checks, manual conditions, limits, and approval routing.

    Persists ComplianceTest records if repository is supplied.
    Sets automated_conclusion_allowed=False whenever any result is BLOCKED or
    MANUAL_REVIEW, policy_version_confirmed is False, or the policy is running
    in DEMO-UNVERIFIED mode.
    Never emits an overall approve or reject decision.
    """

    from app.modules.policy.approval_route import resolve_approval_route
    from app.modules.policy.checks.bank_holding import check_bank_holding
    from app.modules.policy.checks.concentration import (
        check_allotment_concentration,
    )
    from app.modules.policy.checks.free_float import check_free_float
    from app.modules.policy.checks.manual_conditions import (
        evaluate_manual_conditions,
    )
    from app.modules.policy.checks.market_cap import (
        check_post_issue_market_cap,
    )
    from app.modules.policy.checks.profitability import check_profitability
    from app.modules.policy.checks.rating import check_issuer_rating
    from app.modules.policy.checks.stop_loss import check_stop_loss
    from app.modules.policy.limits import evaluate_limits

    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError("case_id cannot be empty")

    if repository is not None and not isinstance(
        repository, ComplianceRepository
    ):
        raise TypeError("repository does not implement ComplianceRepository")

    ctx = context if context is not None else EvaluationContext(case_id=case_id)
    if ctx.case_id != case_id:
        raise ValueError("context.case_id must match case_id")

    active_policy = policy or ctx.policy_version
    if active_policy is None:
        target_path = policy_path or _DEFAULT_POLICY_PATH
        try:
            active_policy = load_policy(target_path, allow_draft=False)
        except PolicyError as exc:
            if not allow_demo_unverified:
                return _blocked_summary_no_locked_policy(
                    case_id=case_id,
                    regime=ctx.regime,
                    reason=f"No locked policy available: {exc}",
                    policy_version_confirmed=ctx.policy_version_confirmed,
                    repository=repository,
                )
            try:
                active_policy = load_policy(target_path, allow_draft=True)
            except PolicyError as draft_exc:
                return _blocked_summary_no_locked_policy(
                    case_id=case_id,
                    regime=ctx.regime,
                    reason=f"No policy available: {draft_exc}",
                    policy_version_confirmed=ctx.policy_version_confirmed,
                    repository=repository,
                )

    is_demo_unverified = active_policy.status != "locked"
    if is_demo_unverified and not allow_demo_unverified:
        return _blocked_summary_no_locked_policy(
            case_id=case_id,
            regime=ctx.regime,
            reason=(
                f"Policy {active_policy.policy_id} has status "
                f"{active_policy.status!r}, expected 'locked'"
            ),
            policy_version_confirmed=ctx.policy_version_confirmed,
            repository=repository,
        )

    # Ensure context carries the active policy_version.
    if ctx.policy_version is not active_policy:
        ctx = EvaluationContext(
            case_id=ctx.case_id,
            regime=ctx.regime,
            policy_version=active_policy,
            policy_version_confirmed=ctx.policy_version_confirmed,
            metrics=ctx.metrics,
            fields=ctx.fields,
            reviewer_inputs=ctx.reviewer_inputs,
            rating=ctx.rating,
            exposure=ctx.exposure,
            reference_exposure=ctx.reference_exposure,
            manual_resolutions=ctx.manual_resolutions,
            price_band_status=ctx.price_band_status,
            price_snapshot_timestamp=ctx.price_snapshot_timestamp,
            price_snapshot_is_stale=ctx.price_snapshot_is_stale,
            snapshot_max_age_hours=ctx.snapshot_max_age_hours,
            flags=ctx.flags,
            as_of=ctx.as_of,
            reference_date=ctx.reference_date,
            field_history=ctx.field_history,
        )

    results: list[ComplianceTest] = []
    results.append(check_issuer_rating(ctx))

    if find_rule(active_policy, ctx.regime, "market_cap") is not None:
        results.append(check_post_issue_market_cap(ctx))

    results.append(check_profitability(ctx))
    results.append(check_free_float(ctx))
    results.append(check_bank_holding(ctx))
    results.append(check_allotment_concentration(ctx))
    results.append(check_stop_loss(ctx))
    results.extend(evaluate_manual_conditions(ctx))

    proposed_amount = ctx.get_reviewer_input("proposed_amount")
    results.extend(evaluate_limits(ctx, proposed_amount=proposed_amount))

    results = [_qualify_result(test, ctx, is_demo_unverified or not ctx.policy_version_confirmed)
               for test in results]

    approval_route = resolve_approval_route(active_policy, ctx.regime)

    if repository is not None:
        repository.save_batch(case_id, results)

    counter = Counter(test.status.value for test in results)
    counts = {s.value: counter.get(s.value, 0) for s in ComplianceStatus}

    has_blocking_or_manual = any(
        test.status in {ComplianceStatus.BLOCKED, ComplianceStatus.MANUAL_REVIEW}
        for test in results
    )
    automated_conclusion_allowed = (
        ctx.policy_version_confirmed
        and not is_demo_unverified
        and not has_blocking_or_manual
    )

    exceptions: list[dict[str, Any]] = []
    for test in results:
        if test.raises_policy_breach:
            exceptions.append(
                {
                    "type": "POLICY_BREACH",
                    "rule_id": test.rule_id,
                    "clause_ref": test.clause_ref,
                    "reason": test.reason,
                }
            )
        if "STALE" in test.flags:
            exceptions.append(
                {
                    "type": "STALE_DATA",
                    "rule_id": test.rule_id,
                    "clause_ref": test.clause_ref,
                    "reason": "Stale snapshot flagged during policy check",
                }
            )
        if "NET_WORTH_DERIVED_CONFLICT" in test.flags:
            exceptions.append(
                {
                    "type": "CONFLICT",
                    "rule_id": test.rule_id,
                    "clause_ref": test.clause_ref,
                    "reason": test.details.get("net_worth_conflict_reason", ""),
                }
            )

    return PolicySummary(
        case_id=case_id,
        regime=ctx.regime,
        policy_id=active_policy.policy_id,
        policy_version_label=active_policy.version_label,
        policy_content_hash=active_policy.content_hash,
        policy_version_confirmed=ctx.policy_version_confirmed,
        automated_conclusion_allowed=automated_conclusion_allowed,
        counts_by_status=counts,
        results=tuple(results),
        approval_route=approval_route,
        exceptions=tuple(exceptions),
        policy_unverified=is_demo_unverified,
        policy_label="policy unverified" if is_demo_unverified else None,
    )
