from datetime import UTC, date, datetime

import pytest

from osvitni.alerts.combine import (
    KYIV,
    build_school_alerts,
    choose_day_sources,
    day_window,
    in_scope,
)
from osvitni.alerts.model import Alert, AlertDay, School
from osvitni.alerts.sources import SourceInfo, by_priority

OFFICIAL = SourceInfo("official", "", "raion", 10)
LIVE = SourceInfo("live", "", "raion", 15)
VOLUNTEER = SourceInfo("volunteer", "", "oblast", 20)
OBLAST_FIRST = SourceInfo("oblast_first", "", "oblast", 5)


def utc(month, day, hour=0, minute=0):
    return datetime(2026, month, day, hour, minute, tzinfo=UTC)


def kyiv(month, day, hour, minute=0):
    return datetime(2026, month, day, hour, minute, tzinfo=KYIV)


def text(dt):
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def alert(source, start, end, level="yellow", oblast="м. Київ", raion="", hromada="", lv="oblast"):
    return Alert(
        source, f"{source}-{start}", oblast, raion, hromada, lv, text(start),
        text(end) if end else None, level,
    )  # fmt: skip


def test_day_window_is_kyiv_midnight_to_midnight():
    assert day_window(date(2026, 9, 1)) == (utc(8, 31, 21), utc(9, 1, 21))  # UTC+3 in summer
    assert day_window(date(2026, 12, 1)) == (utc(11, 30, 22), utc(12, 1, 22))  # UTC+2 in winter


def test_each_day_takes_the_first_source_covering_it_whole():
    coverage = {
        "official": [(utc(9, 2, 13, 48), utc(9, 7, 5, 28)), (utc(11, 1, 17, 20), utc(12, 20))],
        "volunteer": [(utc(8, 25), utc(12, 20))],
    }
    days = [date(2026, 9, d) for d in (1, 2, 3, 7)] + [date(2026, 11, 2), date(2026, 12, 25)]
    picked = choose_day_sources(days, [OFFICIAL, VOLUNTEER], coverage, "oblast")
    assert [(d.source, d.granularity) for d in picked] == [
        ("volunteer", "oblast"),  # 1 Sep: official gap
        ("volunteer", "oblast"),  # 2 Sep: official starts mid-day, so not the whole day
        ("official", "oblast"),
        ("volunteer", "oblast"),  # 7 Sep: official stops mid-day
        ("official", "oblast"),
        (None, None),  # no source has this day yet
    ]


def test_raion_scope_prefers_raion_detail_and_says_when_it_falls_back():
    coverage = {"oblast_first": [(utc(9, 1), utc(9, 30))], "live": [(utc(9, 10), utc(9, 30))]}
    picked = choose_day_sources(
        [date(2026, 9, 5), date(2026, 9, 15)], [OBLAST_FIRST, LIVE], coverage, "raion"
    )
    assert [(d.source, d.granularity) for d in picked] == [
        ("oblast_first", "oblast"),
        ("live", "raion"),
    ]


def test_alerts_are_cut_to_their_day_and_joined_across_midnight():
    days = [AlertDay(date(2026, 9, 3), "official", "oblast"),
            AlertDay(date(2026, 9, 4), "volunteer", "oblast")]  # fmt: skip
    by_source = {
        # The same night alert in both sources, with slightly different times.
        "official": [alert("official", kyiv(9, 3, 23), kyiv(9, 4, 0, 30), "red")],
        "volunteer": [
            alert("volunteer", kyiv(9, 3, 23, 5), kyiv(9, 4, 0, 40)),
            alert("volunteer", kyiv(9, 3, 10), kyiv(9, 3, 11)),  # day 3 is official's: dropped
            alert("volunteer", kyiv(9, 4, 9), kyiv(9, 4, 9, 30)),
        ],
    }
    out = build_school_alerts(days, by_source)
    assert [(a.started_at, a.finished_at, a.alert_level, a.sources) for a in out] == [
        (kyiv(9, 3, 23), kyiv(9, 4, 0, 40), "red", ("official", "volunteer")),
        (kyiv(9, 4, 9), kyiv(9, 4, 9, 30), "yellow", ("volunteer",)),
    ]


