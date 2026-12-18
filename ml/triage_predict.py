"""Inference for the synthetic H1 clinician-assist model.

The learned red-flag classifier is deliberately NOT allowed to assert safety
flags: its temporal-holdout precision was extremely poor. Only transparent
rule matches are returned as safety triggers until a better validated method
exists. All outputs require clinician review.
"""
from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd

try:
    from .triage_common import prepare_features
except ImportError:
    from triage_common import prepare_features

from web.baseline.baseline import predict as predict_hardcoded_rules

MODEL_PATH = Path(__file__).resolve().with_name("triage_model.joblib")


@lru_cache(maxsize=1)
def _load_model():
    if not MODEL_PATH.is_file():
        raise FileNotFoundError("Triage model is not trained. Run the H1 training workflow.")
    return joblib.load(MODEL_PATH)


def _number(value):
    if value in (None, ""):
        return float("nan")
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def _make_record(intake):
    vitals = intake.get("vital_signs") or {}
    sex = str(intake.get("sex") or "unknown").lower()
    sex = {"female": "F", "male": "M"}.get(sex, "Other" if sex == "other" else "Other")
    pregnant = str(intake.get("pregnant") or "unknown").lower()
    pregnant = {"yes": "Y", "no": "N"}.get(pregnant, "")
    return {
        "visit_id": "QUEUESENSE-DEMO",
        "age_years": _number(intake.get("age_years")),
        "age_months": _number(intake.get("age_months")),
        "sex": sex,
        "pregnant": pregnant,
        "arrival_mode": intake.get("arrival_mode") or "walk-in",
        "bp_systolic": _number(vitals.get("bp_systolic")),
        "bp_diastolic": _number(vitals.get("bp_diastolic")),
        "pulse_bpm": _number(vitals.get("pulse_bpm")),
        "temp_c": _number(vitals.get("temp_c")),
        "spo2_pct": _number(vitals.get("spo2_pct")),
        "chief_complaint": " ".join(str(intake.get(k) or "") for k in ("chief_complaint", "symptoms", "symptom_duration")).strip(),
        "known_conditions": intake.get("medical_history") or "",
        "current_medications": intake.get("medications") or "",
    }


def suggest_triage(intake):
    artifact = _load_model()
    frame = pd.DataFrame([_make_record(intake)])
    features = prepare_features(frame)
    triage_model = artifact["triage_model"]
    probabilities = triage_model.predict_proba(features)[0]
    best = int(probabilities.argmax())
    predicted_level = int(str(triage_model.classes_[best]))
    confidence = float(probabilities[best])

    department_model = artifact["department_model"]
    predicted_department = str(department_model.predict(features)[0])
    department_confidence = None
    if hasattr(department_model, "predict_proba"):
        try:
            department_confidence = float(department_model.predict_proba(features)[0].max())
        except (AttributeError, ValueError, TypeError):
            pass

    # Do not use the poorly-performing learned red-flag classifier as a
    # safety trigger. Its predictions may be retained for offline research only.
    rule_result = predict_hardcoded_rules(frame).iloc[0]
    rule_level = rule_result["triage_level"]
    rule_flags = [x for x in str(rule_result["red_flags"] or "").split(";") if x]
    all_flags = sorted(set(rule_flags))

    base = {
        "available": True,
        "red_flag_codes": all_flags,
        "confidence": round(confidence, 4),
        "confidence_type": "synthetic_model_probability_not_clinical_certainty",
        "department_confidence": round(department_confidence, 4) if department_confidence is not None else None,
        "model_version": artifact.get("version", "unknown"),
        "safety_triggers": rule_flags,
        "rule_override": False,
        "abstained": False,
        "abstention_reason": None,
        "message": "Experimental synthetic-data suggestion only. Not clinically validated. Clinician review is mandatory.",
    }

    if rule_level == "ABSTAIN":
        return {**base, "triage_level": None, "department": None,
                "prediction_source": "safety_rule_abstention",
                "reason_codes": ["INSUFFICIENT_INFORMATION"], "abstained": True,
                "abstention_reason": "Insufficient complaint detail and too few usable vital signs.",
                "message": "Insufficient information. A clinician must assess this patient."}

    # Explicit rules can only increase urgency, never be overruled by ML.
    if rule_level in (1, 2, 3):
        final_level = min(predicted_level, int(rule_level))
        base["rule_override"] = final_level != predicted_level
        source = "safety_rule_priority"
        reasons = ["SAFETY_RULE_PRIORITY_OVERRIDE"]
    elif confidence < float(artifact.get("confidence_threshold", 0.42)):
        return {**base, "triage_level": None, "department": None,
                "prediction_source": "synthetic_ml_abstention",
                "reason_codes": ["MODEL_CONFIDENCE_BELOW_EXPERIMENTAL_THRESHOLD"],
                "abstained": True,
                "abstention_reason": "Experimental model confidence is below threshold.",
                "message": "Model abstained. Manual clinician assessment is required."}
    else:
        final_level = predicted_level
        source = "synthetic_ml_model"
        reasons = ["MODEL_SUGGESTION"]

    # Any explicit rule flag forces at least Level 2 urgency.
    if all_flags:
        final_level = min(final_level, 2)
        base["rule_override"] = True
        source = "safety_rule_priority"
        reasons = ["RED_FLAG_RULE_PRIORITY"]

    return {**base, "triage_level": final_level,
            "department": "Emergency/Casualty" if final_level <= 2 else predicted_department,
            "prediction_source": source, "reason_codes": reasons}
