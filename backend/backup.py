
"""
QueueSense database backup utility.

Create backup:
    python .\\backend\\backup.py

Verify backup:
    python .\\backend\\backup.py --verify path\\to\\backup.db

Use another source:
    python .\\backend\\backup.py --source path\\to\\queue.db
"""

import argparse
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_DATABASE = BACKEND_DIR / "queue.db"
BACKUP_DIR = BACKEND_DIR / "backups"


def verify_database(path: Path) -> None:
    if not path.is_file():
        raise FileNotFoundError(
            f"Database not found: {path}"
        )

    connection = sqlite3.connect(
        str(path),
        timeout=30
    )

    try:
        result = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()

        if not result or result[0] != "ok":
            raise RuntimeError(
                f"Integrity check failed: {result}"
            )

        foreign_key_errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if foreign_key_errors:
            raise RuntimeError(
                f"Foreign key errors: {foreign_key_errors[:10]}"
            )

    finally:
        connection.close()


def create_backup(
    source: Path,
    backup_dir: Path
) -> Path:

    source = source.resolve()
    backup_dir = backup_dir.resolve()

    if not source.is_file():
        raise FileNotFoundError(
            f"Source database not found: {source}"
        )

    backup_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S_%f")

    destination = (
        backup_dir / f"queuesense_{timestamp}.db"
    )

    if source == destination:
        raise ValueError(
            "Source and destination cannot be identical."
        )

    fd, temporary_name = tempfile.mkstemp(
        prefix=".queuesense_backup_",
        suffix=".tmp",
        dir=str(backup_dir)
    )

    os.close(fd)

    temporary_path = Path(temporary_name)

    source_connection = None
    destination_connection = None

    try:
        source_connection = sqlite3.connect(
            str(source),
            timeout=30
        )

        destination_connection = sqlite3.connect(
            str(temporary_path),
            timeout=30
        )

        source_connection.backup(
            destination_connection,
            pages=256,
            sleep=0.05
        )

        destination_connection.commit()

    finally:
        if destination_connection is not None:
            destination_connection.close()

        if source_connection is not None:
            source_connection.close()

    try:
        verify_database(temporary_path)

        # Atomic rename on the same filesystem.
        # Destination names are unique and never intentionally reused.
        if destination.exists():
            raise FileExistsError(
                f"Backup already exists: {destination}"
            )

        os.rename(
            str(temporary_path),
            str(destination)
        )

        return destination

    except Exception:
        if temporary_path.exists():
            temporary_path.unlink()
        raise


def main():
    parser = argparse.ArgumentParser(
        description="QueueSense database backup utility"
    )

    parser.add_argument(
        "--source",
        type=Path,
        default=DEFAULT_DATABASE
    )

    parser.add_argument(
        "--backup-dir",
        type=Path,
        default=BACKUP_DIR
    )

    parser.add_argument(
        "--verify",
        type=Path,
        help="Verify an existing backup"
    )

    args = parser.parse_args()

    try:
        if args.verify:
            verify_database(args.verify.resolve())

            print("PASS: Database integrity check.")
            print("PASS: Foreign-key verification.")
            return 0

        backup = create_backup(
            args.source,
            args.backup_dir
        )

        print("\n===== QUEUESENSE BACKUP SUCCESS =====")
        print(f"Backup file: {backup}")
        print(
            f"Backup size: {backup.stat().st_size:,} bytes"
        )
        print("Integrity: PASS")
        print("Foreign keys: PASS")

        return 0

    except Exception as exc:
        print(f"\nBACKUP FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
