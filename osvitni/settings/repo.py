"""SQL for the calculation settings (one JSON document per school)."""

import json
import sqlite3


def load(conn: sqlite3.Connection, school_id: int) -> dict | None:
    r = conn.execute(
        "SELECT data FROM school_settings WHERE school_id = ?", (school_id,)
    ).fetchone()
    return json.loads(r["data"]) if r else None


def save(conn: sqlite3.Connection, school_id: int, data: dict) -> None:
    with conn:
        conn.execute(
            "INSERT INTO school_settings (school_id, data) VALUES (?, ?)"
            " ON CONFLICT (school_id) DO UPDATE SET data = excluded.data",
            (school_id, json.dumps(data, ensure_ascii=False)),
        )
