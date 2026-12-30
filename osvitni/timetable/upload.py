"""A visitor's uploaded timetable (Excel or CSV): one class or a whole school. No Flask, no DB."""

import re

from .model import SEX_LABELS, Lesson
from .parse import TimetableError, csv_rows, lessons_from_rows, lessons_to_rows, parse_table
from .school import (
    SchoolTimetable,
    classes_from_json,
    classes_to_json,
    is_school_table,
    parse_school_table,
)
from .xlsx import read_rows

MAX_BYTES = 1_000_000


def _decode(raw: bytes) -> str:
    """Excel's "CSV UTF-8" and "Unicode text", or its plain "CSV" (Windows Cyrillic)."""
    try:
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            return raw.decode("utf-16")
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            # This encoding has no "ʼ": Excel writes "?" instead ("П?ятниця").
            return re.sub(r"(?<=[^\W\d_])\?(?=[яюєї])", "ʼ", raw.decode("cp1251"), flags=re.I)
    except UnicodeDecodeError as exc:
        raise TimetableError("Не вдалося прочитати файл. Збережіть його як .xlsx.") from exc


def parse_upload(filename: str, raw: bytes) -> list[Lesson] | SchoolTimetable:
    """`raw` may be cut at MAX_BYTES + 1: that is enough to see that the file is too big."""
    if len(raw) > MAX_BYTES:
        raise TimetableError("Файл розкладу завеликий (максимум 1 МБ).")
    name = filename.lower()
    if name.endswith(".xlsx"):
        rows = read_rows(raw)
    elif name.endswith(".xls"):
        raise TimetableError("Старий формат .xls не підтримується - збережіть файл як .xlsx.")
    else:
        rows = csv_rows(_decode(raw))
    return parse_school_table(rows) if is_school_table(rows) else parse_table(rows)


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
