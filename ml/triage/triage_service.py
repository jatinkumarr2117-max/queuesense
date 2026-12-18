
"""
QueueSense Unified OPD Triage Service.
HC-01 hackathon implementation.

Combines:
1. Vital cleaning
2. Vital-based safety escalation
3. Complaint-based Level 1 escalation
4. Red-flag detection
5. ML prediction with validated output
6. Safety-prioritized department routing
7. Safe ABSTAIN fallback when ML is unavailable

Not clinically validated.
All outputs require clinician review.
"""

import math
import re
from numbers import Real
from typing import Any

from ml.triage.vital_cleaning import clean_vitals

from ml.triage.safety_rules import (
    evaluate_vital_safety,
    evaluate_complaint_safety,
)

from ml.triage.red_flag_detection import (
    detect_red_flags,
    validate_red_flags,
)

from ml.triage.predictor import predict_patient


DEPARTMENTS = {
    "Cardiology",
    "Dental",
    "Dermatology",
    "ENT",
    "Emergency/Casualty",
    "General Medicine",
    "General Surgery",
    "Obstetrics & Gynaecology",
    "Ophthalmology",
    "Orthopaedics",
    "Paediatrics",
    "Psychiatry",
    "Pulmonology/Chest & TB",
}


UNASSESSABLE_COMPLAINTS = {
    "",
    "-",
    "?",
    "na",
    "n/a",
    "none",
    "unknown",
    "doctor ko dikhana hai",
}


SPECIALTY_PATTERNS = [
    (
        "Ophthalmology",
        r"\b(eye pain|eye injury|eye infection|vision loss|"
        r"blurred vision|blindness|red eye|eye redness|"
        r"foreign body in eye|sudden vision)\b",
    ),
    (
        "ENT",
        r"\b(ear pain|ear infection|ear discharge|hearing loss|"
        r"nose bleed|nosebleed|nasal obstruction|"
        r"sore throat|tonsillitis|throat pain)\b",
    ),
    (
        "Dental",
        r"\b(toothache|tooth pain|dental pain|gum pain|"
        r"tooth infection|swollen gums|dental abscess)\b",
    ),
    (
        "Dermatology",
        r"\b(skin rash|skin infection|itching|itchy skin|"
        r"eczema|psoriasis|skin allergy|skin lesion|"
        r"boils|acne|skin disease)\b",
    ),
    (
        "Obstetrics & Gynaecology",
        r"\b(pregnan\w*|labour|labor|vaginal bleeding|"
        r"menstrual problem|period problem|missed period|"
        r"uterine|gynaec\w*|gynec\w*|delivery|postpartum)\b",
    ),
    (
        "Orthopaedics",
        r"\b(fracture|broken bone|bone injury|joint injury|"
        r"dislocated joint|sprain|limb injury|knee injury|"
        r"ankle injury|back injury|musculoskeletal injury)\b",
    ),
    (
        "General Surgery",
        r"\b(appendicitis|hernia|acute abdomen|abdominal injury|"
        r"wound requiring surgery|surgical wound|"
        r"surgical consultation|gallstones|intestinal obstruction)\b",
    ),
    (
        "Cardiology",
        r"\b(chest pain|palpitations|irregular heartbeat|"
        r"heart disease|cardiac|heart problem)\b",
    ),
    (
        "Pulmonology/Chest & TB",
        r"\b(cough|chronic cough|tuberculosis|tb symptoms|"
        r"asthma|wheezing|breathing difficulty|"
        r"respiratory infection|lung disease)\b",
    ),
    (
        "Psychiatry",
        r"\b(depression|anxiety disorder|psychosis|"
        r"hallucinations|mental health problem|"
        r"psychiatric|suicidal thoughts)\b",
    ),
]


def _number(value: Any):
    try:
        if value is None or str(value).strip() == "":
            return None

        result = float(value)

        if not math.isfinite(result):
            return None

        return result

    except (TypeError, ValueError, OverflowError):
        return None


def _get_clean_value(vitals: dict, key: str):
    return _number(vitals.get(key))


def _prepare_clean_record(record: dict, vitals: dict):

    cleaned = dict(record)

    mapping = {
        "bp_systolic": "bp_systolic_clean",
        "bp_diastolic": "bp_diastolic_clean",
        "pulse_bpm": "pulse_clean",
        "temp_c": "temp_c_clean",
        "spo2_pct": "spo2_clean",
    }

    for original_key, clean_key in mapping.items():
        cleaned[original_key] = _get_clean_value(
            vitals,
            clean_key,
        )

    return cleaned


def _count_usable_vitals(vitals: dict) -> int:

    keys = (
        "bp_systolic_clean",
        "pulse_clean",
        "temp_c_clean",
        "spo2_clean",
    )

    return sum(
        1
        for key in keys
        if _get_clean_value(vitals, key) is not None
    )


