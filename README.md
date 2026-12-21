# QueueSense AI

**QueueSense AI** is a prototype outpatient-department (OPD) queue coordination and clinical-intake platform. It combines digital patient tokens, queue tracking, structured intake, clinician-reviewed triage workflows, timestamped observations, operational capacity insights, and experimental machine-learning assistance.

> [!CAUTION]
> **Clinical safety notice:** QueueSense is an academic/hackathon prototype, not a medical device or a clinically validated decision-support system. It must not be used to diagnose patients, autonomously triage real patients, determine emergency priority, or replace qualified clinical judgement. The machine-learning models use synthetic data. Use synthetic demonstration records only. A qualified clinician must independently assess each patient and record the final clinical review. Never delay emergency care for registration, OCR, model output, or queue processing.

---

## Table of contents

- [Project objectives](#project-objectives)
- [Implemented functionality](#implemented-functionality)
- [System architecture](#system-architecture)
- [Technology stack](#technology-stack)
- [Repository layout](#repository-layout)
- [Requirements](#requirements)
- [Local installation](#local-installation)
- [Environment configuration](#environment-configuration)
- [Running the application](#running-the-application)
- [Machine-learning components](#machine-learning-components)
- [Optional wait-time prediction API](#optional-wait-time-prediction-api)
- [Docker deployment](#docker-deployment)
- [API documentation and health check](#api-documentation-and-health-check)
- [Testing and continuous integration](#testing-and-continuous-integration)
- [Database and generated files](#database-and-generated-files)
- [Security, privacy, and limitations](#security-privacy-and-limitations)
- [Deployment notes](#deployment-notes)
- [Evaluation submission](#evaluation-submission)

## Project objectives

- Digitise OPD patient registration and token generation.
- Give patients a way to check their token and queue status.
- Help staff coordinate waiting queues and service completion.
- Capture structured clinical intake for clinician review.
- Keep clinician decisions, reassessments, and operational actions auditable.
- Provide visibility into workload, capacity, and illustrative queue scenarios.
- Explore machine-learning assistance without allowing a model to make clinical decisions.

## Implemented functionality

### Patient registration and tracking

- Patient registration creates a queue token and a one-time access key.
- Staff and administrators can submit up to 50 patient registrations in a batch. Each row reports success or validation/conflict failure; successful patient access keys are returned once for private handoff. Batch registration is rate-limited and is not yet idempotent, so do not blindly retry a timed-out batch.
- The backend stores a hash of the access key rather than the raw key.
- Patients can view their token status, queue position, estimated wait, and messages.
- Patients can confirm their presence or cancel their token.
- The active registration venue is **Government Hospital, Hyderabad**. Legacy venue records are retained for historical references and are not offered for new registrations.

### Staff and queue operations

- Role-protected staff and administrator access.
- Staff queue view and call-next workflow.
- Department-filtered call-next operation.
- Mark a token's service as complete.
- Update venue status, notice, and delay.
- Pending or unreviewed clinical intakes are surfaced for review and temporarily pause Call Next.

### Structured clinical intake and clinician review

- Structured capture of chief complaint, symptoms, symptom duration, medical history, medications, allergies, age, sex, pregnancy status, arrival mode, and optional vital signs.
- Browser-supported speech transcription can help enter symptoms; staff must verify the editable transcript.
- PDF, PNG, and JPEG slip extraction is supported within configured file limits. OCR output is a draft and must be checked against the original document.
- Authenticated clinicians record the reviewed priority level, department, red flags, and notes.
- A clinician can reassess an active patient. Reassessment requires a reason and creates an audit event.
- A clinician or administrator can explicitly reassign an active, reviewed patient to another department. A reason is mandatory and the reassignment is recorded in the clinical audit trail.
- The ML suggestion is advisory only. It does not write a clinical decision or change queue priority.

### Observation Watch

- Staff can append timestamped observations and notes.
- Staff can record a manual concern for clinician acknowledgement.
- QueueSense does **not** autonomously interpret vital signs or predict patient deterioration.

### Queue prioritisation

- Clinician-reviewed priority levels 1–5 influence waiting order, with level 1 first.
- Existing priority flags and token number are used as subsequent ordering factors.
- An unreviewed intake is not assigned a clinical priority by the system; it is surfaced for clinician review.

### Capacity Intelligence

- Aggregate waiting and serving workload, configured counter count, and estimated counter utilisation.
- Department workload summaries and operational wait ranges.
- Recent completed service durations are used when enough samples are available; otherwise the configured venue average is used.
- Low sample counts are labelled as low confidence.
- Congestion indicators highlight conditions such as all counters being busy, high waiting workload per counter, or a recorded venue delay.
- A read-only scenario calculator explores changes in time horizon, counters, service duration, arrival rate, demand surge, and break time.
- A protected historical operations endpoint and Capacity Intelligence panel summarise daily registrations, completions, cancellations and department activity over a configurable 7–90 day window. The response contains aggregates only, not patient identifiers.
- Scenario calculations do not create tokens or modify live venue settings.

### Experimental machine learning

- Synthetic-data H1 triage suggestion pipeline with abstention behaviour.
- Optional LightGBM wait-time prediction component trained on synthetic queue simulations.
- Wait-time predictions are operational experiments only. They do not determine clinical priority or change queue order.

### QueueSense Assistant

- Floating hospital-help launcher and a dedicated Assistant workspace.
- Role-aware support for public visitors, patients, staff, administrators and clinicians.
- Public responses contain aggregate queue information; patient responses require the patient's own token access key; staff/admin responses use existing role sessions; clinician responses expose aggregate review workload only.
- Responses are grounded in current QueueSense records and identify their information source.
- The assistant is read-only: it does not call the next patient, cancel tokens, change queue priority, edit clinical assessments or perform other workflow mutations.
- It does not diagnose, recommend treatment, autonomously triage or assign emergency priority. Urgent medical concerns must be taken directly to hospital staff.
- Optional OpenAI Responses API language layer (`OPENAI_API_KEY`, `QS_AI_MODEL`) for natural-language explanations and short conversation context. If no key is configured or the provider is unavailable, the deterministic assistant remains available.\n- The LLM receives only role-scoped aggregate queue data or the authenticated patient's own token status; it has no database connection, tools, or workflow-mutation capability. Conversation history is kept in the browser and sent as a bounded context window; QueueSense does not persist chat transcripts. Provider requests set `store=false`; review the provider's current data-handling terms before enabling this with real data.\n- Medical advice and urgent-symptom prompts are intercepted before the LLM. The assistant does not diagnose, recommend treatment, autonomously triage or assign emergency priority. Urgent medical concerns must be taken directly to hospital staff or emergency services.\n- Queue changes and clinical decisions remain explicit, permission-checked actions in the existing QueueSense workflows.

## System architecture

```text
                  ┌──────────────────────────────┐
                  │   React + TypeScript + Vite  │
                  │          Frontend            │
                  └──────────────┬───────────────┘
                                 │ HTTP / JSON
                                 ▼
                  ┌──────────────────────────────┐
                  │       FastAPI Backend        │
                  │ Auth · Tokens · Queue        │
                  │ Intake · Review · Audit      │
                  │ Observations · Capacity      │
                  └──────────────┬───────────────┘
                                 │
                                 ▼
                  ┌──────────────────────────────┐
                  │          SQLite              │
                  │ Queue · Intake · Audit       │
                  │ Observations · Messages      │
                  └──────────────────────────────┘

        Synthetic ML training / inference components
        - H1 clinician-assist triage suggestion model
        - Optional LightGBM wait-time prediction API
```

The main FastAPI application can serve the production-built frontend from `web/frontend/dist` when that directory exists. The optional wait-time prediction API is a separate process.

## Technology stack

| Layer | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite |
| API | Python, FastAPI, Uvicorn |
| Database | SQLite with WAL mode |
| Validation | Pydantic |\n| Assistant LLM | OpenAI Python SDK / Responses API (optional, backend-only) |
| Document extraction | PyMuPDF, Pillow, pytesseract, Tesseract OCR |
| Triage ML | scikit-learn, NumPy, pandas, joblib |
| Wait-time ML | LightGBM, scikit-learn, NumPy, pandas |
| Frontend HTTP client | Axios |
| Containerisation | Docker, Docker Compose |
| CI | GitHub Actions, pytest, npm audit, TypeScript/Vite build |

## Repository layout

```text
queuesense/
├── .github/workflows/       # CI and model-training workflows
├── backend/                 # FastAPI app, SQLite persistence, auth, services and API tests
├── docs/                    # Implementation audit, presentation runbook and technical notes
├── ml/                      # Synthetic model training, inference and tests
├── scripts/                 # Windows full-check script
├── tests/                   # Focused H1 baseline-rule regression tests
├── web/
│   ├── baseline/             # Transparent baseline triage rules
│   ├── data/                 # Synthetic H1 data and supporting reference files
│   └── frontend/             # React + TypeScript + Vite application
├── .env.example
├── Dockerfile
├── compose.yaml
├── README.md
└── SUBMISSION_GUIDE.md
```

Further technical notes:

- [System architecture](docs/ARCHITECTURE.md)
- [ML methodology and reproducibility](docs/ML_METHODOLOGY.md)
- [Implementation audit and known gaps](docs/IMPLEMENTATION_AUDIT.md)
- [Presentation runbook](docs/PRESENTATION_RUNBOOK.md)
- [Advancement sprint and remaining production blockers](docs/ADVANCEMENT_SPRINT.md)
- [Source-code ZIP instructions](SUBMISSION_GUIDE.md)

## Requirements

For local development:

- Windows 10/11, macOS, or Linux.
- Python 3.11.
- Node.js 22 and npm.
- Git.
- Optional: Docker Desktop with Docker Compose.
- Optional for scanned-document OCR: Tesseract OCR and the required language data files.

## Local installation

Clone the repository and enter its directory:

```powershell
git clone https://github.com/jatinkumarr2117-max/queuesense.git
cd queuesense
```

### 1. Create and activate the Python environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation for the current terminal session, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 2. Install backend dependencies

```powershell
python -m pip install --upgrade pip
pip install -r backend\requirements.txt
```

### 3. Configure environment variables

Copy the example file:

```powershell
Copy-Item .env.example .env
```

Open `.env` and replace every placeholder with private values. Do not commit this file.

### 4. Start the backend

From the repository root:

```powershell
$env:PYTHONPATH = "$PWD\backend"
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

The API will be available at:

- Application/API: http://127.0.0.1:8000
- Health check: http://127.0.0.1:8000/health
- Interactive API documentation: http://127.0.0.1:8000/docs

### 5. Install and start the frontend

Open a second terminal at the repository root:

```powershell
cd web\frontend
npm ci
npm run dev
```

Open the local URL printed by Vite (normally http://127.0.0.1:5173).

The Vite development server is configured for local backend proxying. For a deployed frontend, configure the frontend API base URL to point to the deployed backend and allow the frontend origin through the backend CORS setting.

## Environment configuration

The root `.env.example` documents the supported settings.

| Variable | Required | Description |
|---|---:|---|
| `QS_AUTH_SECRET` | Yes for authenticated sessions | Private signing secret; use a random value of at least 32 characters. |
| `QS_STAFF_PASSWORD` | Yes for staff login | Shared staff demonstration password. |
| `QS_ADMIN_PASSWORD` | Yes for admin login | Shared administrator demonstration password. |
| `QS_CLINICIAN_PASSWORD` | Yes for clinician login | Shared clinician demonstration password. |
| `QS_CORS_ORIGINS` | Deployment-specific | Comma-separated list of permitted browser origins. |\n| `OPENAI_API_KEY` | Optional | Backend-only OpenAI API key for the LLM language layer. Leave empty to use deterministic responses. Never expose this key to the frontend. |\n| `QS_AI_MODEL` | No | OpenAI model name; defaults to `gpt-4.1-mini`. |
| `QS_DB` | No | SQLite database path. Defaults to `backend/queue.db`. |
| `QS_TESSERACT_LANG` | No | Tesseract language selection; defaults to `eng`. For example, `eng+hin` requires the Hindi traineddata pack. |

Use different strong passwords for each role. Never put secrets in frontend environment variables or commit them to source control.

## Running the application

For the standard local workflow, keep the backend and frontend terminals running:

1. Start FastAPI from the repository root with `PYTHONPATH=backend`.
2. Start Vite from `web/frontend`.
3. Open the Vite local URL in a browser.
4. Use synthetic demonstration data and the configured role passwords.

To build the frontend for serving through FastAPI:

```powershell
cd web\frontend
npm ci
npm run build
```

The generated `web/frontend/dist` directory is ignored by Git. When it exists, the backend can serve the built frontend.

## Machine-learning components

### H1 clinician-assist triage suggestion model

The H1 pipeline is trained using the repository's synthetic dataset and combines text and structured intake features with hard-coded escalation rules. It can abstain when information is insufficient or confidence is low. Its output is shown to authenticated clinicians for consideration; it does not independently assign priority, diagnose, or modify the queue.

Train it from the repository root:

```powershell
pip install -r ml\requirements-triage.txt
python -m ml.triage_train
```

The generated model artifact is `ml/triage_model.joblib` and is intentionally excluded from Git. The separate `ml/train_h1_temporal.py` script is an additional chronological-holdout experiment; the standard Docker and CI workflows currently use `ml.triage_train`. See [ML methodology](docs/ML_METHODOLOGY.md) for the distinction.

### Optional wait-time model

The separate LightGBM component is trained on synthetic queue simulations. It is an experimental operational estimate, not a validated hospital ETA, appointment promise, or clinical-priority signal.

Train the model from the repository root:

```powershell
pip install -r ml\requirements.txt
python -m ml.train
```

The wait-time model artifact `ml/model.joblib` and chart `ml/results.png` are currently tracked in the repository. Running the training script regenerates them; inspect any resulting changes before committing.

## Optional wait-time prediction API

The optional prediction API runs separately from the main FastAPI backend.

From the repository root:

```powershell
pip install -r ml\requirements.txt
$env:PYTHONPATH = "$PWD\ml"
python -m uvicorn ml_api:app --app-dir ml --host 127.0.0.1 --port 8001 --reload
```

Interactive API documentation, when the service is running:

http://127.0.0.1:8001/docs

This service is optional. The main QueueSense application does not require it for the core registration, queue, intake, and clinician-review workflow.

## Docker deployment

The root Dockerfile builds the frontend, installs the backend and triage dependencies, trains the synthetic ML artifacts into the image, and starts the FastAPI application. The container uses `/data/queue.db` for SQLite storage.

### Run with Docker Compose

1. Create the environment file:

```powershell
Copy-Item .env.example .env
```

2. Replace all example secrets and passwords in `.env`.
3. Start the application from the repository root:

```powershell
docker compose up --build -d
```

4. Follow the logs:

```powershell
docker compose logs -f app
```

5. Open:

- Application: http://localhost:8000
- Health: http://localhost:8000/health
- API documentation: http://localhost:8000/docs

### Database persistence in Docker

Compose mounts the named volume `queuesense_data` at `/data`. The database is stored at `/data/queue.db` inside the container and survives ordinary container restarts and image rebuilds as long as the volume is retained.

**Do not run `docker compose down -v` if you need to preserve the database.** The `-v` option removes the named volume.

### SQLite backup and verification

The repository includes a consistent online backup utility and a read-only verifier. From the repository root:

```powershell
python scripts\backup_database.py --destination backups\queuesense-backup.db
python scripts\verify_database_backup.py backups\queuesense-backup.db
```

The backup utility refuses to overwrite an existing file. Store backups outside the public web root, restrict filesystem access, define a retention policy, and protect backup files as sensitive data. These utilities do not replace an off-site backup strategy or a tested disaster-recovery process.

### Advancement API endpoints

| Endpoint | Access | Purpose |
|---|---|---|
| `POST /staff/bulk-register/{venue_id}` | Staff/admin | Submit up to 50 patient registrations with per-row outcomes and one-time access-key delivery. |
| `POST /clinician/assessments/{assessment_id}/transfer` | Clinician/admin | Reassign an active reviewed patient to a new department with a mandatory reason and audit event. |
| `GET /operations/history/{venue_id}?days=30` | Staff/admin | Return aggregate daily and department-level operational history for 7–90 days. |

Bulk registration returns bearer access keys to the authenticated staff session. Keep the response private. Successful rows commit independently and the endpoint is not idempotent yet; do not blindly retry a timed-out batch.

## API documentation and health check

When the backend is running:

- `GET /health` checks whether SQLite can execute a query.
- `/docs` provides FastAPI's interactive Swagger UI.
- `/redoc` provides the alternative ReDoc API documentation.

The health endpoint reports the service and database connection status. It is not a substitute for backups, monitoring, or disaster-recovery testing.

## Testing and continuous integration

### Backend tests

From the repository root:

```powershell
pip install -r backend\requirements-dev.txt
$env:PYTHONPATH = "$PWD\backend"
pytest backend\test_flow.py -q
```

### ML tests

From the repository root:

```powershell
pip install -r ml\requirements.txt
$env:PYTHONPATH = "$PWD\ml"
python -m ml.train
python -m ml.triage_train
pytest ml\test_model.py ml\test_triage_model.py -q
pytest tests\test_h1_fever_thresholds.py -q
```

### Frontend checks

```powershell
cd web\frontend
npm ci
npm audit --audit-level=high
npm run build
```

### GitHub Actions

The workflow at `.github/workflows/ci.yml` runs on pushes and pull requests. It includes:

- Backend workflow tests.
- Frontend dependency installation, npm security audit, and production build.
- Wait-time and triage model training and tests.
- H1 baseline-rule threshold regression tests.
- Docker image build.

A successful local test run does not automatically deploy the application.

## Database and generated files

- Local development defaults to `backend/queue.db`.
- Docker Compose uses the persistent named volume `queuesense_data` and stores the database at `/data/queue.db`.
- SQLite database files and their WAL/SHM sidecars are excluded from Git.
- The wait-time model artifact `ml/model.joblib` and chart `ml/results.png` are currently tracked; the H1 artifact `ml/triage_model.joblib` and frontend build output are generated locally or during the container build and are excluded from Git.
- Back up the SQLite database before changing hosting providers, changing database configuration, or performing a migration.
- Never commit a real database containing personal or patient information.

## Security, privacy, and limitations

- Use synthetic demonstration data only. Do not upload real patient slips or enter identifiable patient information into this prototype.
- Role authentication currently uses configured shared passwords and signed eight-hour role sessions. It is suitable only for a controlled demonstration, not a production hospital identity system.
- Login throttling is process-local and is not a distributed rate limiter.
- Configure HTTPS and exact CORS origins when deploying.
- Uploaded slip files are processed in memory and are not persisted by the application. OCR output is an editable draft that must be checked against the original.
- Scanned PDFs and images require the Tesseract executable. The container installs English Tesseract OCR; additional language packs must be installed separately.
- The SQLite health check confirms database query availability; it does not verify backups or disaster recovery.
- The current SQLite deployment is intended for a single application instance. Do not horizontally scale multiple instances sharing independent local SQLite files.
- Before any real-world use, the system would require clinical validation, hospital governance, individual staff accounts, secure credential storage, privacy and security assessment, managed database infrastructure, verified backups, monitoring, access controls, and formal operational approval.

## Deployment notes

The repository includes a `render.yaml` Blueprint for a Docker-based demonstration service with a persistent disk mounted at `/data`. The checked-in Blueprint currently selects the **Render Starter plan**, which is paid. Review hosting costs and environment settings before creating the service.

For a Vercel frontend deployment:

1. Set the frontend environment variable `VITE_API_BASE_URL` to the deployed backend's base URL.
2. Set backend `QS_CORS_ORIGINS` to the exact Vercel frontend origin.
3. Redeploy the frontend after changing its build-time environment variable.
4. Ensure the backend's SQLite database is stored on persistent storage. Do not rely on an ephemeral server filesystem for database retention.

---

## Evaluation submission

For the recommended source-only ZIP contents, exclusions, final verification and packaging command, follow [SUBMISSION_GUIDE.md](SUBMISSION_GUIDE.md). Keep the synthetic datasets under `web/data/`; the H1 training scripts depend on them. Do not include local databases, virtual environments, `node_modules`, secrets, or real patient information.

## Project status

QueueSense is an academic prototype intended for demonstration, evaluation, and further development. Its operational queue features and synthetic ML experiments should be evaluated separately. The presence of a working software workflow does not establish clinical validity or readiness for patient care.
