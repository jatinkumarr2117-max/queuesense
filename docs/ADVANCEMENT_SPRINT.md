# QueueSense advancement sprint

This document tracks the operational improvements added on the
`feature/queuesense-advancement-sprint` branch. It deliberately separates
implemented software capabilities from items that require external evidence,
clinical governance, or infrastructure work.

## Implemented in this sprint

### Staff bulk registration

- Added `POST /staff/bulk-register/{venue_id}`, restricted to staff/admin sessions
  and rate-limited to three batches per minute per client address.
- Each batch is limited to 50 rows and returns an outcome for each row; a
  duplicate active phone or closed venue rejects only the affected row.
- Successful rows return the patient access key once so authorised staff can
  hand it to the matching patient privately.
- The frontend includes a CSV-style entry panel with per-row outcomes.
- Each successful registration commits independently. The endpoint is not yet
  idempotent: do not blindly retry an entire batch after a timeout, and handle
  the one-time access keys as secrets.

### Clinician-controlled department reassignment

- Added `POST /clinician/assessments/{assessment_id}/transfer`.
- Restricted the action to clinician and administrator sessions.
- Requires a destination department and a documented reason.
- Only reviewed assessments attached to active waiting/serving tokens can be
  transferred.
- Updates the reviewed assessment's department and appends a
  `department_transfer` event to the clinical assessment audit table.
- Added a department reassignment form to the clinician workspace. It does
  not change the clinician-assigned triage level.

### Aggregate historical operations

- Added `GET /operations/history/{venue_id}?days=30`.
- Staff and administrator authentication is required.
- The requested period is limited to 7–90 days.
- Returns daily aggregate registration, completion and cancellation counts,
  observed waiting/service duration averages where timestamps exist, and
  department-level totals.
- The endpoint does not return patient names, phone numbers or token IDs.
- Added a historical flow panel to Capacity Intelligence with daily activity
  bars, period totals and department activity.

### ML inference resilience and response caching

- The optional LightGBM wait-time artifact now loads lazily, so an absent model
  does not prevent importing the separate ML API.
- Model health reports a degraded state when the artifact is unavailable;
  prediction requests return a controlled service-unavailable response.
- Non-finite model outputs are rejected rather than exposed as estimates.
- Sensitive authentication, patient credential and intake responses receive
  no-store cache headers from the main API.

### SQLite backup and verification utilities

- Added `scripts/backup_database.py`, which uses SQLite's online backup API
  to produce a consistent snapshot while the application may be running.
- Added `scripts/verify_database_backup.py`, which opens a backup read-only,
  checks SQLite integrity and verifies core tables.
- Backup creation refuses to overwrite an existing destination.

## Intentionally not implemented as automatic behaviour

- No automatic deterioration scoring, clinical escalation thresholds or
  reassessment intervals were added. Those must come from an approved clinical
  protocol and be validated with qualified clinical stakeholders.
- No real-patient dataset was fabricated or substituted for the existing
  synthetic data. Model retraining and external validation require a lawful,
  appropriately de-identified and governed dataset.
- No autonomous appointment or queue priority changes were introduced.
- No shared-password authentication was re-labelled as production identity
  management. Individual staff accounts, password hashing, account lifecycle,
  session revocation and identity governance remain production blockers.
- No PostgreSQL switch was made. The current application uses SQLite-specific
  SQL and connection handling; a safe PostgreSQL migration requires a planned
  persistence-layer refactor and versioned schema migrations.
- No cloud deployment was performed. The existing Render/Docker configuration
  remains a single-instance demonstration deployment.

## Remaining implementation priorities

1. Introduce individual staff identities, secure password hashing, account
   lifecycle controls and revocable sessions.
2. Create a versioned migration framework and refactor persistence behind a
   database interface before PostgreSQL adoption.
3. Add idempotent bulk registration with one-time patient credential delivery.
4. Add patient notification delivery only after selecting and configuring a
   supported delivery provider and consent workflow.
5. Add protocol-configured reassessment reminders only after a hospital-approved
   protocol defines ownership, timing, acknowledgement and escalation.
6. Add operational historical trend filters/export and staff workload views.
7. Add a deployment environment with managed persistence, backup retention,
   monitoring, HTTPS and documented recovery procedures.
8. Obtain appropriately governed data and independent evaluation before making
   any model performance or clinical effectiveness claims.

## Validation status

The user requested that the full test run be performed after the advancement
work is complete. No test suite is intentionally run as part of this sprint
until that joint validation step. The new code therefore remains unverified
until the agreed test and manual-review session.

QueueSense remains an academic prototype. Use synthetic data only. It is not
a medical device or a clinically validated decision-support system. A
qualified clinician must independently assess patients and determine care.
Emergency care must never be delayed for registration, queue processing,
document extraction or model output.
