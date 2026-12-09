"""`flask import-archive` — load the public archive CSV into the alerts table."""

import io
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import click
import httpx
from flask import Flask, current_app

from ..config import SCHOOL_YEAR_START
from ..db import connect
from ..losses.overlap import KYIV
from . import repo
from .sources.archive import ARCHIVE_URL, parse_rows


@click.command("import-archive", help="Import the air-raid sirens archive CSV (official, uk).")
@click.option(
    "--file",
    "path",
    type=click.Path(exists=True, dir_okay=False),
    default=None,
    help="Local CSV file; downloads the archive when omitted.",
)
@click.option(
    "--since",
    default=SCHOOL_YEAR_START.isoformat(),
    show_default=True,
    help="First school day to keep (YYYY-MM-DD); earlier alerts are skipped.",
)
def import_archive(path: str | None, since: str) -> None:
    if path:
        text = Path(path).read_text(encoding="utf-8")
    else:
        click.echo(f"downloading {ARCHIVE_URL} ...")
        resp = httpx.get(ARCHIVE_URL, timeout=120, follow_redirects=True)
        resp.raise_for_status()
        text = resp.content.decode("utf-8")
    # Keep the day before too, so alerts still active on the first morning are not lost.
    start = datetime.combine(date.fromisoformat(since) - timedelta(days=1), time(0), tzinfo=KYIV)
    cutoff = start.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    alerts = (a for a in parse_rows(io.StringIO(text)) if a.started_at >= cutoff)
    conn = connect(current_app.config["DATABASE_PATH"])
    try:
        added = repo.insert_many(conn, alerts)
        first, last, total = repo.data_range(conn)
    finally:
        conn.close()
    click.echo(f"added {added} alerts; table now has {total} ({first} .. {last})")


def init_app(app: Flask) -> None:
    app.cli.add_command(import_archive)
