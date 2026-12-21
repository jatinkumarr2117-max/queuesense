# QueueSense release implementation audit

Audit target: the current presentation-release branch, including the integrated patient, clinical, queue, capacity, observation and deployment workflows.

This is a source-code and CI inventory, not a clinical, privacy or security certification. A feature is called tested only where automated checks or a documented manual check exist.

## 1. Current implementation status

| Area | Current implementation | Remaining gap |
|---|---|---|
| Frontend | React 19, TypeScript and Vite; core queue/clinical/operations workspaces plus floating and full-page role-aware QueueSense Assistant | No separate fully featured nurse/admin/patient application shells; manual browser walkthrough and broader accessibility review remain. |
| API | FastAPI routes, OpenAPI docs, health endpoint, role-protected operations, patient-token access and a read-only role-aware assistant endpoint | Broader browser end-to-end, concurrency and deployment smoke tests remain. |
| Persistence | SQLite WAL, transactional queue operations, compatibility logic, clinical assessment/audit tables and time-stamped patient observation table | Add versioned migrations and a managed PostgreSQL deployment path before multi-instance production. |
| Authentication | HMAC-signed role sessions for staff/admin/clinician using environment-configured shared passwords; patient access keys are stored as hashes | Demo-only. Add individual accounts, securely hashed passwords, session revocation, stronger rate limiting and identity governance. |
| Patient registration | Government Hospital, Hyderabad demo venue, token generation, duplicate protection and hashed access key; staff/admin can submit up to 50 records with per-row outcomes and one-time credential return | Bulk endpoint is not idempotent and requires careful private credential handoff; add consent and further data-minimisation review before any real patient information is considered. |
| Patient tracking | Token-specific access, queue position, messages, confirm/cancel actions and periodic refresh | Add more complete patient notifications and tested multi-device workflows. |
| Queue operations | Staff queue, clinician-confirmed priority ordering, department-filtered Call Next, counter limits, finish, cancellation/no-show handling, pending-review gate and clinician reassessment that updates active queue order | Add idempotency and more concurrency testing. |
| Department queues | Staff can filter the queue by clinician-assigned department and call the next patient in that department; clinicians/admins can now transfer an active reviewed patient with a mandatory reason and audit event | Validate the transfer workflow in the joint functional test session; department staffing/capacity constraints are not modelled. |
| Clinical intake | Structured complaint, symptoms, duration, history, medication, allergies, demographics and validated vital-sign fields; missing-field reporting | A complete bulk patient registration/intake job is not implemented. |
| Voice intake | Supported browsers can transcribe reported symptoms into an editable field; staff must verify the transcript | Browser support and microphone permission vary; no server-side speech service or language-selection workflow. |
| OCR | In-memory PDF/PNG/JPEG slip extraction, editable text, structured candidates and explicit verification warning | Add image preprocessing and richer field-level confidence/verification. Tesseract is required for scanned images/PDFs. |
| Clinical review | Clinician/admin worklist, detail view, synthetic suggestion, clinician-assigned priority/department/red flags, reason-required reassessment for active patients and audit trail | Expand clinical governance and workflow validation with qualified hospital staff. |
| Clinical AI | Synthetic H1 triage pipeline with red-flag model, safety-rule overrides, reason codes, confidence semantics and abstention; CI trains and tests the model | Synthetic only; not clinically validated. Never use as an autonomous triage or diagnosis system. |
| Batch assessment | Clinician batch priority overview for up to 50 assessment IDs; separates clinician-reviewed items from pending items and does not make clinical decisions | This is not bulk patient registration or automated batch triage. Pending items still require individual clinician review. |
| Observation watch | Time-stamped vital observations; staff can raise a reasoned manual concern; clinician/admin acknowledgement is recorded | Manual staff observation only. No automated deterioration detection, trend scoring, protocol timer or autonomous escalation. |
| Capacity intelligence | Aggregate workload, service-time samples, department workload, operational wait ranges and congestion indicators | Estimates are operational planning aids, not patient-specific or clinically validated forecasts. |
| Digital-twin scenario lab | Live aggregate flow schematic plus read-only what-if calculator for counters, service time, arrivals, surge and breaks; does not mutate the live queue | Schematic/scenario tool, not a 3D floorplan or validated live digital twin. |
| Waiting-time ML | LightGBM experiment trained on synthetic simulated queues; Capacity Intelligence optionally displays its estimate when model/dependencies are available | Synthetic only; not a validated real-world ETA. It does not affect queue order or clinical priority. |
| Admin analytics | Venue controls, aggregate dashboard, capacity workspace and a 7–90 day aggregate historical operations endpoint with a responsive history panel | Historical filters are currently period-based; export, richer trend comparisons and staff workload analytics remain. |
| Deployment | Multi-stage Dockerfile, Docker Compose with persistent SQLite volume, Render Blueprint, CI container build, plus SQLite online-backup and read-only verification scripts | No cloud deployment has been performed or smoke-tested. Current container is a single-instance demo using SQLite; backup restore/recovery has not yet been exercised. |
| CI/testing | Backend flow and assistant role/privacy tests, frontend TypeScript/Vite build, high-severity npm audit, synthetic triage training/tests and Docker image build | Add browser end-to-end, concurrency, migration, backup/restore and deployment smoke tests. |

## 2. Verified workflow boundaries

