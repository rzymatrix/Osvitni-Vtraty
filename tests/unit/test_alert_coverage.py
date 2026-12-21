from datetime import UTC, datetime, timedelta

import pytest

from osvitni.alerts.coverage import covers, merge_spans, spans_from_starts


def t(day: int, hour: int = 0, month: int = 9) -> datetime:
    return datetime(2026, month, day, hour, tzinfo=UTC)


def test_regular_starts_make_one_span():
    starts = [t(1) + timedelta(hours=3 * i) for i in range(16)]  # every 3 h for 2 days
    assert spans_from_starts(starts) == [(starts[0], starts[-1])]


def test_a_long_pause_is_a_gap():
    before = [t(1, h) for h in range(0, 24, 4)]
    after = [t(5, h) for h in range(0, 24, 4)]
    assert spans_from_starts(after + before) == [(t(1, 0), t(1, 20)), (t(5, 0), t(5, 20))]


@pytest.mark.parametrize("starts", [[], [t(1)], [t(1), t(3)]])
def test_nothing_or_isolated_starts_cover_nothing(starts):
    assert spans_from_starts(starts) == []


def test_merge_joins_overlapping_and_touching():
    spans = [(t(5), t(6)), (t(1), t(3)), (t(3), t(4)), (t(2), t(2, 5))]
    assert merge_spans(spans) == [(t(1), t(4)), (t(5), t(6))]


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        (t(2), t(3), True),
        (t(1), t(4), True),  # exactly the span
        (t(3), t(5), False),  # runs past the end
        (t(4), t(6), False),  # crosses the gap
    ],
)
def test_covers_needs_one_span_holding_all(start, end, expected):
    assert covers([(t(1), t(4)), (t(5), t(9))], start, end) is expected
