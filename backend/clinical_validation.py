"""Non-diagnostic intake quality checks for QueueSense.

Bounds below are broad technical plausibility limits for data-entry validation,
not clinical reference ranges or triage thresholds. Clinical interpretation
remains the responsibility of qualified staff.
"""

from fastapi import HTTPException


# Broad plausibility bounds only; values outside these ranges are rejected as
# likely unit/transcription errors and must be re-entered from the source.
VITAL_BOUNDS = {
    "bp_systolic": (30.0, 300.0),
    "bp_diastolic": (20.0, 200.0),
    "pulse_bpm": (20.0, 300.0),
    "temp_c": (25.0, 45.0),
    "spo2_pct": (0.0, 100.0),
    "respiratory_rate": (1.0, 100.0),
    "weight_kg": (0.2, 500.0),
}


def validate_vital_signs(vitals):
    if not isinstance(vitals, dict):
        raise HTTPException(400, "Vital signs must be an object")

    cleaned = {}
    unknown = sorted(set(vitals) - set(VITAL_BOUNDS))
    if unknown:
        raise HTTPException(
            400,
            "Unsupported vital-sign field(s): " + ", ".join(unknown[:10])
        )

    for name, value in vitals.items():
        if value is None or value == "":
            cleaned[name] = None
            continue
        if isinstance(value, bool):
            raise HTTPException(400, f"{name} must be a numeric measurement")
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise HTTPException(400, f"{name} must be a numeric measurement")
        if not (number == number and abs(number) != float("inf")):
            raise HTTPException(400, f"{name} must be a finite measurement")
        low, high = VITAL_BOUNDS[name]
        if not low <= number <= high:
            raise HTTPException(
                400,
                f"{name} is outside the accepted data-entry range ({low:g}–{high:g}); verify the value and units"
            )
        cleaned[name] = number

    systolic = cleaned.get("bp_systolic")
    diastolic = cleaned.get("bp_diastolic")
    if systolic is not None and diastolic is not None and systolic <= diastolic:
        raise HTTPException(
            400,
            "Systolic blood pressure must be greater than diastolic; verify the recorded values"
        )
    return cleaned


def intake_quality(intake):
    """Return missing fields without inferring or filling in any values."""
    missing = []
    if not intake.get("age_years") and intake.get("age_years") != 0:
        missing.append("age_years")
    if not str(intake.get("chief_complaint") or "").strip():
        missing.append("chief_complaint")

    vitals = intake.get("vital_signs") or {}
    for field in ("bp_systolic", "bp_diastolic", "pulse_bpm", "temp_c", "spo2_pct"):
        if vitals.get(field) in (None, ""):
            missing.append("vital_signs." + field)

    return {
        "complete": len(missing) == 0,
        "missing_information": missing,
        "note": (
            "Missing fields are not inferred. Staff should obtain and verify "
            "the information using the hospital's approved workflow."
        ),
    }
