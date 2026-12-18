# QueueSense

QueueSense is a prototype for managing outpatient queues and recording structured patient intake. It combines queue operations, patient-facing token tracking, clinician review, and an auditable assessment workflow.

> **Clinical safety:** This hackathon prototype is not a medical device and must not be used to diagnose patients or independently determine emergency priority. Use synthetic demonstration data only. Qualified clinical staff must assess patients and follow the hospital's emergency escalation protocol. Do not delay emergency care for registration, OCR, model output, or queue processing.

## Current workflow

1. **Venue selection** — Government Hospital, Hyderabad is the active registration venue. Legacy venue records are retained in SQLite for historical references but are not offered for new registrations.
2. **Patient registration** — create a token and a one-time access key. The backend stores only a hash of the access key.
3. **Patient tracking** — the patient can view queue position, estimated wait, messages, confirm presence, or cancel their token.
4. **Clinical intake** — structured complaint, symptoms, history, medication, allergies, age, and optional observations are stored against the token. Supported browsers can transcribe spoken symptoms into an editable field; staff must verify the transcript.
5. **Clinician review and reassessment** — an authenticated clinician reviews the intake and records the priority level, department, red flags, and notes. A later reassessment of an active patient can update the clinician-confirmed priority/department with a mandatory reason and audit event.
6. **Queue prioritisation** — clinician-reviewed levels 1–5 influence the waiting order (level 1 first), followed by the existing priority flag and token number. Pending/unreviewed intakes are surfaced at the top of the staff queue, are not assigned a clinical level, and temporarily pause Call Next until a clinician reviews them.
7. **Observation watch** — staff can append time-stamped observations and raise a reasoned manual concern for clinician acknowledgement. QueueSense does not autonomously interpret measurements or predict deterioration.
8. **Service completion** — staff call the next patient and mark service complete. Assessment changes are recorded in an audit trail.

## Architecture

- **Frontend:** React, TypeScript, Vite (web/frontend)
- **API:** FastAPI (backend)
- **Persistence:** SQLite with WAL mode (backend/queue.db by default)
- **Authentication:** signed role sessions for staff/admin/clinician and per-token customer access keys
- **Clinical-assist ML:** the H1 triage suggestion pipeline is trained on synthetic data and is available to clinicians for review when its model artifact exists. It can abstain and never commits queue priority.
- **Wait-time ML:** the LightGBM queue model is available in Capacity Intelligence as an optional experimental estimate; it is trained on synthetic simulations and is not a validated hospital ETA or clinical-priority input.

## Run locally (Windows PowerShell)

Open two terminals from the repository root.

### 1. Configure environment

Copy .env.example to .env and replace every placeholder with private values. Keep .env out of Git.

### 2. Backend

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
$env:PYTHONPATH="$PWD\backend"
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

API health: http://127.0.0.1:8000/health
API documentation: http://127.0.0.1:8000/docs

For scanned slip images/PDFs, install the Tesseract OCR executable on Windows and add its install directory to PATH before starting the backend. For Hindi slips, install the Hindi traineddata pack and set QS_TESSERACT_LANG=eng+hin in .env. Text-based PDFs do not require Tesseract.

### 3. Frontend

```powershell
cd web\frontend
npm ci
npm run dev
```

