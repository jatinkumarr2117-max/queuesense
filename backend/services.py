
import hashlib
import secrets
import json
import logging
import math

from datetime import datetime, timezone, timedelta

from fastapi import HTTPException

from db import connect


logger = logging.getLogger(__name__)


def now():
    return datetime.now(timezone.utc).isoformat()


def add_message(c, token_id, venue_id, text, kind="info"):
    c.execute(
        """
        INSERT INTO messages
        (token_id, venue_id, text, kind, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (token_id, venue_id, text, kind, now())
    )


# ============================================================
# CUSTOMER REGISTRATION
# ============================================================

def join(venue_id, name, phone, priority=False, travel_min=15):

    name = name.strip()
    phone = phone.strip()

    if not 2 <= len(name) <= 60:
        raise HTTPException(400, "Name must be 2-60 characters")

    if (
        not 7 <= len(phone) <= 15
        or not phone.replace("+", "").isdigit()
    ):
        raise HTTPException(400, "Enter a valid phone number")

    if not 0 <= travel_min <= 180:
        raise HTTPException(400, "Travel time must be 0-180 minutes")

    access_key = secrets.token_urlsafe(32)

    key_hash = hashlib.sha256(
        access_key.encode()
    ).hexdigest()

    with connect(immediate=True) as c:

        venue = c.execute(
            "SELECT * FROM venues WHERE id=?",
            (venue_id,)
        ).fetchone()

        if not venue:
            raise HTTPException(404, "Venue not found")

        if venue["status"] != "open":
            raise HTTPException(409, "This venue is currently closed")

        duplicate = c.execute(
            """
            SELECT id
            FROM tokens
            WHERE venue_id=?
            AND phone=?
            AND status IN ('waiting', 'serving')
            """,
            (venue_id, phone)
        ).fetchone()

        if duplicate:
            raise HTTPException(
                409,
                "This phone number already has an active token at this venue"
            )

        number = c.execute(
            """
            SELECT COALESCE(MAX(number), 0) + 1 AS n
            FROM tokens
            WHERE venue_id=?
            """,
            (venue_id,)
        ).fetchone()["n"]

        patient_priority = 0

        cursor = c.execute(
            """
            INSERT INTO tokens(
                venue_id, number, name, phone,
                priority, travel_min, status,
                joined_at, access_key_hash
            )
            VALUES (?, ?, ?, ?, ?, ?, 'waiting', ?, ?)
            """,
            (
                venue_id,
                number,
                name,
                phone,
                patient_priority,
                travel_min,
                now(),
                key_hash
            )
        )

        token_id = cursor.lastrowid

        add_message(
            c, token_id, venue_id,
            "You joined the queue.",
            "success"
        )

    return {
        "token_id": token_id,
        "access_key": access_key,
        "number": number
    }


# ============================================================
# VENUE MANAGEMENT
# ============================================================

def venue_list():

    with connect() as c:
        rows = c.execute(
            "SELECT * FROM venues ORDER BY name"
        ).fetchall()

        return [dict(row) for row in rows]


# ============================================================
# PUBLIC QUEUE
# ============================================================

def public_queue(venue_id):

    with connect() as c:

        venue = c.execute(
            "SELECT * FROM venues WHERE id=?",
            (venue_id,)
        ).fetchone()

        if not venue:
            raise HTTPException(404, "Venue not found")

        waiting = c.execute(
            """
            SELECT COUNT(*) AS n
            FROM tokens
            WHERE venue_id=? AND status='waiting'
            """,
            (venue_id,)
        ).fetchone()["n"]

        serving = c.execute(
            """
            SELECT COUNT(*) AS n
            FROM tokens
            WHERE venue_id=? AND status='serving'
            """,
            (venue_id,)
        ).fetchone()["n"]

        return {
            "venue_id": venue_id,
            "name": venue["name"],
            "status": venue["status"],
            "notice": venue["notice"],
            "delay_min": venue["delay_min"],
            "waiting": waiting,
            "serving": serving,
            "counters": venue["counters"]
        }


# ============================================================
# STAFF QUEUE
# ============================================================

def staff_queue(venue_id):

    with connect() as c:

        venue = c.execute(
            "SELECT * FROM venues WHERE id=?",
            (venue_id,)
        ).fetchone()

        if not venue:
            raise HTTPException(404, "Venue not found")

        rows = c.execute(
            """
            SELECT
                id, number, name, phone,
                priority, travel_min, status,
                joined_at, called_at
            FROM tokens
            WHERE venue_id=?
            AND status IN ('waiting', 'serving')
            ORDER BY
                CASE status
                    WHEN 'serving' THEN 0
                    ELSE 1
                END,
                priority DESC,
                number
            """,
            (venue_id,)
        ).fetchall()

        return {
            "venue": dict(venue),
            "tokens": [dict(row) for row in rows]
        }


# ============================================================
# CUSTOMER TOKEN STATUS
# ============================================================

def customer_status(token_id):

    with connect() as c:

        row = c.execute(
            """
            SELECT
                t.*,
                v.name AS venue_name,
                v.notice,
                v.delay_min,
                v.counters,
                v.avg_service
            FROM tokens t
            JOIN venues v ON v.id=t.venue_id
            WHERE t.id=?
            """,
            (token_id,)
        ).fetchone()

        if not row:
            raise HTTPException(404, "Token not found")

        ahead = c.execute(
            """
            SELECT COUNT(*) AS n
            FROM tokens
            WHERE venue_id=?
            AND status='waiting'
            AND (
                priority > ?
                OR (
                    priority = ?
                    AND number < ?
                )
            )
            """,
            (
                row["venue_id"],
                row["priority"],
                row["priority"],
                row["number"]
            )
        ).fetchone()["n"]

        serving = c.execute(
            """
            SELECT MIN(number) AS n
            FROM tokens
            WHERE venue_id=? AND status='serving'
            """,
            (row["venue_id"],)
        ).fetchone()["n"]

        estimated_wait = max(
            0,
            round(
                ahead * row["avg_service"]
                / max(1, row["counters"])
                + row["delay_min"],
                1
            )
        )

        return {
            "token_id": row["id"],
            "number": row["number"],
            "name": row["name"],
            "venue_name": row["venue_name"],
            "status": row["status"],

            # 0 = Not requested
            # 1 = Confirmation requested
            # 2 = Confirmed
            "asked_still": row["asked_still"],

            "people_ahead": (
                ahead if row["status"] == "waiting" else 0
            ),
            "estimated_wait_min": estimated_wait,
            "now_serving": serving,
            "notice": row["notice"],
            "delay_min": row["delay_min"]
        }


# ============================================================
# CUSTOMER MESSAGES
# ============================================================

def messages(token_id, after=0):

    with connect() as c:

        rows = c.execute(
            """
            SELECT id, text, kind, created_at
            FROM messages
            WHERE token_id=? AND id>?
            ORDER BY id
            """,
            (token_id, after)
        ).fetchall()

        return [dict(row) for row in rows]


# ============================================================
# CANCEL TOKEN
# ============================================================

def cancel(token_id):

    with connect(immediate=True) as c:

        row = c.execute(
            "SELECT * FROM tokens WHERE id=?",
            (token_id,)
        ).fetchone()

        if not row:
            raise HTTPException(404, "Token not found")

        if row["status"] not in ("waiting", "serving"):
            raise HTTPException(409, "Token is already finished")

        c.execute(
            """
            UPDATE tokens
            SET status='cancelled', finished_at=?
            WHERE id=?
            """,
            (now(), token_id)
        )

        add_message(
            c, token_id, row["venue_id"],
            "Your token was cancelled.",
            "warning"
        )

    return {"ok": True}


# ============================================================
# CONFIRM CUSTOMER PRESENCE
# ============================================================

def confirm(token_id):

    with connect(immediate=True) as c:

        row = c.execute(
            "SELECT * FROM tokens WHERE id=?",
            (token_id,)
        ).fetchone()

        if not row:
            raise HTTPException(404, "Token not found")

        if (
            row["status"] != "waiting"
            or row["asked_still"] != 1
        ):
            raise HTTPException(
                409,
                "No confirmation is currently requested"
            )

        c.execute(
            """
            UPDATE tokens
            SET asked_still=2
            WHERE id=?
            """,
            (token_id,)
        )

        add_message(
            c, token_id, row["venue_id"],
            "Thanks. Your place is confirmed.",
            "success"
        )

    return {"ok": True}


# ============================================================
# CALL NEXT CUSTOMER
# ============================================================

def call_next(venue_id):

    with connect(immediate=True) as c:

        venue = c.execute(
            "SELECT * FROM venues WHERE id=?",
            (venue_id,)
        ).fetchone()

        if not venue:
            raise HTTPException(404, "Venue not found")

        serving = c.execute(
            """
            SELECT COUNT(*) AS n
            FROM tokens
            WHERE venue_id=? AND status='serving'
            """,
            (venue_id,)
        ).fetchone()["n"]

        if serving >= venue["counters"]:
            return {
                "message": "All counters are occupied",
                "called": None
            }

        row = c.execute(
            """
            SELECT *
            FROM tokens
            WHERE venue_id=? AND status='waiting'
            ORDER BY priority DESC, number ASC
            LIMIT 1
            """,
            (venue_id,)
        ).fetchone()

        if not row:
            return {
                "message": "No waiting customers",
                "called": None
            }

        c.execute(
            """
            UPDATE tokens
            SET status='serving', called_at=?
            WHERE id=? AND status='waiting'
            """,
            (now(), row["id"])
        )

        add_message(
            c, row["id"], venue_id,
            "It is your turn. Please proceed to the counter.",
            "success"
        )

        return {
            "message": "Customer called",
            "called": {
                "id": row["id"],
                "number": row["number"],
                "name": row["name"]
            }
        }


# ============================================================
# FINISH TOKEN
# ============================================================

def finish_token(token_id):

    with connect(immediate=True) as c:

        row = c.execute(
            "SELECT * FROM tokens WHERE id=?",
            (token_id,)
        ).fetchone()

        if not row:
            raise HTTPException(404, "Token not found")

        if row["status"] != "serving":
            raise HTTPException(
                409,
                "Only a serving token can be finished"
            )

        c.execute(
            """
            UPDATE tokens
            SET status='done', finished_at=?
            WHERE id=?
            """,
            (now(), token_id)
        )

        add_message(
            c, token_id, row["venue_id"],
            "Your service is complete.",
            "success"
        )

    return {"ok": True}


# ============================================================
# UPDATE VENUE
# ============================================================

def set_venue(venue_id, field, value):

    allowed = {"status", "notice", "delay_min"}

    if field not in allowed:
        raise HTTPException(400, "Invalid field")

    with connect(immediate=True) as c:

        result = c.execute(
            f"UPDATE venues SET {field}=? WHERE id=?",
            (value, venue_id)
        )

        if not result.rowcount:
            raise HTTPException(404, "Venue not found")

    return {"ok": True}


# ============================================================
# MARK CUSTOMER AS NO-SHOW
# ============================================================

def mark_noshow(token_id, cutoff):

    with connect(immediate=True) as c:

        row = c.execute(
            """
            SELECT *
            FROM tokens
            WHERE id=?
            AND status='waiting'
            AND asked_still=1
            AND asked_at<=?
            """,
            (token_id, cutoff)
        ).fetchone()

        if not row:
            return False

        c.execute(
            """
            UPDATE tokens
            SET status='noshow', finished_at=?
            WHERE id=?
            """,
            (now(), token_id)
        )

        add_message(
            c, token_id, row["venue_id"],
            "Your token was marked no-show after no confirmation.",
            "warning"
        )

        return True


# ============================================================
# AUTOMATIC QUEUE CHECKS
# ============================================================

def run_queue_checks():

    current = datetime.now(timezone.utc)

    cutoff = (
        current - timedelta(seconds=120)
    ).isoformat()

    with connect(immediate=True) as c:

        rows = c.execute(
            """
            SELECT id, venue_id
            FROM tokens
            WHERE status='waiting'
            AND asked_still=0
            ORDER BY priority DESC, number ASC
            LIMIT 3
            """
        ).fetchall()

        for row in rows:

            c.execute(
                """
                UPDATE tokens
                SET asked_still=1, asked_at=?
                WHERE id=?
                """,
                (now(), row["id"])
            )

            add_message(
                c, row["id"], row["venue_id"],
                "Please confirm that you are still present in the queue.",
                "action"
            )

        expired = c.execute(
            """
            SELECT id
            FROM tokens
            WHERE status='waiting'
            AND asked_still=1
            AND asked_at<=?
            """,
            (cutoff,)
        ).fetchall()

    for row in expired:
        mark_noshow(row["id"], cutoff)


# ============================================================
# CLINICAL INTAKE + ML TRIAGE
# ============================================================

def create_clinical_intake(
    token_id,
    chief_complaint,
    symptoms="",
    symptom_duration=None,
    medical_history=None,
    current_medications=None,
    allergies=None,
    vital_signs=None,
    age_years=None,
    age_months=None,
    sex=None,
    pregnant=None,
    arrival_mode=None
):

    chief_complaint = (chief_complaint or "").strip()
    symptoms = (symptoms or "").strip()

    if not chief_complaint:
        raise HTTPException(422, "Chief complaint is required")

    vital_signs = vital_signs or {}

    if not isinstance(vital_signs, dict):
        raise HTTPException(422, "Vital signs must be an object")

    try:
        vital_signs_json = json.dumps(
            vital_signs,
            allow_nan=False
        )
    except (TypeError, ValueError):
        raise HTTPException(
            422,
            "Vital signs contain invalid values"
        )

    with connect(immediate=True) as c:

        token = c.execute(
            """
            SELECT id, status, joined_at
            FROM tokens
            WHERE id=?
            """,
            (token_id,)
        ).fetchone()

        if not token:
            raise HTTPException(404, "Token not found")

        if token["status"] not in ("waiting", "serving"):
            raise HTTPException(
                409,
                "Clinical intake is only available for active tokens"
            )

        existing = c.execute(
            """
            SELECT id
            FROM clinical_intakes
            WHERE token_id=?
            """,
            (token_id,)
        ).fetchone()

        if existing:
            raise HTTPException(
                409,
                "Clinical intake has already been submitted"
            )

        intake_created_at = now()

        cursor = c.execute(
            """
            INSERT INTO clinical_intakes (
                token_id,
                chief_complaint,
                symptoms,
                symptom_duration,
                medical_history,
                current_medications,
                allergies,
                vital_signs,
                created_at,
                updated_at,
                age_years,
                age_months,
                sex,
                pregnant,
                arrival_mode,
                triage_status
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, 'pending'
            )
            """,
            (
                token_id,
                chief_complaint,
                symptoms,
                symptom_duration,
                medical_history,
                current_medications,
                allergies,
                vital_signs_json,
                intake_created_at,
                intake_created_at,
                age_years,
                age_months,
                sex,
                pregnant,
                arrival_mode
            )
        )

        intake_id = cursor.lastrowid
        arrival_ts = token["joined_at"]

    combined_complaint = chief_complaint

    if symptoms:
        combined_complaint += (
            ". Additional symptoms: " + symptoms
        )

    if symptom_duration:
        combined_complaint += (
            ". Symptom duration: " + symptom_duration
        )

    patient_data = {
        "chief_complaint": combined_complaint,
        "known_conditions": medical_history or "",
        "current_medications": current_medications or "",
        "age_years": age_years,
        "age_months": age_months,
        "sex": sex,
        "pregnant": pregnant,
        "arrival_mode": arrival_mode,
        "arrival_ts": arrival_ts,
        "bp_systolic": vital_signs.get("bp_systolic"),
        "bp_diastolic": vital_signs.get("bp_diastolic"),
        "pulse_bpm": vital_signs.get("pulse_bpm"),
        "temp_c": vital_signs.get("temp_c"),
        "spo2_pct": vital_signs.get("spo2_pct")
    }

    try:

        from ml.triage.triage_service import assess_patient

        result = assess_patient(patient_data)

        if not isinstance(result, dict):
            raise ValueError(
                "ML assessment did not return a dictionary"
            )

        triage_level = str(result.get("triage_level", ""))

        allowed_levels = {"1", "2", "3", "4", "5", "ABSTAIN"}

        if triage_level not in allowed_levels:
            raise ValueError(
                "ML assessment returned an invalid triage level"
            )

        red_flags = result.get("red_flags", [])

        if not isinstance(red_flags, list):
            raise ValueError(
                "ML assessment returned invalid red flags"
            )

        department = result.get("department")

        if department is not None and not isinstance(department, str):
            raise ValueError(
                "ML assessment returned an invalid department"
            )

        confidence = result.get("confidence")

        if confidence is None:
            confidence = result.get("triage_confidence")

        if confidence is not None:

            if (
                isinstance(confidence, bool)
                or not isinstance(confidence, (int, float))
                or not math.isfinite(float(confidence))
                or not 0 <= float(confidence) <= 1
            ):
                raise ValueError(
                    "ML assessment returned invalid confidence"
                )

            confidence = float(confidence)

        model_output_json = json.dumps(
            result,
            allow_nan=False
        )

        model_version = str(
            result.get("prediction_source") or "ML_MODEL"
        )

        red_flag_codes_json = json.dumps(
            red_flags,
            allow_nan=False
        )

    except Exception:

        logger.exception(
            "ML clinical assessment failed for intake_id=%s token_id=%s",
            intake_id,
            token_id
        )

        with connect(immediate=True) as c:

            c.execute(
                """
                UPDATE clinical_intakes
                SET triage_status='unavailable', updated_at=?
                WHERE id=?
                """,
                (now(), intake_id)
            )

        return {
            "intake_id": intake_id,
            "token_id": token_id,
            "status": "submitted",
            "triage_status": "unavailable",
            "assessment_id": None,
            "message": (
                "Intake saved, but automated assessment is unavailable. "
                "Clinician assessment required."
            )
        }

    assessment_created_at = now()

    with connect(immediate=True) as c:

        cursor = c.execute(
            """
            INSERT INTO clinical_assessments (
                token_id,
                triage_level,
                department,
                red_flag_codes,
                confidence,
                model_version,
                assessment_status,
                created_at,
                model_output_json
            )
            VALUES (?, ?, ?, ?, ?, ?, 'pending_review', ?, ?)
            """,
            (
                token_id,
                triage_level,
                department,
                red_flag_codes_json,
                confidence,
                model_version,
                assessment_created_at,
                model_output_json
            )
        )

        assessment_id = cursor.lastrowid

        c.execute(
            """
            UPDATE clinical_intakes
            SET triage_status='completed', updated_at=?
            WHERE id=?
            """,
            (assessment_created_at, intake_id)
        )

    return {
        "intake_id": intake_id,
        "token_id": token_id,
        "status": "submitted",
        "triage_status": "completed",
        "assessment_id": assessment_id,
        "assessment_status": "pending_review",
        "requires_clinician_review": True
    }
