"""Timetable lessons (local Europe/Kyiv wall-clock times)."""

from dataclasses import dataclass
from datetime import time

WEEKDAY_NAMES = ["Понеділок", "Вівторок", "Середа", "Четвер", "Пʼятниця", "Субота", "Неділя"]

# Alternating weeks: the school year starts with an odd (непарний) week.
ODD, EVEN = "odd", "even"
PARITY_LABELS = {ODD: "непарні тижні", EVEN: "парні тижні"}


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
