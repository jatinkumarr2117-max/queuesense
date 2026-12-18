# QueueSense frontend

This directory contains the active QueueSense browser application.

## Stack

- React 19
- TypeScript
- Vite
- Axios for API requests
- React Router for navigation
- Recharts for data visualisation
- Lucide React icons

## Run locally

From the repository root:

```powershell
cd web\frontend
npm ci
npm run dev
```

Vite prints the local development URL (normally `http://127.0.0.1:5173`). The Vite configuration proxies API requests to the local FastAPI backend. Start the backend separately as described in the root [README](../../README.md).

## Build and checks

```powershell
npm ci
npm run build
npm run lint
npm audit --audit-level=high
```

The production build is written to `dist/`. The root FastAPI app can serve that build when it exists.

## Source of truth

The active application source is under `src/`, especially `src/App.tsx`, `src/api.ts`, and the CSS files imported by the app. The `QueueSense-App*.txt` and `QueueSense-Index-CSS.txt` files in this folder are retained design/source snapshots from earlier iterations; they are not imported by Vite and are not part of the compiled application.

For backend endpoints, environment variables, data handling and the full patient-to-clinician workflow, see the root [README](../../README.md) and [architecture note](../../docs/ARCHITECTURE.md).
