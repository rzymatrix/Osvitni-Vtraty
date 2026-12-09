"""`flask import-archive` — load the public archive CSV into the alerts table."""

import io
from pathlib import Path

import click
import httpx
from flask import Flask, current_app

from ..db import connect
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
    default="2025-09-01",
    show_default=True,
    help="Skip alerts that started before this date (YYYY-MM-DD).",
)
def import_archive(path: str | None, since: str) -> None:
    if path:
        text = Path(path).read_text(encoding="utf-8")
    else:
        click.echo(f"downloading {ARCHIVE_URL} ...")
        resp = httpx.get(ARCHIVE_URL, timeout=120, follow_redirects=True)
        resp.raise_for_status()
        text = resp.content.decode("utf-8")
    alerts = (a for a in parse_rows(io.StringIO(text)) if a.started_at >= since)
    conn = connect(current_app.config["DATABASE_PATH"])
    try:
        added = repo.insert_many(conn, alerts)
        first, last, total = repo.data_range(conn)
    finally:
        conn.close()
    click.echo(f"added {added} alerts; table now has {total} ({first} .. {last})")


def init_app(app: Flask) -> None:
    app.cli.add_command(import_archive)
