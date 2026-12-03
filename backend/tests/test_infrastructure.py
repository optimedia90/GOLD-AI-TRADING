import json
import sqlite3

from app import infrastructure


def test_json_formatter_emits_structured_record():
    import logging
    record=logging.LogRecord("qa",logging.INFO,__file__,1,"infrastructure ready",(),None)
    payload=json.loads(infrastructure.JsonFormatter().format(record))
    assert payload["level"]=="INFO"
    assert payload["message"]=="infrastructure ready"
    assert "timestamp" in payload


def test_backup_and_restore_verification_are_isolated(monkeypatch,tmp_path):
    live=tmp_path/"live.db"
    conn=sqlite3.connect(live)
    conn.execute("CREATE TABLE sample(id INTEGER PRIMARY KEY, value TEXT)")
    conn.execute("INSERT INTO sample(value) VALUES ('preserve-me')")
    conn.commit()
    conn.close()
    monkeypatch.setattr(infrastructure,"database_paths",lambda:{"sample":live})
    result=infrastructure.backup_all_databases(str(tmp_path/"backups"))
    assert result["status"]=="ok"
    backup=result["databases"][0]["backup"]
    verified=infrastructure.verify_restore_backup(backup)
    assert verified["status"]=="ok"
    assert verified["integrity"]=="ok"
    assert verified["live_database_modified"] is False
    conn=sqlite3.connect(live)
    assert conn.execute("SELECT value FROM sample").fetchone()[0]=="preserve-me"
    conn.close()


def test_restore_verification_rejects_missing_file(tmp_path):
    import pytest
    with pytest.raises(FileNotFoundError):
        infrastructure.verify_restore_backup(str(tmp_path/"missing.db"))


def test_database_path_registry_includes_phase15_shadow():
    paths=infrastructure.database_paths()
    assert set(paths)=={"signal_history","phase15_shadow"}
