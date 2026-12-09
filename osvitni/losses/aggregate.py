"""Group a loss report by week / month and by subject × month. Pure — no Flask, no DB."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from .model import Occurrence
from .overlap import KYIV

MONTHS_UK = ["січ", "лют", "бер", "кві", "тра", "чер", "лип", "сер", "вер", "жов", "лис", "гру"]


@dataclass
class Bucket:
    key: str  # ISO date of the bucket start
    label: str
    first: date
    last: date
    scheduled_minutes: int = 0
    lost_minutes: float = 0.0
    alerts: int = 0
    incomplete: bool = False  # overlaps a known gap in the alert data

    @property
    def percent(self) -> float:
        return 100 * self.lost_minutes / self.scheduled_minutes if self.scheduled_minutes else 0.0


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def month_start(d: date) -> date:
    return d.replace(day=1)


def _month_end(d: date) -> date:
    nxt = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    return nxt - timedelta(days=1)


def _make_buckets(first: date, last: date, unit: str) -> dict[date, Bucket]:
    buckets: dict[date, Bucket] = {}
    start = week_start(first) if unit == "week" else month_start(first)
    while start <= last:
        if unit == "week":
            end = start + timedelta(days=6)
            lo, hi = max(start, first), min(end, last)
            label = f"{lo.day:02d}.{lo.month:02d}–{hi.day:02d}.{hi.month:02d}"
            nxt = start + timedelta(days=7)
        else:
            end = _month_end(start)
            lo, hi = max(start, first), min(end, last)
            label = f"{MONTHS_UK[start.month - 1]} {start.year}"
            nxt = end + timedelta(days=1)
        buckets[start] = Bucket(start.isoformat(), label, lo, hi)
        start = nxt
    return buckets


def by_period(
    occurrences: Iterable[Occurrence],
    alert_starts: Iterable[datetime],
    first: date,
    last: date,
    unit: str,
    gaps: Iterable[tuple[date, date]] = (),
) -> list[Bucket]:
    """unit: 'week' (Monday-based) or 'month'. Alerts are counted by their Kyiv start date."""
    key = week_start if unit == "week" else month_start
    buckets = _make_buckets(first, last, unit)
    for occ in occurrences:
        b = buckets[key(occ.day)]
        b.scheduled_minutes += occ.scheduled_minutes
        b.lost_minutes += occ.lost_minutes
    for started in alert_starts:
        d = (
            started.astimezone(KYIV).date()
            if started.tzinfo
            else started.replace(tzinfo=UTC).date()
        )
        if first <= d <= last:
            buckets[key(d)].alerts += 1
    gaps = list(gaps)
    for b in buckets.values():
        b.incomplete = any(a <= b.last and z >= b.first for a, z in gaps)
    return list(buckets.values())


def subject_by_month(occurrences: Iterable[Occurrence], first: date, last: date) -> dict:
    """{subject: [lost minutes per month bucket]} aligned with by_period(..., 'month')."""
    months = list(_make_buckets(first, last, "month"))
    index = {m: i for i, m in enumerate(months)}
    out: dict[str, list[float]] = {}
    for occ in occurrences:
        row = out.setdefault(occ.subject, [0.0] * len(months))
        row[index[month_start(occ.day)]] += occ.lost_minutes
    return out
