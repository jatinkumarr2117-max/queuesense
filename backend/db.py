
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
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            venue_id TEXT NOT NULL,
            number INTEGER NOT NULL,
            name TEXT,
            phone TEXT,
            priority INTEGER DEFAULT 0,
            travel_min INTEGER DEFAULT 15,
            status TEXT DEFAULT 'waiting',
            joined_at TEXT NOT NULL,
            called_at TEXT,
            finished_at TEXT,
            alerted_leave INTEGER DEFAULT 0,
            asked_still INTEGER DEFAULT 0,
            asked_at TEXT,
            access_key_hash TEXT
        );

        CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token_id INTEGER NOT NULL,
            venue_id TEXT,
            text TEXT NOT NULL,
            kind TEXT,
            created_at TEXT NOT NULL
        );

        
        CREATE TABLE IF NOT EXISTS clinical_assessments(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token_id INTEGER NOT NULL,
            triage_level TEXT NOT NULL
                CHECK (triage_level IN ('1', '2', '3', '4', '5', 'ABSTAIN')),
            department TEXT,
            red_flag_codes TEXT NOT NULL DEFAULT '[]',
            confidence REAL,
            model_version TEXT,
            assessment_status TEXT NOT NULL DEFAULT 'pending_review',
            override_reason TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (token_id)
                REFERENCES tokens(id) ON DELETE RESTRICT
        );

        CREATE INDEX IF NOT EXISTS idx_tokens_queue
        ON tokens(venue_id, status, priority DESC, number);

                CREATE INDEX IF NOT EXISTS idx_clinical_assessments_token
        ON clinical_assessments(token_id, created_at);
        
        CREATE INDEX IF NOT EXISTS idx_messages_token
        ON messages(token_id, id);
        """)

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

        venues = [
            (
                "clinic-raman",
                "Dr. Raman's Clinic",
                "Clinic",
                2,
                5
            ),
            (
                "lab-sharma",
                "Sharma Pathology Lab",
                "Laboratory",
                2,
                4
            ),
            (
                "aadhaar-ward5",
                "Aadhaar Centre, Ward 5",
                "Service Centre",
                3,
                6
            )
        ]

        for venue in venues:
            c.execute("""
                INSERT OR IGNORE INTO venues
                (id, name, kind, counters, avg_service)
                VALUES (?, ?, ?, ?, ?)
            """, venue)
