"""Parse a timetable. Pure: no Flask, no DB, no clock.

Two table layouts are accepted (from pasted text, CSV or an Excel sheet):

* **List** — one lesson per row: `day, start, end, subject`, e.g.
  `Понеділок, 08:30, 09:15, Математика`. Day may be a full name, a short name (Пн) or 1–7.
  An optional header row, blank rows and `#` comments are ignored.
* **Grid** — the usual school layout: a header row with weekday names, the first column holds
  the lesson time range (`08:30–09:15`, optionally with a lesson number), cells hold subjects.

A class split into groups lists each group as its own subject at the same time, e.g.
`Англійська мова (1 група)` and `Англійська мова (2 група)` (in a grid: one cell, separated by
`/` or a line break).

Alternating weeks: mark a subject with `(п)` for even (парний) or `(н)` for odd (непарний)
weeks, e.g. `Математика (п) / Інформатика (н)` in one cell. The school year starts on an odd week.

Boys / girls: `Трудове навчання (хл) / Трудове навчання (дв)` — each becomes its own subject,
"Трудове навчання (хлопці)" and "Трудове навчання (дівчата)". Marks combine:
`Фізкультура (хл)(п)`. `/` is the documented separator; space-separated marked subjects
are still accepted.
"""

import csv
import re
from datetime import time

from .model import BOYS, EVEN, GIRLS, ODD, SEX_SUFFIX, Lesson

_DAYS = {
    "понеділок": 0, "пн": 0, "monday": 0, "mon": 0,
    "вівторок": 1, "вт": 1, "tuesday": 1, "tue": 1,
    "середа": 2, "ср": 2, "wednesday": 2, "wed": 2,
    "четвер": 3, "чт": 3, "thursday": 3, "thu": 3,
    "пʼятниця": 4, "п'ятниця": 4, "п’ятниця": 4, "пятниця": 4, "пт": 4, "friday": 4, "fri": 4,
    "субота": 5, "сб": 5, "saturday": 5, "sat": 5,
    "неділя": 6, "нд": 6, "sunday": 6, "sun": 6,
}  # fmt: skip
_TIME = re.compile(r"^(\d{1,2})[:.](\d{2})$")


class TimetableError(ValueError):
    """Human-readable (Ukrainian) parse error."""


def _day(value: str) -> int | None:
    v = value.strip().lower()
    if v.isdigit() and 1 <= int(v) <= 7:
        return int(v) - 1
    return _DAYS.get(v)


def _time(value: str) -> time | None:
    m = _TIME.match(value.strip())
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    if h > 23 or mi > 59:
        return None
    return time(h, mi)


_RANGE = re.compile(r"(\d{1,2})[:.](\d{2})\s*[-–—]\s*(\d{1,2})[:.](\d{2})")
_LIST_EXAMPLE = "Приклад: Понеділок | 08:30 | 09:15 | Математика"

Table = list[list[str]]

_MARK = re.compile(r"\(\s*(п|н|парн\w*|непарн\w*|хл\w*|дв|дівч\w*)\s*\)", re.IGNORECASE)


def _apply_mark(entry: dict, mark: str) -> None:
    mark = mark.lower()
    if mark.startswith("хл"):
        entry["sex"] = BOYS
    elif mark == "дв" or mark.startswith("дівч"):
        entry["sex"] = GIRLS
    else:
        entry["parity"] = ODD if mark.startswith("н") else EVEN


