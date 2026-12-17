"""
QueueSense HC-01 Safety Rules.

Implements:
1. Vital-based safety escalation.
2. Complaint-based Level 1 emergency detection.

Hackathon prototype only.
Not clinically validated.
"""

from ml.triage.red_flag_detection import (
    PATTERNS,
    contains_any,
    normalize_text,
)


def get_age_months(record: dict) -> float | None:
    """Resolve patient age in months."""

    months = record.get("age_months")
    years = record.get("age_years")

    if months is not None:
        try:
            months = float(months)
            if months >= 0:
                return months
        except (TypeError, ValueError):
            pass

    if years is not None:
        try:
            years = float(years)
            if years >= 0:
                return years * 12
        except (TypeError, ValueError):
            pass

    return None


def evaluate_vital_safety(record: dict, vitals: dict) -> dict:
    """Evaluate HC-01 vital-based safety thresholds."""

    triggers = []
    level = None

    def escalate(new_level, reason):
        nonlocal level

        triggers.append(reason)

        if level is None or new_level < level:
            level = new_level

    age_months = get_age_months(record)
    age_unavailable = age_months is None

    age_years = (
        age_months / 12
        if age_months is not None
        else None
    )

    spo2 = vitals.get("spo2_clean")
    temp = vitals.get("temp_c_clean")
    pulse = vitals.get("pulse_clean")
    systolic = vitals.get("bp_systolic_clean")
    diastolic = vitals.get("bp_diastolic_clean")

    pregnant = str(
        record.get("pregnant", "")
    ).strip().lower() in {"yes", "y", "true", "1"}

    # LEVEL 1: SpO2 below 90 with respiratory distress

    complaint = normalize_text(
        record.get("chief_complaint")
    )

    respiratory_distress = contains_any(
        complaint,
        PATTERNS.get("resp", []),
    )

    if (
        spo2 is not None
        and spo2 < 90
        and respiratory_distress
    ):
        escalate(
            1,
            "LEVEL1_LOW_SPO2_WITH_RESPIRATORY_DISTRESS",
        )

    # LEVEL 1: Very low oxygen

    if spo2 is not None and spo2 < 85:
        escalate(1, "LEVEL1_VERY_LOW_SPO2")

    # LEVEL 1: Severe hypotension

    if systolic is not None and age_months is not None:

        if age_months < 1 and systolic < 60:
            escalate(1, "LEVEL1_HYPOTENSION_INFANT")

        elif 1 <= age_months < 12 and systolic < 70:
            escalate(1, "LEVEL1_HYPOTENSION_INFANT")

        elif 12 <= age_months < 120:
            threshold = 70 + (2 * age_years)

            if systolic < threshold:
                escalate(1, "LEVEL1_HYPOTENSION_CHILD")

        elif age_months >= 120 and systolic < 80:
            escalate(1, "LEVEL1_HYPOTENSION_ADULT")

    # LEVEL 1: Slow heart rate in children

    if (
        age_years is not None
        and age_years < 8
        and pulse is not None
        and pulse < 60
    ):
        escalate(1, "LEVEL1_LOW_PULSE_CHILD")

    # LEVEL 2: Oxygen

    if spo2 is not None and spo2 < 92:
        escalate(2, "LEVEL2_LOW_SPO2")

    # LEVEL 2: Temperature

    if temp is not None and temp <= 35:
        escalate(2, "LEVEL2_LOW_TEMPERATURE")

    if age_months is not None and age_months < 3:
        if temp is not None and (temp >= 38 or temp < 36):
            escalate(2, "LEVEL2_INFANT_TEMPERATURE")

    # LEVEL 2: Heart rate

    if age_months is not None and pulse is not None:

        if age_months < 3 and pulse > 180:
            escalate(2, "LEVEL2_HIGH_PULSE_INFANT")

        elif 3 <= age_months < 36 and pulse > 160:
            escalate(2, "LEVEL2_HIGH_PULSE_CHILD")

        elif 36 <= age_months < 96 and pulse > 140:
            escalate(2, "LEVEL2_HIGH_PULSE_CHILD")

        elif 96 <= age_months < 192:
            if pulse > 120 or pulse <= 40:
                escalate(2, "LEVEL2_ABNORMAL_PULSE_CHILD")

        elif age_months >= 192:
            if pulse >= 131 or pulse <= 40:
                escalate(2, "LEVEL2_ABNORMAL_PULSE_ADULT")

    # LEVEL 2: Blood pressure

    if (
        age_years is not None
        and age_years >= 10
        and systolic is not None
        and systolic <= 90
    ):
        escalate(2, "LEVEL2_LOW_SYSTOLIC_BP")

    if (
        age_years is not None
        and age_years >= 16
        and systolic is not None
        and systolic >= 220
    ):
        escalate(2, "LEVEL2_HIGH_SYSTOLIC_BP")

    # LEVEL 2: Pregnancy hypertension

    if pregnant and systolic is not None and diastolic is not None:
        if systolic >= 160 or diastolic >= 110:
            escalate(2, "LEVEL2_PREGNANCY_HYPERTENSION")

    # LEVEL 3: Amber oxygen

    if spo2 is not None and 92 <= spo2 <= 93:
        escalate(3, "LEVEL3_AMBER_SPO2")

    # LEVEL 3: High temperature

    if (
        age_months is not None
        and age_months >= 3
        and temp is not None
        and temp >= 39.1
    ):
        escalate(3, "LEVEL3_HIGH_TEMPERATURE")

    # LEVEL 3: Adult pulse

    if (
        age_years is not None
        and age_years >= 16
        and pulse is not None
        and 111 <= pulse <= 130
    ):
        escalate(3, "LEVEL3_HIGH_PULSE_ADULT")

    # LEVEL 3: Pregnancy blood pressure

    if pregnant and systolic is not None and diastolic is not None:
        if 140 <= systolic <= 159 or 90 <= diastolic <= 109:
            escalate(3, "LEVEL3_PREGNANCY_BP")

    if age_unavailable:
        triggers.append("AGE_UNAVAILABLE")

    return {
        "safety_level": level,
        "safety_triggers": sorted(set(triggers)),
        "age_unavailable": age_unavailable,
    }


