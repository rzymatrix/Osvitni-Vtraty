"""SQL for the alerts table."""

import sqlite3
from collections.abc import Iterable
from datetime import date, datetime

from ..regions.order import uk_key
from .model import Alert, AlertDay, Region, School, SchoolAlert, utc_text

# The existing per-raion report reads the official archive only.
_REPORT_SOURCE = "archive_official"


def insert_many(conn: sqlite3.Connection, alerts: Iterable[Alert]) -> int:
    """Insert new alerts; an alert seen again gets its end time and level updated (an alert
    collected while still active ends later). Returns the number of new or changed rows."""
    before = conn.total_changes
    conn.executemany(
        "INSERT INTO alerts (source, source_id, oblast, raion, hromada, level,"
        " started_at, finished_at, alert_level, end_estimated)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        " ON CONFLICT (source, source_id) DO UPDATE SET"
        " finished_at = excluded.finished_at, alert_level = excluded.alert_level,"
        " end_estimated = excluded.end_estimated"
        " WHERE alerts.finished_at IS NOT excluded.finished_at"
        " OR alerts.alert_level != excluded.alert_level"
        " OR alerts.end_estimated != excluded.end_estimated",
        (
            (
                a.source,
                a.source_id,
                a.oblast,
                a.raion,
                a.hromada,
                a.level,
                a.started_at,
                a.finished_at,
                a.alert_level,
                int(a.end_estimated),
            )
            for a in alerts
        ),
    )
    conn.commit()
    return conn.total_changes - before


def list_regions(conn: sqlite3.Connection) -> list[Region]:
    """Raions per oblast; an oblast with no raion-level alerts (e.g. м. Київ) gets raion ''."""
    rows = conn.execute(
        "SELECT DISTINCT oblast, raion FROM alerts WHERE raion != '' AND source = ?"
        " UNION SELECT DISTINCT oblast, '' FROM alerts WHERE source = ?"
        " AND oblast NOT IN (SELECT oblast FROM alerts WHERE raion != '' AND source = ?)",
        (_REPORT_SOURCE,) * 3,
    )
    regions = [Region(r[0], r[1]) for r in rows]
    return sorted(regions, key=lambda r: (uk_key(r.oblast), uk_key(r.raion)))


def alerts_for_raion(
    conn: sqlite3.Connection, oblast: str, raion: str, start_utc: str, end_utc: str
) -> list[tuple[str, str | None]]:
    """(started_at, finished_at) of alerts covering the raion: whole-oblast or this raion.

    Hromada-only alerts are not attributed to a school (raion granularity, idea-brief §5).
    Official archive only: the combined per-school list is school_alerts (see service.py).
    """
    rows = conn.execute(
        "SELECT started_at, finished_at FROM alerts"
        " WHERE source = ? AND oblast = ? AND (level = 'oblast' OR (level = 'raion' AND raion = ?))"
        " AND started_at < ? AND (finished_at IS NULL OR finished_at > ?)"
        " ORDER BY started_at",
        (_REPORT_SOURCE, oblast, raion, end_utc, start_utc),
    )
    return [(r["started_at"], r["finished_at"]) for r in rows]


def data_range(
    conn: sqlite3.Connection, source: str = "archive_official"
) -> tuple[str | None, str | None, int]:
    r = conn.execute(
        "SELECT MIN(started_at), MAX(started_at), COUNT(*) FROM alerts WHERE source = ?", (source,)
    ).fetchone()
    return r[0], r[1], r[2]


# ---- sources, coverage, schools, per-school alert list ----

_ALERT_COLS = (
    "source, source_id, oblast, raion, hromada, level, started_at, finished_at, alert_level,"
    " end_estimated"
)


def _alert(r: sqlite3.Row) -> Alert:
    return Alert(
        r["source"], r["source_id"], r["oblast"], r["raion"], r["hromada"], r["level"],
        r["started_at"], r["finished_at"], r["alert_level"], bool(r["end_estimated"]),
    )  # fmt: skip


def source_starts(conn: sqlite3.Connection, source: str) -> list[str]:
    return [r[0] for r in conn.execute("SELECT started_at FROM alerts WHERE source = ?", (source,))]


def alerts_in_oblast(
    conn: sqlite3.Connection, source: str, oblast: str, start_utc: str, end_utc: str
) -> list[Alert]:
    """Every alert row of one source in one oblast that overlaps [start, end)."""
    rows = conn.execute(
        f"SELECT {_ALERT_COLS} FROM alerts WHERE source = ? AND oblast = ?"
        " AND started_at < ? AND (finished_at IS NULL OR finished_at > ?) ORDER BY started_at",
        (source, oblast, end_utc, start_utc),
    )
    return [_alert(r) for r in rows]