def split_cell(cell: str) -> list[tuple[str, str | None]]:
    """One timetable cell -> [(subject, parity)]: groups split on `/` or a line break;
    `(п)` / `(н)` mark even / odd weeks, `(хл)` / `(дв)` boys / girls (the subject name then
    ends with "(хлопці)" / "(дівчата)"). Text without a mark is for everyone, every week."""
    entries: list[dict] = []
    for part in re.split(r"\s*(?:/|\n)\s*", cell):
        pos, current = 0, None
        for m in _MARK.finditer(part):
            text = part[pos : m.start()].strip(" ,;")
            if text:  # a new subject; marks right after it (and after each other) belong to it
                current = {"name": text, "parity": None, "sex": None}
                entries.append(current)
            if current is not None:
                _apply_mark(current, m.group(1))
            pos = m.end()
        rest = part[pos:].strip(" ,;")
        if rest:
            entries.append({"name": rest, "parity": None, "sex": None})
    out = []
    for e in entries:
        if not e["name"] or e["name"] in ("-", "—"):
            continue
        name = f"{e['name']} {SEX_SUFFIX[e['sex']]}" if e["sex"] else e["name"]
        out.append((name, e["parity"]))
    return out


def _clean(rows: Table) -> list[tuple[int, list[str]]]:
    """Drop blank rows / comments and trailing empty cells; keep 1-based row numbers."""
    out = []
    for no, row in enumerate(rows, start=1):
        cells = [c.strip().lstrip("\ufeff") for c in row]
        while cells and not cells[-1]:
            cells.pop()
        if not cells or not any(cells) or cells[0].startswith("#"):
            continue
        out.append((no, cells))
    return out


def _grid_days(header: list[str]) -> dict[int, int]:
    """Column index -> weekday, if this looks like a grid header (>= 2 weekday names)."""
    days = {i: d for i, c in enumerate(header) if i > 0 and (d := _DAYS.get(c.lower())) is not None}
    return days if len(days) >= 2 else {}


def _parse_grid(rows: list[tuple[int, list[str]]], days: dict[int, int]) -> list[Lesson]:
    lessons = []
    for no, cells in rows[1:]:
        m = _RANGE.search(cells[0])
        if not m:
            if any(cells[i] for i in days if i < len(cells)):
                raise TimetableError(
                    f"Рядок {no}: у першій колонці має бути час уроку, наприклад 08:30-09:15."
                )
            continue
        start = _time(f"{m.group(1)}:{m.group(2)}")
        end = _time(f"{m.group(3)}:{m.group(4)}")
        if start is None or end is None or end <= start:
            raise TimetableError(f"Рядок {no}: некоректний час уроку «{cells[0]}».")
        for col, day in days.items():
            cell = cells[col] if col < len(cells) else ""
            for subject, parity in split_cell(cell):  # groups and odd/even weeks
                lessons.append(Lesson(day, start, end, subject, parity))
    return lessons


def _parse_list(rows: list[tuple[int, list[str]]]) -> list[Lesson]:
    lessons = []
    for idx, (no, parts) in enumerate(rows):
        if len(parts) < 4:
            raise TimetableError(
                f"Рядок {no}: потрібно 4 значення - день, початок, кінець, предмет. {_LIST_EXAMPLE}"
            )
        day, start, end = _day(parts[0]), _time(parts[1]), _time(parts[2])
        subject = ", ".join(p for p in parts[3:] if p)
        if day is None or start is None or end is None:
            if idx == 0 and start is None and end is None:
                continue  # header row, e.g. "день, початок, кінець, предмет"
            raise TimetableError(
                f"Рядок {no}: не вдалося розпізнати «{' | '.join(parts)}». {_LIST_EXAMPLE}"
            )
        if end <= start:
            raise TimetableError(f"Рядок {no}: кінець уроку має бути пізніше за початок.")
        entries = split_cell(subject)
        if not entries:
            raise TimetableError(f"Рядок {no}: не вказано предмет.")
        lessons.extend(Lesson(day, start, end, s, parity) for s, parity in entries)
    return lessons


