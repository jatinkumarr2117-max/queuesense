# QueueSense presentation runbook

This runbook is for a controlled hackathon demonstration using synthetic records only.

## Before the demo

1. Ensure Node.js 22 and Python 3.11 are available.
2. Copy .env.example to .env and set private values for:
   - QS_AUTH_SECRET (random, at least 32 characters)
   - QS_STAFF_PASSWORD
   - QS_ADMIN_PASSWORD
   - QS_CLINICIAN_PASSWORD
3. Never commit .env or display the passwords during the presentation.
4. If demonstrating scanned slips, install Tesseract OCR and verify it works before the event.
5. If demonstrating voice transcription, use a supported browser and grant microphone permission. Keep typed input as the fallback.
6. Use synthetic patient names and measurements only.

7. The Docker build trains both synthetic ML artifacts automatically. If running the backend directly on Windows, use Python 3.11 for the ML dependencies and train from the repository root:

```powershell
pip install -r ml\requirements.txt
python -m ml.train
python -m ml.triage_train
```

If local ML training is unavailable, use the Docker demo or present the explicit model-unavailable/abstention state; do not substitute fabricated predictions.

## Local startup

### Terminal 1 — backend

From the repository root:

```powershell
cd backend
..\\.venv\\Scripts\\Activate.ps1
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

If the virtual environment is not at the repository root, activate the correct environment first. The backend must be started from the backend directory because main.py imports db and services as local modules.

Verify:
- http://127.0.0.1:8000/health
- http://127.0.0.1:8000/docs

### Terminal 2 — frontend

```powershell
cd web\\frontend
npm ci
npm run dev
```

Open the Vite URL shown in the terminal, normally http://127.0.0.1:5173.

## Five-to-seven-minute demo flow

1. **Problem and dashboard** — explain OPD congestion and show live aggregate queue/counter information.
2. **Patient registration** — register a synthetic patient and show the generated token.
3. **Patient tracking** — select the saved token and show queue position, messages and access-key-protected status.
4. **Clinical intake** — enter a synthetic complaint and symptoms. Optionally demonstrate voice transcription or OCR; review and correct every extracted/transcribed value before submission.
5. **Clinician review** — sign in with the clinician password, open the pending assessment, inspect the experimental suggestion/abstention and record a clinician-assigned priority and department.
6. **Batch priority board** — demonstrate how clinician-confirmed assessments are ordered separately from pending reviews. Explain that the board does not make clinical decisions.
7. **Department queue** — sign in as staff/admin, choose a department and call the next patient from that department.
8. **Observation Watch** — record a synthetic observation, raise a reasoned manual staff concern, then acknowledge it with a clinician/admin session.
9. **Dynamic reassessment** — reopen a reviewed active patient, change the priority or department with a documented reason, and show the audit event and updated queue ordering.
10. **Capacity Intelligence** — show the live hospital-flow schematic, current aggregate workload, department estimates, experimental ML wait estimate and isolated what-if scenario. Emphasize that estimates are experimental planning aids, not guaranteed ETAs.
11. **Close with safety** — explain human oversight, synthetic data, current limitations and the work required before real hospital use.

## Demo credentials

Use only the private passwords configured in .env. There are no safe public/default passwords. Do not put credentials in slides, screenshots or the repository.

## Container deployment

After configuring .env from the repository root:

```powershell
docker compose up --build -d
docker compose logs -f app
```

Open http://localhost:8000. The Docker Compose volume named queuesense_data preserves /data/queue.db across container restarts.

To stop the demo without deleting data:

```powershell
docker compose down
```

Do not use docker compose down -v unless you intentionally want to delete the demo database volume.

## Fallback plan

- If OCR fails, type the intake manually.
- If browser speech recognition is unsupported or microphone permission is denied, type the symptoms.
- If the triage model is unavailable, show the explicit abstention/model-unavailable state and complete manual clinician review.
- If the internet fails, use the local demo or a pre-recorded walkthrough.
- Never enter real patient data to make the demo look realistic.
