"""Whole-school timetable: every class with its weekly lessons. Pure.

`parse_school_table` reads the export of the school's timetable program: all classes one under
another on one sheet. Each class is a block:

    Клас - 5А
    # | Час | Понеділок | | Вівторок | | ...          (every weekday takes two columns)
      |     | Предмет | Каб. | Предмет | Каб. | ...
    1 | 8:30 - 9:15 | <subject> | <room> | ...
      |             | <teacher> |        |
      |             | <subject of the second group> ...
      |             | <teacher>

A mark after the teacher, (н) or (п), means odd / even weeks only. Two subjects without marks in one
cell are parallel groups. Teachers and rooms are used only to read the file, never kept.
"""

import re
from dataclasses import dataclass
from datetime import time

from .model import EVEN, ODD, Lesson
from .parse import _DAYS, _RANGE, Table, TimetableError, _time, lessons_from_rows

_CLASS = re.compile(r"^клас\s*[-–—:]\s*(\d{1,2})\s*-?\s*(\S*)$", re.IGNORECASE)
_PARITY = re.compile(r"\(\s*([пн])\s*\)", re.IGNORECASE)
# "Іваненко І. І." / "Іваненко І."; or a post without a teacher.
_TEACHER = re.compile(r"^(\D+\s[А-ЯІЇЄҐ]\.(\s*[А-ЯІЇЄҐ]\.)?|ВАКАНСІЯ)$")

# The program cuts names to 15 characters and shortens some; full names for the reports.
_FULL_NAMES = {
    "Алгебра і почат": "Алгебра і початки аналізу",
    "Алгебра/Геометр": "Алгебра / Геометрія",
    "Англійська спец": "Англійська мова (спецкурс)",
    "Біологія спецку": "Біологія (спецкурс)",
    "Біологія і екол": "Біологія і екологія",
    "Всесв.іст/ГО": "Всесвітня історія / Громадянська освіта",
    "Всесвітня істор": "Всесвітня історія",
    "Година спілкува": "Година спілкування",
    "Громадянська ос": "Громадянська освіта",
    "ЗБД/Фін.гр": "ЗБД / Фінансова грамотність",
    "Зарубіжна літер": "Зарубіжна література",
    "Здоров'я безпек": "Здоров'я, безпека та добробут",
    "Іст.України/ГО": "Історія України / Громадянська освіта",
    "Історія спецкур": "Історія (спецкурс)",
    "Математика спец": "Математика (спецкурс)",
    "Право/ГО": "Право / Громадянська освіта",
    "Пізнаємо природ": "Пізнаємо природу",
    "Укр мова/літера": "Українська мова / література",
    "Укр.мова спецку": "Українська мова (спецкурс)",
    "Українська літе": "Українська література",
    "Фізика спецкурс": "Фізика (спецкурс)",
    "Фізика і астрон": "Фізика і астрономія",
    "Фізична культур": "Фізична культура",
}


@dataclass(frozen=True)
class ClassLesson:
    weekday: int  # 0 = Monday
    no: int
    start: time
    end: time
    subject: str
    parity: str | None = None  # None = every week


@dataclass(frozen=True)
class SchoolClass:
    name: str
    grade: int
    lessons: tuple[ClassLesson, ...]


@dataclass(frozen=True)
class SchoolTimetable:
    title: str
    classes: tuple[SchoolClass, ...]


def full_name(subject: str) -> str:
    text = " ".join(subject.replace("’", "'").replace("ʼ", "'").split())
    return _FULL_NAMES.get(text, text)


def read_cell(lines: list[str]) -> list[tuple[str, str | None]]:
    """The texts of one lesson cell, top to bottom -> [(subject, parity)], without repeats
    (both groups having the same subject is one lesson of the class)."""
    found: list[list] = []
    for line in (part.strip() for text in lines for part in text.split("\n")):
        if not line:
            continue
        mark = _PARITY.search(line)
        parity = (ODD if mark.group(1).lower() == "н" else EVEN) if mark else None
        text = _PARITY.sub("", line).strip()
        if not _TEACHER.match(text):
            found.append([full_name(text), parity])
        elif found and parity:
            found[-1][1] = parity
    return list(dict.fromkeys((subject, parity) for subject, parity in found))


def is_school_table(rows: Table) -> bool:
    return any(row and _CLASS.match(row[0].strip()) for row in rows)


def classes_to_json(classes: tuple[SchoolClass, ...]) -> list[dict]:
    return [
        {
            "name": c.name,
            "grade": c.grade,
            "lessons": [
                [x.weekday, f"{x.start:%H:%M}", f"{x.end:%H:%M}", x.subject, x.parity, x.no]
                for x in c.lessons
            ],
        }
        for c in classes
    ]


