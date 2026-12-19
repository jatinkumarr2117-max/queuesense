# QueueSense AI — System Architecture

## 1. Scope

QueueSense is a single-instance academic prototype for OPD queue coordination and structured intake. The main runtime is a React frontend served during development by Vite and backed by a FastAPI application. SQLite stores operational records. Experimental ML modules provide advisory or operational estimates only.

## 2. Component view

```text
Browser
  React 19 + TypeScript + Vite
       |
       | HTTP / JSON (Axios)
       v
FastAPI application (backend/main.py)
  |-- role authentication and patient access-key checks
  |-- patient registration, tokens and queue operations
- authenticated staff bulk registration with per-row outcomes
  |-- structured intake, OCR and clinician review
  |-- reassessment and audit events
  |-- manual observation records and acknowledgement
  |-- capacity summaries and read-only scenarios
  |
  +---- SQLite (backend/db.py; QS_DB override)
  |
  +---- H1 inference (ml/triage_predict.py)
  |       |-- trained synthetic model (ml/triage_model.joblib)
  |       +-- transparent baseline rules (web/baseline/)
  |
  +---- optional LightGBM wait estimate (ml/predict.py)
          +-- synthetic simulation model (ml/model.joblib)

Separate optional process:
  ml/ml_api.py — wait-time prediction API
```

The main FastAPI app can serve `web/frontend/dist` when the frontend has been built. In development, Vite serves the frontend and proxies API requests to the local backend.

## 3. Main request and data flows

### Patient registration and tracking

1. The frontend submits registration details to the API.
2. The backend creates a token and generates a one-time patient access key.
3. Only a hash of the access key is stored.
4. The patient uses the key as a bearer credential for token-specific status and message access.

### Clinical intake and queue release

1. Intake data is stored as a pending clinical assessment.
2. Pending review is surfaced to the authorised clinician worklist.
3. Call Next is paused while pending reviews exist.
4. An authorised clinician records the reviewed priority, department, flags and notes.
5. The queue orders eligible waiting tokens using clinician-reviewed priority and the configured tie-breakers.
6. A later reassessment of an active patient requires a reason and records an audit event.

The ML suggestion does not write the clinical decision or directly update queue order.

### OCR and speech input

OCR and browser speech recognition are input aids. Their output is editable and must be checked by staff against the original source. They do not create an autonomous clinical assessment.

### Observation Watch

Staff manually enter timestamped observations and may record a concern. An authorised clinician acknowledges the concern. The application does not autonomously interpret observations or predict deterioration.

### Capacity Intelligence

The backend aggregates queue and service workload for operational summaries. Scenario calculations are read-only and do not create tokens or modify live venue settings.

## 4. Persistence

SQLite is configured by `QS_DB`; without an override, the path is `backend/queue.db`. The database initialisation in `backend/db.py` creates and indexes the operational tables. Docker Compose sets `QS_DB=/data/queue.db` and mounts the named volume `queuesense_data` at `/data`.

Core record groups include venues, tokens, messages, clinical assessments, clinical assessment audit events, and patient observations. SQLite WAL mode and a busy timeout are enabled. This design is for a single application instance; it is not a horizontally scaled or managed multi-user hospital database architecture.

## 5. Security boundaries

- Staff, administrator and clinician sessions are HMAC-signed and expire after eight hours.
- Role passwords and the signing secret are read from environment variables.
- Patient access keys are stored as SHA-256 hashes and compared using constant-time comparison.
- Uploaded documents are processed in memory; OCR output must be verified.
- The current shared-password authentication, process-local throttling and SQLite deployment are demonstration-grade controls, not production security.

Never commit `.env`, database files, or real patient data. Use `.env.example` as a placeholder template.

## 6. Runtime and build

- Python runtime: 3.11.
- Frontend runtime/build: Node.js 22 and npm.
- Backend: install `backend/requirements.txt`, then run Uvicorn with `PYTHONPATH=backend`.
- Frontend: run `npm ci` and `npm run dev` from `web/frontend`.
- Docker: the root Dockerfile builds the frontend, installs backend/triage dependencies, trains the ML artifacts in the image, and starts Uvicorn.

See the root README for exact commands and `docs/IMPLEMENTATION_AUDIT.md` for implemented boundaries and remaining gaps.

## 7. Advancement workflows

### Department reassignment

The protected clinician transfer endpoint updates the department on a reviewed assessment for an active waiting/serving token. It requires a reason, preserves the clinician-assigned triage level, and inserts a `department_transfer` event in the existing clinical audit table. The action is operational reassignment only; it does not independently change clinical priority.

### Historical operations

The staff/admin historical endpoint aggregates token activity by UTC calendar day and latest recorded department. It returns counts and timestamp-derived average durations only; patient names, phone numbers and token identifiers are excluded. Results are descriptive historical aggregates, not validated forecasts or clinical performance measures.

### Backup handling

The SQLite backup utility uses the online backup API to include committed WAL state in a consistent snapshot. The companion verifier opens the snapshot read-only and checks SQLite integrity plus required tables. Restore drills, off-site retention and disaster-recovery procedures remain deployment responsibilities.