def evaluate_complaint_safety(
    record: dict,
    red_flags: list[str] | None = None,
) -> dict:
    """
    Detect specific Level 1 complaint-based emergencies.

    Generic red flags do not automatically become Level 1.
    """

    complaint = normalize_text(
        record.get("chief_complaint")
    )

    conditions = normalize_text(
        record.get("known_conditions")
    )

    medications = normalize_text(
        record.get("current_medications")
    )

    text = " ".join(
        part for part in (
            complaint,
            conditions,
            medications,
        )
        if part
    )

    triggers = []

    def match(patterns, source=text):
        return contains_any(source, patterns)

    # --------------------------------------------------
    # 1. UNRESPONSIVE / UNCONSCIOUS
    # --------------------------------------------------

    if match((
        r"\bunresponsive\b",
        r"\bunconscious\b",
        r"\bnot responding\b",
        r"\bdoes not respond\b",
        r"\bresponds only to pain\b",
        r"\bonly responds to painful stimulus\b",
        r"\bhosh nahi\b",
        r"\bbehosh\b",
        r"\bhush nahi\b",
    )):
        triggers.append("LEVEL1_UNRESPONSIVE")

    # --------------------------------------------------
    # 2. ACTIVE CONVULSIONS
    # --------------------------------------------------

    if match((
        r"\bconvulsing now\b",
        r"\bcurrently convulsing\b",
        r"\bseizing now\b",
        r"\bcurrently having a seizure\b",
        r"\bhaving a seizure now\b",
        r"\bseizure is ongoing\b",
        r"\bongoing seizure\b",
        r"\bcontinuous convulsions\b",
        r"\bcontinuous seizure\b",
        r"\bfit happening now\b",
        r"\bcurrently having fits\b",
        r"\bdaura pad raha hai\b",
        r"\bjhatke aa rahe hain\b",
    )):
        triggers.append("LEVEL1_ACTIVE_CONVULSIONS")

    # --------------------------------------------------
    # 3. IMMEDIATE RESPIRATORY EMERGENCY
    # --------------------------------------------------

    if match((
        r"\bgasping\b",
        r"\bnot breathing\b",
        r"\bnot breathing properly\b",
        r"\bno effective breathing\b",
        r"\bcannot breathe\b",
        r"\bcan't breathe\b",
        r"\bunable to breathe\b",
        r"\bblue lips\b",
        r"\bbluish lips\b",
        r"\blips turning blue\b",
        r"\bturning blue\b",
        r"\bblue skin\b",
        r"\bnot getting enough air\b",
    )):
        triggers.append("LEVEL1_RESPIRATORY_EMERGENCY")

    # --------------------------------------------------
    # 4. SHOCK
    # --------------------------------------------------

    if match((
        r"\bin shock\b",
        r"\bshock state\b",
        r"\bsevere circulatory shock\b",
        r"\bhypovolemic shock\b",
        r"\bhaemorrhagic shock\b",
        r"\bhemorrhagic shock\b",
        r"\bseptic shock\b",
        r"\bcollapsed due to blood loss\b",
        r"\bcollapse due to severe bleeding\b",
    )):
        triggers.append("LEVEL1_SHOCK")

    # --------------------------------------------------
    # 5. MASSIVE / UNCONTROLLED BLEEDING
    # --------------------------------------------------

    if match((
        r"\bmassive bleeding\b",
        r"\bmassive blood loss\b",
        r"\buncontrolled bleeding\b",
        r"\bprofuse bleeding\b",
        r"\bbleeding will not stop\b",
        r"\bbleeding won't stop\b",
        r"\bbleeding cannot be stopped\b",
        r"\blarge amount of blood\b",
        r"\bbleeding heavily\b",
        r"\bsevere blood loss\b",
    )):
        triggers.append("LEVEL1_MASSIVE_BLEEDING")

    # --------------------------------------------------
    # 6. SEVERE ANAPHYLAXIS
    # --------------------------------------------------

    allergy_context = match((
        r"\bsevere allergic reaction\b",
        r"\banaphylaxis\b",
        r"\ballergic reaction\b",
        r"\bafter allergy\b",
        r"\ballergy reaction\b",
    ))

    airway_closing = match((
        r"\bthroat closing\b",
        r"\bthroat is closing\b",
        r"\bthroat closed\b",
        r"\bthroat swelling with breathing difficulty\b",
    ))

    allergic_collapse = (
        allergy_context
        and match((
            r"\bcollapse\b",
            r"\bcollapsed\b",
            r"\bunconscious\b",
            r"\bfainted\b",
        ))
    )

    if (
        (allergy_context and airway_closing)
        or allergic_collapse
    ):
        triggers.append("LEVEL1_SEVERE_ANAPHYLAXIS")

    # --------------------------------------------------
    # 7. SEVERE PESTICIDE POISONING
    # --------------------------------------------------

    pesticide_context = match((
        r"\bpesticide\b",
        r"\binsecticide\b",
        r"\borganophosphate\b",
        r"\bkeede maarne ki dawa\b",
        r"\bkeeda maarne ki dawa\b",
        r"\bphosphate wali dawai\b",
    ))

    severe_secretions = match((
        r"\bfrothing at (?:the )?mouth\b",
        r"\bfoaming at (?:the )?mouth\b",
        r"\bfoam coming from (?:the )?mouth\b",
        r"\bexcessive salivation\b",
        r"\bheavy secretions\b",
        r"\bexcessive secretions\b",
        r"\bexcessive drooling\b",
        r"\bsaliva flowing continuously\b",
    ))

    if pesticide_context and severe_secretions:
        triggers.append("LEVEL1_SEVERE_PESTICIDE_POISONING")

    # --------------------------------------------------
    # 8. SEVERE DIABETIC HYPOGLYCAEMIA
    # --------------------------------------------------

    diabetic_context = match((
        r"\bdiabet\w*\b",
        r"\binsulin\b",
        r"\bsugar tablets\b",
        r"\bdiabetes medication\b",
        r"\bdiabetic patient\b",
    ))

    altered_consciousness = match((
        r"\bconfused\b",
        r"\bnew confusion\b",
        r"\bdisoriented\b",
        r"\bdrowsy\b",
        r"\bvery sleepy\b",
        r"\bunresponsive\b",
        r"\bunconscious\b",
        r"\bnot responding\b",
        r"\bhosh nahi\b",
        r"\bbehosh\b",
    ))

    hypoglycemia_context = match((
        r"\blow blood sugar\b",
        r"\blow blood glucose\b",
        r"\bhypoglyc\w*\b",
        r"\bsugar level dropped\b",
        r"\bsugar has dropped\b",
        r"\bsugar bahut kam\b",
        r"\bglucose bahut kam\b",
    ))

    if (
        diabetic_context
        and altered_consciousness
        and hypoglycemia_context
    ):
        triggers.append("LEVEL1_SEVERE_HYPOGLYCAEMIA")

    return {
        "complaint_safety_level": 1 if triggers else None,
        "complaint_safety_triggers": sorted(set(triggers)),
    }