Open the Vite URL printed in the terminal (normally http://127.0.0.1:5173).

### 4. Production frontend build

```powershell
cd web\frontend
npm ci
npm run build
```

The backend serves web/frontend/dist when that build directory exists.

## Container demo deployment

The repository includes a multi-stage Docker build. It builds the React frontend, installs the FastAPI backend and synthetic triage dependencies, trains the synthetic H1 clinician-assist model into the image, and serves the built frontend from FastAPI.

### Run with Docker Compose

1. Copy .env.example to .env.
2. Replace every placeholder with private values. Use a unique random QS_AUTH_SECRET of at least 32 characters and different passwords for staff, admin and clinician roles.
3. Run from the repository root:

```powershell
docker compose up --build -d
docker compose logs -f app
```

Open http://localhost:8000. The API health check is http://localhost:8000/health and API documentation is http://localhost:8000/docs.

The named Docker volume queuesense_data stores the SQLite database at /data/queue.db across container restarts. Do not delete this volume if you need to preserve demo records. The container includes English Tesseract OCR; install additional language packs separately if required.

### Deploy from the repository

A render.yaml Blueprint is included for a single-instance demonstration deployment with a persistent disk. Connect the GitHub repository in Render and deploy the Blueprint. Set the staff, admin and clinician passwords when prompted. The auth secret is generated by the Blueprint.

This configuration is for a controlled hackathon demonstration only. It uses a single SQLite-backed instance. Do not scale it horizontally or use real patient information. A real hospital deployment requires a managed database, individual staff identities, security/privacy review, clinical governance, verified backups and restore procedures, monitoring, and validation by qualified hospital staff.

## Test

From the repository root:

```powershell
$env:PYTHONPATH="$PWD\backend"
pip install -r backend\requirements-dev.txt
pytest backend\test_flow.py -q
pip install -r ml\requirements.txt
$env:PYTHONPATH="$PWD\ml"
python -m ml.train
python -m ml.triage_train
pytest ml\test_model.py ml\test_triage_model.py -q
cd web\frontend
npm ci
npm run build
```

GitHub Actions runs backend API/workflow tests, ML wait-time and synthetic triage tests, the npm security audit, and the frontend TypeScript/Vite production build on pushes and pull requests.

## Synthetic clinician-assist triage model

The H1 triage assistant is a machine-learning suggestion pipeline trained only on the synthetic hackathon dataset. It combines text and structured intake features with the repository's hard-coded escalation rules. It can abstain when the input is insufficient or model confidence is low. Its suggestions are shown only to authenticated clinicians and do not change queue priority until a clinician records the review.

Train the model from the repository root:

```powershell
pip install -r ml\requirements.txt
python -m ml.triage_train
```

This generates ml/triage_model.joblib. The clinician review screen uses that artifact when present. The model is not clinically validated and must never be used for real patient care.

## Optional ML wait-time API

The repository includes a LightGBM wait-time model under ml/. Capacity Intelligence can display its optional experimental estimate when the model and dependencies are available. It is trained on synthetic queue simulations and is not a clinical triage model or a validated hospital ETA. The estimate never changes queue order or clinical priority.

Run it in a separate terminal:

```powershell
cd ml
pip install -r requirements.txt
python -m uvicorn ml_api:app --host 127.0.0.1 --port 8001 --reload
```

Open http://127.0.0.1:8001/docs to test the prediction endpoint. The API expects hour, weekday, queue length, counter count, priority share, and recent service time.

## Required environment variables

See .env.example. Staff, admin, and clinician passwords must be configured before those roles can sign in. QS_AUTH_SECRET must be a random value with at least 32 characters.

## Operational resilience added for the hackathon build

- Frontend polling is scheduled after each request completes, preventing overlapping refreshes; background polling pauses while the browser tab is hidden and refreshes when it becomes visible again.
- API errors distinguish unreachable servers, timeouts, expired sessions, permission failures, and server-side failures so operators know when to refresh or sign in again.
- The API health endpoint verifies a live SQLite query and returns a service-unavailable response when the database cannot be reached.
- Login attempt tracking is synchronized within the process and prunes stale entries to avoid unbounded growth during long demos.
- Baseline browser security headers are applied to API and served frontend responses.
- CI runs read-only checks; it does not push lockfile changes back into a pull request branch.

## Important limitations

- The optional synthetic triage assistant can provide a suggestion when its model artifact is present. It never assigns priority, diagnoses, or changes the queue by itself; a qualified clinician must independently assess and record the final review.
- The LightGBM wait-time model was trained on synthetic simulation data. Its output must not be represented as a validated real-world hospital estimate.
- Patient slip extraction accepts PDF, PNG and JPEG files in memory (5 MB / 5-page limit); compatible mobile browsers can open the rear camera directly from the slip input. Text-based PDFs work directly; scanned PDFs and images require the Tesseract OCR executable. OCR output is an editable draft and must be checked against the original. Uploaded files are not persisted.
- Staff, admin, and clinician authentication currently uses configured shared passwords and signed eight-hour role sessions. This is suitable only for a controlled demonstration. Production requires individual accounts, securely hashed credentials, identity-provider integration, role governance, HTTPS, distributed/edge rate limiting, managed backups, monitoring, retention controls, and privacy/security review.
- Login throttling in this prototype is process-local. It protects a single demo process but is not a substitute for a shared rate-limit store or reverse-proxy controls in a multi-worker deployment.
- The API readiness endpoint checks that SQLite can execute a query. It does not replace monitoring, backup verification, or disaster-recovery testing.
- Validate queue rules and clinical workflows with hospital staff before any real-world deployment.

## Phase 4 — Operational capacity intelligence

The Capacity Intelligence workspace adds staff/admin-protected operational analytics:

- Aggregate waiting and serving workload, configured counter count, and estimated counter utilisation.
- Department workload summaries and operational wait ranges. The estimate uses recent completed service durations only when at least three usable samples exist; otherwise it falls back to the venue's configured average service time. Fewer than ten samples are labelled low confidence.
- Simple congestion indicators for all counters busy, high waiting workload per counter, and a recorded venue delay.
- A digital-twin scenario calculator for horizon, counter count, service duration, arrival rate, demand surge and break time. It is a read-only fluid-queue calculation and never creates tokens or updates live venue settings.

The backend test suite covers the protected capacity API and verifies that scenario requests leave live queue counts unchanged. The wait estimate is an operational planning range, not an appointment promise. It does not incorporate clinical priority, acuity, patient-level predictions, or department-specific staffing allocation. The scenario lab assumes evenly distributed arrivals and constant service time; it is illustrative rather than a validated forecast. Staff must use hospital procedures and judgement when making staffing or operational decisions. No automated capacity output changes clinical triage or queue priority.
- Validate queue rules and clinical workflows with hospital staff before any real-world deployment.
