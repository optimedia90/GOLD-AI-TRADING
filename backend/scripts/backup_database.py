"""Create verified SQLite backups for the local signal-history database."""
from __future__ import annotations

import argparse
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def default_database_path() -> Path:
    configured = Path(os.getenv("SIGNAL_DB_PATH", "data/signals.db")).expanduser()
    if configured.is_absolute():
        return configured
    return Path(__file__).resolve().parents[1] / configured


def default_backup_directory() -> Path:
    configured = os.getenv("SIGNAL_DB_BACKUP_DIR", "").strip()
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".gold-ai-trading" / "backups"


def backup_database(
    source_path: Path,
    backup_directory: Path,
    keep: int = 30,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Use SQLite's online backup API, verify integrity, then atomically publish."""
    source = Path(source_path).expanduser().resolve()
    destination_dir = Path(backup_directory).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Signal database does not exist: {source}")
    if keep < 1:
        raise ValueError("keep must be at least 1")

    destination_dir.mkdir(parents=True, exist_ok=True)
    timestamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    filename = "signals-" + timestamp.strftime("%Y%m%dT%H%M%SZ") + ".sqlite3"
    destination = destination_dir / filename
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    if temporary.exists():
        temporary.unlink()

    source_connection = sqlite3.connect(str(source), timeout=30)
    destination_connection = sqlite3.connect(str(temporary), timeout=30)
    try:
        source_connection.backup(destination_connection)
        integrity = destination_connection.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise sqlite3.DatabaseError(f"Backup integrity check failed: {integrity}")
        destination_connection.commit()
    finally:
        destination_connection.close()
        source_connection.close()

    temporary.replace(destination)
    # Backup names contain an ISO-like UTC timestamp, so lexical ordering is
    # deterministic and does not depend on filesystem mtime resolution. This
    # also avoids deleting the just-created backup when several files share
    # the same coarse timestamp (common on Windows filesystems).
    backups = sorted(
        destination_dir.glob("signals-*.sqlite3"),
        key=lambda item: item.name,
        reverse=True,
    )
    for old_backup in backups[keep:]:
        old_backup.unlink()

    return {
        "status": "ok",
        "source": str(source),
        "backup": str(destination),
        "size_bytes": destination.stat().st_size,
        "integrity_check": "ok",
        "retained_backups": min(len(backups), keep),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=default_database_path())
    parser.add_argument("--backup-dir", type=Path, default=default_backup_directory())
    parser.add_argument("--keep", type=int, default=30)
    args = parser.parse_args()
    result = backup_database(args.database, args.backup_dir, keep=args.keep)
    print(f"Backup verified: {result['backup']}")
    print(f"Size: {result['size_bytes']} bytes · integrity: {result['integrity_check']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