def classes_from_json(data) -> tuple[SchoolClass, ...]:
    """Inverse of `classes_to_json`; the data comes back from the browser, so check it all."""
    bad = TimetableError("Не вдалося прочитати розклад — завантажте файл ще раз.")
    if not isinstance(data, list) or not 0 < len(data) <= 200:
        raise bad
    classes = []
    for c in data:
        if not isinstance(c, dict):
            raise bad
        name, grade, rows = c.get("name"), c.get("grade"), c.get("lessons")
        if (
            not isinstance(name, str) or not 0 < len(name) <= 20
            or not isinstance(grade, int) or not isinstance(rows, list) or len(rows) > 500
        ):  # fmt: skip
            raise bad
        lessons = []
        for row in rows:
            if not (isinstance(row, list) and len(row) == 6):
                raise bad
            if not isinstance(row[5], int) or not 0 <= row[5] <= 30:
                raise bad
            x = lessons_from_rows([row[:5]])[0]
            lessons.append(ClassLesson(x.weekday, row[5], x.start, x.end, x.subject, x.parity))
        classes.append(SchoolClass(name, grade, tuple(lessons)))
    if len({c.name for c in classes}) != len(classes):
        raise bad
    return tuple(classes)


def class_from_lessons(name: str, lessons: list[Lesson]) -> SchoolClass:
    """A class made of a visitor's own lessons (Monday to Friday). Their file has no lesson
    numbers: they come from the order of the start times over the whole week."""
    lessons = [x for x in lessons if x.weekday < 5]
    if not lessons:
        raise TimetableError("У розкладі немає уроків з понеділка по п'ятницю.")
    numbers = {start: no for no, start in enumerate(sorted({x.start for x in lessons}), start=1)}
    found = [
        ClassLesson(x.weekday, numbers[x.start], x.start, x.end, x.subject, x.parity)
        for x in lessons
    ]
    return SchoolClass(name, 0, tuple(sorted(found, key=lambda x: (x.weekday, x.no))))


def parse_school_table(rows: Table) -> SchoolTimetable:
    heads = [(i, m) for i, row in enumerate(rows) if row and (m := _CLASS.match(row[0].strip()))]
    if not heads:
        raise TimetableError("У файлі не знайдено жодного класу (рядка «Клас - 5А»).")
    title = next((r[0].strip() for r in rows[: heads[0][0]] if r and r[0].strip()), "Розклад")
    ends = [i for i, _ in heads[1:]] + [len(rows)]
    classes = []
    for (first, m), end in zip(heads, ends, strict=True):
        name = f"{m.group(1)}{m.group(2)}"
        lessons = _class_lessons(name, rows[first + 1 : end], first + 2)
        classes.append(SchoolClass(name, int(m.group(1)), tuple(lessons)))
    names = [c.name for c in classes]
    if len(names) != len(set(names)):
        raise TimetableError("Один клас записано у файлі двічі.")
    return SchoolTimetable(title, tuple(classes))


def _class_lessons(name: str, rows: Table, first_row: int) -> list[ClassLesson]:
    days = {
        col: day
        for col, cell in enumerate(rows[0] if rows else [])
        if (day := _DAYS.get(cell.strip().lower())) is not None
    }
    if not days:
        raise TimetableError(f"Клас {name}: не знайдено рядок із днями тижня.")
    starts = [i for i, r in enumerate(rows) if len(r) > 1 and r[0].isdigit() and r[1]]
    lessons = []
    for i, start_row in enumerate(starts):
        # A lesson takes 1-4 rows: until the next lesson or a note in the first column.
        stop = start_row + 1
        limit = starts[i + 1] if i + 1 < len(starts) else len(rows)
        while stop < limit and not (rows[stop] and rows[stop][0]):
            stop += 1
        m = _RANGE.search(rows[start_row][1])
        begin = _time(f"{m.group(1)}:{m.group(2)}") if m else None
        finish = _time(f"{m.group(3)}:{m.group(4)}") if m else None
        if begin is None or finish is None or finish <= begin:
            raise TimetableError(
                f"Рядок {first_row + start_row}: некоректний час уроку «{rows[start_row][1]}»."
            )
        for col, day in days.items():
            cell = [r[col] for r in rows[start_row:stop] if col < len(r)]
            for subject, parity in read_cell(cell):
                no = int(rows[start_row][0])
                lessons.append(ClassLesson(day, no, begin, finish, subject, parity))
    return sorted(lessons, key=lambda x: (x.weekday, x.no))
