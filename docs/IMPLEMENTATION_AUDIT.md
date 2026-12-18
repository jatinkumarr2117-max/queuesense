# QueueSense architecture audit and implementation plan

Audit target: `feature/premium-ui-polish` at `ff87838177bfac5db44d40450c877fe42cf0d8f0`.
Implementation branch: `feature/queuesense-intelligent-hospital`.

This audit is based on the source files inspected in the target branch. It is an implementation inventory, not a clinical or security certification.

## 1. Existing architecture

| Area | Existing implementation | Gap / required work |
|---|---|---|
| Frontend | React 19, TypeScript, Vite; eight existing page types in `web/frontend/src/App.tsx`; API client in `api.ts`; Light Luxury theme | Extend existing shell and components; do not create a parallel app. Add role-aware workspaces and real API-backed pages incrementally. |
| API | FastAPI routes in `backend/main.py`; OpenAPI docs; health check checks SQLite | Modularise new functionality into service modules; add consistent schemas, authorization and tests. |
| Persistence | SQLite WAL in `backend/db.py`; schema creation and compatibility logic; indexes for queue, clinical status and messages | Add versioned, additive migrations and indexes. Preserve existing databases and historical rows. |
| Authentication | HMAC-signed eight-hour role sessions; shared staff/admin/clinician passwords from environment; patient access-key hash | Demonstration-grade only. Add individual accounts, password hashing, session revocation/rotation and stronger deployment controls before production. |
| Patient registration | Single Government Hospital venue; validation, active-phone duplicate check, transaction using `BEGIN IMMEDIATE`, token and hashed access key | Extend intake demographics/history with explicit consent and data minimisation; test concurrent registrations and uniqueness constraints. |
| Patient tracking | Per-token access key; public queue endpoint returns aggregate counts only; token status/messages/confirm/cancel are protected | Review status response for data minimisation; add privacy tests for every public route. |
| Queue operations | Staff queue, priority ordering, counters, Call Next, finish, cancellation/no-show checks; pending clinical review blocks Call Next | Add department-specific queues, transfer/state transition model, reassessment-driven updates, idempotency and concurrency tests. |
| Clinical intake | Structured complaint, symptoms, duration, history, medication, allergies, age, sex, pregnancy and free-form vitals JSON | Add typed vital validation, missing-field reporting and versioned structured intake schema. |
| Clinical review | Clinician/admin-only worklist, assessment detail, review, audit; AI suggestion does not write queue priority | Preserve human review and override reasons; record original AI output and complete provenance consistently. |
| Clinical AI | `ml/triage_train.py`, `ml/triage_predict.py`, `ml/triage_common.py`; synthetic classifier, red-flag model and hard-coded baseline safety rules; abstention | Improve explainability, input validation, safety test coverage and prediction provenance. Never call synthetic scores clinical performance. |
| OCR | `backend/slip_ocr.py`; in-memory PDF/PNG/JPEG extraction, upload limits, Tesseract for scanned images, editable text warning | Add preprocessing, structured draft extraction, field-level uncertainty/confidence and explicit staff verification. |
| Waiting-time ML | Separate `ml/predict.py` and `ml/ml_api.py`, trained on synthetic simulation data | Integrate behind a clear experimental label; return ranges/uncertainty and operational factors; gracefully abstain if artifact unavailable. |
| Batch intake | No batch API/workflow found in inspected routes/services | Add bounded batch job processing with per-record results and early escalation; avoid blocking one urgent record on the batch. |
| Voice intake | No speech endpoint or speech processing module found | Optional later phase; add only with explicit transcript review, privacy controls and dependency/runtime evaluation. |
| Deterioration/reassessment | Existing background loop handles confirmation/no-show checks only | Add time-stamped observations, configured reassessment reminders, deterministic trend/safety checks and acknowledged escalation audit. |
| Hospital flow intelligence | Existing venue summary and queue counts; no workload forecasting service | Build operational metrics from persisted events and recorded capacity; clearly distinguish observations from estimates. |
| Digital twin/simulation | `/simulate/{venue_id}` creates synthetic registrations only | Replace/add a separate what-if simulator that reads a point-in-time snapshot and does not mutate live patient/queue data. |
| Admin analytics | Venue controls and basic dashboard counts | Add authenticated date/department filters, source labels and metrics computed from actual records. |
| Tests | `backend/test_flow.py`; `ml/test_model.py`; CI backend, ML and frontend jobs | Expand tests for privacy, clinical safety, queue concurrency, migrations, new analytics and simulations. |
| Deployment | README local setup; frontend static mount; environment example; GitHub Actions | Add tested container workflow, production server configuration, backups/restore drill and deployment smoke tests. |

## 2. Verified current workflows and evidence

