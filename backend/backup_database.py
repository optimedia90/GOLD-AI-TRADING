"""Operator utility for consistent signal-history SQLite backups.

Run from the backend directory:
  python backup_database.py backup
  python backup_database.py backup --destination data/manual-backup.db
  python backup_database.py restore data/backups/signals_YYYYMMDDTHHMMSSZ.db

Stop the FastAPI backend before restore so Windows file handles are released.
"""
from __future__ import annotations

import argparse
import json

from app.signal_history import backup_database, restore_database


def main() -> int:
    parser = argparse.ArgumentParser(description="Back up or restore the local signal-history database.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    backup_parser = subparsers.add_parser("backup", help="Create a consistent SQLite backup.")
    backup_parser.add_argument("--destination", help="Optional destination .db path.")
    restore_parser = subparsers.add_parser("restore", help="Restore a validated backup atomically.")
    restore_parser.add_argument("source", help="Path to a previously created backup .db file.")
    args = parser.parse_args()

    result = backup_database(args.destination) if args.command == "backup" else restore_database(args.source)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
