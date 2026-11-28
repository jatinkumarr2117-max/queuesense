import os
import sqlite3
from contextlib import contextmanager

DB_PATH = os.environ.get(
    'QS_DB',
    os.path.join(os.path.dirname(os.path.abspath(__file__)), 'queue.db'))


@contextmanager
def connect():
    """Open the database, save changes if all went well, always close."""
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row   # lets us read rows like dictionaries
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init():
    with connect() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS venues (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            kind TEXT DEFAULT 'clinic',
            counters INTEGER DEFAULT 1,
            avg_service REAL DEFAULT 8.0,
            status TEXT DEFAULT 'open',
            notice TEXT DEFAULT '',
            delay_min REAL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS tokens (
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
            asked_at TEXT
        );
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token_id INTEGER NOT NULL,
            venue_id TEXT,
            text TEXT NOT NULL,
            kind TEXT,
            created_at TEXT NOT NULL
        );
        ''')


def seed():
    """Add 3 demo venues if the table is empty."""
    with connect() as c:
        n = c.execute('SELECT COUNT(*) FROM venues').fetchone()[0]
        if n == 0:
            c.executemany(
                'INSERT INTO venues (id, name, kind, counters, avg_service) '
                'VALUES (?,?,?,?,?)',
                [('clinic-raman', "Dr. Raman's Clinic", 'clinic', 1, 8.0),
                 ('lab-sharma', 'Sharma Pathology Lab', 'lab', 2, 6.0),
                 ('aadhaar-ward5', 'Aadhaar Centre, Ward 5', 'govt', 3, 10.0)])