def _is_unassessable(record: dict, vitals: dict) -> bool:

    complaint = str(
        record.get("chief_complaint") or ""
    ).strip().lower()

    unusable = (
        complaint in UNASSESSABLE_COMPLAINTS
        or len(complaint) <= 1
    )

    return (
        unusable
        and _count_usable_vitals(vitals) <= 1
    )


def _get_age_months(record: dict):

    months = _number(record.get("age_months"))

    if months is not None and months >= 0:
        return months

    years = _number(record.get("age_years"))

    if years is not None and years >= 0:
        return years * 12

    return None


def _route_department(
    record: dict,
    triage_level: int,
    model_department: str,
) -> str:

    if triage_level in (1, 2):
        return "Emergency/Casualty"

    complaint = str(
        record.get("chief_complaint") or ""
    ).lower()

    for department, pattern in SPECIALTY_PATTERNS:
        if re.search(pattern, complaint):
            return department

    age_months = _get_age_months(record)

    if age_months is not None and age_months < 144:
        return "Paediatrics"

    if model_department in DEPARTMENTS:
        return model_department

    return "General Medicine"


def _normalise_safety_level(value, field_name):

    if value is None:
        return None

    if isinstance(value, bool):
        raise ValueError(
            f"Invalid {field_name} returned by safety rules."
        )

    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(
            f"Invalid {field_name} returned by safety rules."
        )

    if not math.isfinite(number) or not number.is_integer():
        raise ValueError(
            f"Invalid {field_name} returned by safety rules."
        )

    level = int(number)

    if level not in (1, 2, 3, 4, 5):
        raise ValueError(
            f"Out-of-range {field_name} returned by safety rules."
        )

    return level


def _normalise_prediction(prediction: Any) -> dict:
    """
    Validate the complete ML prediction before using it.

    Invalid output must never be converted into an assumed
    triage level or department.
    """

    if not isinstance(prediction, dict):
        raise ValueError("ML prediction is not a dictionary.")

    raw_level = prediction.get("triage_level")

    if isinstance(raw_level, bool):
        raise ValueError("Invalid ML triage level.")

    if not isinstance(raw_level, (Real, str)):
        raise ValueError("Invalid ML triage level.")

    try:
        numeric_level = float(raw_level)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Invalid ML triage level.")

    if (
        not math.isfinite(numeric_level)
        or not numeric_level.is_integer()
    ):
        raise ValueError("Invalid ML triage level.")

    triage_level = int(numeric_level)

    if triage_level not in (1, 2, 3, 4, 5):
        raise ValueError("ML triage level is outside the allowed range.")

    department = prediction.get("department")

    if (
        not isinstance(department, str)
        or department not in DEPARTMENTS
    ):
        raise ValueError("Invalid ML department.")

    def validate_confidence(field):
        value = prediction.get(field)

        if isinstance(value, bool) or not isinstance(value, Real):
            raise ValueError(
                f"Invalid ML confidence field: {field}"
            )

        confidence = float(value)

        if not math.isfinite(confidence) or not 0 <= confidence <= 1:
            raise ValueError(
                f"Out-of-range ML confidence field: {field}"
            )

        return confidence

    return {
        "triage_level": triage_level,
        "department": department,
        "triage_confidence": validate_confidence(
            "triage_confidence"
        ),
        "department_confidence": validate_confidence(
            "department_confidence"
        ),
    }


def _abstain_result(
    red_flags=None,
    safety_triggers=None,
    complaint_triggers=None,
    safety_level=None,
    complaint_level=None,
    reason="INSUFFICIENT_INFORMATION",
):

    red_flags = list(red_flags or [])
    safety_triggers = list(safety_triggers or [])
    complaint_triggers = list(complaint_triggers or [])

    reason_codes = (
        safety_triggers
        + complaint_triggers
        + red_flags
    )

    return {
        "triage_level": "ABSTAIN",
        "department": "",
        "red_flags": red_flags,
        "confidence": None,
        "triage_confidence": None,
        "department_confidence": None,
        "prediction_source": "ABSTAIN",
        "reason_codes": sorted(set(reason_codes)),
        "abstain_reason": reason,
        "safety_level": safety_level,
        "safety_triggers": safety_triggers,
        "complaint_safety_level": complaint_level,
        "complaint_safety_triggers": complaint_triggers,
        "requires_clinician_review": True,
        "safety_check_required": True,
        "model_only": False,
    }


