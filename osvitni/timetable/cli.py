"""`flask import-timetable FILE`: load the whole school's timetable from its Excel export."""

from datetime import UTC, datetime
from pathlib import Path

import click
from flask import Flask, current_app
from flask.cli import with_appcontext

from ..alerts.model import utc_text
from ..alerts.repo import get_school
from ..db import connect
from . import repo
from .parse import TimetableError
from .school import parse_school_table
from .xlsx import read_rows


@click.command("import-timetable", help="Load the whole school's timetable (.xlsx, all classes).")
@click.argument("path", type=click.Path(exists=True, dir_okay=False))
@click.option("--school", "school_id", type=int, default=1, show_default=True)
@with_appcontext
def import_timetable(path: str, school_id: int) -> None:
    try:
        timetable = parse_school_table(read_rows(Path(path).read_bytes()))
    except TimetableError as err:
        raise click.ClickException(str(err)) from None
    conn = connect(current_app.config["DATABASE_PATH"])
    try:
        if get_school(conn, school_id) is None:
            raise click.ClickException(f"Школи з id {school_id} немає")
        repo.replace_timetable(conn, school_id, timetable, utc_text(datetime.now(UTC)))
    finally:
        conn.close()
    subjects = {x.subject for c in timetable.classes for x in c.lessons}
    slots = sum(len({(x.weekday, x.no) for x in c.lessons}) for c in timetable.classes)
    click.echo(f"{timetable.title}")
    click.echo(
        f"{len(timetable.classes)} classes, {slots} lessons a week, {len(subjects)} subjects"
    )


def init_app(app: Flask) -> None:
    app.cli.add_command(import_timetable)
