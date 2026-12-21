"""The research core: lesson time lost to air-raid alerts. Pure — no Flask, no DB, no clock.

Rule: a lesson loses every minute during which an alert covering the school's raion is active
(whole-oblast alerts count too). Overlapping alerts are merged first, so no minute is counted
twice. Lesson times are Europe/Kyiv wall-clock; all math happens in UTC.
"""

from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from ..timetable.model import ODD, Lesson
from .model import DayTotal, LessonLoss, LossReport, Occurrence, SubjectLoss

KYIV = ZoneInfo("Europe/Kyiv")
Interval = tuple[datetime, datetime]


def merge_intervals(intervals: Iterable[Interval]) -> list[Interval]:
    merged: list[Interval] = []
    for start, end in sorted(intervals):
        if end <= start:
            continue
        if merged and start <= merged[-1][1]:
            if end > merged[-1][1]:
                merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    return merged


def overlap_seconds(a: Interval, merged: list[Interval], hit: set[int] | None = None) -> float:
    """Seconds of interval `a` covered by `merged`; indices of touching intervals go to `hit`."""
    total = 0.0
    for i, (start, end) in enumerate(merged):
        if start >= a[1]:
            break
        lo, hi = max(start, a[0]), min(end, a[1])
        if hi > lo:
            total += (hi - lo).total_seconds()
            if hit is not None:
                hit.add(i)
    return total


def lesson_interval_utc(lesson: Lesson, day: date) -> Interval:
    start = datetime.combine(day, lesson.start, tzinfo=KYIV).astimezone(UTC)
    end = datetime.combine(day, lesson.end, tzinfo=KYIV).astimezone(UTC)
    return start, end


def week_parity(day: date, year_start: date) -> str:
    """ODD / EVEN for the school week containing `day`; the week of `year_start` is week 1 (odd)."""
    monday = day - timedelta(days=day.weekday())
    first_monday = year_start - timedelta(days=year_start.weekday())
    week_no = (monday - first_monday).days // 7 + 1
    return ODD if week_no % 2 else "even"


def compute_losses(
    lessons: list[Lesson],
    alerts: Iterable[Interval],
    first_day: date,
    last_day: date,
    year_start: date | None = None,
) -> LossReport:
    """`year_start` anchors odd/even weeks (defaults to `first_day`)."""
    year_start = year_start or first_day
    lessons = list(dict.fromkeys(lessons))  # an identical row listed twice is one lesson
    alerts = list(alerts)
    merged = merge_intervals(alerts)
    by_lesson = {
        lesson: LessonLoss(
            lesson.weekday, lesson.start.strftime("%H:%M"), lesson.end.strftime("%H:%M"),
            lesson.subject, lesson.parity,
        )
        for lesson in lessons
    }  # fmt: skip
    occurrences: list[Occurrence] = []
    days: list[DayTotal] = []
    hit: set[int] = set()
    day = first_day
    while day <= last_day:
        parity = week_parity(day, year_start)
        todays = [
            lesson
            for lesson in lessons
            if lesson.weekday == day.weekday() and lesson.parity in (None, parity)
        ]
        if todays:
            # Parallel groups share the class's time: count the union of lesson intervals once.
            class_time = merge_intervals(lesson_interval_utc(lesson, day) for lesson in todays)
            days.append(
                DayTotal(
                    day,
                    round(sum((b - a).total_seconds() for a, b in class_time) / 60),
                    sum(overlap_seconds(iv, merged) for iv in class_time) / 60,
                )
            )
        for lesson in todays:
            row = by_lesson[lesson]
            lost = overlap_seconds(lesson_interval_utc(lesson, day), merged, hit) / 60
            occurrences.append(
                Occurrence(
                    day, lesson.subject, lesson.minutes, lost, lesson.start.strftime("%H:%M")
                )
            )
            row.occurrences += 1
            row.scheduled_minutes += lesson.minutes
            row.lost_minutes += lost
            if lost > 0:
                row.affected += 1
        day += timedelta(days=1)

    subjects: dict[str, SubjectLoss] = {}
    for row in by_lesson.values():
        s = subjects.setdefault(row.subject, SubjectLoss(row.subject))
        s.scheduled_minutes += row.scheduled_minutes
        s.lost_minutes += row.lost_minutes
        s.affected_lessons += row.affected

    report = LossReport(
        lessons=sorted(by_lesson.values(), key=lambda r: (r.weekday, r.start)),
        subjects=sorted(subjects.values(), key=lambda s: s.lost_minutes, reverse=True),
        alerts_count=len(alerts),
        alerts_in_lessons=len(hit),
        occurrences=occurrences,
        days=days,
    )
    report.scheduled_minutes = sum(d.scheduled_minutes for d in days)
    report.lost_minutes = sum(d.lost_minutes for d in days)
    return report
