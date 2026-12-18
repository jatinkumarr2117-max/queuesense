
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "queue.db"


def get_connection(immediate=False):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    if immediate:
        conn.execute("BEGIN IMMEDIATE")

    return conn


def init_db():
    with get_connection() as conn:
        c = conn.cursor()

        c.executescript("""
        CREATE TABLE IF NOT EXISTS venues (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            kind TEXT NOT NULL,
            counters INTEGER NOT NULL,
            avg_service REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'open',
            notice TEXT NOT NULL DEFAULT '',
            delay_min REAL NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS tokens (
            id TEXT PRIMARY KEY,
            venue_id TEXT NOT NULL,
            number INTEGER NOT NULL,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            travel_min INTEGER NOT NULL DEFAULT 15,
            status TEXT NOT NULL DEFAULT 'waiting',
            priority INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            access_key_hash TEXT,
            alerted_leave INTEGER DEFAULT 0,
            FOREIGN KEY (venue_id) REFERENCES venues(id)
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token_id TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (token_id) REFERENCES tokens(id)
        );

        CREATE INDEX IF NOT EXISTS idx_tokens_queue
        ON tokens(venue_id, status, priority DESC, number);

        CREATE INDEX IF NOT EXISTS idx_messages_token
        ON messages(token_id, id);
        """)

        # Apply migrations to existing databases.
        columns = {
            row["name"]
            for row in c.execute(
                "PRAGMA table_info(tokens)"
            ).fetchall()
        }

        if "access_key_hash" not in columns:
            c.execute(
                "ALTER TABLE tokens ADD COLUMN access_key_hash TEXT"
            )

        if "alerted_leave" not in columns:
            c.execute(
                "ALTER TABLE tokens ADD COLUMN alerted_leave INTEGER DEFAULT 0"
            )

        # Configure Government Hospital, Hyderabad.
        venues = [
            (
                "govt-hospital-hyderabad",
                "Government Hospital, Hyderabad",
                "Hospital",
                5,
                15
            )
        ]

        for venue in venues:
            c.execute("""
                INSERT OR IGNORE INTO venues
                (id, name, kind, counters, avg_service)
                VALUES (?, ?, ?, ?, ?)
            """, venue)

        conn.commit()


# Compatibility with backend/main.py
connect = get_connection
init = init_db
