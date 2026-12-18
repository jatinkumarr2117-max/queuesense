
import math
from typing import Any


def is_valid_number(value: Any) -> bool:
    """Check whether a value is a finite number."""
    try:
        return value is not None and math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def clean_bp(systolic: Any, diastolic: Any) -> dict:
    """Validate a blood pressure pair."""

    result = {
        "bp_systolic_clean": None,
        "bp_diastolic_clean": None,
        "bp_missing": False,
        "bp_invalid": False,
    }

    if not is_valid_number(systolic) or not is_valid_number(diastolic):
        result["bp_missing"] = True
        return result

    systolic = float(systolic)
    diastolic = float(diastolic)

    # Zero/zero means BP was not measured.
    if systolic == 0 and diastolic == 0:
        result["bp_missing"] = True
        return result

    # The primer defines a usable BP pair as 20–260 mmHg.
    if not (20 <= systolic <= 260 and 20 <= diastolic <= 260):
        result["bp_invalid"] = True
        return result

    if systolic <= diastolic:
        result["bp_invalid"] = True
        return result

    result["bp_systolic_clean"] = systolic
    result["bp_diastolic_clean"] = diastolic

    return result


def clean_pulse(value: Any) -> dict:
    """Validate pulse rate."""

    result = {
        "pulse_clean": None,
        "pulse_missing": False,
        "pulse_invalid": False,
    }

    if not is_valid_number(value):
        result["pulse_missing"] = True
        return result

    value = float(value)

    if not 25 <= value <= 250:
        result["pulse_invalid"] = True
        return result

    result["pulse_clean"] = value

    return result


def clean_temperature(value: Any) -> dict:
    """Convert Fahrenheit-like readings and validate temperature."""

    result = {
        "temp_c_clean": None,
        "temp_missing": False,
        "temp_invalid": False,
        "temp_converted_from_f": False,
    }

    if not is_valid_number(value):
        result["temp_missing"] = True
        return result

    value = float(value)

    # The primer allows Fahrenheit readings between 86 and 113.
    if 86 <= value <= 113:
        value = (value - 32) * 5 / 9
        result["temp_converted_from_f"] = True

    # Valid Celsius range according to the primer.
    if not 30 <= value <= 45:
        result["temp_invalid"] = True
        return result

    result["temp_c_clean"] = value

    return result


def clean_spo2(value: Any) -> dict:
    """Validate oxygen saturation."""

    result = {
        "spo2_clean": None,
        "spo2_missing": False,
        "spo2_invalid": False,
    }

    if not is_valid_number(value):
        result["spo2_missing"] = True
        return result

    value = float(value)

    if not 50 <= value <= 100:
        result["spo2_invalid"] = True
        return result

    result["spo2_clean"] = value

    return result


def clean_vitals(record: dict) -> dict:
    """Clean all vital signs for one patient record."""

    result = {}

    result.update(
        clean_bp(
            record.get("bp_systolic"),
            record.get("bp_diastolic"),
        )
    )

    result.update(clean_pulse(record.get("pulse_bpm")))
    result.update(clean_temperature(record.get("temp_c")))
    result.update(clean_spo2(record.get("spo2_pct")))

    return result
