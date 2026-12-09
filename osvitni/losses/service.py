"""Builds a loss report for a raion + timetable + period (reads alerts via the alerts repo)."""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from ..alerts import repo as alerts_repo
from ..alerts.model import parse_utc
from ..config import SCHOOL_YEAR_START
from ..timetable.model import Lesson
from .aggregate import Bucket, by_period, subject_by_month
from .model import LossReport
from .overlap import KYIV, compute_losses

# Known holes in the archive (UTC), from its datasets/README.md "Known gaps".
ARCHIVE_GAPS = [
    (date(2026, 8, 29), date(2026, 9, 2)),
    (date(2026, 9, 7), date(2026, 11, 1)),
]


@dataclass
class ReportView:
    report: LossReport
    weeks: list[Bucket]
    months: list[Bucket]
    subject_months: dict[str, list[float]]
    gaps: list[tuple[date, date]]


def _utc_text(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def gaps_in_period(first_day: date, last_day: date) -> list[tuple[date, date]]:
    return [(a, b) for a, b in ARCHIVE_GAPS if a <= last_day and b >= first_day]


def build_report(
    conn: sqlite3.Connection,
    oblast: str,
    raion: str,
    lessons: list[Lesson],
    first_day: date,
    last_day: date,
    now: datetime,
) -> ReportView:
    start = datetime.combine(first_day, time(0), tzinfo=KYIV)
    end = datetime.combine(last_day + timedelta(days=1), time(0), tzinfo=KYIV)
    rows = alerts_repo.alerts_for_raion(conn, oblast, raion, _utc_text(start), _utc_text(end))
    intervals = [(parse_utc(s), parse_utc(f) if f else now) for s, f in rows]
    report = compute_losses(lessons, intervals, first_day, last_day, SCHOOL_YEAR_START)
    gaps = gaps_in_period(first_day, last_day)
    starts = [s for s, _ in intervals]
    return ReportView(
        report=report,
        weeks=by_period(report.days, starts, first_day, last_day, "week", gaps),
        months=by_period(report.days, starts, first_day, last_day, "month", gaps),
        subject_months=subject_by_month(report.occurrences, first_day, last_day),
        gaps=gaps,
    )
