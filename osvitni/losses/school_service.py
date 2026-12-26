"""Runs the pure calculation for a visitor's timetable with the alerts of their area."""

import sqlite3
from datetime import UTC, date, datetime, time, timedelta

from ..alerts import repo as alerts_repo
from ..alerts import service as alerts_service
from ..alerts.model import Region, School, parse_utc, utc_text
from ..config import SCHOOL_YEAR_START
from ..errors import ValidationError
from ..settings import model as settings_model
from ..timetable.model import Lesson, merge_parts, select
from ..timetable.parse import TimetableError
from ..timetable.school import SchoolClass, class_from_lessons
from .overlap import KYIV
from .school import Query, school_report

SCHOOL_ID = 1  # the place whose combined alerts are kept ready in `school_alerts`
OWN_CLASS = "Мій розклад"  # the name of a class uploaded as a one-class file


def prepared_region(conn: sqlite3.Connection) -> Region | None:
    school = alerts_repo.get_school(conn, SCHOOL_ID)
    return Region(school.oblast, school.raion) if school else None


def regions(conn: sqlite3.Connection) -> list[Region]:
    """Every place a visitor can choose."""
    found, prepared = alerts_repo.list_regions(conn), prepared_region(conn)
    return found if prepared is None or prepared in found else [prepared, *found]


def meta(today: date) -> dict:
    """What the dashboard needs once, before any report."""
    return {
        "today": today.isoformat(),
        "dataFrom": SCHOOL_YEAR_START.isoformat(),
        "defaults": settings_model.default_json(),
    }


def own_report(
    conn: sqlite3.Connection,
    own: list[Lesson] | tuple[SchoolClass, ...],
    region: Region,
    settings,
    first: date,
    last: date,
    now: datetime,
    *,
    class_names: list[str] | None = None,
    subjects: list[str] | None = None,
    group: str | None = None,
    sex: str | None = None,
) -> dict:
    """The report for a visitor's own timetable; nothing is stored.

    `own` is one class (a list of lessons; `group` and `sex` pick a part of it) or a whole school
    (`class_names` picks its classes, None = all). `settings` is the page's JSON, None = defaults.
    """
    if region not in regions(conn):
        raise ValidationError("Оберіть область і район зі списку.")
    if isinstance(own, tuple):
        classes = own
    else:
        # Group and boys / girls marks are dropped once the visitor's part of the class is chosen.
        try:
            classes = (class_from_lessons(OWN_CLASS, merge_parts(select(own, group, sex))),)
        except TimetableError as err:
            raise ValidationError(str(err)) from None
    names = [c.name for c in classes]
    if settings is None:
        settings = settings_model.default_json()
    else:
        settings = settings_model.clean_json(settings, names, now.date())
    wanted = None
    if subjects is not None:
        known = {x.subject for c in classes for x in c.lessons}
        if not subjects or set(subjects) - known:
            raise ValidationError("Виберіть предмети зі списку.")
        wanted = frozenset(subjects)
    if class_names is not None:
        if not class_names or set(class_names) - set(names):
            raise ValidationError("Виберіть класи зі списку.")
        classes = tuple(c for c in classes if c.name in class_names)
    return _run(conn, classes, wanted, region, settings, first, last, now)


def _run(
    conn: sqlite3.Connection,
    classes: tuple[SchoolClass, ...],
    wanted: frozenset[str] | None,
    region: Region,
    settings: dict,
    first: date,
    last: date,
    now: datetime,
) -> dict:
    if first > last:
        raise ValidationError("Дата початку має бути не пізніше дати кінця.")
    today = now.date()
    first, last = max(first, SCHOOL_YEAR_START), min(last, today)
    if region == prepared_region(conn):
        start = datetime.combine(first, time(0), tzinfo=KYIV)
        end = datetime.combine(last + timedelta(days=1), time(0), tzinfo=KYIV)
        alerts = [
            (parse_utc(r["started_at"]), parse_utc(r["finished_at"]))
            for r in alerts_repo.school_alerts(conn, SCHOOL_ID, utc_text(start), utc_text(end))
        ]
        text = alerts_repo.alerts_until(conn, SCHOOL_ID)
        until = parse_utc(text) if text else None
        days = alerts_repo.school_alert_days(conn, SCHOOL_ID)
    else:
        scope = "raion" if region.raion else "oblast"
        area = School(0, "", region.oblast, region.raion, alert_scope=scope)
        merged, days, until = alerts_service.area_alerts(conn, area, first, last, now)
        alerts = [(a.started_at, a.finished_at) for a in merged]
    query = Query(
        first=first,
        last=last,
        until=until or datetime(1970, 1, 1, tzinfo=UTC),
        classes=classes,
        subjects=wanted,
        no_data_days=frozenset(d.day for d in days if d.source is None),
    )
    result = school_report(query, alerts, settings_model.from_json(settings, today))
    result["alertsUntil"] = f"{until.astimezone(KYIV):%d.%m.%Y %H:%M}" if until else None
    return result
