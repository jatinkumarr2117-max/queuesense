"""Additional operational workflows for QueueSense.

These workflows are deliberately operational: department reassignment is
clinician-authorised and audited, while historical analytics return aggregates
only. They do not make clinical decisions.
"""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from db import connect


def bulk_register(venue_id, records):
    """Register a bounded batch with per-record outcomes.

    Patient access keys are returned once to the authenticated staff caller;
    callers must hand them to the matching patient through a private channel.
    Successful rows commit independently. Never retry a timed-out batch blindly.
    """
    if not 1 <= len(records) <= 50:
        raise HTTPException(400, "Submit between 1 and 50 patient records")

    from services import join

    results = []
    for index, record in enumerate(records, start=1):
        try:
            created = join(
                venue_id,
                record.name,
                record.phone,
                False,
                record.travel_min,
            )
            results.append({
                "row": index,
                "ok": True,
                "token_id": str(created["token_id"]),
                "token_number": created["number"],
                "access_key": created["access_key"],
            })
        except HTTPException as exc:
            results.append({
                "row": index,
                "ok": False,
                "error": str(exc.detail),
            })
        except Exception:
            # Do not expose SQL errors, stack traces, or other internals through
            # an endpoint that may be handling patient registration data.
            results.append({
                "row": index,
                "ok": False,
                "error": "Registration failed for this row due to an internal error. Contact an administrator before retrying the batch.",
            })

    succeeded = sum(1 for item in results if item["ok"])
    return {
        "venue_id": venue_id,
        "submitted": len(records),
        "created": succeeded,
        "rejected": len(records) - succeeded,
        "one_time_credentials": True,
        "results": results,
        "warning": "Access keys are bearer credentials. Deliver each key privately to the matching patient and do not save or share the response publicly. Successful rows are committed independently; do not blindly retry the whole batch.",
    }


