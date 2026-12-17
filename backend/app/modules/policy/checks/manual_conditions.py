"""
Manual-condition checklist evaluation for UC2 (Unit 4, function 4.10).

Produces MANUAL_REVIEW rows with prompts pointing where to look for conditions
the package cannot verify automatically, and allows reviewer resolutions.
"""

from decimal import Decimal

from app.modules.policy.models import (
    ComplianceTest,
    EvaluationContext,
    PolicyRule,
)
from app.modules.policy.rule_engine import evaluate_rule


_DEFAULT_MANUAL_RULES: dict[str, tuple[PolicyRule, ...]] = {
    "MAINBOARD": (
        PolicyRule(
            rule_id="mainboard_manual_track_record",
            rule_name="Investee Track Record",
            clause_ref="Equity - IPO/FPO/OFS/QIB, Eligibility Criteria, p.38",
            policy_page=38,
            operator="MANUAL",
            threshold=Decimal("5"),
            unit="years",
            required_inputs=(),
            applies_to=("MAINBOARD",),
            prompt="Verify in RHP Business / History section that investee has an operating track record of at least 5 years.",
        ),
        PolicyRule(
            rule_id="mainboard_manual_legal_cases",
            rule_name="No Material Legal Cases or Economic Offences",
            clause_ref="Equity - IPO/FPO/OFS/QIB, Litigation & Governance, p.39",
            policy_page=39,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("MAINBOARD",),
            prompt="Review RHP Outstanding Litigation and Material Developments section for material legal, civil, or economic offences.",
        ),
        PolicyRule(
            rule_id="mainboard_manual_no_default",
            rule_name="No Default on Obligations in Last 5 Years",
            clause_ref="Equity - IPO/FPO/OFS/QIB, Default History, p.39",
            policy_page=39,
            operator="MANUAL",
            threshold=Decimal("5"),
            unit="years",
            required_inputs=(),
            applies_to=("MAINBOARD",),
            prompt="Verify in RHP Risk Factors / Financial Indebtedness that issuer has no default on obligations in the last 5 years.",
        ),
        PolicyRule(
            rule_id="mainboard_manual_registered_exchange",
            rule_name="Listed on a Registered Indian Exchange",
            clause_ref="Equity - IPO/FPO/OFS/QIB, Listing Eligibility, p.38",
            policy_page=38,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("MAINBOARD",),
            prompt="Confirm in RHP Cover Page / General Information that proposed listing is on a registered Indian stock exchange (NSE/BSE).",
        ),
        PolicyRule(
            rule_id="mainboard_manual_no_conflict_of_interest",
            rule_name="No Conflict of Interest with the Bank",
            clause_ref="Equity - IPO/FPO/OFS/QIB, Conflict of Interest, p.40",
            policy_page=40,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("MAINBOARD",),
            prompt="Confirm via internal compliance check that there is no conflict of interest between the bank and the issuer/promoters.",
        ),
        PolicyRule(
            rule_id="mainboard_manual_sebi_takeover",
            rule_name="Not Attracting SEBI Takeover Regulations",
            clause_ref="Equity - IPO/FPO/OFS/QIB, Regulatory Compliance, p.39",
            policy_page=39,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("MAINBOARD",),
            prompt="Confirm that the proposed subscription does not attract SEBI (SAST) takeover regulations.",
        ),
        PolicyRule(
            rule_id="mainboard_manual_br_act_19_2",
            rule_name="Banking Regulation Act Section 19(2) and RBI Limits",
            clause_ref="Equity - IPO/FPO/OFS/QIB, Statutory Ceilings, p.25",
            policy_page=25,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("MAINBOARD",),
            prompt="Confirm compliance with Banking Regulation Act Section 19(2) and RBI guidelines.",
        ),
        PolicyRule(
            rule_id="mainboard_manual_bank_crar",
            rule_name="Bank CRAR Not Below Minimum Post-Investment",
            clause_ref="Capital Adequacy and Prudential Checks, p.25",
            policy_page=25,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("MAINBOARD",),
            prompt="Confirm from Treasury / Finance that bank CRAR remains above regulatory minimum post-investment.",
        ),
        PolicyRule(
            rule_id="mainboard_manual_bank_net_profit",
            rule_name="Bank Reported Net Profit in Preceding Two Financial Years",
            clause_ref="Prudential Eligibility for Equity Investment, p.25",
            policy_page=25,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("MAINBOARD",),
            prompt="Confirm from Bank audited financials that AU SFB reported net profit in each of the preceding two financial years.",
        ),
        PolicyRule(
            rule_id="mainboard_manual_rbi_defaulter_list",
            rule_name="Not in RBI Defaulter List",
            clause_ref="Equity - IPO/FPO/OFS/QIB, Credit Hygiene, p.40",
            policy_page=40,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("MAINBOARD",),
            prompt="Independently verify RBI wilful defaulter / CIBIL defaulter list (reference note states clean, package has no source).",
        ),
        PolicyRule(
            rule_id="mainboard_manual_ic_approval",
            rule_name="IC Approval Obtained",
            clause_ref="Delegated Authority and Governance, p.45",
            policy_page=45,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("MAINBOARD",),
            prompt="Verify formal Investment Committee approval sign-off before execution.",
        ),
    ),
    "SME": (
        PolicyRule(
            rule_id="sme_manual_track_record",
            rule_name="SME Investee Track Record",
            clause_ref="Equity - SME IPO, Eligibility Criteria, p.41",
            policy_page=41,
            operator="MANUAL",
            threshold=Decimal("2"),
            unit="years",
            required_inputs=(),
            applies_to=("SME",),
            prompt="Verify in RHP Business / History section that SME investee has an operating track record of at least 2 years.",
        ),
        PolicyRule(
            rule_id="sme_manual_legal_cases",
            rule_name="No Material Legal Cases or Economic Offences",
            clause_ref="Equity - SME IPO, Litigation & Governance, p.42",
            policy_page=42,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("SME",),
            prompt="Review RHP Outstanding Litigation section for material legal, civil, or economic offences.",
        ),
        PolicyRule(
            rule_id="sme_manual_no_default",
            rule_name="No Default on Obligations in Last 2 Years",
            clause_ref="Equity - SME IPO, Default History, p.42",
            policy_page=42,
            operator="MANUAL",
            threshold=Decimal("2"),
            unit="years",
            required_inputs=(),
            applies_to=("SME",),
            prompt="Verify in RHP Risk Factors / Financial Indebtedness that SME issuer has no default on obligations in the last 2 years.",
        ),
        PolicyRule(
            rule_id="sme_manual_registered_exchange",
            rule_name="Listed on a Registered Indian SME Exchange",
            clause_ref="Equity - SME IPO, Listing Eligibility, p.41",
            policy_page=41,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("SME",),
            prompt="Confirm in RHP Cover Page that proposed listing is on a registered Indian SME platform (NSE Emerge / BSE SME).",
        ),
        PolicyRule(
            rule_id="sme_manual_no_conflict_of_interest",
            rule_name="No Conflict of Interest with the Bank",
            clause_ref="Equity - SME IPO, Conflict of Interest, p.43",
            policy_page=43,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("SME",),
            prompt="Confirm via internal compliance check that there is no conflict of interest between the bank and the issuer/promoters.",
        ),
        PolicyRule(
            rule_id="sme_manual_sebi_takeover",
            rule_name="Not Attracting SEBI Takeover Regulations",
            clause_ref="Equity - SME IPO, Regulatory Compliance, p.42",
            policy_page=42,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("SME",),
            prompt="Confirm that the proposed subscription does not attract SEBI (SAST) takeover regulations.",
        ),
        PolicyRule(
            rule_id="sme_manual_br_act_19_2",
            rule_name="Banking Regulation Act Section 19(2) and RBI Limits",
            clause_ref="Equity - SME IPO, Statutory Ceilings, p.25",
            policy_page=25,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("SME",),
            prompt="Confirm compliance with Banking Regulation Act Section 19(2) and RBI guidelines.",
        ),
        PolicyRule(
            rule_id="sme_manual_bank_crar",
            rule_name="Bank CRAR Not Below Minimum Post-Investment",
            clause_ref="Capital Adequacy and Prudential Checks, p.25",
            policy_page=25,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("SME",),
            prompt="Confirm from Treasury / Finance that bank CRAR remains above regulatory minimum post-investment.",
        ),
        PolicyRule(
            rule_id="sme_manual_bank_net_profit",
            rule_name="Bank Reported Net Profit in Preceding Two Financial Years",
            clause_ref="Prudential Eligibility for Equity Investment, p.25",
            policy_page=25,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("SME",),
            prompt="Confirm from Bank audited financials that AU SFB reported net profit in each of the preceding two financial years.",
        ),
        PolicyRule(
            rule_id="sme_manual_rbi_defaulter_list",
            rule_name="Not in RBI Defaulter List",
            clause_ref="Equity - SME IPO, Credit Hygiene, p.43",
            policy_page=43,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("SME",),
            prompt="Independently verify RBI wilful defaulter / CIBIL defaulter list.",
        ),
        PolicyRule(
            rule_id="sme_manual_ic_approval",
            rule_name="IC Approval Obtained",
            clause_ref="Delegated Authority and Governance, p.45",
            policy_page=45,
            operator="MANUAL",
            threshold=None,
            unit="boolean",
            required_inputs=(),
            applies_to=("SME",),
            prompt="Verify formal Investment Committee approval sign-off before execution.",
        ),
    ),
}


def evaluate_manual_conditions(context: EvaluationContext) -> list[ComplianceTest]:
    """
    Evaluate all manual-condition rules for the active regime.

    Unresolved rules emit MANUAL_REVIEW with source-location prompts; resolved
    rules emit the reviewer-recorded status, note, and evidence source.
    """

    if context.policy_version is not None:
        rules = [
            rule
            for rule in context.policy_version.rule_sets.get(
                context.regime, {}
            ).values()
            if rule.operator == "MANUAL"
        ]
    else:
        rules = list(_DEFAULT_MANUAL_RULES[context.regime])

    return [evaluate_rule(rule, context) for rule in rules]
