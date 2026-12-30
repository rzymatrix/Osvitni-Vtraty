"""Week / month grouping of lesson occurrences and alert counts."""

from datetime import UTC, date, datetime

from osvitni.losses.aggregate import by_period, subject_by_month
from osvitni.losses.model import Occurrence

OCC = [
    Occurrence(date(2026, 11, 30), "Математика", 45, 10.0),  # Mon, week of 30.11
    Occurrence(date(2026, 12, 2), "Фізика", 45, 5.0),
    Occurrence(date(2026, 12, 7), "Математика", 45, 0.0),  # next week
]


def test_weeks_are_monday_based_and_clipped_to_period():
    weeks = by_period(OCC, [], date(2026, 12, 1), date(2026, 12, 9), "week")
    assert [w.label for w in weeks] == ["01.12-06.12", "07.12-09.12"]


def test_months_sum_minutes_and_count_alerts_by_kyiv_date():
    alerts = [datetime(2026, 11, 30, 22, 30, tzinfo=UTC)]  # 00:30 on 1 Dec in Kyiv
    months = by_period(OCC, alerts, date(2026, 11, 30), date(2026, 12, 9), "month",
                       gaps=[(date(2026, 11, 1), date(2026, 11, 30))])  # fmt: skip
    nov, dec = months
    assert (nov.lost_minutes, nov.alerts, nov.incomplete) == (10.0, 0, True)
    assert (dec.lost_minutes, dec.alerts, dec.incomplete) == (5.0, 1, False)


def test_subject_by_month_aligns_with_month_buckets():
    out = subject_by_month(OCC, date(2026, 11, 1), date(2026, 12, 31))
    assert out == {"Математика": [10.0, 0.0], "Фізика": [0.0, 5.0]}
