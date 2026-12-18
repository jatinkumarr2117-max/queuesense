
from pathlib import Path
from datetime import datetime

import joblib
import numpy as np
import pandas as pd


TRIAGE_DIR = Path(__file__).resolve().parent
ARTIFACT_DIR = TRIAGE_DIR / "artifacts"

TRIAGE_MODEL_PATH = ARTIFACT_DIR / "triage_model.joblib"
DEPARTMENT_MODEL_PATH = ARTIFACT_DIR / "department_model.joblib"

_triage_model = None
_department_model = None


def load_models():
    global _triage_model, _department_model

    if not TRIAGE_MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Missing triage model: {TRIAGE_MODEL_PATH}"
        )

    if not DEPARTMENT_MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Missing department model: {DEPARTMENT_MODEL_PATH}"
        )

    _triage_model = joblib.load(TRIAGE_MODEL_PATH)
    _department_model = joblib.load(DEPARTMENT_MODEL_PATH)


def ensure_models_loaded():
    if _triage_model is None or _department_model is None:
        load_models()


def clean_text(value):
    if value is None:
        return ""

    if isinstance(value, float) and np.isnan(value):
        return ""

    return " ".join(str(value).lower().split())


def safe_number(value):
    try:
        if value is None or value == "":
            return np.nan

        number = float(value)

        if not np.isfinite(number):
            return np.nan

        return number

    except (TypeError, ValueError):
        return np.nan


def prepare_record(record):

    if not isinstance(record, dict):
        raise TypeError("Patient record must be a dictionary.")

    row = {}

    complaint = clean_text(record.get("chief_complaint"))
    conditions = clean_text(record.get("known_conditions"))
    medications = clean_text(record.get("current_medications"))

    row["chief_complaint"] = complaint
    row["known_conditions"] = conditions
    row["current_medications"] = medications

    row["combined_text"] = (
        complaint + " " + conditions + " " + medications
    ).strip()

    ranges = {
        "age_years": (0, 120),
        "age_months": (0, 1440),
        "bp_systolic": (20, 260),
        "bp_diastolic": (20, 260),
        "pulse_bpm": (25, 250),
        "temp_c": (30, 45),
        "spo2_pct": (50, 100),
    }

    for column, (low, high) in ranges.items():

        value = safe_number(record.get(column))

        if column == "temp_c" and np.isfinite(value):
            if 86 <= value <= 113:
                value = (value - 32) * 5 / 9

        if not np.isfinite(value) or not low <= value <= high:
            value = np.nan

        row[column] = value

    for column in ["sex", "pregnant", "arrival_mode"]:

        value = record.get(column)

        if value is None:
            value = "UNKNOWN"

        row[column] = str(value).strip() or "UNKNOWN"

    timestamp = record.get("arrival_ts")

    if timestamp:
        timestamp = pd.to_datetime(timestamp, errors="coerce")

        if pd.isna(timestamp):
            raise ValueError("Invalid arrival_ts.")

    else:
        timestamp = pd.Timestamp(datetime.now())

    row["hour"] = timestamp.hour
    row["weekday"] = timestamp.dayofweek

    return pd.DataFrame([row])


def predict_patient(record):

    ensure_models_loaded()

    features = prepare_record(record)

    triage_probabilities = _triage_model.predict_proba(features)[0]
    triage_classes = _triage_model.classes_

    triage_index = int(np.argmax(triage_probabilities))

    triage_level = int(triage_classes[triage_index])

    triage_confidence = float(
        triage_probabilities[triage_index]
    )

    department_probabilities = (
        _department_model.predict_proba(features)[0]
    )

    department_classes = _department_model.classes_

    department_index = int(
        np.argmax(department_probabilities)
    )

    department = str(
        department_classes[department_index]
    )

    department_confidence = float(
        department_probabilities[department_index]
    )

    if triage_level in (1, 2):
        department = "Emergency/Casualty"

    return {
        "triage_level": triage_level,
        "department": department,
        "triage_confidence": round(triage_confidence, 4),
        "department_confidence": round(
            department_confidence, 4
        ),
        "prediction_source": "ML_MODEL",
        "safety_check_required": True,
        "clinician_review_required": True,
        "model_only": True,
    }


def model_health():

    return {
        "triage_model_exists": TRIAGE_MODEL_PATH.exists(),
        "department_model_exists": DEPARTMENT_MODEL_PATH.exists(),
        "models_loaded": (
            _triage_model is not None
            and _department_model is not None
        ),
    }