- Patient registration creates a token and returns a one-time access key; only its hash is stored.
- Patient public queue summary returns aggregate counts and venue information, not names or clinical data.
- Patient token status and messages require the token-specific bearer access key.
- Staff queue and queue actions require staff/admin role sessions.
- Clinical worklist, assessment detail, suggestions, review and audit require clinician/admin role sessions.
- Intake starts as `pending_review` with no assigned triage level.
- Call Next is protected by an immediate SQLite transaction, checks pending reviews and counter capacity, then moves one patient to serving.
- The triage suggestion is generated on clinician request; the clinician's review is what commits the final triage level and department.
- OCR is in-memory and returns extracted text with a warning; it does not automatically populate verified clinical fields.
- The wait-time model is separate from the primary API and uses synthetic training data.
- The current `/simulate/{venue_id}` route inserts demo registrations; it is not an isolated scenario simulator.
- The current frontend navigation has Dashboard, Patient Intake, Patient Queue, Patient Tracking, Clinician Review, Venue Controls, Safety Rules and Model Evaluation.

## 3. Safety, data integrity and deployment findings

1. The triage model and wait-time model are trained on synthetic data. They are experimental and not clinically validated.
2. Staff/admin/clinician logins use shared configured passwords. This is not an adequate production identity system.
3. Login throttling is process-local; multi-worker deployment needs a shared limiter or reverse-proxy protection.
4. OCR requires local Tesseract for image/scanned PDF extraction; text PDF extraction works without it.
5. The background loop previously deleted completed token and message rows after 24 hours while leaving clinical assessment/audit rows. This conflicted with operator-managed retention and risked orphaned clinical records. The implementation branch removes that automatic deletion; retention must remain an explicit, documented operator policy until a linked-record retention design and tests exist.
6. SQLite WAL and immediate transactions are appropriate for the current single-instance demo, not a substitute for a planned multi-instance production database.
7. No production deployment has been performed or verified.

## 4. Phased implementation plan

### Phase 1 — Baseline and data integrity
- Preserve current branch and database; run backend, ML and frontend tests.
- Resolve retention inconsistency and document backup/restore policy.
- Add migration framework/version table and migration tests without destructive schema rebuilds.
- Add endpoint inventory and privacy regression tests.

### Phase 2 — Structured clinical intake and assessment
- Typed vital-sign schema with clinically reviewed configurable bounds; invalid values are rejected or explicitly marked untrusted, never silently corrected.
- Missing-information checklist and assessment provenance.
- Explainable AI result contract: model/rule source, reasons, flags, confidence semantics, abstention, missing data and clinician-review status.
- Preserve the original suggestion and clinician override reason in audit.

### Phase 3 — Batch, OCR and voice intake
- Bounded batch submission with per-patient outcomes, deduplication and immediate processing of urgent records.
- OCR preprocessing and structured *draft* extraction with uncertainty; mandatory staff verification.
- Voice transcript capture only if local deployment and privacy requirements can be met; mandatory editable transcript and staff verification.

### Phase 4 — Reassessment and deterioration watch
- Append-only patient observation history.
- Protocol-configured reassessment due times.
- Deterministic red-flag/trend alerts, acknowledgement/escalation states and audit.
- No synthetic-data deterioration ML model.

### Phase 5 — Department queue and flow intelligence
- Department queue assignment/transfer and explicit state transitions.
- Workload/service-rate metrics based on recorded events and capacity inputs.
- Long-wait and overload alerts with human approval for operational changes.

### Phase 6 — Predictions and hospital digital twin
- Integrate experimental wait-time model with prediction ranges, input factors and explicit synthetic-data notice.
- Congestion forecasts only when enough appropriately sourced history exists; otherwise show descriptive operational metrics.
- Read-only live digital-twin snapshot from actual application data.
- Isolated deterministic what-if simulation; no mutation of live queues or patient records.

### Phase 7 — Role workspaces and frontend
- Extend current React navigation for nurse, clinician, administrator and patient/public experiences.
- Each screen must consume implemented APIs and include loading, empty, error and access-denied states.
- Responsive/accessibility checks and end-to-end workflows.

### Phase 8 — Security, QA and deployment
- Individual accounts/password hashing, session lifecycle, secret management, HTTPS and deployment-specific rate limiting.
- File upload and public-data privacy tests.
- Backend/ML/frontend/integration/migration/concurrency test suites.
- Docker Compose only after local and CI smoke tests pass; backup and restore verification.
- Publish a feature status matrix with evidence and known limitations.

## 5. Acceptance policy

A feature is marked **Completed and tested** only when its backend, frontend integration and automated or documented manual test evidence exist. Otherwise it is marked **Implemented but not fully tested**, **Partially implemented**, or **Not implemented**. No synthetic model score is a claim of clinical effectiveness. Emergency care must never wait for registration, OCR, model inference, queue processing or this software.
