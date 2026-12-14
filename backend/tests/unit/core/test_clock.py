
from datetime import datetime, timezone

import app.core.clock as clock


def test_1_6_T1_result_is_timezone_aware_utc():
    result = clock.utc_now()

    assert isinstance(result, datetime)
    assert result.tzinfo is timezone.utc


def test_1_6_T2_clock_can_be_monkeypatched(monkeypatch):

    frozen_time = datetime(
        2026,
        12,
        14,
        10,
        30,
        0,
        tzinfo=timezone.utc,
    )

    monkeypatch.setattr(
        clock,
        "datetime",
        type(
            "FrozenDateTime",
            (),
            {
                "now": staticmethod(lambda tz: frozen_time)
            },
        ),
    )

    result = clock.utc_now()

    assert result == frozen_time
