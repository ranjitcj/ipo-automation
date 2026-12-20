"""Connect reviewer edits to the calculation and generation stages."""
from pathlib import Path
from decimal import Decimal
from sqlalchemy import select
from app.core.periods import parse_period
from app.db.models.field import ExtractedFieldModel
from app.db.models.metric import CalculatedMetricModel
from app.db.models.override import CaseInputModel
from app.db.repositories.field_repo import FieldRepository
from app.db.repositories.metric_repo import MetricRepository
from app.modules.calculation.catalogue import load_formula_catalogue
from app.modules.calculation.engine import compute_all
from app.modules.calculation.models import MetricDelta
from app.modules.calculation.resolver import EffectiveFieldValue

CATALOGUE = Path(__file__).resolve().parents[2] / "config_data" / "formula_catalogue.yaml"
FIELDS = CATALOGUE.with_name("field_catalogue.yaml")


class ReviewReader(FieldRepository):
    def get_effective_value(self, case_id, field_key, period, period_offset=0, basis=None):
        value = super().get_effective_value(case_id, field_key, period, period_offset, basis)
        if value.value is not None or value.validation_status == "conflict":
            return value
        entry = self._session.scalars(select(CaseInputModel).where(CaseInputModel.case_id == case_id,
            CaseInputModel.input_key == field_key).order_by(CaseInputModel.version.desc(),
            CaseInputModel.created_at.desc())).first()
        if entry and entry.value_numeric is not None:
            return EffectiveFieldValue(field_key, entry.value_numeric, entry.unit, period,
                                       entry.id, validation_status="overridden", override_id=entry.id)
        return value


def recalculate(case_id, changed_key, *, session, include_metrics=False):
    from app.modules.calculation.field_catalogue import load_field_catalogue
    reader = ReviewReader(session, load_field_catalogue(FIELDS))
    old = {}
    for row in session.scalars(select(CalculatedMetricModel).where(CalculatedMetricModel.case_id == case_id)
                               .order_by(CalculatedMetricModel.version, CalculatedMetricModel.computed_at)):
        old[(row.formula_id, row.period_label)] = row.result
    labels = {p for _, p in old}
    labels.update(session.scalars(select(ExtractedFieldModel.period_label).where(
        ExtractedFieldModel.case_id == case_id)))
    periods = []
    for label in sorted(labels):
        try:
            periods.append(parse_period(label))
        except (ValueError, TypeError):
            continue
    if not periods:
        return ([], []) if include_metrics else []
    metrics = compute_all(case_id, load_formula_catalogue(CATALOGUE), reader, periods)
    version = MetricRepository(session).save_run(case_id, metrics)
    from app.modules.calculation.offer_scenarios import store_offer_scenarios
    store_offer_scenarios(case_id, session=session, version=version)
    deltas = [MetricDelta(m.metric_id, m.formula_id, old.get((m.formula_id, m.period.label)),
                        m.result, changed_key) for m in metrics
            if old.get((m.formula_id, m.period.label)) != m.result]
    return (deltas, metrics) if include_metrics else deltas


def generate_case(case_id, version, *, session, output_root="outputs"):
    from app.modules.generation.excel.workbook import build_workbook
    from app.db.models.case import CaseModel
    from app.db.repositories.compliance_repo import ComplianceRepository
    from app.modules.workflow.policy_confirmation import policy_is_confirmed, transaction_needs_review, load_rating_record
    from app.modules.policy.context import build_evaluation_context
    from app.modules.policy.rule_engine import evaluate_all
    from app.modules.calculation.field_catalogue import load_field_catalogue
    deltas, metrics = recalculate(case_id, "regeneration", session=session, include_metrics=True)
    case = session.get(CaseModel, case_id)
    inputs = {}
    for row in session.scalars(select(CaseInputModel).where(CaseInputModel.case_id == case_id)
                               .order_by(CaseInputModel.version, CaseInputModel.created_at)):
        inputs[row.input_key] = row.value_numeric if row.value_numeric is not None else row.value_json
    fields = load_field_catalogue(FIELDS)
    periods = list({m.period for m in metrics})
    context = build_evaluation_context(case_id, regime=case.regime,
        field_reader=ReviewReader(session, fields), field_keys=tuple(fields.fields),
        periods=periods, metrics=metrics, case_inputs=inputs, reference_date=case.reference_date,
        policy_version_confirmed=policy_is_confirmed(inputs),
        rating=load_rating_record(session, case_id),
        flags={"transaction_review_required": transaction_needs_review(session, case_id, inputs)})
    summary = evaluate_all(case_id, context=context,
                 allow_demo_unverified=True)
    ComplianceRepository(session).save_batch(case_id, summary.results)
    from app.modules.workflow.outputs import build_outputs
    outputs, messages = build_outputs(case_id, version, session=session, output_root=output_root)
    diff = [{"metric": d.formula_id, "before": str(d.before), "after": str(d.after)} for d in deltas]
    return outputs, diff + [{"message": m} for m in messages]
