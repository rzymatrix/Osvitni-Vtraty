"""Plain-SQL migration runner: `flask db upgrade` / `flask db downgrade`.

Migrations live in migrations/NNNN_snake_name.up.sql + .down.sql; applied versions are tracked in
table schema_migrations. Each migration runs in its own transaction.
"""

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import click
from flask import Flask, current_app

from .db import connect

DEFAULT_MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
_NAME = re.compile(r"^(\d{4})_([a-z0-9_]+)\.up\.sql$")


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    up: Path
    down: Path


def discover(migrations_dir: Path) -> list[Migration]:
    found = []
    for up in sorted(migrations_dir.glob("*.up.sql")):
        m = _NAME.match(up.name)
        if not m:
            raise click.ClickException(f"Bad migration file name: {up.name}")
        down = up.with_name(up.name.replace(".up.sql", ".down.sql"))
        if not down.exists():
            raise click.ClickException(f"Missing down migration for {up.name}")
        found.append(Migration(int(m.group(1)), m.group(2), up, down))
    versions = [mig.version for mig in found]
    if len(versions) != len(set(versions)):
        raise click.ClickException("Duplicate migration version numbers")
    return found


def _ensure_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " version INTEGER PRIMARY KEY,"
        " name TEXT NOT NULL,"
        " applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')))"
    )
    conn.commit()


def applied_versions(conn: sqlite3.Connection) -> list[int]:
    _ensure_table(conn)
    return [r[0] for r in conn.execute("SELECT version FROM schema_migrations ORDER BY version")]


def _run_in_transaction(conn: sqlite3.Connection, sql: str, bookkeeping: str) -> None:
    try:
        conn.executescript(f"BEGIN;\n{sql}\n;\n{bookkeeping};\nCOMMIT;")
    except sqlite3.Error:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


def upgrade(conn: sqlite3.Connection, migrations_dir: Path) -> list[Migration]:
    done = set(applied_versions(conn))
    applied = []
    for mig in discover(migrations_dir):
        if mig.version in done:
            continue
        _run_in_transaction(
            conn,
            mig.up.read_text(encoding="utf-8"),
            f"INSERT INTO schema_migrations (version, name) VALUES ({mig.version}, '{mig.name}')",
        )
        applied.append(mig)
    return applied


def downgrade(conn: sqlite3.Connection, migrations_dir: Path) -> Migration | None:
    done = applied_versions(conn)
    if not done:
        return None
    latest = done[-1]
    by_version = {mig.version: mig for mig in discover(migrations_dir)}
    if latest not in by_version:
        raise click.ClickException(f"No migration files for applied version {latest:04d}")
    mig = by_version[latest]
    _run_in_transaction(
        conn,
        mig.down.read_text(encoding="utf-8"),
        f"DELETE FROM schema_migrations WHERE version = {mig.version}",
    )
    return mig


def _migrations_dir() -> Path:
    return Path(current_app.config.get("MIGRATIONS_DIR", DEFAULT_MIGRATIONS_DIR))


@click.group("db", help="Database migrations.")
def db_cli() -> None:
    pass


@db_cli.command("upgrade", help="Apply all pending migrations.")
def upgrade_cmd() -> None:
    conn = connect(current_app.config["DATABASE_PATH"])
    try:
        applied = upgrade(conn, _migrations_dir())
    finally:
        conn.close()
    for mig in applied:
        click.echo(f"applied {mig.version:04d}_{mig.name}")
    if not applied:
        click.echo("database is up to date")


@db_cli.command("downgrade", help="Revert the latest applied migration.")
def downgrade_cmd() -> None:
    conn = connect(current_app.config["DATABASE_PATH"])
    try:
        mig = downgrade(conn, _migrations_dir())
    finally:
        conn.close()
    click.echo(f"reverted {mig.version:04d}_{mig.name}" if mig else "nothing to revert")


def init_app(app: Flask) -> None:
    app.cli.add_command(db_cli)
