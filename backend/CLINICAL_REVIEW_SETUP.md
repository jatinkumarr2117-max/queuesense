# Clinical intake, slip extraction and clinician review

This is a hackathon prototype. All included clinical training data and triage rules are synthetic. It is not for real patient care.

## Local configuration

Add private values to the repository-root .env file and never commit it:

```dotenv
QS_AUTH_SECRET=replace-with-a-random-secret-at-least-32-characters
QS_STAFF_PASSWORD=choose-a-private-staff-password
QS_ADMIN_PASSWORD=choose-a-different-admin-password
QS_CLINICIAN_PASSWORD=choose-a-private-clinician-password
```

Restart FastAPI after changing the environment.

## End-to-end workflow

1. Register a patient and retain the returned token access key.
2. Select the patient's saved token in Patient Tracking.
3. Optionally upload a general slip as PDF, PNG or JPEG. The backend extracts text in memory and returns it as an editable draft in the chief-complaint field. Uploaded files are not persisted.
4. Verify and correct all OCR output against the original document. OCR can misread names, medicine names, numbers and vital signs.
5. Submit the structured intake. It is linked to the patient token with status pending_review.
6. Train the optional synthetic clinician-assist model from the repository root:
   `pip install -r ml/requirements.txt`
   `python -m ml.triage_train`
   This creates ml/triage_model.joblib.
7. Open Clinician Review and sign in with QS_CLINICIAN_PASSWORD.
8. The worklist can show an AI-assisted suggestion for triage level, department and red flags. The model uses text and structured features plus the repository's hard-coded escalation rules. It can abstain when information is insufficient or confidence is low.
9. A qualified clinician independently verifies the patient, chooses the final level, department and red flags, and saves the review. The submitted model suggestion and the clinician's final decision are recorded in the audit details.
10. Pending reviews are surfaced at the top of the staff queue. Call Next is paused while any waiting patient has a pending clinical assessment, preventing an unreviewed intake from being silently treated as low priority.
11. Once pending reviews are completed, the live queue orders waiting patients by clinician-reviewed triage level (1 first), then the existing priority flag, then token number. Patients without a clinical intake retain the normal queue order.

## OCR requirements

- Text-based PDFs can be extracted without a separate OCR executable.
- Scanned PDFs and image slips require the Tesseract OCR executable installed on the host and available on PATH. The Python package pytesseract alone does not install Tesseract.
- Upload limit: 5 MB and up to 5 PDF pages.
- Supported image types: PNG and JPEG.
- Files are processed in memory and discarded after text extraction. Extracted text is stored only when the patient submits the intake.

## Important limits

- The H1 dataset, triage primer and baseline are synthetic hackathon material and explicitly not for clinical use.
- The triage model is not clinically validated. Its output is only a suggestion for the clinician; it never commits queue priority automatically.
- The separate LightGBM wait-time model is trained on synthetic queue simulations and is not a validated hospital ETA.
- This single-password clinician login is a prototype, not production identity management. Production use needs individual accounts, authorization governance, secure hosting, audit retention controls, privacy review and clinical validation.
- Do not enter real patient information into this hackathon prototype. Use synthetic demonstration records only.
- Never delay emergency escalation for registration, OCR, model inference or queue processing. Follow the hospital's emergency protocol immediately.