def parse_table(rows: Table) -> list[Lesson]:
    """Parse a table (list of rows of cell strings) in list or grid layout."""
    cleaned = _clean(rows)
    if not cleaned:
        raise TimetableError("Розклад порожній - додайте хоча б один урок.")
    days = _grid_days(cleaned[0][1])
    lessons = _parse_grid(cleaned, days) if days else _parse_list(cleaned)
    lessons = list(dict.fromkeys(lessons))  # drop exact duplicate rows
    if not lessons:
        raise TimetableError("У розкладі не знайдено жодного уроку.")
    return lessons


def _split(text: str, delimiter: str, strict: bool = False) -> Table:
    """Standard CSV: a quoted cell may hold separators and line breaks."""
    lines = text.splitlines(keepends=True)
    try:
        return list(csv.reader(lines, delimiter=delimiter, skipinitialspace=True, strict=strict))
    except csv.Error as exc:
        raise TimetableError(
            "Не вдалося прочитати .csv: перевірте лапки в назвах предметів."
        ) from exc


def _score(rows: Table) -> tuple[int, int]:
    """How many cells are weekday names or times: the right separator gives the most.
    The number of cells decides between equals (a header without days or times)."""
    cells = (c.strip().lower() for row in rows for c in row)
    known = sum(c in _DAYS or bool(_TIME.match(c) or _RANGE.fullmatch(c)) for c in cells)
    return known, sum(map(len, rows))


def _best_split(text: str) -> Table:
    best = max(";\t,", key=lambda d: _score(_split(text, d)))
    return _split(text, best, strict=True)  # an unclosed quote would swallow the lessons after it


def csv_rows(text: str) -> Table:
    """CSV / pasted text -> table. The separator (`;`, tab or `,`) is found from the content."""
    text = re.sub(r"\Asep=.\r?\n", "", text.lstrip("\ufeff"), flags=re.IGNORECASE)  # Excel's hint
    rows = _best_split(text)
    if not any(len(_grid_days(["", *row])) >= 2 for row in rows):
        # A list may use another separator on every line.
        if any(0 < len(row) < 4 for row in rows):
            rows = [row for line in text.splitlines() for row in _best_split(line) or [[line]]]
        return rows
    header = next(row for row in rows if any(c.strip() for c in row))
    if _grid_days(header):
        for no, row in enumerate(rows, start=1):
            # An unquoted separator inside a name would silently move lessons to other days.
            if len(row) > len(header) and _RANGE.search(row[0]):
                raise TimetableError(
                    f"Рядок {no}: клітинок більше, ніж у заголовку. Якщо в назві предмета є кома "
                    "або крапка з комою, візьміть назву в лапки."
                )
    return rows


def parse_timetable(text: str) -> list[Lesson]:
    """Parse pasted text / CSV: cells separated by `,` `;` or tab."""
    return parse_table(csv_rows(text))


def lessons_to_rows(lessons: list[Lesson]) -> list[list]:
    """Compact JSON-able form, so the report page can re-request itself without a re-upload."""
    return [
        [x.weekday, x.start.strftime("%H:%M"), x.end.strftime("%H:%M"), x.subject, x.parity]
        for x in lessons
    ]


def lessons_from_rows(rows) -> list[Lesson]:
    """Inverse of `lessons_to_rows`; the data comes back from the browser, so check it all."""
    bad = TimetableError("Не вдалося прочитати розклад - завантажте файл ще раз.")
    if not isinstance(rows, list) or not rows or len(rows) > 500:
        raise bad
    lessons = []
    for row in rows:
        if not (isinstance(row, list) and len(row) == 5):
            raise bad
        day, start, end, subject, parity = row
        start = _time(start) if isinstance(start, str) else None
        end = _time(end) if isinstance(end, str) else None
        if (
            not isinstance(day, int) or not 0 <= day <= 6
            or start is None or end is None or end <= start
            or not isinstance(subject, str) or not 0 < len(subject) <= 200
            or parity not in (None, ODD, EVEN)
        ):  # fmt: skip
            raise bad
        lessons.append(Lesson(day, start, end, subject, parity))
    return list(dict.fromkeys(lessons))
