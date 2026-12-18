
import hashlib
import json
import secrets
import uuid

from datetime import datetime, timezone, timedelta

from fastapi import HTTPException

from db import connect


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



def table_columns(c, table_name):
    return {
        row["name"]
        for row in c.execute(f"PRAGMA table_info({table_name})").fetchall()
    }


def _primary_key_info(c, table_name):
    rows = c.execute(f"PRAGMA table_info({table_name})").fetchall()
    return next((row for row in rows if row["pk"] == 1), None)


def write_clinical_audit(
    c, assessment_id, action, actor_role, details, created_at,
    previous_triage_level=None, new_triage_level=None
):
    columns = table_columns(c, "clinical_assessment_audit")

    if {"actor_role", "details_json"}.issubset(columns):
        c.execute(
            """
            INSERT INTO clinical_assessment_audit(
                assessment_id, action, actor_role, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                assessment_id, action, actor_role,
                json.dumps(details, ensure_ascii=False), created_at
            )
        )
        return

    # Backward compatibility for databases created by the earlier schema.
    values = {
        "assessment_id": assessment_id,
        "action": action,
        "clinician_id": actor_role,
        "previous_triage_level": previous_triage_level,
        "new_triage_level": new_triage_level,
        "reason": (
            details.get("override_reason")
            or details.get("reviewer_note")
            or json.dumps(details, ensure_ascii=False)
        ),
        "created_at": created_at,
    }
    fields = [key for key in values if key in columns]
    if not fields:
        raise RuntimeError("Unsupported clinical assessment audit schema")
    sql = (
        "INSERT INTO clinical_assessment_audit ("
        + ", ".join(fields)
        + ") VALUES ("
        + ", ".join("?" for _ in fields)
        + ")"
    )
    c.execute(sql, [values[field] for field in fields])


def join(venue_id, name, phone, priority=False, travel_min=15):
    # Legacy venues remain readable for existing tokens, but cannot receive
    # new registrations after the project moved to the single hospital venue.
    if venue_id != "govt-hospital-hyderabad":
        raise HTTPException(404, "This venue is not accepting new registrations")

    name = name.strip()
    phone = phone.strip()

    if not 2 <= len(name) <= 60:
        raise HTTPException(400, "Name must be 2-60 characters")
    if not 7 <= len(phone) <= 15 or not phone.replace("+", "").isdigit():
        raise HTTPException(400, "Enter a valid phone number")
    if not 0 <= travel_min <= 180:
        raise HTTPException(400, "Travel time must be 0-180 minutes")

    access_key = secrets.token_urlsafe(32)
    key_hash = hashlib.sha256(access_key.encode()).hexdigest()

    with connect(immediate=True) as c:
        venue = c.execute(
            "SELECT * FROM venues WHERE id=?", (venue_id,)
        ).fetchone()
        if not venue:
            raise HTTPException(404, "Venue not found")
        if venue["status"] != "open":
            raise HTTPException(409, "This venue is currently closed")

        duplicate = c.execute(
            """
            SELECT id FROM tokens
            WHERE venue_id=? AND phone=?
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
            "SELECT COALESCE(MAX(number), 0) + 1 AS n FROM tokens WHERE venue_id=?",
            (venue_id,)
        ).fetchone()["n"]

        pk = _primary_key_info(c, "tokens")
        if pk and str(pk["type"]).upper() == "INTEGER":
            cursor = c.execute(
                """
                INSERT INTO tokens(
                    venue_id, number, name, phone, priority, travel_min,
                    status, joined_at, access_key_hash
                ) VALUES (?, ?, ?, ?, ?, ?, 'waiting', ?, ?)
                """,
                (
                    venue_id, number, name, phone, int(priority),
                    travel_min, now(), key_hash
                )
            )
            token_id = cursor.lastrowid
        else:
            token_id = str(uuid.uuid4())
            c.execute(
                """
                INSERT INTO tokens(
                    id, venue_id, number, name, phone, priority, travel_min,
                    status, joined_at, access_key_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'waiting', ?, ?)
                """,
                (
                    token_id, venue_id, number, name, phone, int(priority),
                    travel_min, now(), key_hash
                )
            )

        add_message(c, token_id, venue_id, "You joined the queue.", "success")

    return {"token_id": token_id, "access_key": access_key, "number": number}