- Patient registration creates a token and returns a one-time access key; only the key hash is stored.
- Public queue information is aggregate; token status and messages require the patient-specific access key.
- QueueSense Assistant applies the same access boundaries: public aggregate queue only, patient-token-scoped status, authenticated staff/admin queue summaries, and aggregate-only clinician workload; assistant responses are read-only and non-cacheable.
- Assistant responses are deterministic and intent-based in this release; no generative LLM or external AI-provider integration is enabled.
- Staff queue actions require a staff/admin role session.
- Clinical assessment worklist, suggestions, review and audit require clinician/admin authorization.
- A clinical intake starts as pending_review and is not assigned a clinical priority automatically.
- Call Next is blocked while pending clinical reviews exist.
- Initial clinician review commits the priority and department; a clinician can later reassess an active waiting/serving patient with a mandatory reason, an audit event and an updated queue order.
- Department filters affect which waiting patient is called; the department is sourced from clinician review.
- OCR and voice transcription produce editable drafts; staff must verify information against the original source.
- Observation Watch stores staff-entered measurements and concerns. It does not interpret measurements or predict deterioration.
- Batch assessment overview sorts only clinician-confirmed priority and keeps pending items separate.
- Capacity simulation is isolated and does not change live queue records.
- Capacity Intelligence can optionally display the synthetic LightGBM wait estimate; unavailable dependencies/artifacts result in an unavailable value, not a failure of the core API.
- The Docker image builds the frontend and trains the synthetic H1 model artifact during image construction.

## 3. Safety and deployment constraints

1. All clinical training and demonstration data are synthetic. Model scores are not evidence of clinical effectiveness.
2. The synthetic triage assistant may suggest or abstain; a qualified clinician must independently assess and record the final decision.
3. The observation watch is a manual documentation/escalation feature, not an automated deterioration monitor.
4. Voice transcripts and OCR output may be wrong. Verify names, medicines, numbers and measurements against the source.
5. Do not enter real patient information or use this prototype for clinical decisions.
6. Emergency care must never wait for registration, OCR, voice transcription, model inference, queue processing or QueueSense.
7. The current shared-password role authentication is not production identity management.
8. The Docker/Render configuration is a single-instance demonstration deployment. Do not scale it horizontally with SQLite.
9. A real hospital deployment requires privacy/security review, clinical governance, individual staff identities, managed database and backups, monitoring, retention policy, disaster-recovery tests and validation by qualified hospital staff.

## 4. Remaining release work

### Presentation/demo readiness
- Complete a full manual browser walkthrough using synthetic records.
- Verify staff, clinician and administrator credentials from the private environment configuration.
- Verify OCR on the actual demo machine; use typed intake as fallback.
- Verify browser speech recognition support; use typed symptoms as fallback.
- Confirm Docker startup and persistent-volume behaviour on the target host.
- Prepare a recorded fallback demo and architecture/workflow slides.

### Product gaps
- Bulk patient intake with per-record outcomes.
- Protocol-configured reassessment reminders and longitudinal deterioration trend workflow.
- Explicit department transfer/reassignment.
- Dedicated nurse, doctor and administrator workspaces.
- Keep the experimental wait estimate clearly labelled and improve uncertainty calibration only with appropriately sourced operational data.
- Historical congestion analysis based on appropriately sourced data.
- More complete patient communication and notifications.

### Production blockers
- Individual staff accounts and secure credential lifecycle.
- Versioned database migrations and managed PostgreSQL.
- Distributed rate limiting, secrets management, HTTPS, privacy/retention controls.
- End-to-end, concurrency, migration and backup/restore tests.
- A real deployment and deployment smoke test.
- Clinical, legal, privacy and security validation before any real-world use.

## 5. Acceptance policy

Mark a feature Completed and tested only when backend behaviour, frontend integration and automated or documented manual evidence exist. Otherwise mark it Partially implemented, Implemented but not fully tested, or Not implemented. Synthetic model performance must never be presented as clinical validation.


## 6. Advancement sprint update (2026-12-19)

The advancement branch adds clinician-controlled department reassignment with a required reason and audit event, aggregate daily operational history (7–90 day window) with a Capacity Intelligence visualization, and SQLite online-backup plus read-only backup verification scripts. See [ADVANCEMENT_SPRINT.md](ADVANCEMENT_SPRINT.md) for details and explicit remaining blockers.

The new endpoints and UI have not yet been validated. The full test and manual-review session is intentionally deferred until the implementation sprint is complete.


## 7. QueueSense Assistant integration update (2026-12-21)

- Added a floating hospital-help launcher and a dedicated assistant workspace.
- Added role-aware backend responses for public, patient, staff, administrator and clinician sessions.
- Patient requests are checked against the supplied patient token access key; staff/admin requests require a valid role session; clinician output is aggregate-only.
- Assistant queue lookups are restricted to currently configured venues, and assistant responses receive no-store cache headers.
- Added automated API tests for public aggregate privacy, patient-token isolation, staff/admin role sessions, clinician aggregate responses, venue restrictions and cache controls. CI now runs these assistant tests alongside the existing backend flow suite.
- The assistant remains deterministic and read-only. It is not a generative LLM, and it does not make clinical decisions or mutate queue state.
- Remaining release evidence: the new CI run must pass, followed by a manual browser walkthrough of all five roles. Production blockers in Section 3 remain unchanged.
