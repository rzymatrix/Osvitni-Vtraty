"""SQL for the alerts table."""

import sqlite3
from collections.abc import Iterable

from ..regions.order import uk_key
from .model import Alert, Region


def insert_many(conn: sqlite3.Connection, alerts: Iterable[Alert]) -> int:
    before = conn.total_changes
    conn.executemany(
        "INSERT OR IGNORE INTO alerts (source, source_id, oblast, raion, hromada, level,"
        " started_at, finished_at, alert_level) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
            )
            for a in alerts
        ),
    )
    conn.commit()
    return conn.total_changes - before


def list_regions(conn: sqlite3.Connection) -> list[Region]:
    """Raions per oblast; an oblast with no raion-level alerts (e.g. м. Київ) gets raion ''."""
    rows = conn.execute(
        "SELECT DISTINCT oblast, raion FROM alerts WHERE raion != ''"
        " UNION SELECT DISTINCT oblast, '' FROM alerts"
        " WHERE oblast NOT IN (SELECT oblast FROM alerts WHERE raion != '')"
    )
    regions = [Region(r[0], r[1]) for r in rows]
    return sorted(regions, key=lambda r: (uk_key(r.oblast), uk_key(r.raion)))


def alerts_for_raion(
    conn: sqlite3.Connection, oblast: str, raion: str, start_utc: str, end_utc: str
) -> list[tuple[str, str | None]]:
    """(started_at, finished_at) of alerts covering the raion: whole-oblast or this raion.

    Hromada-only alerts are not attributed to a school (raion granularity, idea-brief §5).
    """
    rows = conn.execute(
        "SELECT started_at, finished_at FROM alerts"
        " WHERE oblast = ? AND (level = 'oblast' OR (level = 'raion' AND raion = ?))"
        " AND started_at < ? AND (finished_at IS NULL OR finished_at > ?)"
        " ORDER BY started_at",
        (oblast, raion, end_utc, start_utc),
    )
    return [(r["started_at"], r["finished_at"]) for r in rows]


def data_range(conn: sqlite3.Connection) -> tuple[str | None, str | None, int]:
    r = conn.execute("SELECT MIN(started_at), MAX(started_at), COUNT(*) FROM alerts").fetchone()
    return r[0], r[1], r[2]
