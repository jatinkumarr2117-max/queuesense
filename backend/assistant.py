"""Role-aware QueueSense conversational assistant.

This first release is deterministic and grounded in existing QueueSense services.
It deliberately does not generate clinical advice or execute queue mutations.
"""
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from auth import require_customer, verify_session
import services
from db import connect

router = APIRouter(prefix="/assistant", tags=["assistant"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1200)
    venue_id: str | None = Field(default=None, max_length=100)
    patient_token_id: str | None = Field(default=None, max_length=100)


def _role(authorization: str | None):
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization[7:]
    try:
        return verify_session(token, {"staff", "admin", "clinician"})["role"]
    except HTTPException:
        return None


def _known_venue_id(venue_id):
    venues = services.venue_list()
    if not venues:
        return None
    allowed = {venue["id"] for venue in venues}
    selected = venue_id or venues[0]["id"]
    if selected not in allowed:
        raise HTTPException(404, "Venue not found.")
    return selected


def _public_queue(venue_id):
    selected = _known_venue_id(venue_id)
    if not selected:
        return None
    return services.public_queue(selected)


@router.post("/chat")
def chat(body: ChatRequest, authorization: str | None = Header(default=None)):
    question = body.message.strip()
    lowered = question.casefold()
    role = _role(authorization)

    # Patient access keys are scoped to one token and never grant staff data.
    if body.patient_token_id:
        if not authorization:
            raise HTTPException(401, "Patient sign-in is required.")
        require_customer(body.patient_token_id, authorization)
        status = services.customer_status(body.patient_token_id)
        if any(word in lowered for word in ("ahead", "position", "wait", "status", "token", "turn")):
            answer = (
                f"Your token is #{status['number']} at {status['venue_name']}. "
                f"Current status: {status['status']}. There are {status['people_ahead']} "
                f"people ahead of you and the current estimated wait is "
                f"{status['estimated_wait_min']} minutes."
            )
        elif any(word in lowered for word in ("cancel", "appointment", "leave")):
            answer = "You can manage your token from Patient Tracking. I won't cancel it from chat; use the explicit Cancel control there so you can review the action."
        elif any(word in lowered for word in ("department", "where", "location")):
            answer = f"Your queue is registered at {status['venue_name']}. Please confirm the specific department or clinic location with hospital staff."
        else:
            answer = (
                f"I can help with your own queue token. You are #{status['number']} "
                f"with status {status['status']}; {status['people_ahead']} people are ahead "
                f"and the estimated wait is {status['estimated_wait_min']} minutes. "
                "These are operational estimates, not guaranteed appointment times."
            )
        return {"reply": answer, "role": "patient", "source": "authenticated patient token"}

    if role in {"staff", "admin"}:
        selected_venue_id = _known_venue_id(body.venue_id)
        if not selected_venue_id:
            raise HTTPException(400, "Select a venue before asking about staff operations.")
        queue = services.staff_queue(selected_venue_id)
        tokens = queue.get("tokens", [])
        waiting = [item for item in tokens if item.get("status") == "waiting"]
        serving = [item for item in tokens if item.get("status") == "serving"]
        pending = queue.get("pending_review_count", 0)
        if any(word in lowered for word in ("department", "longest", "busy", "workload")):
            counts = {}
            for item in waiting:
                name = item.get("department") or "Not assigned"
                counts[name] = counts.get(name, 0) + 1
            busiest = sorted(counts.items(), key=lambda pair: pair[1], reverse=True)[:3]
            detail = "; ".join(f"{name}: {count} waiting" for name, count in busiest) or "No department workload is currently recorded."
            answer = f"Department workload: {detail}. This is a count of waiting tokens, not a clinical priority assessment."
        else:
            answer = (
                f"{queue['venue']['name']} currently has {len(waiting)} patients waiting "
                f"and {len(serving)} being served. {pending} waiting intake(s) are pending "
                "clinician review. Call Next remains controlled by the existing staff workflow."
            )
        return {"reply": answer, "role": role, "source": "authenticated staff queue"}

    if role == "clinician":
        # The clinician assistant only reports aggregate review workload.
        with connect() as connection:
            rows = connection.execute(
                "SELECT assessment_status, COUNT(*) AS total FROM clinical_assessments GROUP BY assessment_status"
            ).fetchall()
        counts = {row["assessment_status"]: row["total"] for row in rows}
        pending = counts.get("pending_review", 0)
        reviewed = counts.get("reviewed", 0)
        if any(word in lowered for word in ("alert", "observation", "concern")):
            answer = (
                f"There are {pending} clinical assessment(s) pending review and "
                f"{reviewed} reviewed in the current records. Open Clinician Review and "
                "Observation Watch to inspect individual records and acknowledge alerts."
            )
        else:
            answer = (
                f"Clinical review overview: {pending} assessment(s) pending review and "
                f"{reviewed} reviewed. I only provide aggregate workflow information; "
                "a qualified clinician must inspect records and make every clinical decision."
            )
        return {"reply": answer, "role": role, "source": "aggregate clinical workflow"}

    # Unauthenticated users receive public, aggregate queue information only.
    queue = _public_queue(body.venue_id)
    if not queue:
        return {
            "reply": "Welcome to QueueSense. Select a hospital venue or sign in with your patient token to ask about your personal queue.",
            "role": "public",
            "source": "general guidance",
        }
    answer = (
        f"{queue['name']} is currently {queue['status']}. The public queue shows "
        f"{queue['waiting']} waiting and {queue['serving']} currently being served. "
        f"Displayed delay: {queue['delay_min']} minutes. Sign in with your patient "
        "token to see your own position and estimated wait."
    )
    return {"reply": answer, "role": "public", "source": "public queue summary"}
