# QueueSense AI/ML — Backend Handover

## 1. Integration Entry Point

Import:

    from ml.triage.triage_service import assess_patient

Call:

    result = assess_patient(patient_data)

The function accepts a Python dictionary and returns a dictionary.

## 2. Input Format

Example:

    patient_data = {
        "chief_complaint": "Mild headache",
        "age_years": 35,
        "bp_systolic": 120,
        "bp_diastolic": 80,
        "pulse_bpm": 82,
        "temp_c": 37,
        "spo2_pct": 98
    }

Unavailable measurements may be passed as None.

## 3. Output Fields

The response contains:

- triage_level
- department
- red_flags
- confidence
- triage_confidence
- department_confidence
- prediction_source
- reason_codes
- abstain_reason
- safety_level
- safety_triggers
- complaint_safety_level
- complaint_safety_triggers
- requires_clinician_review
- safety_check_required
- model_only

Preserve all response fields in the backend.

## 4. Model Artifacts

Required files:

    ml/triage/artifacts/
        department_model.joblib
        triage_model.joblib
        training_metrics.json

Do not rename or remove these files.

## 5. Dependencies

Install:

    pip install -r requirements-ml.txt

## 6. Integration Example

    from ml.triage.triage_service import assess_patient

    def get_ai_triage(patient_data):
        try:
            result = assess_patient(patient_data)
            return {
                "success": True,
                "triage": result
            }
        except Exception:
            return {
                "success": False,
                "error": "AI triage service unavailable"
            }

## 7. Safety Requirements

- Never bypass safety rules.
- Never downgrade a safety escalation using the ML prediction.
- Levels 1 and 2 route to Emergency/Casualty.
- Preserve red flags and safety triggers.
- Require clinician review.
- Handle service failures safely.
- Do not treat an ABSTAIN result as a non-urgent classification.

## 8. Known Limitations

- Models were trained using hackathon data.
- Clinical validation has not been performed.
- Red-flag detection has known coverage gaps.
- Emergency recall on the validation dataset was approximately 72.68%.
- Specialty routing includes rule-based English keyword matching.
- Predictions are decision-support outputs, not medical diagnoses.

## 9. Verification

Five integration scenarios passed:
- Mild headache.
- Unconscious patient.
- Severe breathlessness with low oxygen.
- Toothache.
- Two-month-old infant.

These are software checks, not clinical validation.