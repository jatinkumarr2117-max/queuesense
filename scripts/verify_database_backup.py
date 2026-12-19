"""Verify a QueueSense SQLite backup without modifying it.

Usage:
  python scripts/verify_database_backup.py backups/queuesense-backup.db
"""
import argparse
import sqlite3
from pathlib import Path


REQUIRED_TABLES = {
    "venues",
    "tokens",
    "messages",
    "clinical_assessments",
    "clinical_assessment_audit",
    "patient_observations",
}


def main():
    parser = argparse.ArgumentParser(description="Verify a QueueSense SQLite backup.")
    parser.add_argument("backup", help="Path to the backup database.")
    args = parser.parse_args()
    path = Path(args.backup).expanduser().resolve()
    if not path.is_file():
        parser.error(f"Backup does not exist: {path}")

    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        missing = sorted(REQUIRED_TABLES - tables)
        if integrity != "ok" or missing:
            raise SystemExit(
                f"Backup verification failed. integrity={integrity}; missing_tables={missing}"
            )
        print("Backup verification passed.")
        print(f"Tables present: {len(tables)}")
        print(f"Tokens recorded: {connection.execute('SELECT COUNT(*) FROM tokens').fetchone()[0]}")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
