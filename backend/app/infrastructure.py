"""Phase 16.2 infrastructure: structured logs and SQLite backup/restore verification."""
from __future__ import annotations
import json, logging, os, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {"timestamp":datetime.now(timezone.utc).isoformat(),"level":record.levelname,
                "logger":record.name,"message":record.getMessage()}
        for key in ("request_id","method","path","status_code","duration_ms","error_type"):
            value=getattr(record,key,None)
            if value is not None: data[key]=value
        if record.exc_info: data["exception"]=self.formatException(record.exc_info)
        return json.dumps(data,separators=(",",":"),default=str)

def configure_logging() -> None:
    handler=logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root=logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(os.getenv("LOG_LEVEL","INFO").upper())

def database_paths() -> dict[str,Path]:
    root=Path(__file__).resolve().parents[1]/"data"
    signal=Path(os.getenv("SIGNAL_DB_PATH","data/signals.db"))
    if not signal.is_absolute(): signal=Path(__file__).resolve().parents[1]/signal
    shadow=Path(os.getenv("PHASE15_DB_PATH","")) if os.getenv("PHASE15_DB_PATH") else root/"phase15_shadow.db"
    if not shadow.is_absolute(): shadow=Path(__file__).resolve().parents[1]/shadow
    return {"signal_history":signal.resolve(),"phase15_shadow":shadow.resolve()}

def backup_all_databases(destination_dir: str|None=None) -> dict[str,Any]:
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder=Path(destination_dir).expanduser().resolve() if destination_dir else Path(__file__).resolve().parents[1]/"data"/"backups"
    folder.mkdir(parents=True,exist_ok=True)
    results=[]
    for name,source_path in database_paths().items():
        if not source_path.is_file():
            results.append({"database":name,"status":"skipped_missing","source":str(source_path)})
            continue
        dest=folder/(name+"_"+stamp+".db")
        source=sqlite3.connect(source_path.resolve().as_uri()+"?mode=ro",uri=True,timeout=15)
        target=sqlite3.connect(dest,timeout=15)
        try:
            source.backup(target)
            check=target.execute("PRAGMA quick_check").fetchone()
            if not check or str(check[0]).lower()!="ok": raise sqlite3.DatabaseError("Backup integrity failed: "+name)
        finally:
            target.close(); source.close()
        results.append({"database":name,"status":"ok","backup":str(dest),"size_bytes":dest.stat().st_size})
    return {"status":"ok" if any(x["status"]=="ok" for x in results) else "no_databases",
            "created_at":datetime.now(timezone.utc).isoformat(),"databases":results}

def verify_restore_backup(backup_file: str) -> dict[str,Any]:
    """Restore-test into a temporary isolated DB; never modifies the live database."""
    source_path=Path(backup_file).expanduser().resolve()
    if not source_path.is_file(): raise FileNotFoundError(str(source_path))
    test_path=source_path.with_name(source_path.stem+".restore-test-"+uuid.uuid4().hex[:8]+".db")
    source=sqlite3.connect(source_path.as_uri()+"?mode=ro",uri=True,timeout=15)
    target=sqlite3.connect(test_path,timeout=15)
    try:
        source.backup(target)
        check=target.execute("PRAGMA integrity_check").fetchone()
        tables=[r[0] for r in target.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        if not check or str(check[0]).lower()!="ok": raise sqlite3.DatabaseError("Restore test integrity check failed.")
        return {"status":"ok","integrity":str(check[0]),"tables":tables,
                "test_copy":str(test_path),"live_database_modified":False}
    finally:
        target.close(); source.close()
        try: test_path.unlink(missing_ok=True)
        except OSError: pass


def error_snapshot() -> dict[str, Any]:
    """Describe configured error-monitoring capability without claiming external alerting."""
    return {
        "status": "ok",
        "monitor": "structured_application_logs",
        "provider": "local",
        "external_alerting_configured": bool(os.getenv("ERROR_WEBHOOK_URL")),
    }
