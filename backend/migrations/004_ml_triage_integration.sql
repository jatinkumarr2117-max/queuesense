-- QueueSense Migration 004
-- Add ML input fields and preserve complete assessment output.

ALTER TABLE clinical_intakes
ADD COLUMN age_years REAL;

ALTER TABLE clinical_intakes
ADD COLUMN age_months REAL;

ALTER TABLE clinical_intakes
ADD COLUMN sex TEXT;

ALTER TABLE clinical_intakes
ADD COLUMN pregnant TEXT;

ALTER TABLE clinical_intakes
ADD COLUMN arrival_mode TEXT;

ALTER TABLE clinical_intakes
ADD COLUMN triage_status TEXT NOT NULL DEFAULT 'pending'
CHECK (triage_status IN ('pending', 'completed', 'unavailable'));

ALTER TABLE clinical_assessments
ADD COLUMN model_output_json TEXT NOT NULL DEFAULT '{}'
CHECK (json_valid(model_output_json));
