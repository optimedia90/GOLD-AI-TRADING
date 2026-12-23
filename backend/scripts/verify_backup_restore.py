"""Restore backups into a new directory only; never write to source files."""
import argparse
import hashlib
import sqlite3
from pathlib import Path
import tempfile


def fingerprint(conn):
    digest = hashlib.sha256()
    for line in conn.iterdump():
        digest.update(line.encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def verify(source):
    source = Path(source).resolve(strict=True)
    files = sorted(source.glob("*.db"))
    if not files:
        raise ValueError("No backup databases found")
    destination = Path(tempfile.mkdtemp(prefix="gold-ai-restore-"))
    for db in files:
        with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as src:
            with sqlite3.connect(destination / db.name) as dst:
                src.backup(dst)
                for conn in (src, dst):
                    if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                        raise RuntimeError(f"Integrity failure: {db.name}")
                if fingerprint(src) != fingerprint(dst):
                    raise RuntimeError(f"Logical content mismatch: {db.name}")
                print(db.name, "RESTORE VERIFIED")
    print("Isolated restored files:", destination)
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("backup_directory")
    verify(parser.parse_args().backup_directory)
