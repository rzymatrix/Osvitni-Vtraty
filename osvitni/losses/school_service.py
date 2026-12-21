"""Reads timetable, settings and alerts for one school and runs the pure calculation."""

import sqlite3
from datetime import UTC, date, datetime, time, timedelta

from ..alerts import repo as alerts_repo
from ..alerts.model import School, parse_utc, utc_text
from ..config import SCHOOL_YEAR_START
from ..errors import NotFound, ValidationError
from ..regions.order import uk_key
from ..settings import model as settings_model
from ..settings import repo as settings_repo
from ..timetable import repo as timetable_repo
from ..timetable.school import SchoolTimetable
from .overlap import KYIV
from .school import Query, school_report

SCHOOL_ID = 1  # one school for now


def _school(conn: sqlite3.Connection) -> School:
    school = alerts_repo.get_school(conn, SCHOOL_ID)
    if school is None:
        raise NotFound("Школу не знайдено.")
    return school


def _timetable(conn: sqlite3.Connection) -> SchoolTimetable:
    timetable = timetable_repo.load_timetable(conn, SCHOOL_ID)
    if timetable is None:
        raise NotFound("Розклад ще не завантажено. Виконайте команду flask import-timetable.")
    return timetable


def meta(conn: sqlite3.Connection, today: date) -> dict:
    """What the dashboard needs once, before any report."""
    school, timetable = _school(conn), _timetable(conn)
    until = alerts_repo.alerts_until(conn, SCHOOL_ID)
    classes_of: dict[str, set[str]] = {}
    bells: dict[int, list[int]] = {}
    for c in timetable.classes:
        for x in c.lessons:
            classes_of.setdefault(x.subject, set()).add(c.name)
            bells[x.no] = [x.start.hour * 60 + x.start.minute, x.end.hour * 60 + x.end.minute]
    return {
        "school": {"name": school.name, "area": school.raion or school.oblast},
        "today": today.isoformat(),
        "dataFrom": SCHOOL_YEAR_START.isoformat(),
        "alertsUntil": f"{parse_utc(until).astimezone(KYIV):%d.%m.%Y %H:%M}" if until else None,
        "timetable": timetable.title,
        "classes": [{"id": c.name, "grade": c.grade} for c in timetable.classes],
        "subjects": [
            {"name": name, "classes": len(classes_of[name])}
            for name in sorted(classes_of, key=uk_key)
        ],
        "bells": {str(no): bells[no] for no in sorted(bells)},
    }


def get_settings(conn: sqlite3.Connection) -> dict:
    grades = {c.name: c.grade for c in _timetable(conn).classes}
    defaults = settings_model.default_json(grades)
    # Defaults first: a setting added later appears with its default in older saved documents.
    return {
        "settings": {**defaults, **(settings_repo.load(conn, SCHOOL_ID) or {})},
        "defaults": defaults,
    }


def save_settings(conn: sqlite3.Connection, data, today: date) -> dict:
    names = [c.name for c in _timetable(conn).classes]
    settings_repo.save(conn, SCHOOL_ID, settings_model.clean_json(data, names, today))
    return get_settings(conn)


def report(
    conn: sqlite3.Connection,
    mode: str,
    first: date,
    last: date,
    class_names: list[str],
    subjects: list[str],
    today: date,
) -> dict:
    timetable = _timetable(conn)
    if mode not in ("school", "class", "subjects"):
        raise ValidationError("Невідомий вид звіту.")
    if first > last:
        raise ValidationError("Дата початку має бути не пізніше дати кінця.")
    first, last = max(first, SCHOOL_YEAR_START), min(last, today)
    classes = timetable.classes
    if mode != "school":
        unknown = set(class_names) - {c.name for c in classes}
        if unknown or not class_names:
            raise ValidationError("Виберіть класи зі списку.")
        classes = tuple(c for c in classes if c.name in class_names)
    wanted = None
    if mode == "subjects":
        known = {x.subject for c in timetable.classes for x in c.lessons}
        if not subjects or set(subjects) - known:
            raise ValidationError("Виберіть предмети зі списку.")
        wanted = frozenset(subjects)

    start = datetime.combine(first, time(0), tzinfo=KYIV)
    end = datetime.combine(last + timedelta(days=1), time(0), tzinfo=KYIV)
    alerts = [
        (parse_utc(r["started_at"]), parse_utc(r["finished_at"]))
        for r in alerts_repo.school_alerts(conn, SCHOOL_ID, utc_text(start), utc_text(end))
    ]
    until = alerts_repo.alerts_until(conn, SCHOOL_ID)
    query = Query(
        first=first,
        last=last,
        until=parse_utc(until) if until else datetime(1970, 1, 1, tzinfo=UTC),
        classes=classes,
        subjects=wanted,
        no_data_days=frozenset(
            d.day for d in alerts_repo.school_alert_days(conn, SCHOOL_ID) if d.source is None
        ),
    )
    settings = settings_model.from_json(get_settings(conn)["settings"], today)
    return school_report(query, alerts, settings)
