"""Alert records (no I/O)."""

from dataclasses import dataclass
from datetime import UTC, date, datetime


@dataclass(frozen=True)
class Alert:
    source: str
    source_id: str
    oblast: str
    raion: str
    hromada: str
    level: str
    started_at: str  # UTC ISO-8601, e.g. 2026-09-01T06:30:00Z
    finished_at: str | None
    alert_level: str = ""
    end_estimated: bool = False  # the source guessed the end time


@dataclass(frozen=True)
class Region:
    oblast: str
    raion: str


@dataclass(frozen=True)
class School:
    id: int
    name: str
    oblast: str
    raion: str = ""
    hromada: str = ""
    alert_scope: str = "oblast"  # 'oblast' | 'raion'


@dataclass(frozen=True)
class SchoolAlert:
    """One alert period for a school: overlapping alerts merged into one."""

    started_at: datetime  # UTC
    finished_at: datetime  # UTC
    alert_level: str  # 'red' | 'yellow' | '' (unknown)
    sources: tuple[str, ...]
    end_estimated: bool = False


@dataclass(frozen=True)
class AlertDay:
    """Which source a day (Europe/Kyiv date) of a school's alert list came from."""

    day: date
    source: str | None  # None = no source covers this day
    granularity: str | None  # 'oblast' | 'raion' | None


def parse_utc(value: str) -> datetime:
    """Parse our stored UTC ISO-8601 text (trailing Z) into an aware datetime."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def utc_text(value: datetime) -> str:
    """An aware datetime as our stored UTC ISO-8601 text: 2026-09-01T06:30:00Z."""
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