def assess_patient(record: dict) -> dict:
    """
    Main backend integration interface.

    If ML prediction fails or returns invalid output, the
    service preserves computed safety information and returns
    ABSTAIN for mandatory clinician assessment.
    """

    if not isinstance(record, dict):
        raise TypeError(
            "Patient record must be a dictionary."
        )

    # 1. CLEAN VITALS

    vitals = clean_vitals(record)

    cleaned_record = _prepare_clean_record(
        record,
        vitals,
    )

    # 2. RED FLAGS

    red_flags = detect_red_flags(cleaned_record)

    if not validate_red_flags(red_flags):
        raise ValueError(
            "Red flag detector returned an invalid official code."
        )

    # 3. VITAL SAFETY

    safety = evaluate_vital_safety(
        cleaned_record,
        vitals,
    )

    if not isinstance(safety, dict):
        raise ValueError("Invalid vital safety result.")

    safety_level = _normalise_safety_level(
        safety.get("safety_level"),
        "safety_level",
    )

    safety_triggers = list(
        safety.get("safety_triggers", [])
    )

    # 4. COMPLAINT SAFETY

    complaint_safety = evaluate_complaint_safety(
        cleaned_record,
        red_flags,
    )

    if not isinstance(complaint_safety, dict):
        raise ValueError("Invalid complaint safety result.")

    complaint_level = _normalise_safety_level(
        complaint_safety.get("complaint_safety_level"),
        "complaint_safety_level",
    )

    complaint_triggers = list(
        complaint_safety.get(
            "complaint_safety_triggers",
            [],
        )
    )

    # 5. INSUFFICIENT INFORMATION

    if (
        _is_unassessable(cleaned_record, vitals)
        and safety_level is None
        and complaint_level is None
        and not red_flags
    ):
        return _abstain_result(
            red_flags=red_flags,
            safety_triggers=safety_triggers,
            complaint_triggers=complaint_triggers,
            safety_level=safety_level,
            complaint_level=complaint_level,
        )

    # 6. ML PREDICTION WITH SAFE FALLBACK

    try:
        raw_prediction = predict_patient(cleaned_record)

        prediction = _normalise_prediction(
            raw_prediction
        )

    except Exception as exc:

        # Do not discard already-computed clinical safety data.
        # Do not invent a replacement triage level.

        failure_reason = (
            "INVALID_MODEL_OUTPUT"
            if isinstance(exc, ValueError)
            else "MODEL_UNAVAILABLE"
        )

        return _abstain_result(
            red_flags=red_flags,
            safety_triggers=safety_triggers,
            complaint_triggers=complaint_triggers,
            safety_level=safety_level,
            complaint_level=complaint_level,
            reason=failure_reason,
        )

    model_level = prediction["triage_level"]
    model_department = prediction["department"]

    triage_confidence = prediction["triage_confidence"]
    department_confidence = prediction["department_confidence"]

    # 7. COMBINE ALL DECISIONS

    final_level = model_level

    reason_codes = (
        safety_triggers
        + complaint_triggers
        + red_flags
    )

    prediction_source = "ML_MODEL"

    # Complaint-based safety override

    if complaint_level is not None:

        if complaint_level < final_level:
            final_level = complaint_level
            prediction_source = "COMPLAINT_SAFETY_OVERRIDE"

    # Vital-based safety override

    if safety_level is not None:

        if safety_level < final_level:
            final_level = safety_level
            prediction_source = "SAFETY_RULE_OVERRIDE"

        elif (
            safety_level == final_level
            and prediction_source == "ML_MODEL"
        ):
            prediction_source = "SAFETY_RULE_CONFIRMED"

    # Red flags require at least Level 2

    if red_flags and final_level > 2:

        final_level = 2
        prediction_source = "RED_FLAG_OVERRIDE"

    # 8. INFANT SAFEGUARD

    age_months = _get_age_months(cleaned_record)

    if (
        age_months is not None
        and age_months < 3
        and final_level == 5
    ):

        final_level = 4

        reason_codes.append(
            "INFANT_UNDER_3_MONTHS_NOT_LEVEL5"
        )

        prediction_source = "SAFETY_RULE_OVERRIDE"

    # 9. DEPARTMENT ROUTING

    final_department = _route_department(
        cleaned_record,
        final_level,
        model_department,
    )

    # 10. RESPONSE

    return {
        "triage_level": str(final_level),
        "department": final_department,
        "red_flags": red_flags,
        "confidence": round(triage_confidence, 4),
        "triage_confidence": round(triage_confidence, 4),
        "department_confidence": round(department_confidence, 4),
        "prediction_source": prediction_source,
        "reason_codes": sorted(set(reason_codes)),
        "abstain_reason": None,
        "safety_level": safety_level,
        "safety_triggers": safety_triggers,
        "complaint_safety_level": complaint_level,
        "complaint_safety_triggers": complaint_triggers,
        "requires_clinician_review": True,
        "safety_check_required": True,
        "model_only": False,
    }
