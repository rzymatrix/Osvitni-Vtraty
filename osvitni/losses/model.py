"""Loss report shapes (no I/O)."""

from dataclasses import dataclass, field
from datetime import date


@dataclass
class LessonLoss:
    weekday: int
    start: str
    end: str
    subject: str
    parity: str | None = None
    occurrences: int = 0  # how many times the lesson took place in the period
    affected: int = 0  # how many of those overlapped an alert
    scheduled_minutes: int = 0
    lost_minutes: float = 0.0

    @property
    def per_week(self) -> float:
        """Average times per week: alternating-week lessons count as half."""
        return 1.0 if self.parity is None else 0.5


@dataclass
class SubjectLoss:
    subject: str
    scheduled_minutes: int = 0
    lost_minutes: float = 0.0
    affected_lessons: int = 0

    @property
    def percent(self) -> float:
        return 100 * self.lost_minutes / self.scheduled_minutes if self.scheduled_minutes else 0.0


@dataclass(frozen=True)
class Occurrence:
    """One lesson on one date."""

    day: date
    subject: str
    scheduled_minutes: int
    lost_minutes: float
    start: str = ""  # "08:30", Europe/Kyiv


@dataclass(frozen=True)
class DayTotal:
    """Class time on one date: lessons of parallel groups count once."""

    day: date
    scheduled_minutes: int
    lost_minutes: float


@dataclass
class LossReport:
    lessons: list[LessonLoss] = field(default_factory=list)
    subjects: list[SubjectLoss] = field(default_factory=list)
    scheduled_minutes: int = 0
    lost_minutes: float = 0.0
    alerts_count: int = 0
    alerts_in_lessons: int = 0  # merged alert periods that hit at least one lesson
    occurrences: list[Occurrence] = field(default_factory=list)
    days: list[DayTotal] = field(default_factory=list)

    @property
    def lessons_total(self) -> int:
        return sum(r.occurrences for r in self.lessons)

    @property
    def lessons_affected(self) -> int:
        return sum(r.affected for r in self.lessons)

    @property
    def percent(self) -> float:
        return 100 * self.lost_minutes / self.scheduled_minutes if self.scheduled_minutes else 0.0
