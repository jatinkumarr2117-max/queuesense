"""Inference for the synthetic H1 clinician-assist model."""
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
        raise FileNotFoundError(
            "Triage model is not trained. Run: python -m ml.triage_train"
        )
    return joblib.load(MODEL_PATH)


def _number(value):
    if value in (None, ""):
        return float("nan")
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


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
        "chief_complaint": " ".join([
            str(intake.get("chief_complaint") or ""),
            str(intake.get("symptoms") or ""),
            str(intake.get("symptom_duration") or ""),
        ]).strip(),
        "known_conditions": intake.get("medical_history") or "",
        "current_medications": intake.get("medications") or "",
    }


def suggest_triage(intake):
    artifact = _load_model()
    frame = pd.DataFrame([_make_record(intake)])
    features = prepare_features(frame)

    triage_model = artifact["triage_model"]
    triage_probabilities = triage_model.predict_proba(features)[0]
    triage_index = int(triage_probabilities.argmax())
    predicted_level = int(str(triage_model.classes_[triage_index]))
    confidence = float(triage_probabilities[triage_index])

    department_model = artifact["department_model"]
    predicted_department = str(department_model.predict(features)[0])
    department_confidence = None
    if hasattr(department_model, "predict_proba"):
        try:
            department_confidence = float(department_model.predict_proba(features)[0].max())
        except (AttributeError, ValueError, TypeError):
            department_confidence = None

    flag_model = artifact["red_flag_model"]
    flag_probabilities = flag_model.predict_proba(features)[0]
    model_flags = [
        code for code, probability in zip(
            artifact["red_flag_classes"], flag_probabilities
        )
        if float(probability) >= artifact["red_flag_threshold"]
    ]

    rule_result = predict_hardcoded_rules(frame).iloc[0]
    rule_level = rule_result["triage_level"]
    rule_flags = [
        code for code in str(rule_result["red_flags"] or "").split(";")
        if code
    ]
    all_flags = sorted(set(rule_flags + model_flags))

    if rule_level == "ABSTAIN":
        return {
            "available": True,
            "triage_level": None,
            "department": None,
            "red_flag_codes": all_flags,
            "confidence": round(confidence, 4),
            "confidence_type": "synthetic_model_probability_not_clinical_certainty",
            "department_confidence": department_confidence,
            "model_version": artifact["version"],
            "prediction_source": "safety_rule_abstention",
            "reason_codes": ["INSUFFICIENT_INFORMATION"],
            "safety_triggers": rule_flags,
            "rule_override": False,
            "abstained": True,
            "abstention_reason": "The baseline rules could not safely assign a level from the available information.",
            "message": "Insufficient information. A clinician must assess this patient.",
        }

    rule_override = rule_level in (1, 2, 3)
    if rule_override:
        final_level = min(predicted_level, int(rule_level))
    elif confidence < artifact["confidence_threshold"]:
        final_level = None
    else:
        final_level = predicted_level

    if all_flags and final_level is not None:
        final_level = min(final_level, 2)

    if final_level is None:
        return {
            "available": True,
            "triage_level": None,
            "department": None,
            "red_flag_codes": all_flags,
            "confidence": round(confidence, 4),
            "confidence_type": "synthetic_model_probability_not_clinical_certainty",
            "department_confidence": department_confidence,
            "model_version": artifact["version"],
            "prediction_source": "synthetic_ml_abstention",
            "reason_codes": ["MODEL_CONFIDENCE_BELOW_EXPERIMENTAL_THRESHOLD"],
            "safety_triggers": rule_flags,
            "rule_override": False,
            "abstained": True,
            "abstention_reason": "The experimental model confidence is below its configured threshold.",
            "message": "The model is not confident enough. Manual clinician assessment is required.",
        }

    department = (
        "Emergency/Casualty"
        if final_level <= 2
        else predicted_department
    )
    return {
        "available": True,
        "triage_level": final_level,
        "department": department,
        "red_flag_codes": all_flags,
        "confidence": round(confidence, 4),
        "confidence_type": "synthetic_model_probability_not_clinical_certainty",
        "department_confidence": (
            round(department_confidence, 4)
            if department_confidence is not None else None
        ),
        "model_version": artifact["version"],
        "prediction_source": (
            "safety_rule_override" if rule_override else "synthetic_ml_model"
        ),
        "reason_codes": (
            ["SAFETY_RULE_PRIORITY_OVERRIDE"] if rule_override else ["MODEL_SUGGESTION"]
        ),
        "safety_triggers": rule_flags,
        "rule_override": rule_override,
        "abstained": False,
        "abstention_reason": None,
        "message": "Experimental synthetic-data suggestion only. Not clinically validated. Clinician review is mandatory.",
    }
