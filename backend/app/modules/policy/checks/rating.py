"""
Issuer credit rating check for UC2 (Unit 4, function 4.3).

Compares issuer long-term rating against ordered scale (AAA to D) and
requires Stable outlook. Licensed rating rationale text is not exported.
"""

from decimal import Decimal

from app.core.enums import ComplianceStatus
from app.modules.policy.models import (
    ComplianceTest,
    EvaluationContext,
    InputLineage,
    PolicyRule,
)
from app.modules.policy.rule_engine import evaluate_rule, find_rule


_DEFAULT_RATING_SCALE = (
    "AAA",
    "AA+",
    "AA",
    "AA-",
    "A+",
    "A",
    "A-",
    "BBB+",
    "BBB",
    "BBB-",
    "BB+",
    "BB",
    "BB-",
    "B+",
    "B",
    "B-",
    "C",
    "D",
)

_DEFAULT_RATING_RULES = {
    "MAINBOARD": PolicyRule(
        rule_id="mainboard_issuer_rating",
        rule_name="Minimum Issuer Long-Term Rating",
        clause_ref="Equity - IPO/FPO/OFS/QIB, Credit Rating, p.38",
        policy_page=38,
        operator=">=",
        threshold="BBB-",
        unit="rating",
        required_inputs=("issuer_rating", "issuer_rating_outlook"),
        definition_status="confirmed",
        applies_to=("MAINBOARD",),
    ),
    "SME": PolicyRule(
        rule_id="sme_issuer_rating",
        rule_name="Minimum Issuer Long-Term Rating",
        clause_ref="Equity - SME IPO, Credit Rating, p.41",
        policy_page=41,
        operator=">=",
        threshold="BBB-",
        unit="rating",
        required_inputs=("issuer_rating", "issuer_rating_outlook"),
        definition_status="confirmed",
        applies_to=("SME",),
    ),
}


def _normalise_rating_symbol(symbol: str) -> str:
    cleaned = symbol.strip().upper()
    for prefix in ("CRISIL ", "ICRA ", "CARE ", "IND ", "BWR ", "ACUITE "):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip()
    return cleaned


