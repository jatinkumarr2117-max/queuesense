"""Create a consistent SQLite backup while the application may be running.

Usage:
  python scripts/backup_database.py --destination backups/queuesense-backup.db

The SQLite backup API is used instead of copying the live database file, so
WAL contents are included in a transactionally consistent snapshot.
"""
import argparse
import os
import sqlite3
from dotenv import load_dotenv
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')


def main():
    parser = argparse.ArgumentParser(description="Create a consistent QueueSense SQLite backup.")
    parser.add_argument("--source", default=os.getenv("QS_DB", str(ROOT / "backend" / "queue.db")))
    parser.add_argument("--destination", required=True)
    args = parser.parse_args()

    source = Path(args.source).expanduser().resolve()
    destination = Path(args.destination).expanduser().resolve()
    if not source.is_file():
        parser.error(f"Database does not exist: {source}")
    if source == destination:
        parser.error("Backup destination must differ from the source database.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        parser.error(f"Refusing to overwrite existing backup: {destination}")

    source_connection = sqlite3.connect(source.as_uri() + '?mode=ro', uri=True, timeout=30)
    destination_connection = sqlite3.connect(destination, timeout=30)
    try:
        source_connection.backup(destination_connection)
        result = destination_connection.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            destination.unlink(missing_ok=True)
            raise RuntimeError(f"Backup integrity check failed: {result}")
    finally:
        destination_connection.close()
        source_connection.close()

    print(f"Backup created: {destination}")
    print(f"Integrity: ok")
    print(f"Created at: {datetime.now(timezone.utc).isoformat()}")


if __name__ == "__main__":
    main()
