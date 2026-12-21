"""Alert data commands.

- `flask import-archive`: load the public archive CSVs (official + volunteer) into the alerts table.
- `flask collect-alerts`: download the last month from alerts.in.ua (schedule it, see README).
- `flask build-school-alerts`: rebuild each school's combined alert list and show its sources.

Each import ends by recomputing coverage and rebuilding the school lists.
"""

import io
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import click
import httpx
from flask import Flask, current_app
from flask.cli import with_appcontext

from ..config import SCHOOL_YEAR_START
from ..db import connect
from ..errors import UpstreamError, ValidationError
from ..regions.names import OBLASTS
from . import repo, service
from .combine import KYIV, day_window
from .model import utc_text
from .sources import alerts_in_ua, archive, volunteer

DATASETS = {
    "official": (archive.ARCHIVE_URL, archive.parse_rows, archive.SOURCE),
    "volunteer": (volunteer.VOLUNTEER_URL, volunteer.parse_rows, volunteer.SOURCE),
}


def _today() -> date:
    return datetime.now(KYIV).date()


def _rebuild(conn) -> None:
    for school_id, days in service.rebuild_all(
        conn, SCHOOL_YEAR_START, _today(), datetime.now(UTC)
    ).items():
        school = repo.get_school(conn, school_id)
        click.echo(f"school {school_id} ({school.name}, {school.oblast}): alert sources by day")
        for line in service.summarize_days(days):
            click.echo(f"  {line}")


def _download(url: str) -> str:
    click.echo(f"downloading {url} ...")
    resp = httpx.get(url, timeout=180, follow_redirects=True)
    resp.raise_for_status()
    return resp.content.decode("utf-8")


@click.command("import-archive", help="Import the air-raid sirens archive CSVs (uk).")
@click.option(
    "--dataset",
    type=click.Choice(["all", *DATASETS]),
    default="all",
    show_default=True,
    help="Which archive file: official (ukrainealarm, raion) or volunteer (eTryvoga, oblast).",
)
@click.option(
    "--file",
    "path",
    type=click.Path(exists=True, dir_okay=False),
    default=None,
    help="Local CSV file instead of downloading (needs --dataset official or volunteer).",
)
@click.option(
    "--since",
    default=SCHOOL_YEAR_START.isoformat(),
    show_default=True,
    help="First school day to keep (YYYY-MM-DD); earlier alerts are skipped.",
)
@with_appcontext
def import_archive(dataset: str, path: str | None, since: str) -> None:
    if path and dataset == "all":
        raise click.UsageError("--file needs --dataset official or --dataset volunteer")
    # Keep the day before too, so alerts still active on the first morning are not lost.
    cutoff = utc_text(day_window(date.fromisoformat(since) - timedelta(days=1))[0])
    conn = connect(current_app.config["DATABASE_PATH"])
    try:
        for name in DATASETS if dataset == "all" else [dataset]:
            url, parse, source = DATASETS[name]
            text = Path(path).read_text(encoding="utf-8") if path else _download(url)
            alerts = (a for a in parse(io.StringIO(text)) if a.started_at >= cutoff)
            changed = repo.insert_many(conn, alerts)
            first, last, total = repo.data_range(conn, source)
            spans = service.refresh_archive_coverage(conn, source)
            click.echo(f"{name}: {changed} new or changed; {total} alerts ({first} .. {last})")
            click.echo(f"  covered: {', '.join(f'{a} .. {b}' for a, b in spans) or 'nothing'}")
        _rebuild(conn)
    finally:
        conn.close()


@click.command("collect-alerts", help="Download the last month of alerts from alerts.in.ua.")
@click.option(
    "--every",
    type=click.IntRange(min=10),
    default=None,
    help="Keep running and collect every N minutes (otherwise collect once and exit).",
)
@with_appcontext
def collect_alerts(every: int | None) -> None:
    setting = current_app.config.get("ALERTS_IN_UA_OBLASTS", "all")
    try:
        alerts_in_ua.require_token()
    except UpstreamError as err:
        click.echo(f"failed: {err.message}", err=True)
        raise SystemExit(1) from None
    while True:
        conn = connect(current_app.config["DATABASE_PATH"])
        failed = 0
        try:
            stamp = datetime.now(UTC)
            click.echo(f"[{stamp:%Y-%m-%d %H:%M} UTC] collecting from alerts.in.ua")
            lines, failed = service.collect_alerts_in_ua(conn, stamp, setting)
            for line in lines:
                click.echo(f"  {line}")
            _rebuild(conn)
        finally:
            conn.close()
        if every is None:
            if failed:
                raise SystemExit(1)
            return
        time.sleep(every * 60)


@click.command("build-school-alerts", help="Rebuild each school's combined alert list.")
@with_appcontext
def build_school_alerts() -> None:
    conn = connect(current_app.config["DATABASE_PATH"])
    try:
        _rebuild(conn)
    finally:
        conn.close()


@click.group("school", help="The school being analysed: which area's alerts count for it.")
def school_cli() -> None:
    pass


def _describe(s) -> str:
    where = " / ".join(x for x in (s.oblast, s.raion, s.hromada) if x)
    return f"school {s.id}: {s.name} · {where} · alert_scope={s.alert_scope}"


@school_cli.command("show", help="Show the schools and their areas.")
@with_appcontext
def school_show() -> None:
    conn = connect(current_app.config["DATABASE_PATH"])
    try:
        for s in repo.list_schools(conn):
            click.echo(_describe(s))
    finally:
        conn.close()


@school_cli.command("regions", help="List oblasts, or the raions of one oblast, to choose from.")
@click.option("--oblast", default=None, help="Show this oblast's raions.")
@with_appcontext
def school_regions(oblast: str | None) -> None:
    if oblast is None:
        for name in OBLASTS:
            click.echo(name)
        return
    conn = connect(current_app.config["DATABASE_PATH"])
    try:
        raions = repo.list_raions(conn, oblast)
    finally:
        conn.close()
    click.echo("\n".join(raions) or "no raions in the data (the whole oblast is one area)")


@school_cli.command("set", help="Move a school to another area and rebuild its alert list.")
@click.option("--id", "school_id", type=int, default=1, show_default=True)
@click.option("--oblast", required=True, help='e.g. "Харківська область" or "м. Київ".')
@click.option("--raion", default="", help='e.g. "Харківський район".')
@click.option("--hromada", default="", help="Only with --raion and --scope raion.")
@click.option(
    "--scope",
    type=click.Choice(["oblast", "raion"]),
    default="oblast",
    show_default=True,
    help="oblast: under alert while any part of the oblast is (same in every source). "
    "raion: only whole-oblast alerts and the school's raion.",
)
@click.option("--name", default=None, help="Rename the school too.")
@with_appcontext
def school_set(school_id, oblast, raion, hromada, scope, name) -> None:
    conn = connect(current_app.config["DATABASE_PATH"])
    try:
        try:
            school = service.set_school_region(conn, school_id, oblast, raion, hromada, scope, name)
        except ValidationError as err:
            raise click.ClickException(err.message) from None
        click.echo(_describe(school))
        days = service.rebuild_school_alerts(
            conn, school, SCHOOL_YEAR_START, _today(), datetime.now(UTC)
        )
        for line in service.summarize_days(days):
            click.echo(f"  {line}")
    finally:
        conn.close()


def init_app(app: Flask) -> None:
    app.cli.add_command(import_archive)
    app.cli.add_command(collect_alerts)
    app.cli.add_command(build_school_alerts)
    app.cli.add_command(school_cli)
