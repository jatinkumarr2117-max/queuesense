
import argparse
import re
import sqlite3
from pathlib import Path

from db import DB_PATH


MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def get_connection():
    conn = sqlite3.connect(
        DB_PATH,
        timeout=30,
        isolation_level=None
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


def ensure_migration_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)


def get_current_version(conn):
    row = conn.execute("""
        SELECT MAX(version) AS version
        FROM schema_migrations
    """).fetchone()

    return row["version"] or 0


def get_applied_migrations(conn):
    return conn.execute("""
        SELECT version, name, applied_at
        FROM schema_migrations
        ORDER BY version
    """).fetchall()


def split_sql_statements(sql):
    """Split SQL while respecting quoted strings and comments."""

    statements = []
    buffer = ""

    in_single = False
    in_double = False
    in_backtick = False
    in_bracket = False
    in_line_comment = False
    in_block_comment = False

    i = 0

    while i < len(sql):
        char = sql[i]
        next_char = sql[i + 1] if i + 1 < len(sql) else ""

        if in_line_comment:
            buffer += char
            if char == "\n":
                in_line_comment = False
            i += 1
            continue

        if in_block_comment:
            buffer += char
            if char == "*" and next_char == "/":
                buffer += next_char
                i += 2
                in_block_comment = False
            else:
                i += 1
            continue

        if not in_single and not in_double and not in_backtick and not in_bracket:
            if char == "-" and next_char == "-":
                buffer += char + next_char
                i += 2
                in_line_comment = True
                continue

            if char == "/" and next_char == "*":
                buffer += char + next_char
                i += 2
                in_block_comment = True
                continue

        if char == "'" and not in_double and not in_backtick and not in_bracket:
            if in_single and next_char == "'":
                buffer += char + next_char
                i += 2
                continue
            in_single = not in_single

        elif char == '"' and not in_single and not in_backtick and not in_bracket:
            in_double = not in_double

        elif char == "`" and not in_single and not in_double and not in_bracket:
            in_backtick = not in_backtick

        elif char == "[" and not in_single and not in_double and not in_backtick:
            in_bracket = True

        elif char == "]" and in_bracket:
            in_bracket = False

        if (
            char == ";"
            and not in_single
            and not in_double
            and not in_backtick
            and not in_bracket
        ):
            statement = buffer.strip()
            if statement:
                statements.append(statement)
            buffer = ""
        else:
            buffer += char

        i += 1

    if buffer.strip():
        statements.append(buffer.strip())

    if (
        in_single or in_double or in_backtick
        or in_bracket or in_block_comment
    ):
        raise ValueError("Unterminated SQL quote or comment in migration.")

    return statements


def get_migration_files():
    """Discover and validate numbered SQL migration files."""

    if not MIGRATIONS_DIR.exists():
        return []

    migrations = []
    seen_versions = set()

    for path in MIGRATIONS_DIR.glob("*.sql"):
        match = re.fullmatch(r"(\d+)_(.+)\.sql", path.name)

        if not match:
            raise ValueError(
                f"Invalid migration filename: {path.name}. "
                "Expected format: 001_migration_name.sql"
            )

        version = int(match.group(1))
        name = match.group(2)

        if version in seen_versions:
            raise ValueError(
                f"Duplicate migration version: {version}"
            )

        seen_versions.add(version)
        migrations.append((version, name, path))

    migrations.sort(key=lambda item: item[0])
    return migrations


def apply_migration(version, name, sql):
    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")
        ensure_migration_table(conn)

        existing = conn.execute(
            "SELECT name FROM schema_migrations WHERE version = ?",
            (version,)
        ).fetchone()

        if existing:
            if existing["name"] != name:
                raise ValueError(
                    f"Migration {version} is already recorded as "
                    f"{existing['name']}, not {name}."
                )

            conn.execute("ROLLBACK")
            print(f"Migration {version} already applied.")
            return

        statements = split_sql_statements(sql)

        for statement in statements:
            conn.execute(statement)

        conn.execute("""
            INSERT INTO schema_migrations (version, name)
            VALUES (?, ?)
        """, (version, name))

        conn.execute("COMMIT")

        print(f"Migration {version} applied successfully: {name}")

    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise

    finally:
        conn.close()


def apply_pending_migrations():
    migrations = get_migration_files()

    conn = get_connection()

    try:
        conn.execute("BEGIN")
        ensure_migration_table(conn)

        applied_rows = get_applied_migrations(conn)
        applied = {
            row["version"]: row["name"]
            for row in applied_rows
        }

        conn.execute("COMMIT")

    finally:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        conn.close()

    pending = []

    for version, name, path in migrations:
        if version in applied:
            if applied[version] != name:
                raise ValueError(
                    f"Migration {version} filename does not match "
                    f"the recorded migration name."
                )
            continue

        if version <= max(applied.keys(), default=0):
            raise ValueError(
                f"Migration history has a gap or an older migration "
                f"is missing: {path.name}"
            )

        pending.append((version, name, path))

    if not pending:
        print("Database is already up to date.")
        return

    for version, name, path in pending:
        sql = path.read_text(encoding="utf-8")
        apply_migration(version, name, sql)


def show_status():
    conn = get_connection()

    try:
        conn.execute("BEGIN")
        ensure_migration_table(conn)

        version = get_current_version(conn)
        migrations = get_applied_migrations(conn)

        conn.execute("COMMIT")

        print("Database:", DB_PATH)
        print("Current schema version:", version)
        print("\nApplied migrations:")

        if not migrations:
            print("No migrations applied yet.")

        for migration in migrations:
            print(
                f"Version: {migration['version']} | "
                f"Name: {migration['name']} | "
                f"Applied: {migration['applied_at']}"
            )

    finally:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="QueueSense database migration manager"
    )

    parser.add_argument(
        "command",
        nargs="?",
        choices=["status", "upgrade"],
        default="status"
    )

    args = parser.parse_args()

    if args.command == "upgrade":
        apply_pending_migrations()
    else:
        show_status()
