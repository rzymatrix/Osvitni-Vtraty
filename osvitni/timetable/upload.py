"""A visitor's uploaded timetable (Excel or CSV): one class or a whole school. No Flask, no DB."""

from .model import SEX_LABELS, Lesson
from .parse import TimetableError, lessons_from_rows, lessons_to_rows, parse_table, parse_timetable
from .school import (
    SchoolTimetable,
    classes_from_json,
    classes_to_json,
    is_school_table,
    parse_school_table,
)
from .xlsx import read_rows

MAX_BYTES = 1_000_000


def parse_upload(filename: str, raw: bytes) -> list[Lesson] | SchoolTimetable:
    """`raw` may be cut at MAX_BYTES + 1: that is enough to see that the file is too big."""
    if len(raw) > MAX_BYTES:
        raise TimetableError("Файл розкладу завеликий (максимум 1 МБ).")
    name = filename.lower()
    if name.endswith(".xlsx"):
        rows = read_rows(raw)
        return parse_school_table(rows) if is_school_table(rows) else parse_table(rows)
    if name.endswith(".xls"):
        raise TimetableError("Старий формат .xls не підтримується — збережіть файл як .xlsx.")
    try:
        return parse_timetable(raw.decode("utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise TimetableError("Файл має бути Excel (.xlsx) або CSV у кодуванні UTF-8.") from exc


def upload_json(filename: str, parsed: list[Lesson] | SchoolTimetable) -> dict:
    """What the browser keeps. It sends the lessons back with every report, so they must pass the
    same checks here already."""
    if isinstance(parsed, SchoolTimetable):
        classes = classes_to_json(parsed.classes)
        classes_from_json(classes)
        return {"name": filename, "classes": classes}
    rows = lessons_to_rows(parsed)
    lessons_from_rows(rows)
    return {
        "name": filename,
        "lessons": rows,
        "groups": sorted({x.group for x in parsed if x.group}, key=int),
        "sexes": [
            {"id": key, "name": label}
            for key, label in SEX_LABELS.items()
            if any(x.sex == key for x in parsed)
        ],
    }
