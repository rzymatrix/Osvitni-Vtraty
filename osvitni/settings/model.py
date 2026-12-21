"""Calculation settings (Методика §1.3): defaults, validation, JSON form. Pure.

The JSON form is what the dashboard edits and the database keeps. An end date may be the word
"today": it then moves with the calendar.
"""

from dataclasses import dataclass, field
from datetime import date

from ..errors import ValidationError

TODAY = "today"
MAX_ITEMS = 50


@dataclass(frozen=True)
class Holiday:
    name: str
    first: date
    last: date


@dataclass(frozen=True)
class RemoteModel:
    """N school days in class -> M school days remote, for some classes, within a period."""

    in_person: int
    remote: int
    first: date
    last: date
    classes: frozenset[str]


@dataclass(frozen=True)
class Settings:
    holidays: tuple[Holiday, ...] = ()
    shelter_learning: bool = False  # lessons go on in the shelter
    remote_alert_learning: bool = False  # remote lessons go on during an alert
    to_shelter: int = 5  # minutes
    from_shelter: int = 5
    remote: tuple[RemoteModel, ...] = field(default=())
    # A second alert right after a morning one: the class goes on learning in the shelter.
    morning_learning_continues: bool = True
    first_week_odd: bool = True  # the week of 1 September is an odd (непарний) one


def default_json(class_grades: dict[str, int]) -> dict:
    """The defaults of the Методика; `class_grades` maps class name -> grade."""
    return {
        "holidays": [{"name": "Осінні канікули", "from": "2026-10-26", "to": "2026-11-01"}],
        "shelter": "no",
        "remoteAlert": "no",
        "toShelter": 5,
        "back": 5,
        "remote": [
            {
                "inPerson": 10,
                "remote": 5,
                "start": "2026-11-02",
                "end": TODAY,
                "classes": [name for name, grade in class_grades.items() if grade >= 9],
            }
        ],
        "morningChain": "yes",
        "firstWeek": "odd",
    }


def _date(value, today: date, what: str) -> date:
    if value == TODAY:
        return today
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{what}: вкажіть правильну дату.") from None


def _int(value, low: int, high: int, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValidationError(f"{what}: має бути ціле число від {low} до {high}.")
    return value


def _choice(data: dict, key: str, allowed: tuple[str, str], what: str) -> str:
    if data.get(key) not in allowed:
        raise ValidationError(f"{what}: некоректне значення.")
    return data[key]


def _items(data: dict, key: str, what: str) -> list[dict]:
    items = data.get(key)
    if (
        not isinstance(items, list)
        or len(items) > MAX_ITEMS
        or not all(isinstance(x, dict) for x in items)
    ):
        raise ValidationError(f"{what}: некоректний список.")
    return items


def clean_json(data, class_names: list[str], today: date) -> dict:
    """Check everything that came from the browser; returns only the known keys."""
    if not isinstance(data, dict):
        raise ValidationError("Некоректні налаштування.")
    holidays = []
    for h in _items(data, "holidays", "Канікули"):
        first = _date(h.get("from"), today, "Канікули")
        last = _date(h.get("to"), today, "Канікули")
        if first > last:
            raise ValidationError("Канікули: початок має бути не пізніше кінця.")
        name = str(h.get("name") or "").strip()[:100]
        holidays.append({"name": name, "from": first.isoformat(), "to": last.isoformat()})
    remote = []
    for i, m in enumerate(_items(data, "remote", "Дистанційне навчання"), start=1):
        what = f"Модель {i}"
        first = _date(m.get("start"), today, what)
        last = _date(m.get("end"), today, what)
        if first > last:
            raise ValidationError(f"{what}: початок має бути не пізніше кінця.")
        wanted = m.get("classes")
        if not isinstance(wanted, list):
            raise ValidationError(f"{what}: некоректний список класів.")
        # Classes that are no longer in the timetable are dropped; order follows the timetable.
        classes = [name for name in class_names if name in wanted]
        if not classes:
            raise ValidationError(f"{what}: виберіть хоча б один клас.")
        end = TODAY if m.get("end") == TODAY or last == today else last.isoformat()
        remote.append(
            {
                "inPerson": _int(m.get("inPerson"), 1, 60, f"{what}, очно"),
                "remote": _int(m.get("remote"), 1, 60, f"{what}, дистанційно"),
                "start": first.isoformat(),
                "end": end,
                "classes": classes,
            }
        )
    yes_no = ("yes", "no")
    return {
        "holidays": holidays,
        "shelter": _choice(data, "shelter", yes_no, "Навчання в укритті"),
        "remoteAlert": _choice(data, "remoteAlert", yes_no, "Дистанційні уроки під час тривоги"),
        "toShelter": _int(data.get("toShelter"), 0, 30, "До укриття"),
        "back": _int(data.get("back"), 0, 30, "З укриття"),
        "remote": remote,
        "morningChain": _choice(data, "morningChain", yes_no, "Тривоги поспіль зранку"),
        "firstWeek": _choice(data, "firstWeek", ("odd", "even"), "Парність тижнів"),
    }


def from_json(data: dict, today: date) -> Settings:
    """`data` must have gone through `clean_json` or `default_json`."""
    return Settings(
        holidays=tuple(
            Holiday(h["name"], _date(h["from"], today, ""), _date(h["to"], today, ""))
            for h in data["holidays"]
        ),
        shelter_learning=data["shelter"] == "yes",
        remote_alert_learning=data["remoteAlert"] == "yes",
        to_shelter=data["toShelter"],
        from_shelter=data["back"],
        remote=tuple(
            RemoteModel(
                m["inPerson"],
                m["remote"],
                _date(m["start"], today, ""),
                _date(m["end"], today, ""),
                frozenset(m["classes"]),
            )  # fmt: skip
            for m in data["remote"]
        ),
        morning_learning_continues=data["morningChain"] == "yes",
        first_week_odd=data["firstWeek"] == "odd",
    )
