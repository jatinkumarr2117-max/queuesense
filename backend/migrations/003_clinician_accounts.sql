-- QueueSense Migration 003
-- Individual clinician account storage.

CREATE TABLE clinicians (
    id TEXT PRIMARY KEY,

    username TEXT NOT NULL COLLATE NOCASE UNIQUE,

    password_hash TEXT NOT NULL,

    full_name TEXT NOT NULL,

    is_active INTEGER NOT NULL DEFAULT 1
        CHECK (is_active IN (0, 1)),

    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_clinicians_active
ON clinicians(is_active);
