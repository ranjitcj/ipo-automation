"""Indicative full-subscription OFS scenarios with cited input lineage."""
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from app.db.models.field import ExtractedFieldModel
from app.db.models.metric import CalculatedMetricModel

KEYS = ("issue_type", "fresh_issue_amount", "public_offer_shares", "employee_reservation_shares",
        "employee_discount", "price_band_floor", "price_band_cap")
FORMULA = "(public_offer_shares * price_band - employee_reservation_shares * employee_discount) / 10000000"


def offer_scenarios(values):
    """Return floor/cap INR crore for an OFS-only offer, or None for incomplete inputs."""
    if any(values.get(k) is None for k in KEYS) or values["issue_type"] != "OFS":
        return None
    if values["fresh_issue_amount"] != 0:
        return None
    shares, employees, discount, floor, cap = (values[k] for k in KEYS[2:])
    if (shares <= 0 or employees < 0 or employees > shares or discount < 0
            or floor <= 0 or cap < floor or discount > floor):
        return None
    return {name: (shares * price - employees * discount) / Decimal("10000000")
            for name, price in (("floor", floor), ("cap", cap))}


def store_offer_scenarios(case_id, *, session, version):
    """Persist scenarios only from current verified evidence. Never assume missing inputs."""
    rows = session.scalars(select(ExtractedFieldModel).where(
        ExtractedFieldModel.case_id == case_id, ExtractedFieldModel.field_key.in_(KEYS),
        ExtractedFieldModel.route == "VALIDATION", ExtractedFieldModel.superseded.is_(False),
        ExtractedFieldModel.validation_status == "verified"
    ).order_by(ExtractedFieldModel.created_at, ExtractedFieldModel.id))
    by_key = {}
    for row in rows:
        if row.period_label == "N/A" and row.document_id and row.page_no:
            by_key[row.field_key] = row
    values = {k: (r.value_numeric if r.value_numeric is not None else r.value_text)
              for k, r in by_key.items()}
    results = offer_scenarios(values)
    if results is None:
        return
    run_id = "run-" + str(version)
    for side, amount in results.items():
        inputs = [{"input_name": k, "field_key": k, "value": str(values[k]),
                   "unit": by_key[k].unit, "original_value": str(values[k]),
                   "original_unit": by_key[k].unit, "period": "N/A", "field_id": by_key[k].id,
                   "source_file_id": by_key[k].document_id, "source_page": by_key[k].page_no,
                   "validation_status": "verified"} for k in KEYS]
        for metric in ("ofs_amount", "total_issue_size"):
            session.add(CalculatedMetricModel(id=str(uuid4()), case_id=case_id, run_id=run_id,
                version=version, formula_id=metric + "_" + side + "_scenario", period_label="N/A",
                result=amount, display_result=amount.quantize(Decimal("0.001")),
                formula_text=FORMULA, inputs_json=inputs, unit="INR crore", status="CALCULATED",
                catalogue_version="offer_scenarios_v1",
                metadata_json={"assumption": "Maximum offer and employee reservation fully subscribed",
                               "scenario": side, "scope": "OFS only; indicative, not final"}))
    session.flush()
