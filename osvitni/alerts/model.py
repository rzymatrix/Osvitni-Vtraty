"""Alert records (no I/O)."""

from dataclasses import dataclass
from datetime import datetime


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


@dataclass(frozen=True)
class Region:
    oblast: str
    raion: str


def parse_utc(value: str) -> datetime:
    """Parse our stored UTC ISO-8601 text (trailing Z) into an aware datetime."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