def check_issuer_rating(context: EvaluationContext) -> ComplianceTest:
    """
    Evaluate issuer long-term credit rating and outlook.

    - Missing rating document -> BLOCKED.
    - Unparseable rating or unstated/non-issuer rating kind -> MANUAL_REVIEW.
    - Licensed content: stores only rating, outlook, agency, and page; never
      exports full rationale text.
    """

    rule = (
        find_rule(context.policy_version, context.regime, "issuer_rating")
        or _DEFAULT_RATING_RULES[context.regime]
    )

    if not context.policy_version_confirmed or rule.definition_status != "confirmed":
        return evaluate_rule(rule, context, actual_override=None)

    rating_rec = context.rating
    if rating_rec is None:
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=f"{rule.threshold}/Stable",
            actual=None,
            status=ComplianceStatus.BLOCKED,
            reason="Rating rationale document absent",
        )

    scale = (
        context.policy_version.rating_scale
        if context.policy_version is not None
        else _DEFAULT_RATING_SCALE
    )
    scale_map = {grade.upper(): len(scale) - idx for idx, grade in enumerate(scale)}

    # Licensed storage: only metadata (agency, rating, outlook, page), never exportable body text.
    lineage = (
        InputLineage(
            key="issuer_rating",
            value=f"{rating_rec.rating}/{rating_rec.outlook}".strip("/"),
            source="rating_rationale",
            source_file_id=rating_rec.source_document_id,
            source_page=rating_rec.source_page,
        ),
    )

    base_details = {
        "agency": rating_rec.agency,
        "rating": rating_rec.rating,
        "outlook": rating_rec.outlook,
        "action": rating_rec.action,
        "rating_date": rating_rec.rating_date.isoformat()
        if rating_rec.rating_date
        else None,
        "rating_kind": rating_rec.rating_kind,
        "source_page": rating_rec.source_page,
        "licensed": rating_rec.licensed,
        "exportable": not rating_rec.licensed,
    }

    if rating_rec.raw_text and (not rating_rec.rating or not rating_rec.outlook):
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=f"{rule.threshold}/Stable",
            actual=rating_rec.raw_text if not rating_rec.licensed else "UNPARSEABLE",
            status=ComplianceStatus.MANUAL_REVIEW,
            reason="Rating rationale text could not be parsed cleanly",
            input_lineage=lineage,
            flags=("LICENSED_NO_EXPORT",) if rating_rec.licensed else (),
            details=base_details,
        )

    if rating_rec.rating_kind is None or rating_rec.rating_kind.lower() not in {
        "issuer",
        "issuer_long_term",
    }:
        quoted = rating_rec.quoted_text or (
            f"{rating_rec.agency} {rating_rec.rating}/{rating_rec.outlook}".strip()
        )
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=f"{rule.threshold}/Stable",
            actual=f"{rating_rec.rating}/{rating_rec.outlook}".strip("/"),
            status=ComplianceStatus.MANUAL_REVIEW,
            reason=(
                "Rating kind (issuer vs facility) not stated or not issuer long-term: "
                f"{quoted}"
            ),
            input_lineage=lineage,
            flags=("LICENSED_NO_EXPORT",) if rating_rec.licensed else (),
            details={**base_details, "quoted_text": quoted},
        )

    norm_rating = _normalise_rating_symbol(rating_rec.rating)
    norm_threshold = _normalise_rating_symbol(str(rule.threshold or "BBB-"))

    if norm_rating not in scale_map or norm_threshold not in scale_map:
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=f"{rule.threshold}/Stable",
            actual=f"{rating_rec.rating}/{rating_rec.outlook}",
            status=ComplianceStatus.MANUAL_REVIEW,
            reason=f"Unrecognised rating grade on policy scale: {rating_rec.rating!r}",
            input_lineage=lineage,
            flags=("LICENSED_NO_EXPORT",) if rating_rec.licensed else (),
            details=base_details,
        )

    actual_score = Decimal(scale_map[norm_rating])
    threshold_score = Decimal(scale_map[norm_threshold])

    numeric_rule = PolicyRule(
        rule_id=rule.rule_id,
        rule_name=rule.rule_name,
        clause_ref=rule.clause_ref,
        policy_page=rule.policy_page,
        operator=">=",
        threshold=threshold_score,
        unit="rating",
        required_inputs=rule.required_inputs,
        definition_status=rule.definition_status,
        applies_to=rule.applies_to,
    )

    grade_eval = evaluate_rule(
        numeric_rule,
        context,
        actual_override=actual_score,
        lineage_override=lineage,
        details_override=base_details,
        flags_override=("LICENSED_NO_EXPORT",) if rating_rec.licensed else (),
    )

    outlook_ok = rating_rec.outlook.strip().casefold() == "stable"
    actual_display = f"{norm_rating}/{rating_rec.outlook.strip()}"
    threshold_display = f"{norm_threshold}/Stable"

    if grade_eval.status == ComplianceStatus.PASS and outlook_ok:
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=threshold_display,
            actual=actual_display,
            status=ComplianceStatus.PASS,
            reason=f"Issuer rating {actual_display} satisfies >= {threshold_display}",
            input_lineage=lineage,
            flags=("LICENSED_NO_EXPORT",) if rating_rec.licensed else (),
            details=base_details,
        )

    failure_reasons: list[str] = []
    if grade_eval.status != ComplianceStatus.PASS:
        failure_reasons.append(
            f"rating {norm_rating} is below minimum {norm_threshold}"
        )
    if not outlook_ok:
        failure_reasons.append(
            f"outlook {rating_rec.outlook!r} is not 'Stable'"
        )

    return ComplianceTest(
        case_id=context.case_id,
        rule_id=rule.rule_id,
        clause_ref=rule.clause_ref,
        policy_page=rule.policy_page,
        threshold=threshold_display,
        actual=actual_display,
        status=ComplianceStatus.FAIL,
        reason="Issuer rating check failed: " + "; ".join(failure_reasons),
        input_lineage=lineage,
        flags=("LICENSED_NO_EXPORT", "POLICY_BREACH")
        if rating_rec.licensed
        else ("POLICY_BREACH",),
        details=base_details,
        raises_policy_breach=True,
    )
