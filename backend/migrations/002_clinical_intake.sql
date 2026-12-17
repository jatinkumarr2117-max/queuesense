
-- QueueSense Migration 002
-- Patient clinical intake storage.

CREATE TABLE clinical_intakes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    token_id INTEGER NOT NULL UNIQUE,

    chief_complaint TEXT NOT NULL,

    symptoms TEXT NOT NULL DEFAULT '',

    symptom_duration TEXT,

    medical_history TEXT,

    current_medications TEXT,

    allergies TEXT,

    vital_signs TEXT NOT NULL DEFAULT '{}'
        CHECK (json_valid(vital_signs)),

    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (token_id)
        REFERENCES tokens(id)
        ON DELETE RESTRICT
);

CREATE INDEX idx_clinical_intakes_created
ON clinical_intakes(created_at);
