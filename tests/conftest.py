"""Shared fixtures: an app on a temporary, migrated SQLite file + its test client."""

import pytest

from osvitni import create_app
from osvitni.db import connect
from osvitni.migrate import DEFAULT_MIGRATIONS_DIR, upgrade


@pytest.fixture(scope="session")
def database_path(tmp_path_factory) -> str:
    path = str(tmp_path_factory.mktemp("db") / "test.sqlite3")
    conn = connect(path)
    try:
        upgrade(conn, DEFAULT_MIGRATIONS_DIR)
    finally:
        conn.close()
    return path


@pytest.fixture
def app(database_path):
    app = create_app({"TESTING": True, "DATABASE_PATH": database_path, "SECRET_KEY": "test"})
    yield app


@pytest.fixture
def client(app):
    return app.test_client()
