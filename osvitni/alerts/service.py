"""Orchestration: coverage after imports, alerts.in.ua collection, per-school alert lists."""

import sqlite3
import time as _time
from collections.abc import Callable
from datetime import date, datetime, timedelta

from ..errors import UpstreamError, ValidationError
from ..regions.names import OBLASTS, canonical_oblast
from . import repo
from .combine import build_school_alerts, choose_day_sources, day_window, in_scope
from .coverage import merge_spans, spans_from_starts
from .model import AlertDay, School, SchoolAlert, parse_utc, utc_text
from .sources import alerts_in_ua, by_priority


def refresh_archive_coverage(conn: sqlite3.Connection, source: str) -> list[tuple[str, str]]:
    """Recompute a nationwide archive's covered spans from its alert start times."""
    spans = spans_from_starts(parse_utc(s) for s in repo.source_starts(conn, source))
    texts = [(utc_text(a), utc_text(b)) for a, b in spans]
    repo.replace_coverage(conn, source, "", texts)
    return texts


def record_download(
    conn: sqlite3.Connection, source: str, oblast: str, start: datetime, end: datetime
) -> None:
    """Add [start, end) to what a per-region source covers for this oblast."""
    old = [(parse_utc(a), parse_utc(b)) for a, b in repo.get_coverage(conn, source, oblast)]
    spans = merge_spans([*old, (start, end)])
    repo.replace_coverage(conn, source, oblast, [(utc_text(a), utc_text(b)) for a, b in spans])


MAX_FAILURES_IN_A_ROW = 3


def collect_alerts_in_ua(
    conn: sqlite3.Connection,
    now: datetime,
    setting: str = "all",
    fetch: Callable[[int], list[dict]] = alerts_in_ua.fetch_month_ago,
    sleep: Callable[[float], None] = _time.sleep,
) -> tuple[list[str], int]:
    """Download the last month for each oblast in `alerts_in_ua.collection_order`.

    One failed oblast does not stop the others, and nothing is recorded as covered for it.
    Returns lines to report and the number of failed oblasts.
    """
    report, failed, in_a_row = [], 0, 0
    schools = [s.oblast for s in repo.list_schools(conn)]
    for s in schools:
        if s not in alerts_in_ua.OBLAST_UIDS:
            report.append(f"{s}: no alerts.in.ua UID known, skipped")
    for i, oblast in enumerate(alerts_in_ua.collection_order(setting, schools)):
        if i:
            sleep(alerts_in_ua.HISTORY_MIN_INTERVAL_S)
        try:
            items = fetch(alerts_in_ua.OBLAST_UIDS[oblast])
        except UpstreamError as err:
            failed += 1
            in_a_row += 1
            report.append(f"{oblast}: failed: {err.message}")
            if in_a_row >= MAX_FAILURES_IN_A_ROW:
                report.append(f"stopped after {in_a_row} failures in a row; the next run retries")
                break
            continue
        in_a_row = 0
        changed = repo.insert_many(conn, alerts_in_ua.parse_alerts(items))
        record_download(
            conn, alerts_in_ua.SOURCE, oblast,
            now - timedelta(days=alerts_in_ua.COVERED_DAYS), now,
        )  # fmt: skip
        report.append(f"{oblast}: {len(items)} alerts received, {changed} new or changed")
    return report, failed


def _days(first: date, last: date) -> list[date]:
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def area_alerts(
    conn: sqlite3.Connection,
    school: School,
    first_day: date,
    last_day: date,
    now: datetime | None = None,
) -> tuple[list[SchoolAlert], list[AlertDay], datetime | None]:
    """The combined alerts of the school's area, the source of each day, and the moment up to
    which they are complete. `school` need not be in the database."""
    sources = by_priority()
    coverage = {
        s.name: [
            (parse_utc(a), parse_utc(b)) for a, b in repo.get_coverage(conn, s.name, school.oblast)
        ]
        for s in sources
    }
    days = choose_day_sources(
        _days(first_day, last_day), sources, coverage, school.alert_scope, now
    )
    start, end = day_window(first_day)[0], day_window(last_day)[1]
    alerts = {
        s.name: [
            a
            for a in repo.alerts_in_oblast(
                conn, s.name, school.oblast, utc_text(start), utc_text(end)
            )
            if in_scope(a, school)
        ]
        for s in sources
    }
    until = max((b for spans in coverage.values() for _, b in spans), default=None)
    if until and now:
        until = min(until, now)
    return build_school_alerts(days, alerts, now), days, until


def rebuild_school_alerts(
    conn: sqlite3.Connection,
    school: School,
    first_day: date,
    last_day: date,
    now: datetime | None = None,
) -> list[AlertDay]:
    merged, days, until = area_alerts(conn, school, first_day, last_day, now)
    repo.replace_school_alerts(conn, school.id, merged, days, until)
    return days


def rebuild_all(
    conn: sqlite3.Connection, first_day: date, last_day: date, now: datetime | None = None
) -> dict[int, list[AlertDay]]:
    return {
        s.id: rebuild_school_alerts(conn, s, first_day, last_day, now)
        for s in repo.list_schools(conn)
    }


def summarize_days(days: list[AlertDay]) -> list[str]:
    """Per month: how many days came from which source (and how many have no data)."""
    months: dict[str, dict[str, int]] = {}
    for d in days:
        key = f"{d.source} ({d.granularity})" if d.source else "NO DATA"
        m = months.setdefault(d.day.strftime("%Y-%m"), {})
        m[key] = m.get(key, 0) + 1
    return [
        f"{month}: " + ", ".join(f"{k} {n}" for k, n in sorted(counts.items()))
        for month, counts in sorted(months.items())
    ]


def set_school_region(
    conn: sqlite3.Connection,
    school_id: int,
    oblast: str,
    raion: str = "",
    hromada: str = "",
    scope: str = "oblast",
    name: str | None = None,
) -> School:
    """Point a school at another area. Checks names against the regions in the alert data."""
    current = repo.get_school(conn, school_id)
    if current is None:
        raise ValidationError(f"Школи з id {school_id} немає")
    oblast = canonical_oblast(oblast)
    if oblast not in OBLASTS:
        raise ValidationError(f"Невідома область: {oblast}")
    if scope not in ("oblast", "raion"):
        raise ValidationError("scope має бути oblast або raion")
    raion, hromada = " ".join(raion.split()), " ".join(hromada.split())
    known = repo.list_raions(conn, oblast)
    if raion and raion not in known:
        hint = ", ".join(known) or "у даних немає районів цієї області"
        raise ValidationError(f"Невідомий район «{raion}» для {oblast}. Відомі: {hint}")
    if scope == "raion" and known and not raion:
        raise ValidationError("Для scope raion вкажіть район (--raion)")
    if hromada and not raion:
        raise ValidationError("Громаду можна вказати лише разом із районом")
    school = School(school_id, name or current.name, oblast, raion, hromada, scope)
    repo.update_school(conn, school)
    return school
