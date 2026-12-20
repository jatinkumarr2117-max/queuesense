import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = os.getenv("QS_DB", str(BASE_DIR / "queue.db"))


@contextmanager
def connect(immediate=False):
    conn = sqlite3.connect(
        DB_PATH,
        timeout=30,
        check_same_thread=False
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA journal_mode=WAL")

    try:
        if immediate:
            conn.execute("BEGIN IMMEDIATE")

        yield conn
        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def init():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS venues(
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            kind TEXT DEFAULT 'General',
            counters INTEGER NOT NULL DEFAULT 1,
            avg_service REAL NOT NULL DEFAULT 5,
            status TEXT NOT NULL DEFAULT 'open',
            notice TEXT DEFAULT '',
            delay_min INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS tokens(
            id TEXT PRIMARY KEY,
            venue_id TEXT NOT NULL,
            number INTEGER NOT NULL,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            priority INTEGER DEFAULT 0,
            travel_min INTEGER DEFAULT 15,
            status TEXT NOT NULL DEFAULT 'waiting',
            joined_at TEXT NOT NULL,
            called_at TEXT,
            finished_at TEXT,
            asked_still INTEGER DEFAULT 0,
            asked_at TEXT,
            access_key_hash TEXT
        );

        CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token_id TEXT NOT NULL,
            venue_id TEXT NOT NULL,
            text TEXT NOT NULL,
            kind TEXT DEFAULT 'info',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS clinical_assessments(
            id TEXT PRIMARY KEY,
            token_id TEXT NOT NULL,
            intake_json TEXT NOT NULL,
            assessment_status TEXT NOT NULL DEFAULT 'pending_review',
            triage_level INTEGER,
            department TEXT,
            red_flag_codes TEXT NOT NULL DEFAULT '[]',
            confidence REAL,
            override_reason TEXT,
            reviewer_role TEXT,
            reviewer_note TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_clinical_assessments_status
        ON clinical_assessments(assessment_status, created_at);

        CREATE INDEX IF NOT EXISTS idx_clinical_assessments_token_created
        ON clinical_assessments(token_id, created_at DESC);

        CREATE TABLE IF NOT EXISTS clinical_assessment_audit(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            assessment_id TEXT NOT NULL,
            action TEXT NOT NULL,
            actor_role TEXT NOT NULL,
            details_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_tokens_queue
        ON tokens(venue_id, status, priority DESC, number);

        CREATE INDEX IF NOT EXISTS idx_tokens_venue_joined
        ON tokens(venue_id, joined_at);

        CREATE INDEX IF NOT EXISTS idx_messages_token
        ON messages(token_id, id);

        CREATE TABLE IF NOT EXISTS patient_observations(
            id TEXT PRIMARY KEY,
            token_id TEXT NOT NULL,
            observed_at TEXT NOT NULL,
            actor_role TEXT NOT NULL,
            vital_signs_json TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            staff_concern INTEGER NOT NULL DEFAULT 0,
            concern_note TEXT NOT NULL DEFAULT '',
            acknowledged_at TEXT,
            acknowledged_by TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_patient_observations_token_time
        ON patient_observations(token_id, observed_at DESC);
        """)

        # Add the access-key column to older databases safely.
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

        # Only the Government Hospital is exposed for new registrations.
        # Existing legacy venue rows and their tokens/messages are deliberately
        # retained so historical records remain accessible.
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