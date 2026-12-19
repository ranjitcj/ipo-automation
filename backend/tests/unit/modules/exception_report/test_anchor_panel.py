from datetime import date, timedelta
from decimal import Decimal as D
import pytest
from app.core.exceptions import Conflict
from app.modules.parsing.readers.anchor_allocation import AnchorAllocation, AnchorAllocationRow
from app.modules.exception_report.anchor_panel import build_anchor_panel


def allocation(mf, insurer, other):
    rows = tuple(AnchorAllocationRow(name, category, 1, D(shares), D(1), D(0), False)
        for name, category, shares in [("MF", "MF", mf), ("Life", "LIFE_INSURER", insurer),
                                       ("Other", "FPI", other)])
    return AnchorAllocation(rows, D(10000), D(10000))


def test_category_and_expiry():
    panel = build_anchor_panel(allocation(5772, 783, 3445))
    assert {c.category: c.percent for c in panel.categories} == {
        "MF": D("57.72"), "LIFE_INSURER": D("7.83"), "FPI": D("34.45")}
    assert panel.expiry_30 == "Pending allotment date"
    day = date(2026, 12, 1)
    panel = build_anchor_panel(allocation(3333, 600, 6067), day)
    checks = {c.category: c.status for c in panel.reservation_checks}
    assert checks["mutual funds"] == "MEETS"
    assert checks["insurers and pensions"] == "DOES_NOT_MEET"
    assert panel.expiry_30 == day + timedelta(days=30)
    assert panel.expiry_90 == day + timedelta(days=90)


def test_mismatched_total():
    with pytest.raises(Conflict):
        build_anchor_panel(allocation(100, 200, 300))
