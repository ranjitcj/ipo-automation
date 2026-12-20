"""Reviewer corrections and case inputs."""
from decimal import Decimal
from sqlalchemy import select
from app.core.exceptions import Conflict, NotFound, ValidationFailed
from app.core.numeric import to_decimal, parse_indian_number
from app.core.units import normalize_unit
from app.db.models.override import CaseInputModel
from app.db.models.case import CaseModel
from app.db.models.field import ExtractedFieldModel
from app.db.models.exception import ExceptionModel
from app.db.models.review import CaseVersionModel, CommentModel
from app.db.repositories.override_repo import OverrideRepository
from app.db.repositories.exception_repo import ExceptionRepository
from app.db.repositories.audit_repo import AuditRepository
from app.modules.validation.models import Evidence
from app.modules.validation.plausibility import check_plausibility


def editable(case_id, session):
    case = session.get(CaseModel, case_id)
    if not case:
        raise NotFound("Case not found")
    version = session.scalars(select(CaseVersionModel).where(
        CaseVersionModel.case_id == case_id, CaseVersionModel.version_no == case.current_version)).first()
    if case.approval_status == "APPROVED" or (version and version.locked):
        raise Conflict("Approved version is locked. Create a new version.")
    return case


def rationale(text):
    if not isinstance(text, str) or len(text.strip()) < 10:
        raise ValidationFailed("Reason must contain at least 10 characters")
    return text.strip()


def submit_correction(field_id, new_value, unit, reason, reviewer, *, session, recompute=None):
    reason = rationale(reason)
    field = session.get(ExtractedFieldModel, field_id)
    if not field:
        raise NotFound("Field not found")
    case = editable(field.case_id, session)
    if not unit:
        raise ValidationFailed("Unit required")
    try:
        value = parse_indian_number(str(new_value)) if field.value_numeric is not None else new_value
        if field.value_numeric is not None and not isinstance(value, Decimal):
            raise ValueError()
    except (ValueError, TypeError):
        raise ValidationFailed("Invalid value") from None
    try:
        if isinstance(value, Decimal):
            normalize_unit(value, unit, field.unit)
    except ValueError:
        raise ValidationFailed("Unit incompatible with field") from None
    evidence = Evidence(field.field_key, field.period_label, field.basis, value, unit, "REVIEWER")
    if check_plausibility(evidence):
        raise ValidationFailed("Correction fails plausibility checks")
    case.current_version += 1
    session.add(CaseVersionModel(case_id=case.id, version_no=case.current_version,
                                 reason=reason, created_by=reviewer))
    override = OverrideRepository(session).add_override(field_id=field_id, unit=unit, reason=reason,
        reviewer_id=reviewer, new_value_numeric=value if isinstance(value, Decimal) else None,
        new_value_text=None if isinstance(value, Decimal) else str(value), version=case.current_version)
    if recompute is None:
        from app.modules.review.pipeline import recalculate
        deltas = recalculate(case.id, field.field_key, session=session)
    else:
        deltas = recompute(case.id, field.field_key)
    AuditRepository(session).append(case_id=case.id, actor=reviewer, action="FIELD_CORRECTED",
        entity="field", entity_id=field_id, before={"value": str(field.value_numeric if field.value_numeric is not None else field.value_text)},
        after={"value": str(value), "unit": unit, "override_id": override.id,
               "source_file": field.document_id, "page": field.page_no}, reason=reason, version=case.current_version)
    return override, deltas


def resolve_conflict(conflict_id, selected_value, selected_source, rationale_text, reviewer, *,
                     session, manual=False, recompute=None):
    reason = rationale(rationale_text)
    exc = session.get(ExceptionModel, conflict_id)
    if not exc or exc.type != "CONFLICT":
        raise NotFound("Conflict not found")
    editable(exc.case_id, session)
    candidates = exc.source_refs_json or []
    matches = [r for r in candidates if str(r.get("value")) == str(selected_value)
               and str(r.get("document_id")) == str(selected_source)]
    if not manual and not matches:
        raise ValidationFailed("Selection must match a candidate")
    field_id = next((r.get("field_id") for r in (matches or candidates) if r.get("field_id")), None)
    if not field_id:
        raise ValidationFailed("Conflict has no linked field")
    field = session.get(ExtractedFieldModel, field_id)
    if not field:
        raise NotFound("Field not found")
    submit_correction(field_id, selected_value, field.unit, reason, reviewer, session=session, recompute=recompute)
    resolution = ExceptionRepository(session).resolve(exception_id=conflict_id,
        selected_value=str(selected_value), selected_source=selected_source, rationale=reason,
        reviewer_id=reviewer, is_manual=manual)
    AuditRepository(session).append(case_id=exc.case_id, actor=reviewer, action="CONFLICT_RESOLVED",
        entity="exception", entity_id=conflict_id, after={"value": str(selected_value),
        "source": selected_source}, reason=reason)
    return resolution


def add_comment(entity, entity_id, text, reviewer, *, case_id, session):
    if not isinstance(text, str) or not text.strip():
        raise ValidationFailed("Comment must be non-empty")
    editable(case_id, session)
    row = CommentModel(case_id=case_id, entity_type=entity, entity_id=entity_id,
                       text=text.strip(), reviewer_id=reviewer)
    session.add(row)
    session.flush()
    AuditRepository(session).append(case_id=case_id, actor=reviewer, action="COMMENT_ADDED",
        entity=entity, entity_id=entity_id, after={"comment_id": row.id})
    return row


