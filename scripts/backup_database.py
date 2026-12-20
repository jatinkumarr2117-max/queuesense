"""Create a consistent SQLite backup while the application may be running.

Usage:
  python scripts/backup_database.py --destination backups/queuesense-backup.db

The SQLite backup API includes WAL contents in a transactionally consistent
snapshot. A temporary file is verified before it is published at the destination.
"""
import argparse
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def main():
    parser = argparse.ArgumentParser(
        description="Create a consistent QueueSense SQLite backup."
    )
    parser.add_argument(
        "--source",
        default=os.getenv("QS_DB", str(ROOT / "backend" / "queue.db")),
    )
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

    source_connection = None
    destination_connection = None
    temporary_path = None

    try:
        fd, temporary_name = tempfile.mkstemp(
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=destination.parent,
        )
        os.close(fd)
        temporary_path = Path(temporary_name)

        source_connection = sqlite3.connect(
            source.as_uri() + "?mode=ro",
            uri=True,
            timeout=30,
        )
        destination_connection = sqlite3.connect(
            temporary_path,
            timeout=30,
        )

        source_connection.backup(destination_connection)
        integrity_row = destination_connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()
        integrity = integrity_row[0] if integrity_row else "no result"
        if integrity != "ok":
            raise RuntimeError(f"Backup integrity check failed: {integrity}")

        destination_connection.close()
        destination_connection = None
        source_connection.close()
        source_connection = None

        # Publish without overwriting a destination created by another process.
        # os.link fails if the destination already exists.
        os.link(temporary_path, destination)
        temporary_path.unlink()
        temporary_path = None

    finally:
        if destination_connection is not None:
            destination_connection.close()
        if source_connection is not None:
            source_connection.close()
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)

    print(f"Backup created: {destination}")
    print("Integrity: ok")
    print(f"Created at: {datetime.now(timezone.utc).isoformat()}")


if __name__ == "__main__":
    main()
