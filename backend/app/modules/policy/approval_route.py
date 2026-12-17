"""
Approval route resolution for UC2 (Unit 4, function 4.13).

Returns the governance routing text from the Investment Policy for Mainboard or
SME regimes. The system never records an approval decision itself.
"""

from app.modules.policy.models import ApprovalRoute, PolicyVersion


def resolve_approval_route(
    policy: PolicyVersion | None,
    regime: str,
) -> ApprovalRoute:
    """
    Resolve the Investment Policy approval route for the requested regime.

    Returns a BLOCKED ApprovalRoute if the policy or regime rule set is missing.
    Never sets an approval status.
    """

    if not isinstance(regime, str) or not regime.strip():
        return ApprovalRoute(
            regime=str(regime),
            status="BLOCKED",
            reason="Regime must be a non-empty string",
        )

    if policy is None:
        return ApprovalRoute(
            regime=regime,
            status="BLOCKED",
            reason="No policy loaded",
        )

    if regime not in policy.rule_sets:
        return ApprovalRoute(
            regime=regime,
            status="BLOCKED",
            reason=f"Rule set missing for regime {regime!r}",
        )

    route = policy.approval_routes.get(regime)
    if route is None:
        return ApprovalRoute(
            regime=regime,
            status="BLOCKED",
            reason=f"Approval route missing for regime {regime!r}",
        )

    return route