def set_case_inputs(case_id, inputs, reviewer, *, session):
    case = editable(case_id, session)
    validated = []
    for key, item in inputs.items():
        if not isinstance(item, dict) or not item.get("unit") or "value" not in item:
            raise ValidationFailed("Input value and unit required", {"key": key})
        value, unit = item["value"], item["unit"]
        if key == "policy_version_confirmed":
            from app.modules.workflow.policy_confirmation import policy_is_confirmed
            if not policy_is_confirmed({key: value}):
                raise ValidationFailed("Confirmation must reference the current policy and include a review note")
            number = None
        elif key == "input_evidence":
            previous = session.scalars(select(CaseInputModel).where(CaseInputModel.case_id == case_id,
                CaseInputModel.input_key == key).order_by(CaseInputModel.version.desc(),
                CaseInputModel.created_at.desc())).first()
            if isinstance(value, dict):
                value = {k: dict(v) if isinstance(v, dict) else v for k, v in value.items()}
                for k, v in value.items():
                    if not isinstance(v, dict):
                        continue
                    if k in inputs and isinstance(inputs[k], dict):
                        raw = inputs[k].get("value")
                        v["value"] = [str(to_decimal(x)) for x in raw] if isinstance(raw, list) else str(to_decimal(raw))
                    else:
                        prior = session.scalars(select(CaseInputModel).where(CaseInputModel.case_id == case_id,
                            CaseInputModel.input_key == k).order_by(CaseInputModel.version.desc(),
                            CaseInputModel.created_at.desc())).first()
                        if prior and prior.value_numeric is not None:
                            v["value"] = str(prior.value_numeric)
            if previous and isinstance(previous.value_json, dict) and isinstance(value, dict):
                value = {**previous.value_json, **value}
            if not isinstance(value, dict) or not all(isinstance(v, dict) and
                all(isinstance(v.get(k), str) and v[k].strip() for k in ("source", "as_of", "reason"))
                for v in value.values()):
                raise ValidationFailed("Input evidence requires source, as-of date and reason")
            number = None
        elif key == "transaction_review":
            if (not isinstance(value, dict) or value.get("purpose") not in
                {"PRE_ISSUE_PROPOSAL", "RETROSPECTIVE", "POST_LISTING_HOLDING"} or
                value.get("amount_basis") not in {"APPLICATION", "EXPECTED_ALLOTMENT", "FINAL_EXPOSURE"} or
                not isinstance(value.get("reason"), str) or len(value["reason"].strip()) < 10):
                raise ValidationFailed("Transaction purpose, amount basis and explanation required")
            number = None
        elif key == "reviewer_recommendation":
            if (not isinstance(value, dict) or value.get("outcome") not in {"PROPOSE", "DEFER", "DO_NOT_PROPOSE"}
                or not isinstance(value.get("rationale"), str) or len(value["rationale"].strip()) < 10):
                raise ValidationFailed("Reviewer recommendation and rationale required")
            if value["outcome"] == "PROPOSE":
                try:
                    quantity = to_decimal(value.get("quantity"))
                    price = to_decimal(value.get("max_price"))
                    valid = quantity > 0 and quantity == quantity.to_integral_value() and price > 0
                except (ValueError, TypeError, ArithmeticError):
                    valid = False
                if not valid or not all(isinstance(value.get(k), str) and value[k].strip()
                                        for k in ("conditions", "stop_loss")):
                    raise ValidationFailed("A proposal requires shares, maximum price, conditions and stop-loss terms")
            number = None
        elif key == "oversubscription_multiples":
            raw = value if isinstance(value, list) else [value]
            try:
                numbers = [to_decimal(x) for x in raw]
                if not numbers or any(not x.is_finite() or x <= 0 for x in numbers):
                    raise ValueError()
            except (ValueError, TypeError, ArithmeticError):
                raise ValidationFailed("Subscription multiples must be positive") from None
            value = [str(x) for x in numbers]
            number = None
        elif key == "ai_narrative_enabled":
            if not isinstance(value, bool):
                raise ValidationFailed("AI narrative preference must be a boolean")
            if value:
                from app.modules.generation.note.ai_sections import ai_configuration
                if not ai_configuration()["configured"]:
                    raise ValidationFailed("Configure the OpenAI API key before enabling AI narrative")
            number = None
        elif key == "tech_led":
            if not isinstance(value, bool):
                raise ValidationFailed("Tech-led input must be a boolean")
            number = None
        elif key == "allotment_date":
            number = None
        else:
            try:
                number = to_decimal(value)
            except (ValueError, TypeError, ArithmeticError):
                raise ValidationFailed("Invalid input number", {"key": key}) from None
            if number < 0 or ("multiple" in unit and number <= 0) or (
                    "oversubscription" in key and number <= 0) or (
                    ("rate" in key or "pct" in key) and number > 100):
                raise ValidationFailed("Input outside allowed range", {"key": key})
        validated.append((key, value, unit, number))
    if not validated:
        return []
    case.current_version += 1
    session.add(CaseVersionModel(case_id=case.id, version_no=case.current_version,
                                 reason="Reviewer inputs updated", created_by=reviewer))
    rows = []
    repo = OverrideRepository(session)
    for key, value, unit, number in validated:
        old = session.scalars(select(CaseInputModel).where(CaseInputModel.case_id == case_id,
            CaseInputModel.input_key == key).order_by(CaseInputModel.version.desc(),
            CaseInputModel.created_at.desc())).first()
        row = repo.add_case_input(case_id=case_id, input_key=key, unit=unit, user_id=reviewer,
            value_numeric=number, value_json=value if number is None else None, version=case.current_version)
        rows.append(row)
        AuditRepository(session).append(case_id=case_id, actor=reviewer, action="CASE_INPUT_SET",
            entity="case_input", entity_id=row.id, before={"value": str(old.value_numeric or old.value_json) if old else None},
            after={"value": str(value), "unit": unit}, version=case.current_version)
    return rows