def test_overlapping_alerts_merge_and_red_wins():
    days = [AlertDay(date(2026, 11, 3), "official", "raion")]
    by_source = {"official": [
        alert("official", kyiv(11, 3, 8), kyiv(11, 3, 9), "yellow"),
        alert("official", kyiv(11, 3, 8, 30), kyiv(11, 3, 10), "red"),
        alert("official", kyiv(11, 3, 12), None, "yellow"),  # still active: until end of day
    ]}  # fmt: skip
    out = build_school_alerts(days, by_source)
    assert [(a.started_at, a.finished_at, a.alert_level) for a in out] == [
        (kyiv(11, 3, 8), kyiv(11, 3, 10), "red"),
        (kyiv(11, 3, 12), kyiv(11, 4, 0), "yellow"),
    ]


def test_days_without_a_source_contribute_nothing():
    days = [AlertDay(date(2026, 9, 10), None, None)]
    by_source = {"official": [alert("official", kyiv(9, 10, 9), kyiv(9, 10, 10))]}
    assert build_school_alerts(days, by_source) == []


SCHOOL_OBLAST = School(1, "", "Київська область", "Бучанський район", "", "oblast")
SCHOOL_RAION = School(1, "", "Київська область", "Бучанський район", "", "raion")
SCHOOL_HROMADA = School(1, "", "Київська область", "Бучанський район", "Ірпінська", "raion")


@pytest.mark.parametrize(
    ("school", "oblast", "lv", "raion", "hromada", "expected"),
    [
        (SCHOOL_OBLAST, "Київська область", "raion", "Броварський район", "", True),
        (SCHOOL_OBLAST, "м. Київ", "oblast", "", "", False),  # the city is its own region
        (SCHOOL_RAION, "Київська область", "oblast", "", "", True),
        (SCHOOL_RAION, "Київська область", "raion", "Бучанський район", "", True),
        (SCHOOL_RAION, "Київська область", "raion", "Броварський район", "", False),
        (SCHOOL_RAION, "Київська область", "hromada", "Бучанський район", "Ірпінська", False),
        (SCHOOL_HROMADA, "Київська область", "hromada", "Бучанський район", "Ірпінська", True),
        (SCHOOL_HROMADA, "Київська область", "hromada", "Бучанський район", "Бучанська", False),
    ],
)
def test_in_scope(school, oblast, lv, raion, hromada, expected):
    a = alert(
        "x", kyiv(9, 1, 9), kyiv(9, 1, 10), oblast=oblast, raion=raion, hromada=hromada, lv=lv
    )
    assert in_scope(a, school) is expected


def test_source_priority_order():
    assert [s.name for s in by_priority()] == [
        "archive_official",
        "alerts_in_ua",
        "archive_volunteer",
    ]


def test_today_counts_as_covered_up_to_the_freshest_source():
    today = date(2026, 12, 20)
    now = utc(12, 20, 18, 55)
    coverage = {
        "official": [(utc(11, 1), utc(12, 20, 4, 49))],  # archive: only this morning so far
        "live": [(utc(11, 22), utc(12, 20, 18, 50))],  # collected 5 minutes ago
    }
    picked = choose_day_sources(
        [date(2026, 12, 19), today], [OFFICIAL, LIVE], coverage, "oblast", now
    )
    assert [d.source for d in picked] == ["official", "live"]
    assert choose_day_sources([today], [OFFICIAL], {}, "oblast", now) == [
        AlertDay(today, None, None)
    ]


def test_an_alert_still_active_lasts_until_now():
    days = [AlertDay(date(2026, 12, 20), "live", "oblast")]
    out = build_school_alerts(
        days, {"live": [alert("live", kyiv(12, 20, 19), None)]}, now=kyiv(12, 20, 19, 30)
    )
    assert [(a.started_at, a.finished_at) for a in out] == [
        (kyiv(12, 20, 19), kyiv(12, 20, 19, 30))
    ]
