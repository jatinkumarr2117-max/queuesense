# Clinical intake and clinician review (prototype)

This adds a patient intake record and a role-protected clinician review worklist.

## Local configuration

The backend loads the repository-root `.env` file. Add these variables there (use your own strong random values; never commit the file):

```dotenv
QS_AUTH_SECRET=replace-with-a-random-secret-at-least-32-characters
QS_STAFF_PASSWORD=choose-a-private-staff-password
QS_ADMIN_PASSWORD=choose-a-different-admin-password
QS_CLINICIAN_PASSWORD=choose-a-private-clinician-password
```

Restart FastAPI after changing the environment.

## Workflow

1. Register a patient and retain the returned token access key.
2. Select that patient's saved token in Patient Tracking.
3. Submit the clinical intake. The backend stores it with status `pending_review`.
4. Train the optional synthetic suggestion model from the repository root with `pip install -r ml/requirements.txt` and `python -m ml.triage_train`.
5. Open Clinician Review and sign in with `QS_CLINICIAN_PASSWORD`.
6. The worklist can show an AI-assisted suggestion for triage level, department and red flags. The model combines text/structured features with hard-coded escalation rules and can abstain.
7. A qualified clinician independently verifies the patient, chooses the final level/department/red flags and saves the review. The model suggestion and final clinician decision are recorded in the audit details.
8. Reviewed clinical levels affect the live waiting order (level 1 first), then the existing priority flag and token number.

## Important limits

- No automated triage prediction is connected to this workflow. The reviewer selects the assessment.
- The H1 triage primer and baseline included in this repository explicitly use synthetic hackathon data and state that the rubric is not for clinical use.
- This single-password clinician login is a hackathon prototype, not production identity management. Production use needs individual clinician accounts, authorization governance, secure hosting, audit retention controls, privacy review and clinical validation.
- Do not enter real patient information into this hackathon prototype. Use synthetic demonstration records only.
- This software must not delay emergency escalation or replace a clinician's assessment.
