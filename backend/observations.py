"""Append-only patient observations and clinician-acknowledged staff concerns.

This module records measurements and staff-reported concerns. It does not
interpret vital signs, diagnose, or autonomously predict deterioration.
"""
import json
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException

from db import connect
from clinical_validation import validate_vital_signs


def _now():
    return datetime.now(timezone.utc).isoformat()


def record_observation(token_id, vital_signs, note, staff_concern, concern_note, actor_role):
    cleaned = validate_vital_signs(vital_signs or {})
    note = str(note or "").strip()
    concern_note = str(concern_note or "").strip()

    if not cleaned and not note:
        raise HTTPException(400, "Provide at least one observation or a note")
    if staff_concern and not concern_note:
        raise HTTPException(400, "Explain the staff concern before raising an escalation")
    if len(note) > 1000 or len(concern_note) > 1000:
        raise HTTPException(400, "Observation notes must be 1000 characters or fewer")

    observed_at = _now()
    observation_id = str(uuid4())
    with connect(immediate=True) as connection:
        token = connection.execute(
            "SELECT id, number, name, status FROM tokens WHERE id=?",
            (str(token_id),),
        ).fetchone()
        if not token:
            raise HTTPException(404, "Patient token not found")
        if token["status"] not in {"waiting", "serving"}:
            raise HTTPException(409, "Observations can only be added while the patient is waiting or being served")

        connection.execute(
            """
            INSERT INTO patient_observations
            (id, token_id, observed_at, actor_role, vital_signs_json,
             note, staff_concern, concern_note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                observation_id, str(token_id), observed_at, actor_role,
                json.dumps(cleaned, ensure_ascii=False), note,
                1 if staff_concern else 0, concern_note,
            ),
        )

    return {
        "id": observation_id,
        "token_id": str(token_id),
        "token_number": token["number"],
        "patient_name": token["name"],
        "status": token["status"],
        "observed_at": observed_at,
        "actor_role": actor_role,
        "vital_signs": cleaned,
        "note": note,
        "staff_concern": bool(staff_concern),
        "concern_note": concern_note,
        "acknowledged": False,
        "message": "Observation saved. Measurements are recorded without automated clinical interpretation.",
    }


def observation_watch(limit=100):
    limit = max(1, min(int(limit), 200))
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT o.*, t.number AS token_number, t.name AS patient_name,
                   t.status AS patient_status
            FROM patient_observations o
            JOIN tokens t ON t.id=o.token_id
            WHERE t.status IN ('waiting', 'serving')
            ORDER BY
                CASE WHEN o.staff_concern=1 AND o.acknowledged_at IS NULL THEN 0 ELSE 1 END,
                o.observed_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    items = []
    for row in rows:
        item = dict(row)
        item["vital_signs"] = json.loads(item.pop("vital_signs_json") or "{}")
        item["staff_concern"] = bool(item["staff_concern"])
        item["acknowledged"] = bool(item["acknowledged_at"])
        items.append(item)

    return {
        "count": len(items),
        "items": items,
        "monitoring_mode": "staff_recorded_observations_and_manual_escalations",
        "automated_deterioration_detection": False,
        "message": "This watch lists recorded observations and staff-raised concerns. It does not interpret measurements or replace clinical reassessment.",
    }


def acknowledge_observation(observation_id, actor_role):
    acknowledged_at = _now()
    with connect(immediate=True) as connection:
        row = connection.execute(
            "SELECT id, staff_concern, acknowledged_at FROM patient_observations WHERE id=?",
            (str(observation_id),),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Observation not found")
        if not row["staff_concern"]:
            raise HTTPException(400, "Only staff-raised concerns can be acknowledged here")
        if row["acknowledged_at"]:
            raise HTTPException(409, "This concern has already been acknowledged")
        connection.execute(
            """
            UPDATE patient_observations
            SET acknowledged_at=?, acknowledged_by=?
            WHERE id=? AND acknowledged_at IS NULL
            """,
            (acknowledged_at, actor_role, str(observation_id)),
        )

    return {
        "id": str(observation_id),
        "acknowledged": True,
        "acknowledged_at": acknowledged_at,
        "acknowledged_by": actor_role,
        "message": "Staff-reported concern acknowledged. Follow the hospital's reassessment and escalation protocol.",
    }
