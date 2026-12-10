"""Timetable lessons (local Europe/Kyiv wall-clock times)."""

import re
from dataclasses import dataclass, replace
from datetime import time

WEEKDAY_NAMES = ["Понеділок", "Вівторок", "Середа", "Четвер", "Пʼятниця", "Субота", "Неділя"]

# Alternating weeks: the school year starts with an odd (непарний) week.
ODD, EVEN = "odd", "even"
PARITY_LABELS = {ODD: "непарні тижні", EVEN: "парні тижні"}

# A class split by sex: the subject name carries the canonical suffix.
BOYS, GIRLS = "boys", "girls"
SEX_SUFFIX = {BOYS: "(хлопці)", GIRLS: "(дівчата)"}
SEX_LABELS = {BOYS: "Хлопці", GIRLS: "Дівчата"}

_GROUP = re.compile(r"\(\s*(\d+)\s*-?\s*(?:а\s+)?гр\w*\.?\s*\)", re.IGNORECASE)


@dataclass(frozen=True)
class Lesson:
    weekday: int  # 0 = Monday
    start: time
    end: time
    subject: str
    parity: str | None = None  # None = every week; ODD / EVEN = only on those weeks

    @property
    def minutes(self) -> int:
        return (self.end.hour * 60 + self.end.minute) - (self.start.hour * 60 + self.start.minute)

    @property
    def group(self) -> str | None:
        """Class group number from the subject name, e.g. "Англійська мова (1 група)" -> "1"."""
        m = _GROUP.search(self.subject)
        return m.group(1) if m else None

    @property
    def sex(self) -> str | None:
        for key, suffix in SEX_SUFFIX.items():
            if self.subject.endswith(suffix):
                return key
        return None


def select(lessons: list[Lesson], group: str | None = None, sex: str | None = None) -> list[Lesson]:
    """Lessons one part of the class attends: `group` / `sex` None means the whole class.
    Lessons without a group (or sex) mark are taught to everyone, so they always stay."""
    return [
        lesson
        for lesson in lessons
        if (group is None or lesson.group in (None, group))
        and (sex is None or lesson.sex in (None, sex))
    ]


def base_subject(subject: str, groups: bool = True, sexes: bool = True) -> str:
    """Subject name without its group / boys-girls part: "Англійська мова (1 група)" ->
    "Англійська мова"."""
    if sexes:
        for suffix in SEX_SUFFIX.values():
            if subject.endswith(suffix):
                subject = subject[: -len(suffix)]
    if groups:
        subject = _GROUP.sub("", subject)
    return " ".join(subject.split())


def merge_parts(lessons: list[Lesson], groups: bool = True, sexes: bool = True) -> list[Lesson]:
    """The whole-class view: the groups' (or boys' and girls') lessons of one subject become one
    subject. Parallel lessons at the same time collapse into one lesson of the class; lessons at
    different times add up."""
    merged = [
        replace(lesson, subject=base_subject(lesson.subject, groups, sexes)) for lesson in lessons
    ]
    return list(dict.fromkeys(merged))