def get_coverage(conn: sqlite3.Connection, source: str, oblast: str) -> list[tuple[str, str]]:
    """Spans for all oblasts ('') plus those for this oblast."""
    rows = conn.execute(
        "SELECT covered_from, covered_to FROM source_coverage"
        " WHERE source = ? AND oblast IN ('', ?) ORDER BY covered_from",
        (source, oblast),
    )
    return [(r[0], r[1]) for r in rows]


def replace_coverage(
    conn: sqlite3.Connection, source: str, oblast: str, spans: Iterable[tuple[str, str]]
) -> None:
    with conn:
        conn.execute(
            "DELETE FROM source_coverage WHERE source = ? AND oblast = ?", (source, oblast)
        )
        conn.executemany(
            "INSERT INTO source_coverage (source, oblast, covered_from, covered_to)"
            " VALUES (?, ?, ?, ?)",
            ((source, oblast, a, b) for a, b in spans),
        )


def list_coverage(conn: sqlite3.Connection) -> list[tuple[str, str, str, str]]:
    rows = conn.execute(
        "SELECT source, oblast, covered_from, covered_to FROM source_coverage"
        " ORDER BY source, oblast, covered_from"
    )
    return [tuple(r) for r in rows]


def _school(r: sqlite3.Row) -> School:
    return School(r["id"], r["name"], r["oblast"], r["raion"], r["hromada"], r["alert_scope"])


def list_schools(conn: sqlite3.Connection) -> list[School]:
    return [_school(r) for r in conn.execute("SELECT * FROM schools ORDER BY id")]


def update_school(conn: sqlite3.Connection, school: School) -> None:
    with conn:
        conn.execute(
            "UPDATE schools SET name = ?, oblast = ?, raion = ?, hromada = ?, alert_scope = ?"
            " WHERE id = ?",
            (school.name, school.oblast, school.raion, school.hromada, school.alert_scope,
             school.id),
        )  # fmt: skip


def list_raions(conn: sqlite3.Connection, oblast: str) -> list[str]:
    """Raions of an oblast that appear in the alert data (any source), alphabetically."""
    rows = conn.execute(
        "SELECT DISTINCT raion FROM alerts WHERE oblast = ? AND raion != ''", (oblast,)
    )
    return sorted((r[0] for r in rows), key=uk_key)


def get_school(conn: sqlite3.Connection, school_id: int) -> School | None:
    r = conn.execute("SELECT * FROM schools WHERE id = ?", (school_id,)).fetchone()
    return _school(r) if r else None


def replace_school_alerts(
    conn: sqlite3.Connection,
    school_id: int,
    alerts: Iterable[SchoolAlert],
    days: Iterable[AlertDay],
    until: datetime | None = None,
) -> None:
    """Swap the school's whole list in one transaction; it is complete up to `until`."""
    with conn:
        conn.execute(
            "UPDATE schools SET alerts_until = ? WHERE id = ?",
            (utc_text(until) if until else None, school_id),
        )
        conn.execute("DELETE FROM school_alerts WHERE school_id = ?", (school_id,))
        conn.execute("DELETE FROM school_alert_days WHERE school_id = ?", (school_id,))
        conn.executemany(
            "INSERT INTO school_alerts (school_id, started_at, finished_at, alert_level, sources,"
            " end_estimated) VALUES (?, ?, ?, ?, ?, ?)",
            (
                (school_id, utc_text(a.started_at), utc_text(a.finished_at), a.alert_level,
                 "+".join(a.sources), int(a.end_estimated))
                for a in alerts
            ),
        )  # fmt: skip
        conn.executemany(
            "INSERT INTO school_alert_days (school_id, day, source, granularity)"
            " VALUES (?, ?, ?, ?)",
            ((school_id, d.day.isoformat(), d.source, d.granularity) for d in days),
        )


def school_alerts(
    conn: sqlite3.Connection, school_id: int, start_utc: str, end_utc: str
) -> list[sqlite3.Row]:
    """The school's merged alerts overlapping [start, end): what the loss calculation reads."""
    return conn.execute(
        "SELECT started_at, finished_at, alert_level, sources, end_estimated FROM school_alerts"
        " WHERE school_id = ? AND started_at < ? AND finished_at > ? ORDER BY started_at",
        (school_id, end_utc, start_utc),
    ).fetchall()


def alerts_until(conn: sqlite3.Connection, school_id: int) -> str | None:
    """The moment up to which the school's alert list is complete."""
    r = conn.execute("SELECT alerts_until FROM schools WHERE id = ?", (school_id,)).fetchone()
    return r[0] if r else None


def school_alert_days(conn: sqlite3.Connection, school_id: int) -> list[AlertDay]:
    rows = conn.execute(
        "SELECT day, source, granularity FROM school_alert_days WHERE school_id = ? ORDER BY day",
        (school_id,),
    )
    return [AlertDay(date.fromisoformat(r[0]), r[1], r[2]) for r in rows]