def transfer_department(assessment_id, department, reason, actor_role):
    department = str(department or "").strip()
    reason = str(reason or "").strip()
    if not 2 <= len(department) <= 100:
        raise HTTPException(400, "Department must be 2-100 characters")
    if not 5 <= len(reason) <= 1000:
        raise HTTPException(400, "Provide a transfer reason (5-1000 characters)")

    now = datetime.now(timezone.utc).isoformat()
    with connect(immediate=True) as connection:
        row = connection.execute(
            """
            SELECT a.id, a.token_id, a.assessment_status, a.department,
                   t.number, t.status, t.venue_id
            FROM clinical_assessments a
            JOIN tokens t ON t.id=a.token_id
            WHERE a.id=?
              AND a.id=(
                  SELECT latest.id FROM clinical_assessments latest
                  WHERE latest.token_id=a.token_id
                  ORDER BY latest.created_at DESC LIMIT 1
              )
            """,
            (str(assessment_id),),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Clinical assessment not found")
        if row["assessment_status"] != "reviewed":
            raise HTTPException(409, "A clinician must complete the initial review before department transfer")
        if row["status"] not in {"waiting", "serving"}:
            raise HTTPException(409, "Only active patients can be reassigned")
        previous = str(row["department"] or "Unassigned")
        if previous.casefold() == department.casefold():
            raise HTTPException(409, "Patient is already assigned to this department")

        connection.execute(
            "UPDATE clinical_assessments SET department=?, updated_at=? WHERE id=?",
            (department, now, str(assessment_id)),
        )
        details = {
            "previous_department": previous,
            "new_department": department,
            "reason": reason,
            "token_number": row["number"],
        }
        from services import write_clinical_audit
        write_clinical_audit(
            connection, str(assessment_id), "department_transfer",
            actor_role, details, now
        )
        connection.execute(
            """
            INSERT INTO messages (token_id, venue_id, text, kind, created_at)
            VALUES (?, ?, ?, 'info', ?)
            """,
            (
                str(row["token_id"]),
                row["venue_id"],
                f"Your care destination has been updated to {department}. Please follow the hospital staff's instructions.",
                now,
            ),
        )

    return {
        "ok": True,
        "assessment_id": str(assessment_id),
        "token_number": row["number"],
        "previous_department": previous,
        "department": department,
        "status": row["status"],
        "transferred_at": now,
        "message": "Department reassignment recorded. The clinician remains responsible for all clinical decisions.",
    }


def operational_history(venue_id, days=30):
    if not 7 <= int(days) <= 90:
        raise HTTPException(400, "History window must be between 7 and 90 days")

    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=int(days) - 1)
    start_text = start.isoformat()
    end_text = (end + timedelta(days=1)).isoformat()

    with connect() as connection:
        venue = connection.execute(
            "SELECT id, name FROM venues WHERE id=?",
            (venue_id,),
        ).fetchone()
        if not venue:
            raise HTTPException(404, "Venue not found")

        rows = connection.execute(
            """
            SELECT substr(joined_at, 1, 10) AS day,
                   COUNT(*) AS registered,
                   SUM(CASE WHEN status='done' THEN 1 ELSE 0 END) AS completed,
                   SUM(CASE WHEN status='cancelled' THEN 1 ELSE 0 END) AS cancelled,
                   SUM(CASE WHEN called_at IS NOT NULL THEN 1 ELSE 0 END) AS called_count,
                   AVG(CASE WHEN called_at IS NOT NULL
                       THEN (julianday(called_at)-julianday(joined_at))*1440 END) AS avg_wait_min,
                   AVG(CASE WHEN status='done' AND called_at IS NOT NULL AND finished_at IS NOT NULL
                       THEN (julianday(finished_at)-julianday(called_at))*1440 END) AS avg_service_min
            FROM tokens
            WHERE venue_id=? AND joined_at>=? AND joined_at<?
            GROUP BY substr(joined_at, 1, 10)
            ORDER BY day
            """,
            (venue_id, start_text, end_text),
        ).fetchall()

        department_rows = connection.execute(
            """
            SELECT COALESCE(a.department, 'Unassigned') AS department,
                   COUNT(*) AS patients,
                   SUM(CASE WHEN t.status='done' THEN 1 ELSE 0 END) AS completed
            FROM tokens t
            LEFT JOIN clinical_assessments a ON a.id=(
                SELECT latest.id FROM clinical_assessments latest
                WHERE latest.token_id=t.id
                ORDER BY latest.created_at DESC LIMIT 1
            )
            WHERE t.venue_id=? AND t.joined_at>=? AND t.joined_at<?
            GROUP BY COALESCE(a.department, 'Unassigned')
            ORDER BY patients DESC, department
            """,
            (venue_id, start_text, end_text),
        ).fetchall()

    by_day = {row["day"]: row for row in rows}
    daily = []
    for offset in range(int(days)):
        day = (start + timedelta(days=offset)).isoformat()
        row = by_day.get(day)
        daily.append({
            "date": day,
            "registered": int(row["registered"] or 0) if row else 0,
            "completed": int(row["completed"] or 0) if row else 0,
            "cancelled": int(row["cancelled"] or 0) if row else 0,
            "called_count": int(row["called_count"] or 0) if row else 0,
            "average_wait_min": round(float(row["avg_wait_min"]), 1) if row and row["avg_wait_min"] is not None else None,
            "average_service_min": round(float(row["avg_service_min"]), 1) if row and row["avg_service_min"] is not None else None,
        })

    totals = {
        "registered": sum(item["registered"] for item in daily),
        "completed": sum(item["completed"] for item in daily),
        "cancelled": sum(item["cancelled"] for item in daily),
    }
    return {
        "venue_id": venue_id,
        "venue_name": venue["name"],
        "period_days": int(days),
        "start_date": start_text,
        "end_date": end.isoformat(),
        "totals": totals,
        "daily": daily,
        "departments": [
            {
                "department": row["department"],
                "patients": int(row["patients"] or 0),
                "completed": int(row["completed"] or 0),
            }
            for row in department_rows
        ],
        "privacy": "Aggregate operational statistics only; patient names, phone numbers and token identifiers are not returned.",
        "limitations": "Historical counts reflect records currently retained in this single-instance prototype. Averages exclude records without the required timestamps and are not clinical performance measures.",
    }
