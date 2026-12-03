from __future__ import annotations
import argparse, json
from app.infrastructure import backup_all_databases, verify_restore_backup
parser=argparse.ArgumentParser(description="Backup or restore-test SQLite databases.")
parser.add_argument("command",choices=["backup","verify-restore"])
parser.add_argument("backup_file",nargs="?")
parser.add_argument("--destination-dir")
args=parser.parse_args()
if args.command=="backup":
    result=backup_all_databases(args.destination_dir)
else:
    if not args.backup_file: parser.error("verify-restore requires a backup file")
    result=verify_restore_backup(args.backup_file)
print(json.dumps(result,indent=2))
