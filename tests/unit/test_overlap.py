"""Overlap math: merged alerts, partial / full / no overlap, Kyiv → UTC conversion."""

from datetime import UTC, date, datetime, time

import pytest

from osvitni.losses.overlap import compute_losses, merge_intervals, overlap_seconds
from osvitni.timetable.model import Lesson


def utc(h, m, d=7):
    return datetime(2026, 12, d, h, m, tzinfo=UTC)


def test_merge_overlapping_and_touching():
    merged = merge_intervals(
        [(utc(8, 0), utc(9, 0)), (utc(8, 30), utc(9, 30)), (utc(9, 30), utc(10, 0))]
    )
    assert merged == [(utc(8, 0), utc(10, 0))]


@pytest.mark.parametrize(
    ("alert", "expected_min"),
    [
        ((utc(6, 0), utc(6, 20)), 0),  # before the lesson
        ((utc(6, 20), utc(6, 45)), 15),  # starts before, ends inside
        ((utc(6, 35), utc(6, 50)), 15),  # inside
        ((utc(6, 40), utc(8, 0)), 35),  # starts inside, ends after
        ((utc(6, 0), utc(8, 0)), 45),  # covers the whole lesson
        ((utc(7, 15), utc(8, 0)), 0),  # starts exactly at the end
    ],
)
def test_overlap_cases(alert, expected_min):
    lesson = (utc(6, 30), utc(7, 15))
    assert overlap_seconds(lesson, merge_intervals([alert])) / 60 == expected_min


def test_compute_losses_converts_kyiv_wall_clock_to_utc():
    # Monday 2026-12-07, 08:30–09:15 Kyiv (UTC+2 in winter) = 06:30–07:15 UTC.
    lessons = [Lesson(0, time(8, 30), time(9, 15), "Математика")]
    alerts = [(utc(6, 45), utc(7, 0)), (utc(6, 50), utc(7, 5))]  # merged: 06:45–07:05 = 20 min
    report = compute_losses(lessons, alerts, date(2026, 12, 7), date(2026, 12, 13))
    assert report.lost_minutes == 20
    assert report.scheduled_minutes == 45
    assert report.lessons[0].occurrences == 1 and report.lessons[0].affected == 1
    assert report.subjects[0].subject == "Математика"


def test_compute_losses_counts_each_weekday_occurrence():
    lessons = [Lesson(0, time(8, 30), time(9, 15), "Математика")]
    report = compute_losses(lessons, [], date(2026, 11, 30), date(2026, 12, 13))  # two Mondays
    assert report.lessons[0].occurrences == 2
    assert report.lost_minutes == 0


def test_parallel_groups_count_once_for_the_class_but_separately_per_subject():
    lessons = [
        Lesson(0, time(8, 30), time(9, 15), "Англійська мова (1 група)"),
        Lesson(0, time(8, 30), time(9, 15), "Англійська мова (2 група)"),
    ]
    alerts = [(utc(6, 45), utc(7, 0))]  # 15 min inside the 08:30–09:15 Kyiv slot
    report = compute_losses(lessons, alerts, date(2026, 12, 7), date(2026, 12, 7))
    assert report.scheduled_minutes == 45 and report.lost_minutes == 15  # class time, once
    assert {s.subject: s.lost_minutes for s in report.subjects} == {
        "Англійська мова (1 група)": 15,
        "Англійська мова (2 група)": 15,
    }
    assert report.lessons_affected == 2


def test_alternating_weeks_start_odd_on_the_school_year_week():
    from osvitni.losses.overlap import week_parity

    start = date(2026, 9, 1)  # Tuesday; its week (31.08–06.09) is week 1 = odd
    assert week_parity(date(2026, 8, 31), start) == "odd"
    assert week_parity(date(2026, 9, 7), start) == "even"
    assert week_parity(date(2026, 9, 14), start) == "odd"

    lessons = [
        Lesson(0, time(8, 30), time(9, 15), "Математика", "even"),
        Lesson(0, time(8, 30), time(9, 15), "Інформатика", "odd"),
    ]
    report = compute_losses(lessons, [], date(2026, 8, 31), date(2026, 9, 13), start)
    held = {row.subject: row.occurrences for row in report.lessons}
    assert held == {"Математика": 1, "Інформатика": 1}  # two Mondays, one each
    assert report.scheduled_minutes == 90
