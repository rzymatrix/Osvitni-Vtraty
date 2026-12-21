"""One consistent alert list for a school, from several sources. Pure: no Flask, no DB, no clock.

1. Each Europe/Kyiv calendar day gets one source: the first by priority whose coverage holds the
   whole day. In 'raion' scope a source with raion detail wins over an oblast-only one; the day
   records the granularity it really got.
2. That source's alerts for the school's area are cut to the day.
3. The pieces are merged: overlapping or touching pieces become one alert, so an alert that crosses
   midnight between two sources is joined again.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .coverage import Span, covers
from .model import Alert, AlertDay, School, SchoolAlert, parse_utc
from .sources import SourceInfo

KYIV = ZoneInfo("Europe/Kyiv")
_LEVEL_RANK = {"": 0, "yellow": 1, "red": 2}


def day_window(day: date) -> Span:
    """[00:00, 24:00) of a Kyiv calendar day, in UTC (23 or 25 h on DST change days)."""
    start = datetime.combine(day, time(0), tzinfo=KYIV).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), time(0), tzinfo=KYIV).astimezone(UTC)
    return start, end


def in_scope(alert: Alert, school: School) -> bool:
    """Does this alert row put the school's area under alert?"""
    if alert.oblast != school.oblast:
        return False
    if school.alert_scope == "oblast":
        return True  # any alert anywhere in the oblast, like the volunteer data defines it
    if alert.level == "oblast":
        return True
    if alert.level == "raion":
        return alert.raion == school.raion
    return bool(school.hromada) and alert.raion == school.raion and alert.hromada == school.hromada


def choose_day_sources(
    days: Iterable[date],
    sources: list[SourceInfo],
    coverage: dict[str, list[Span]],
    scope: str,
    now: datetime | None = None,
) -> list[AlertDay]:
    """`sources` in priority order; `coverage` maps source name -> covered spans.

    Today (the day holding `now`) cannot be covered whole yet: it counts as covered up to the
    furthest point any source reaches into it, so the source with the freshest data wins.
    """
    out = []
    for day in days:
        start, end = day_window(day)
        if now is not None and now < end:
            reach = [b for s in sources for a, b in coverage.get(s.name, []) if a <= start < b]
            if not reach:
                out.append(AlertDay(day, None, None))
                continue
            end = min(end, max(reach))
        usable = [s for s in sources if covers(coverage.get(s.name, []), start, end)]
        if scope == "raion":
            usable.sort(key=lambda s: s.granularity != "raion")  # stable: priority kept
        if not usable:
            out.append(AlertDay(day, None, None))
            continue
        pick = usable[0]
        granularity = "raion" if scope == "raion" and pick.granularity == "raion" else "oblast"
        out.append(AlertDay(day, pick.name, granularity))
    return out


def build_school_alerts(
    days: list[AlertDay], alerts_by_source: dict[str, list[Alert]], now: datetime | None = None
) -> list[SchoolAlert]:
    """Alerts must already be filtered to the school's area (`in_scope`). An alert still active
    lasts until `now` (or, without `now`, until the end of its day)."""
    by_day: dict[tuple[str, date], list[tuple[datetime, datetime | None, Alert]]] = defaultdict(
        list
    )
    for source, alerts in alerts_by_source.items():
        for a in alerts:
            s = parse_utc(a.started_at)
            e = parse_utc(a.finished_at) if a.finished_at else None
            d = s.astimezone(KYIV).date()
            last = e.astimezone(KYIV).date() if e else d + timedelta(days=1)
            while d <= last:
                by_day[(source, d)].append((s, e, a))
                d += timedelta(days=1)

    pieces = []
    for ad in days:
        if ad.source is None:
            continue
        w0, w1 = day_window(ad.day)
        for s, e, a in by_day.get((ad.source, ad.day), []):
            open_end = min(w1, now) if now is not None else w1
            lo, hi = max(s, w0), min(e or open_end, w1)
            if hi > lo:
                pieces.append((lo, hi, a.alert_level, ad.source, a.end_estimated))
    pieces.sort(key=lambda p: (p[0], p[1]))

    merged: list[list] = []
    for lo, hi, level, source, est in pieces:
        if merged and lo <= merged[-1][1]:
            cur = merged[-1]
            cur[1] = max(cur[1], hi)
            if _LEVEL_RANK.get(level, 0) > _LEVEL_RANK.get(cur[2], 0):
                cur[2] = level
            if source not in cur[3]:
                cur[3].append(source)
            cur[4] = cur[4] or est
        else:
            merged.append([lo, hi, level, [source], est])
    return [SchoolAlert(lo, hi, lv, tuple(src), est) for lo, hi, lv, src, est in merged]
