"""Conservative, source-grounded field candidates from OCR text.

This module performs label/pattern extraction only. It does not diagnose,
interpret free text, normalize medication instructions, or fill missing data.
Every candidate is unverified and must be checked against the original document.
"""
import re


def _candidate(value, source):
    if value is None:
        return None
    return {
        "value": value,
        "source_excerpt": source.strip()[:240],
        "verified": False,
        "requires_confirmation": True,
    }


def extract_structured_fields(text):
    if not isinstance(text, str):
        raise ValueError("Document text must be a string")
    source = text[:12000]

    def first(pattern, cast=str):
        match = re.search(pattern, source, flags=re.IGNORECASE | re.MULTILINE)
        if not match:
            return None
        raw = match.group(1).strip()
        try:
            value = cast(raw)
        except (TypeError, ValueError):
            return None
        return _candidate(value, match.group(0))

    complaint = first(
        r"^(?:chief\s+complaint|presenting\s+complaint|complaint)\s*[:\-]\s*(.{1,300})$"
    )
    age = first(r"^\s*age\s*[:\-]\s*(\d{1,3})\s*(?:years?|yrs?)?\s*$", int)
    bp_match = re.search(
        r"\b(?:BP|blood\s+pressure)\s*[:\-]?\s*(\d{2,3})\s*/\s*(\d{2,3})\b",
        source, flags=re.IGNORECASE
    )
    bp = None
    if bp_match:
        bp = {
            "value": {"systolic": int(bp_match.group(1)), "diastolic": int(bp_match.group(2))},
            "source_excerpt": bp_match.group(0)[:240],
            "verified": False,
            "requires_confirmation": True,
        }

    pulse = first(r"\b(?:pulse|HR|heart\s+rate)\s*[:\-]?\s*(\d{1,3})\s*(?:bpm|/min)?\b", int)
    temperature = first(r"\b(?:temperature|temp)\s*[:\-]?\s*(\d{2}(?:\.\d+)?)\s*°?\s*(?:C|°C)\b", float)
    spo2 = first(r"\b(?:SpO2|oxygen\s+saturation)\s*[:\-]?\s*(\d{1,3})\s*%?", int)

    medications = first(
        r"^(?:medications?|current\s+medications?)\s*[:\-]\s*(.{1,500})$"
    )
    allergies = first(r"^allergies\s*[:\-]\s*(.{1,300})$")

    return {
        "schema_version": "queuesense-slip-fields-v1",
        "source": "ocr_pattern_extraction",
        "all_candidates_unverified": True,
        "fields": {
            "chief_complaint": complaint,
            "age_years": age,
            "blood_pressure": bp,
            "pulse_bpm": pulse,
            "temperature_c": temperature,
            "spo2_pct": spo2,
            "medications": medications,
            "allergies": allergies,
        },
        "not_extracted": [
            "diagnosis", "triage_level", "department", "treatment_plan",
            "dose_interpretation", "missing_or_ambiguous_values"
        ],
        "warning": (
            "These are unverified text matches, not clinical interpretations. "
            "Check every value against the original document and confirm it "
            "before copying it into the patient record."
        ),
    }
