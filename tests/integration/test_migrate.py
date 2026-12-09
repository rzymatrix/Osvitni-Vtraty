"""Migration runner: upgrade applies every migration, downgrade reverts the latest."""

from osvitni.db import connect
from osvitni.migrate import DEFAULT_MIGRATIONS_DIR, applied_versions, discover, downgrade, upgrade


def test_upgrade_then_downgrade_on_fresh_file(tmp_path):
    conn = connect(str(tmp_path / "fresh.sqlite3"))
    try:
        all_versions = [m.version for m in discover(DEFAULT_MIGRATIONS_DIR)]
        assert upgrade(conn, DEFAULT_MIGRATIONS_DIR)
        assert applied_versions(conn) == all_versions
        assert upgrade(conn, DEFAULT_MIGRATIONS_DIR) == []  # idempotent

        reverted = downgrade(conn, DEFAULT_MIGRATIONS_DIR)
        assert reverted is not None and reverted.version == all_versions[-1]
        assert applied_versions(conn) == all_versions[:-1]
    finally:
        conn.close()
