"""Timetable lessons (local Europe/Kyiv wall-clock times)."""

from dataclasses import dataclass
from datetime import time

WEEKDAY_NAMES = ["Понеділок", "Вівторок", "Середа", "Четвер", "Пʼятниця", "Субота", "Неділя"]


@dataclass(frozen=True)
class Lesson:
    weekday: int  # 0 = Monday
    start: time
    end: time
    subject: str

    @property
    def minutes(self) -> int:
        return (self.end.hour * 60 + self.end.minute) - (self.start.hour * 60 + self.start.minute)