def venue_list():
    # Keep legacy venues in SQLite for historical token/message references,
    # but expose only the configured Government Hospital for new UI sessions.
    with connect() as c:
        rows = c.execute(
            """
            SELECT * FROM venues
            WHERE id = ?
            ORDER BY name
            """,
            ("govt-hospital-hyderabad",)
        ).fetchall()

        return [dict(row) for row in rows]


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
                t.id, t.number, t.name, t.phone,
                t.priority, t.travel_min, t.status,
                t.joined_at, t.called_at,
                ca.triage_level,
                ca.department,
                ca.red_flag_codes,
                ca.assessment_status AS clinical_status
            FROM tokens t
            LEFT JOIN clinical_assessments ca
                ON ca.id = (
                    SELECT a.id
                    FROM clinical_assessments a
                    WHERE a.token_id = t.id
                    ORDER BY a.created_at DESC
                    LIMIT 1
                )
            WHERE t.venue_id=?
              AND t.status IN ('waiting', 'serving')
            ORDER BY
                CASE t.status WHEN 'serving' THEN 0 ELSE 1 END,
                CASE
                    WHEN ca.assessment_status = 'pending_review' THEN 0
                    WHEN ca.assessment_status = 'reviewed' THEN 1
                    ELSE 2
                END ASC,
                CASE
                    WHEN ca.assessment_status = 'reviewed'
                    THEN CAST(ca.triage_level AS INTEGER)
                    ELSE 6
                END ASC,
                t.priority DESC,
                t.number ASC
            """,
            (venue_id,)
        ).fetchall()

        tokens = [dict(row) for row in rows]
        for token in tokens:
            if token.get("clinical_status") != "reviewed":
                token["triage_level"] = None
                token["red_flag_codes"] = []
            else:
                if token.get("triage_level") is not None:
                    token["triage_level"] = int(token["triage_level"])
                try:
                    token["red_flag_codes"] = json.loads(
                        token.get("red_flag_codes") or "[]"
                    )
                except (TypeError, ValueError):
                    token["red_flag_codes"] = []

        pending_review_count = sum(
            1 for token in tokens
            if token.get("status") == "waiting"
            and token.get("clinical_status") == "pending_review"
        )
        return {
            "venue": dict(venue),
            "tokens": tokens,
            "pending_review_count": pending_review_count
        }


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
                v.avg_service,
                COALESCE((
                    SELECT CASE
                        WHEN a.assessment_status = 'pending_review' THEN 0
                        WHEN a.assessment_status = 'reviewed'
                        THEN CAST(a.triage_level AS INTEGER)
                        ELSE 6
                    END
                    FROM clinical_assessments a
                    WHERE a.token_id = t.id
                    ORDER BY a.created_at DESC
                    LIMIT 1
                ), 6) AS clinical_rank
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
            FROM tokens t
            WHERE t.venue_id=?
              AND t.status='waiting'
              AND (
                COALESCE((
                    SELECT CASE
                        WHEN a.assessment_status = 'pending_review' THEN 0
                        WHEN a.assessment_status = 'reviewed'
                        THEN CAST(a.triage_level AS INTEGER)
                        ELSE 6
                    END
                    FROM clinical_assessments a
                    WHERE a.token_id = t.id
                    ORDER BY a.created_at DESC
                    LIMIT 1
                ), 6) < ?
                OR (
                    COALESCE((
    SELECT CASE
                        WHEN a.assessment_status = 'pending_review' THEN 0
                        WHEN a.assessment_status = 'reviewed'
                        THEN CAST(a.triage_level AS INTEGER)
                        ELSE 6
                    END
                    FROM clinical_assessments a
                    WHERE a.token_id = t.id
                    ORDER BY a.created_at DESC
                    LIMIT 1
                    ), 6) = ?
                    AND (
                        t.priority > ?
                        OR (t.priority = ? AND t.number < ?)
                    )
                )
              )
            """,
            (
                row["venue_id"],
                row["clinical_rank"],
                row["clinical_rank"],
                row["priority"],
                row["priority"],
                row["number"]
            )
        ).fetchone()["n"]

        serving = c.execute(
            """
            SELECT MIN(number) AS n
            FROM tokens
            WHERE venue_id=?
            AND status='serving'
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
            "clinical_priority": (
                row["clinical_rank"]
                if 1 <= row["clinical_rank"] <= 5
                else None
            ),
            "people_ahead": ahead if row["status"] == "waiting" else 0,
            "estimated_wait_min": estimated_wait,
            "now_serving": serving,
            "notice": row["notice"],
            "delay_min": row["delay_min"]
        }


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


def cancel(token_id):
    with connect(immediate=True) as c:
        row = c.execute(
            "SELECT * FROM tokens WHERE id=?",
            (token_id,)
        ).fetchone()

        if not row:
            raise HTTPException(404, "Token not found")

        if row["status"] not in ("waiting", "serving"):
            raise HTTPException(
                409,
                "Token is already finished"
            )

        c.execute(
            """
            UPDATE tokens
            SET status='cancelled', finished_at=?
            WHERE id=?
            """,
            (now(), token_id)
        )

        add_message(
            c,
            token_id,
            row["venue_id"],
            "Your token was cancelled.",
            "warning"
        )

    return {"ok": True}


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
            c,
            token_id,
            row["venue_id"],
            "Thanks. Your place is confirmed.",
            "success"
        )

    return {"ok": True}


def call_next(venue_id, department=None):
    with connect(immediate=True) as c:
        venue = c.execute(
            "SELECT * FROM venues WHERE id=?",
            (venue_id,)
        ).fetchone()

        if not venue:
            raise HTTPException(404, "Venue not found")

        pending_review_count = c.execute(
            """
            SELECT COUNT(*) AS n
            FROM tokens t
            JOIN clinical_assessments a
              ON a.id = (
                  SELECT latest.id
                  FROM clinical_assessments latest
                  WHERE latest.token_id = t.id
                  ORDER BY latest.created_at DESC
                  LIMIT 1
              )
            WHERE t.venue_id=?
              AND t.status='waiting'
              AND a.assessment_status='pending_review'
            """,
            (venue_id,)
        ).fetchone()["n"]
        if pending_review_count:
            return {
                "called": None,
                "pending_reviews": pending_review_count,
                "message": (
                    f"{pending_review_count} patient(s) are awaiting clinician review. "
                    "Complete clinical review before calling the next patient."
                )
            }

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
            SELECT t.*
            FROM tokens t
            WHERE t.venue_id=? AND t.status='waiting'
              AND (
                  ? IS NULL
                  OR COALESCE((
                      SELECT a.department
                      FROM clinical_assessments a
                      WHERE a.token_id=t.id
                      ORDER BY a.created_at DESC
                      LIMIT 1
                  ), 'Unassigned')=?
              )
            ORDER BY
                COALESCE((
                    SELECT CASE
                        WHEN a.assessment_status = 'pending_review' THEN 0
                        WHEN a.assessment_status = 'reviewed'
                        THEN CAST(a.triage_level AS INTEGER)
                        ELSE 6
                    END
                    FROM clinical_assessments a
                    WHERE a.token_id = t.id
                    ORDER BY a.created_at DESC
                    LIMIT 1
                ), 6) ASC,
                t.priority DESC,
                t.number ASC
            LIMIT 1
            """,
            (venue_id, department, department)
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
            WHERE id=?
            """,
            (now(), row["id"])
        )

        add_message(
            c,
            row["id"],
            venue_id,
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
            c,
            token_id,
            row["venue_id"],
            "Your service is complete.",
            "success"
        )

    return {"ok": True}


def set_venue(venue_id, field, value):
    allowed = {
        "status",
        "notice",
        "delay_min"
    }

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
            c,
            token_id,
            row["venue_id"],
            "Your token was marked no-show after no confirmation.",
            "warning"
        )

        return True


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
                c,
                row["id"],
                row["venue_id"],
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


# ---------------------------------------------------------------------------
# CLINICAL INTAKE AND HUMAN REVIEW
# The hackathon triage primer and baseline are synthetic and explicitly
# not for clinical use. Intake is stored for qualified human assessment.
# No automated triage level is generated by this service.
# ---------------------------------------------------------------------------


def create_clinical_intake(token_id, intake):
    from clinical_validation import intake_quality, validate_vital_signs

    intake = dict(intake)
    intake["vital_signs"] = validate_vital_signs(intake.get("vital_signs") or {})
    quality = intake_quality(intake)

    with connect(immediate=True) as c:
        token = c.execute(
            "SELECT id, venue_id FROM tokens WHERE id=?", (token_id,)
        ).fetchone()
        if not token:
            raise HTTPException(404, "Patient token not found")

        existing = c.execute(
            """
            SELECT id FROM clinical_assessments
            WHERE token_id=? AND assessment_status='pending_review'
            ORDER BY created_at DESC LIMIT 1
            """,
            (token_id,)
        ).fetchone()
        if existing:
            raise HTTPException(
                409,
                "This patient already has an intake awaiting clinician review"
            )

        columns = table_columns(c, "clinical_assessments")
        pk = _primary_key_info(c, "clinical_assessments")
        triage_meta = next(
            (
                row for row in c.execute(
                    "PRAGMA table_info(clinical_assessments)"
                ).fetchall()
                if row["name"] == "triage_level"
            ),
            None
        )
        # Legacy databases require the explicit ABSTAIN sentinel; the current
        # schema allows NULL. Neither value represents a clinical priority.
        triage_value = "ABSTAIN" if triage_meta and triage_meta["notnull"] else None
        timestamp = now()

        values = {
            "token_id": token_id,
            "intake_json": json.dumps(intake, ensure_ascii=False),
            "assessment_status": "pending_review",
            "triage_level": triage_value,
            "department": None,
            "red_flag_codes": "[]",
            "created_at": timestamp,
            "updated_at": timestamp,
        }
        fields = [key for key in values if key in columns]

        if pk and str(pk["type"]).upper() == "INTEGER":
            cursor = c.execute(
                "INSERT INTO clinical_assessments ("
                + ", ".join(fields)
                + ") VALUES ("
                + ", ".join("?" for _ in fields)
                + ")",
                [values[field] for field in fields]
            )
            assessment_id = cursor.lastrowid
        else:
            assessment_id = str(uuid.uuid4())
            values["id"] = assessment_id
            fields = ["id"] + fields
            c.execute(
                "INSERT INTO clinical_assessments ("
                + ", ".join(fields)
                + ") VALUES ("
                + ", ".join("?" for _ in fields)
                + ")",
                [values[field] for field in fields]
            )

        write_clinical_audit(
            c, assessment_id, "intake_submitted", "patient",
            {"intake_quality": quality}, timestamp
        )
        add_message(
            c, token_id, token["venue_id"],
            "Your clinical intake was submitted for clinician review.",
            "success"
        )

    return {
        "assessment_id": assessment_id,
        "token_id": token_id,
        "assessment_status": "pending_review",
        "triage_level": None,
        "intake_quality": quality,
        "message": "Intake saved. A qualified clinician must assess the patient."
    }

def list_clinical_assessments(status="pending_review"):
    with connect() as c:
        rows = c.execute(
            """
            SELECT a.id, a.token_id, a.assessment_status,
                   a.triage_level, a.department, a.created_at,
                   t.number AS token_number, t.name AS patient_name,
                   t.venue_id
            FROM clinical_assessments a
            JOIN tokens t ON t.id=a.token_id
            WHERE (? = 'all' OR a.assessment_status = ?)
            ORDER BY a.created_at ASC
            """,
            (status, status)
        ).fetchall()
        result = [dict(row) for row in rows]
        for item in result:
            if item["assessment_status"] != "reviewed":
                item["triage_level"] = None
            elif item["triage_level"] is not None:
                item["triage_level"] = int(item["triage_level"])
        return result


def get_clinical_assessment(assessment_id):
    with connect() as c:
        row = c.execute(
            """
            SELECT a.*, t.number AS token_number,
                   t.name AS patient_name, t.venue_id
            FROM clinical_assessments a
            JOIN tokens t ON t.id=a.token_id
            WHERE a.id=?
            """,
            (assessment_id,)
        ).fetchone()
        if not row:
            raise HTTPException(404, "Assessment not found")
        result = dict(row)
        result["intake"] = json.loads(result.pop("intake_json") or "{}")
        from clinical_validation import intake_quality
        result["intake_quality"] = intake_quality(result["intake"])
        result["red_flag_codes"] = json.loads(result.get("red_flag_codes") or "[]")
        if result.get("assessment_status") != "reviewed":
            result["triage_level"] = None
        elif result.get("triage_level") is not None:
            result["triage_level"] = int(result["triage_level"])
        return result


def review_clinical_assessment(
    assessment_id, triage_level, department, red_flag_codes,
    reviewer_note, override_reason, actor_role, model_suggestion=None
):
    if triage_level not in (1, 2, 3, 4, 5):
        raise HTTPException(400, "Triage level must be between 1 and 5")
    if not department or len(department) > 100:
        raise HTTPException(400, "A valid department is required")
    if len(reviewer_note) > 2000 or len(override_reason) > 1000:
        raise HTTPException(400, "Review text is too long")

    # When the clinician changes a concrete model suggestion, require a
    # documented reason. The suggestion itself is retained in the audit event.
    if isinstance(model_suggestion, dict) and not model_suggestion.get("abstained"):
        suggested_level = model_suggestion.get("triage_level")
        suggested_department = model_suggestion.get("department")
        changed = (
            (suggested_level is not None and int(suggested_level) != triage_level)
            or (
                suggested_department
                and str(suggested_department) != department
            )
        )
        if changed and not override_reason.strip():
            raise HTTPException(
                400,
                "Record an override reason when changing the AI suggestion"
            )

    flags = sorted(set(
        str(x).strip().upper()
        for x in red_flag_codes
        if str(x).strip()
    ))
    if len(flags) > 30:
        raise HTTPException(400, "Too many red-flag codes")

    with connect(immediate=True) as c:
        row = c.execute(
            "SELECT * FROM clinical_assessments WHERE id=?", (assessment_id,)
        ).fetchone()
        if not row:
            raise HTTPException(404, "Assessment not found")
        if row["assessment_status"] == "reviewed":
            raise HTTPException(409, "Assessment has already been reviewed")

        timestamp = now()
        columns = table_columns(c, "clinical_assessments")
        values = {
            "assessment_status": "reviewed",
            "triage_level": triage_level,
            "department": department,
            "red_flag_codes": json.dumps(flags),
            "reviewer_role": actor_role,
            "reviewer_note": reviewer_note,
            "override_reason": override_reason,
            "reviewed_by": actor_role,
            "reviewed_at": timestamp,
            "updated_at": timestamp,
        }
        fields = [key for key in values if key in columns]
        assignments = ", ".join(field + "=?" for field in fields)
        c.execute(
            "UPDATE clinical_assessments SET " + assignments + " WHERE id=?",
            [values[field] for field in fields] + [assessment_id]
        )

        details = {
            "triage_level": triage_level,
            "department": department,
            "red_flag_codes": flags,
            "reviewer_note": reviewer_note,
            "override_reason": override_reason,
            "model_suggestion": model_suggestion,
        }
        previous = row["triage_level"]
        if previous == "ABSTAIN":
            previous = None
        write_clinical_audit(
            c, assessment_id, "clinician_reviewed", actor_role, details,
            timestamp, previous_triage_level=previous,
            new_triage_level=triage_level
        )
        token = c.execute(
            "SELECT venue_id FROM tokens WHERE id=?", (row["token_id"],)
        ).fetchone()
        add_message(
            c, row["token_id"], token["venue_id"],
            "A clinician has completed review of your intake.",
            "success"
        )

    return {
        "assessment_id": assessment_id,
        "assessment_status": "reviewed",
        "triage_level": triage_level,
        "department": department,
        "red_flag_codes": flags,
        "reviewed_at": timestamp
    }


def reassess_clinical_assessment(
    assessment_id, triage_level, department, red_flag_codes,
    reviewer_note, reason, actor_role
):
    if triage_level not in (1, 2, 3, 4, 5):
        raise HTTPException(400, "Triage level must be between 1 and 5")
    department = str(department or "").strip()
    if not department or len(department) > 100:
        raise HTTPException(400, "A valid department is required")
    reviewer_note = str(reviewer_note or "").strip()
    reason = str(reason or "").strip()
    if not reason:
        raise HTTPException(400, "A reason is required for reassessment")
    if len(reviewer_note) > 2000 or len(reason) > 1000:
        raise HTTPException(400, "Reassessment text is too long")

    flags = sorted(set(
        str(value).strip().upper()
        for value in (red_flag_codes or [])
        if str(value).strip()
    ))
    if len(flags) > 30:
        raise HTTPException(400, "Too many red-flag codes")

    with connect(immediate=True) as connection:
        row = connection.execute(
            "SELECT * FROM clinical_assessments WHERE id=?",
            (assessment_id,),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Assessment not found")
        if row["assessment_status"] != "reviewed":
            raise HTTPException(409, "Only a previously reviewed assessment can be reassessed")

        token = connection.execute(
            "SELECT venue_id, status FROM tokens WHERE id=?",
            (row["token_id"],),
        ).fetchone()
        if not token or token["status"] not in {"waiting", "serving"}:
            raise HTTPException(409, "Only active waiting or serving patients can be reassessed")

        previous_level = row["triage_level"]
        if str(previous_level or "").isdigit():
            previous_level = int(previous_level)
        else:
            previous_level = None
        previous_department = row["department"]
        timestamp = now()
        columns = table_columns(connection, "clinical_assessments")
        values = {
            "assessment_status": "reviewed",
            "triage_level": triage_level,
            "department": department,
            "red_flag_codes": json.dumps(flags),
            "reviewer_role": actor_role,
            "reviewer_note": reviewer_note,
            "override_reason": reason,
            "reviewed_by": actor_role,
            "reviewed_at": timestamp,
            "updated_at": timestamp,
        }
        fields = [field for field in values if field in columns]
        assignments = ", ".join(field + "=?" for field in fields)
        connection.execute(
            "UPDATE clinical_assessments SET " + assignments + " WHERE id=?",
            [values[field] for field in fields] + [assessment_id],
        )
        write_clinical_audit(
            connection,
            assessment_id,
            "clinician_reassessed",
            actor_role,
            {
                "previous_department": previous_department,
                "new_department": department,
                "previous_triage_level": previous_level,
                "new_triage_level": triage_level,
                "red_flag_codes": flags,
                "reviewer_note": reviewer_note,
                "reason": reason,
            },
            timestamp,
            previous_triage_level=previous_level,
            new_triage_level=triage_level,
        )
        add_message(
            connection,
            row["token_id"],
            token["venue_id"],
            "A clinician has updated your assessment and department assignment.",
            "info",
        )

    return {
        "assessment_id": assessment_id,
        "assessment_status": "reviewed",
        "triage_level": triage_level,
        "department": department,
        "red_flag_codes": flags,
        "reassessed_at": timestamp,
        "message": "Clinician reassessment saved. The active queue will use the updated clinician-confirmed priority.",
    }


def clinical_assessment_audit(assessment_id):
    with connect() as c:
        exists = c.execute(
            "SELECT id FROM clinical_assessments WHERE id=?", (assessment_id,)
        ).fetchone()
        if not exists:
            raise HTTPException(404, "Assessment not found")

        columns = table_columns(c, "clinical_assessment_audit")
        if {"actor_role", "details_json"}.issubset(columns):
            rows = c.execute(
                """
                SELECT action, actor_role, details_json, created_at
                FROM clinical_assessment_audit
                WHERE assessment_id=? ORDER BY id
                """,
                (assessment_id,)
            ).fetchall()
            result = []
            for row in rows:
                item = dict(row)
                item["details"] = json.loads(item.pop("details_json") or "{}")
                result.append(item)
            return result

        rows = c.execute(
            """
            SELECT action, clinician_id, previous_triage_level,
                   new_triage_level, reason, created_at
            FROM clinical_assessment_audit
            WHERE assessment_id=? ORDER BY id
            """,
            (assessment_id,)
        ).fetchall()
        return [
            {
                "action": row["action"],
                "actor_role": row["clinician_id"],
                "details": {
                    "previous_triage_level": (
                        int(row["previous_triage_level"])
                        if str(row["previous_triage_level"] or "").isdigit()
                        else None
                    ),
                    "new_triage_level": (
                        int(row["new_triage_level"])
                        if str(row["new_triage_level"] or "").isdigit()
                        else None
                    ),
                    "reason": row["reason"],
                },
                "created_at": row["created_at"],
            }
            for row in rows
        ]



def batch_assessment_overview(assessment_ids):
    """Build a clinician-confirmed priority board without making clinical decisions."""
    if not isinstance(assessment_ids, list) or not 1 <= len(assessment_ids) <= 50:
        raise HTTPException(400, "Provide between 1 and 50 assessment IDs")
    if len(set(str(item) for item in assessment_ids)) != len(assessment_ids):
        raise HTTPException(400, "Duplicate assessment IDs are not allowed")

    reviewed = []
    pending = []
    unavailable = []
    for assessment_id in assessment_ids:
        try:
            assessment = get_clinical_assessment(assessment_id)
        except HTTPException as exc:
            if exc.status_code == 404:
                unavailable.append({
                    "assessment_id": assessment_id,
                    "available": False,
                    "error": "Assessment not found",
                })
                continue
            raise

        intake = assessment.get("intake") or {}
        quality = assessment.get("intake_quality") or {}
        complaint = str(intake.get("chief_complaint") or "").strip()
        is_reviewed = assessment.get("assessment_status") == "reviewed"
        item = {
            "assessment_id": assessment["id"],
            "available": True,
            "token_id": assessment["token_id"],
            "token_number": assessment["token_number"],
            "patient_name": assessment["patient_name"],
            "assessment_status": assessment["assessment_status"],
            "created_at": assessment["created_at"],
            "intake_complete": bool(quality.get("complete")),
            "missing_information": quality.get("missing_information", []),
            "chief_complaint_excerpt": complaint[:240],
            "triage_level": (
                int(assessment["triage_level"])
                if is_reviewed and assessment.get("triage_level") is not None
                else None
            ),
            "department": assessment.get("department") if is_reviewed else None,
            "red_flag_codes": (
                assessment.get("red_flag_codes", []) if is_reviewed else []
            ),
            "priority_source": "clinician_review" if is_reviewed else None,
            "requires_individual_clinician_review": not is_reviewed,
        }
        if is_reviewed:
            reviewed.append(item)
        else:
            pending.append(item)

    # Level 1 is the highest clinician-assigned urgency. Pending assessments
    # are never assigned a level or mixed into the ranked clinical list.
    reviewed.sort(key=lambda item: (
        item["triage_level"] if item["triage_level"] is not None else 6,
        0 if item["red_flag_codes"] else 1,
        item["token_number"],
    ))
    pending.sort(key=lambda item: (item["created_at"], item["token_number"]))

    # Keep a flat compatibility list for clients/tests while exposing the
    # clinically safer separated groups above. This list is informational only.
    items = reviewed + pending + unavailable

    return {
        "count": len(items),
        "items": items,
        "reviewed_priority_order": reviewed,
        "awaiting_clinician_review": pending,
        "unavailable": unavailable,
        "clinical_decisions_made": False,
        "message": (
            "Ranked items use only clinician-confirmed triage levels (Level 1 is "
            "highest urgency). Pending assessments are shown separately and are "
            "not ranked. This board does not diagnose or make clinical decisions."
        ),
    }



def clinical_alert_feed():
    """Return a bounded clinician-only alert feed derived from stored assessments."""
    with connect() as c:
        rows = c.execute(
            """
            SELECT a.id, a.token_id, a.assessment_status, a.triage_level,
                   a.red_flag_codes, a.created_at, a.updated_at,
                   t.number AS token_number, t.name AS patient_name
            FROM clinical_assessments a
            JOIN tokens t ON t.id=a.token_id
            ORDER BY a.updated_at DESC
            LIMIT 200
            """
        ).fetchall()
        audit_columns = table_columns(c, "clinical_assessment_audit")
        acknowledged = set()
        if {"actor_role", "details_json"}.issubset(audit_columns):
            events = c.execute(
                """
                SELECT assessment_id, details_json
                FROM clinical_assessment_audit
                WHERE action='clinical_alert_acknowledged'
                ORDER BY id DESC LIMIT 1000
                """
            ).fetchall()
            for event in events:
                try:
                    details = json.loads(event["details_json"] or "{}")
                    acknowledged.add((event["assessment_id"], details.get("alert_code")))
                except (TypeError, ValueError):
                    continue

    alerts = []
    for row in rows:
        item = dict(row)
        if item["assessment_status"] != "reviewed":
            code = "PENDING_CLINICIAN_REVIEW"
            alerts.append({
                "alert_id": item["id"] + ":" + code,
                "assessment_id": item["id"],
                "alert_code": code,
                "severity": "review",
                "title": "Clinical review required",
                "message": "This intake is awaiting an individual clinician assessment.",
                "token_number": item["token_number"],
                "patient_name": item["patient_name"],
                "created_at": item["created_at"],
                "acknowledged": (item["id"], code) in acknowledged,
            })
            continue

        flags = json.loads(item.get("red_flag_codes") or "[]")
        for flag in flags:
            code = str(flag).strip().upper()
            if not code:
                continue
            alerts.append({
                "alert_id": item["id"] + ":" + code,
                "assessment_id": item["id"],
                "alert_code": code,
                "severity": "urgent",
                "title": "Clinician-recorded red flag",
                "message": "A clinician-recorded red flag requires attention under hospital protocol.",
                "token_number": item["token_number"],
                "patient_name": item["patient_name"],
                "created_at": item["updated_at"],
                "acknowledged": (item["id"], code) in acknowledged,
            })

    alerts.sort(key=lambda alert: (
        alert["acknowledged"],
        0 if alert["severity"] == "urgent" else 1,
        alert["created_at"],
    ))
    return {
        "count": len(alerts),
        "unacknowledged_count": sum(not item["acknowledged"] for item in alerts),
        "items": alerts[:100],
        "source": "stored_clinician_assessments",
        "clinical_decisions_made": False,
    }


def acknowledge_clinical_alert(assessment_id, alert_code, actor_role):
    code = str(alert_code or "").strip().upper()
    if not code or len(code) > 80:
        raise HTTPException(400, "A valid alert code is required")
    assessment = get_clinical_assessment(assessment_id)
    if code == "PENDING_CLINICIAN_REVIEW":
        if assessment.get("assessment_status") == "reviewed":
            raise HTTPException(409, "This assessment has already been reviewed")
    else:
        if assessment.get("assessment_status") != "reviewed":
            raise HTTPException(409, "Red-flag alerts require a reviewed assessment")
        if code not in assessment.get("red_flag_codes", []):
            raise HTTPException(404, "Alert is no longer present on this assessment")

    with connect(immediate=True) as c:
        columns = table_columns(c, "clinical_assessment_audit")
        if not {"actor_role", "details_json"}.issubset(columns):
            raise HTTPException(
                409,
                "This database schema does not support detailed alert acknowledgement audit"
            )
        existing = c.execute(
            """
            SELECT details_json FROM clinical_assessment_audit
            WHERE assessment_id=? AND action='clinical_alert_acknowledged'
            ORDER BY id DESC
            """,
            (assessment_id,)
        ).fetchall()
        for row in existing:
            try:
                if json.loads(row["details_json"] or "{}").get("alert_code") == code:
                    return {"acknowledged": True, "already_acknowledged": True}
            except (TypeError, ValueError):
                continue
        write_clinical_audit(
            c, assessment_id, "clinical_alert_acknowledged", actor_role,
            {"alert_code": code}, now()
        )
    return {"acknowledged": True, "already_acknowledged": False}
