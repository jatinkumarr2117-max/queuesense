
-- QueueSense Migration 001
-- Clinical review metadata and immutable audit history.

-- 1. Preserve the original model prediction.
ALTER TABLE clinical_assessments
ADD COLUMN original_triage_level TEXT;

-- 2. Record the clinician who reviewed the assessment.
ALTER TABLE clinical_assessments
ADD COLUMN reviewed_by TEXT;

-- 3. Record the review timestamp.
ALTER TABLE clinical_assessments
ADD COLUMN reviewed_at TEXT;

-- 4. Create a separate clinical audit history.
CREATE TABLE clinical_assessment_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    assessment_id INTEGER NOT NULL,

    clinician_id TEXT NOT NULL,

    action TEXT NOT NULL
        CHECK (
            action IN (
                'reviewed',
                'approved',
                'overridden',
                'rejected'
            )
        ),

    previous_triage_level TEXT,

    new_triage_level TEXT,

    reason TEXT,

    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (assessment_id)
        REFERENCES clinical_assessments(id)
        ON DELETE RESTRICT
);

-- 5. Speed up assessment history retrieval.
CREATE INDEX idx_clinical_audit_assessment
ON clinical_assessment_audit(assessment_id, created_at);

-- 6. Speed up clinician activity history.
CREATE INDEX idx_clinical_audit_clinician
ON clinical_assessment_audit(clinician_id, created_at);
