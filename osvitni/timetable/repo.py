"""SQL for the whole-school timetable."""

import sqlite3
from datetime import time

from .school import ClassLesson, SchoolClass, SchoolTimetable


def replace_timetable(
    conn: sqlite3.Connection, school_id: int, timetable: SchoolTimetable, imported_at: str
) -> None:
    """Swap the school's whole timetable in one transaction."""
    with conn:
        conn.execute("DELETE FROM classes WHERE school_id = ?", (school_id,))  # lessons cascade
        conn.execute(
            "INSERT INTO timetables (school_id, title, imported_at) VALUES (?, ?, ?)"
            " ON CONFLICT (school_id) DO UPDATE SET"
            " title = excluded.title, imported_at = excluded.imported_at",
            (school_id, timetable.title, imported_at),
        )
        for position, c in enumerate(timetable.classes):
            class_id = conn.execute(
                "INSERT INTO classes (school_id, name, grade, position) VALUES (?, ?, ?, ?)",
                (school_id, c.name, c.grade, position),
            ).lastrowid
            conn.executemany(
                "INSERT INTO lessons (class_id, weekday, lesson_no, starts, ends, subject, parity)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    (class_id, x.weekday, x.no, f"{x.start:%H:%M}", f"{x.end:%H:%M}",
                     x.subject, x.parity)
                    for x in c.lessons
                ),
            )  # fmt: skip


def load_timetable(conn: sqlite3.Connection, school_id: int) -> SchoolTimetable | None:
    head = conn.execute("SELECT title FROM timetables WHERE school_id = ?", (school_id,)).fetchone()
    if head is None:
        return None
    lessons: dict[int, list[ClassLesson]] = {}
    for r in conn.execute(
        "SELECT l.* FROM lessons l JOIN classes c ON c.id = l.class_id WHERE c.school_id = ?"
        " ORDER BY l.class_id, l.weekday, l.lesson_no, l.id",
        (school_id,),
    ):
        lessons.setdefault(r["class_id"], []).append(
            ClassLesson(
                r["weekday"],
                r["lesson_no"],
                time.fromisoformat(r["starts"]),
                time.fromisoformat(r["ends"]),
                r["subject"],
                r["parity"],
            )  # fmt: skip
        )
    classes = conn.execute(
        "SELECT id, name, grade FROM classes WHERE school_id = ? ORDER BY position", (school_id,)
    )
    return SchoolTimetable(
        head["title"],
        tuple(SchoolClass(r["name"], r["grade"], tuple(lessons.get(r["id"], []))) for r in classes),
    )
