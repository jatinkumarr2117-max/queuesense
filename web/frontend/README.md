# QueueSense Frontend

React + TypeScript + Vite frontend for the QueueSense FastAPI backend.

## Included portals

- Patient: join queue, clinical intake, token status and messages.
- Staff: queue view, call next, finish patient, venue status, notice and delay.
- Clinician: pending assessments, patient intake, approve/reject/override and audit history.
- Admin: clinician account creation, demo queue simulation and venue overview.

Clinical triage is decision support only. Clinician review remains required.

## Install and run (Windows PowerShell)

From the repository root:

```powershell
cd .\web\frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

In a second PowerShell window, from repository root:

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

The Vite development server proxies `/api/*` to `http://127.0.0.1:8000/*`.
No backend CORS change is needed for local development.

## Production build

```powershell
cd .\web\frontend
npm run build
```

The build output is `web/frontend/dist`. For deployment, configure the API base with `VITE_API_BASE_URL` and serve the frontend build separately, or configure the deployment server to serve the build.

## Notes

- Staff and admin passwords are the values configured in `QS_STAFF_PASSWORD` and `QS_ADMIN_PASSWORD`.
- Clinician accounts are created by an admin and use the clinician login endpoint.
- Patient access key and token are retained in `sessionStorage` on the current browser session.
- The patient intake form sends vital-sign fields as optional numeric values. Confirm field naming against the backend's triage vital normalizer before production deployment.
- This frontend does not expose the backend's disabled destructive reset endpoint.
