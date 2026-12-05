from datetime import datetime, timezone
import sqlite3

from scripts.backup_database import backup_database


def test_backup_database_uses_online_backup_and_verifies_integrity(tmp_path):
    source = tmp_path / "signals.db"
    source_connection = sqlite3.connect(source)
    source_connection.execute("CREATE TABLE signals (id INTEGER PRIMARY KEY, value TEXT)")
    source_connection.execute("INSERT INTO signals(value) VALUES ('preserve me')")
    source_connection.commit()
    source_connection.close()

    result = backup_database(
        source,
        tmp_path / "backups",
        now=datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc),
    )

    assert result["status"] == "ok"
    assert result["integrity_check"] == "ok"
    backup = sqlite3.connect(result["backup"])
    try:
        assert backup.execute("SELECT value FROM signals").fetchone()[0] == "preserve me"
        assert backup.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        backup.close()


def test_backup_retention_keeps_newest_requested_count(tmp_path):
    source = tmp_path / "signals.db"
    sqlite3.connect(source).close()
    backup_dir = tmp_path / "backups"
    for day in range(1, 4):
        backup_database(
            source,
            backup_dir,
            keep=2,
            now=datetime(2026, 12, day, 12, 0, tzinfo=timezone.utc),
        )

    assert len(list(backup_dir.glob("signals-*.sqlite3"))) == 2


def test_backup_fails_if_source_database_is_missing(tmp_path):
    try:
        backup_database(tmp_path / "missing.db", tmp_path / "backups")
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("missing source database must fail")
