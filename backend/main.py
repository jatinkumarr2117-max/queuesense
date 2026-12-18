
import os
import time
import asyncio
import sqlite3
import uuid
import json

from datetime import datetime, timezone
from typing import Literal

from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import (
    FastAPI,
    HTTPException,
    Header,
    Request
)

from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from dotenv import load_dotenv

from db import init, connect

from auth import (
    make_session,
    require_role,
    require_customer,
    hash_clinician_password,
    verify_clinician_password
)

import services
from loop import alert_loop


ROOT = Path(__file__).resolve().parent.parent

load_dotenv(ROOT / ".env")

attempts = defaultdict(deque)


# ============================================================
# RATE LIMITING
# ============================================================

def rate_limit(request, bucket, limit=10, window=60):

    ip = (
        request.client.host
        if request.client
        else "unknown"
    )

    queue = attempts[(bucket, ip)]
    current = time.monotonic()

    while queue and current - queue[0] > window:
        queue.popleft()

    if len(queue) >= limit:
        raise HTTPException(
            429,
            "Too many attempts. Wait one minute."
        )

    queue.append(current)


# ============================================================
# APPLICATION LIFESPAN
# ============================================================

@asynccontextmanager
async def lifespan(app):

    init()

    task = asyncio.create_task(alert_loop())

    try:
        yield
    finally:
        task.cancel()


app = FastAPI(
    title="QueueSense API",
    version="2.0.0",
    lifespan=lifespan
)


# ============================================================
# CORS
# ============================================================

origins = [
    item.strip()
    for item in os.getenv(
        "QS_CORS_ORIGINS",
        "http://127.0.0.1:8000,http://localhost:8000"
    ).split(",")
    if item.strip()
]


app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"]
)


# ============================================================
# REQUEST MODELS
# ============================================================

class Login(BaseModel):

    password: str = Field(
        min_length=1,
        max_length=200
    )


class ClinicianCreate(BaseModel):

    username: str = Field(
        min_length=3,
        max_length=40,
        pattern=r"^[A-Za-z0-9._-]+$"
    )

    full_name: str = Field(
        min_length=2,
        max_length=100
    )

    password: str = Field(
        min_length=12,
        max_length=200
    )


class ClinicianLogin(BaseModel):

    username: str = Field(
        min_length=3,
        max_length=40
    )

    password: str = Field(
        min_length=1,
        max_length=200
    )


class Join(BaseModel):

    venue_id: str

    name: str = Field(
        min_length=2,
        max_length=60
    )

    phone: str = Field(
        min_length=7,
        max_length=15
    )

    travel_min: int = Field(
        default=15,
        ge=0,
        le=180
    )


class VenueSetting(BaseModel):

    value: str | int


class ClinicalIntake(BaseModel):

    chief_complaint: str = Field(
        min_length=1,
        max_length=1000
    )

    symptoms: str = Field(
        default="",
        max_length=3000
    )

    symptom_duration: str | None = Field(
        default=None,
        max_length=200
    )

    medical_history: str | None = Field(
        default=None,
        max_length=3000
    )

    current_medications: str | None = Field(
        default=None,
        max_length=2000
    )

    allergies: str | None = Field(
        default=None,
        max_length=2000
    )

    vital_signs: dict = Field(
        default_factory=dict
    )

    age_years: float | None = Field(
        default=None,
        ge=0,
        le=120
    )

    age_months: float | None = Field(
        default=None,
        ge=0,
        le=1440
    )

    sex: str | None = Field(
        default=None,
        max_length=40
    )

    pregnant: str | None = Field(
        default=None,
        max_length=40
    )

    arrival_mode: str | None = Field(
        default=None,
        max_length=100
    )


class ClinicalReview(BaseModel):

    action: Literal[
        "approved",
        "rejected",
        "overridden"
    ]

    triage_level: Literal[
        "1",
        "2",
        "3",
        "4",
        "5",
        "ABSTAIN"
    ] | None = None

    reason: str | None = Field(
        default=None,
        max_length=1000
    )


# ============================================================
# ACTIVE CLINICIAN AUTHENTICATION
# ============================================================

def get_active_clinician(authorization):

    session = require_role(
        authorization,
        {"clinician"}
    )

    clinician_id = session.get("clinician_id")

    if not clinician_id:

        raise HTTPException(
            401,
            "Invalid clinician session"
        )

    with connect() as c:

        clinician = c.execute(
            """
            SELECT
                id,
                username,
                full_name
            FROM clinicians
            WHERE id = ?
              AND is_active = 1
            """,
            (clinician_id,)
        ).fetchone()

    if not clinician:

        raise HTTPException(
            401,
            "Clinician account is inactive or unavailable"
        )

    return dict(clinician)


# ============================================================
# HEALTH CHECK
# ============================================================

@app.get("/health")
def health():

    return {
        "ok": True,
        "service": "QueueSense"
    }


# ============================================================
# VENUES
# ============================================================

@app.get("/venues")
def venues():

    return services.venue_list()


# ============================================================
# STAFF LOGIN
# ============================================================

@app.post("/auth/staff/login")
def staff_login(
    body: Login,
    request: Request
):

    rate_limit(
        request,
        "staff-login",
        8
    )

    expected = os.getenv(
        "QS_STAFF_PASSWORD",
        ""
    )

    if not expected or body.password != expected:

        raise HTTPException(
            401,
            "Incorrect staff password or staff password is not configured"
        )

    return {
        "access_token": make_session("staff"),
        "token_type": "bearer",
        "expires_in": 28800
    }


# ============================================================
# ADMIN LOGIN
# ============================================================

@app.post("/auth/admin/login")
def admin_login(
    body: Login,
    request: Request
):

    rate_limit(
        request,
        "admin-login",
        5
    )

    expected = os.getenv(
        "QS_ADMIN_PASSWORD",
        ""
    )

    if not expected or body.password != expected:

        raise HTTPException(
            401,
            "Incorrect admin password or admin password is not configured"
        )

    return {
        "access_token": make_session("admin"),
        "token_type": "bearer",
        "expires_in": 28800
    }


# ============================================================
# ADMIN: CREATE CLINICIAN ACCOUNT
# ============================================================

@app.post("/admin/clinicians", status_code=201)
def create_clinician(
    body: ClinicianCreate,
    authorization: str | None = Header(default=None)
):

    require_role(
        authorization,
        {"admin"}
    )

    username = body.username.strip().lower()
    full_name = body.full_name.strip()

    if len(full_name) < 2:

        raise HTTPException(
            422,
            "Full name must contain at least 2 non-space characters"
        )

    if not username:

        raise HTTPException(
            422,
            "Username is required"
        )

    clinician_id = str(uuid.uuid4())

    password_hash = hash_clinician_password(
        body.password
    )

    try:

        with connect(immediate=True) as c:

            c.execute(
                """
                INSERT INTO clinicians (
                    id,
                    username,
                    password_hash,
                    full_name,
                    is_active
                )
                VALUES (?, ?, ?, ?, 1)
                """,
                (
                    clinician_id,
                    username,
                    password_hash,
                    full_name
                )
            )

    except sqlite3.IntegrityError:

        raise HTTPException(
            409,
            "A clinician with this username already exists"
        )

    return {
        "status": "created",
        "clinician": {
            "id": clinician_id,
            "username": username,
            "full_name": full_name,
            "is_active": True
        }
    }


# ============================================================
# CLINICIAN LOGIN
# ============================================================

@app.post("/auth/clinician/login")
def clinician_login(
    body: ClinicianLogin,
    request: Request
):

    rate_limit(
        request,
        "clinician-login",
        5
    )

    username = body.username.strip().lower()

    with connect() as c:

        clinician = c.execute(
            """
            SELECT
                id,
                username,
                password_hash,
                full_name,
                is_active
            FROM clinicians
            WHERE username = ?
            """,
            (username,)
        ).fetchone()

    if not clinician or not clinician["is_active"]:

        raise HTTPException(
            401,
            "Invalid clinician username or password"
        )

    if not verify_clinician_password(
        body.password,
        clinician["password_hash"]
    ):

        raise HTTPException(
            401,
            "Invalid clinician username or password"
        )

    access_token = make_session(
        "clinician",
        clinician_id=clinician["id"]
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": 28800,
        "clinician": {
            "id": clinician["id"],
            "username": clinician["username"],
            "full_name": clinician["full_name"]
        }
    }


# ============================================================
# CLINICIAN PROFILE
# ============================================================

@app.get("/clinician/me")
def clinician_me(
    authorization: str | None = Header(default=None)
):

    clinician = get_active_clinician(authorization)

    with connect() as c:

        profile = c.execute(
            """
            SELECT
                id,
                username,
                full_name,
                is_active,
                created_at
            FROM clinicians
            WHERE id = ?
            """,
            (clinician["id"],)
        ).fetchone()

    return {
        "clinician": dict(profile)
    }


# ============================================================
# CLINICIAN: LIST PENDING ASSESSMENTS
# ============================================================

@app.get("/clinician/assessments")
def get_pending_assessments(
    authorization: str | None = Header(default=None),
    limit: int = 50,
    offset: int = 0
):

    get_active_clinician(authorization)

    if not 1 <= limit <= 200 or offset < 0:

        raise HTTPException(
            422,
            "Invalid pagination values"
        )

    with connect() as c:

        rows = c.execute(
            """
            SELECT
                ca.id AS assessment_id,
                ca.token_id,
                ca.triage_level,
                ca.department,
                ca.red_flag_codes,
                ca.confidence,
                ca.model_version,
                ca.assessment_status,
                ca.created_at,
                ci.chief_complaint,
                ci.symptoms
            FROM clinical_assessments ca
            LEFT JOIN clinical_intakes ci
                ON ci.token_id = ca.token_id
            WHERE ca.assessment_status = 'pending_review'
            ORDER BY ca.created_at ASC, ca.id ASC
            LIMIT ? OFFSET ?
            """,
            (limit, offset)
        ).fetchall()

    assessments = []

    for row in rows:

        item = dict(row)

        try:
            item["red_flag_codes"] = json.loads(
                item["red_flag_codes"] or "[]"
            )
        except (TypeError, ValueError):
            item["red_flag_codes"] = []

        assessments.append(item)

    return {
        "count": len(assessments),
        "assessments": assessments
    }


# ============================================================
# CLINICIAN: VIEW ASSESSMENT AND INTAKE
# ============================================================

@app.get("/clinician/assessments/{assessment_id}")
def get_clinical_assessment(
    assessment_id: int,
    authorization: str | None = Header(default=None)
):

    get_active_clinician(authorization)

    with connect() as c:

        row = c.execute(
            """
            SELECT
                ca.*,
                ci.chief_complaint,
                ci.symptoms,
                ci.symptom_duration,
                ci.medical_history,
                ci.current_medications,
                ci.allergies,
                ci.vital_signs,
                ci.age_years,
                ci.age_months,
                ci.sex,
                ci.pregnant,
                ci.arrival_mode
            FROM clinical_assessments ca
            LEFT JOIN clinical_intakes ci
                ON ci.token_id = ca.token_id
            WHERE ca.id = ?
            """,
            (assessment_id,)
        ).fetchone()

    if not row:

        raise HTTPException(
            404,
            "Clinical assessment not found"
        )

    result = dict(row)

    try:

        result["red_flag_codes"] = json.loads(
            result.get("red_flag_codes") or "[]"
        )

    except (TypeError, ValueError):

        result["red_flag_codes"] = []

    try:

        result["vital_signs"] = json.loads(
            result.get("vital_signs") or "{}"
        )

    except (TypeError, ValueError):

        result["vital_signs"] = {}

    try:

        result["model_output"] = json.loads(
            result.get("model_output_json") or "{}"
        )

    except (TypeError, ValueError):

        result["model_output"] = {}

    return result


# ============================================================
# CLINICIAN: APPROVE / REJECT / OVERRIDE ASSESSMENT
# ============================================================

@app.post("/clinician/assessments/{assessment_id}/review")
def review_clinical_assessment(
    assessment_id: int,
    body: ClinicalReview,
    authorization: str | None = Header(default=None)
):

    clinician = get_active_clinician(authorization)

    clinician_id = clinician["id"]

    reason = (
        body.reason.strip()
        if body.reason
        else None
    )

    if body.action in ("rejected", "overridden"):

        if not reason:

            raise HTTPException(
                422,
                "A reason is required for rejection or override"
            )

    if body.action == "overridden" and not body.triage_level:

        raise HTTPException(
            422,
            "A triage level is required for an override"
        )

    if body.action != "overridden" and body.triage_level is not None:

        raise HTTPException(
            422,
            "A new triage level is only allowed for an override"
        )

    reviewed_at = datetime.now(timezone.utc).isoformat()

    with connect(immediate=True) as c:

        active_clinician = c.execute(
            """
            SELECT id
            FROM clinicians
            WHERE id = ?
              AND is_active = 1
            """,
            (clinician_id,)
        ).fetchone()

        if not active_clinician:

            raise HTTPException(
                401,
                "Clinician account is inactive"
            )

        assessment = c.execute(
            """
            SELECT
                id,
                triage_level,
                assessment_status
            FROM clinical_assessments
            WHERE id = ?
            """,
            (assessment_id,)
        ).fetchone()

        if not assessment:

            raise HTTPException(
                404,
                "Clinical assessment not found"
            )

        if assessment["assessment_status"] != "pending_review":

            raise HTTPException(
                409,
                "This assessment has already been reviewed"
            )

        previous_level = assessment["triage_level"]

        if body.action == "overridden":

            new_level = body.triage_level
            new_status = "overridden"

        else:

            new_level = previous_level
            new_status = body.action

        cursor = c.execute(
            """
            UPDATE clinical_assessments
            SET
                triage_level = ?,
                original_triage_level =
                    COALESCE(original_triage_level, triage_level),
                assessment_status = ?,
                override_reason = ?,
                reviewed_by = ?,
                reviewed_at = ?
            WHERE id = ?
              AND assessment_status = 'pending_review'
            """,
            (
                new_level,
                new_status,
                reason if body.action == "overridden" else None,
                clinician_id,
                reviewed_at,
                assessment_id
            )
        )

        if cursor.rowcount != 1:

            raise HTTPException(
                409,
                "Assessment was already reviewed"
            )

        c.execute(
            """
            INSERT INTO clinical_assessment_audit (
                assessment_id,
                clinician_id,
                action,
                previous_triage_level,
                new_triage_level,
                reason,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                assessment_id,
                clinician_id,
                body.action,
                previous_level,
                new_level,
                reason,
                reviewed_at
            )
        )

    return {
        "message": "Clinical assessment review saved",
        "assessment_id": assessment_id,
        "action": body.action,
        "previous_triage_level": previous_level,
        "triage_level": new_level,
        "assessment_status": new_status,
        "reviewed_by": clinician_id,
        "reviewed_at": reviewed_at
    }


# ============================================================
# CLINICIAN: VIEW ASSESSMENT AUDIT HISTORY
# ============================================================

@app.get("/clinician/assessments/{assessment_id}/audit")
def get_assessment_audit(
    assessment_id: int,
    authorization: str | None = Header(default=None)
):

    get_active_clinician(authorization)

    with connect() as c:

        assessment = c.execute(
            """
            SELECT id
            FROM clinical_assessments
            WHERE id = ?
            """,
            (assessment_id,)
        ).fetchone()

        if not assessment:

            raise HTTPException(
                404,
                "Clinical assessment not found"
            )

        rows = c.execute(
            """
            SELECT
                id,
                assessment_id,
                clinician_id,
                action,
                previous_triage_level,
                new_triage_level,
                reason,
                created_at
            FROM clinical_assessment_audit
            WHERE assessment_id = ?
            ORDER BY id ASC
            """,
            (assessment_id,)
        ).fetchall()

    return {
        "assessment_id": assessment_id,
        "audit_count": len(rows),
        "audit_history": [
            dict(row)
            for row in rows
        ]
    }


# ============================================================
# CUSTOMER JOIN
# ============================================================

@app.post("/join")
def join(
    body: Join,
    request: Request
):

    rate_limit(
        request,
        "join",
        20
    )

    return services.join(
        venue_id=body.venue_id,
        name=body.name,
        phone=body.phone,
        travel_min=body.travel_min
    )


# ============================================================
# CLINICAL INTAKE
# ============================================================

@app.post("/clinical/intake/{token_id}")
def submit_clinical_intake(
    token_id: int,
    body: ClinicalIntake,
    authorization: str | None = Header(default=None)
):

    require_customer(
        token_id,
        authorization
    )

    return services.create_clinical_intake(
        token_id=token_id,
        chief_complaint=body.chief_complaint,
        symptoms=body.symptoms,
        symptom_duration=body.symptom_duration,
        medical_history=body.medical_history,
        current_medications=body.current_medications,
        allergies=body.allergies,
        vital_signs=body.vital_signs,
        age_years=body.age_years,
        age_months=body.age_months,
        sex=body.sex,
        pregnant=body.pregnant,
        arrival_mode=body.arrival_mode
    )


# ============================================================
# CUSTOMER STATUS
# ============================================================

@app.get("/status/{token_id}")
def status(
    token_id: int,
    authorization: str | None = Header(default=None)
):

    require_customer(
        token_id,
        authorization
    )

    return services.customer_status(token_id)


# ============================================================
# CUSTOMER MESSAGES
# ============================================================

@app.get("/messages/{token_id}")
def get_messages(
    token_id: int,
    after: int = 0,
    authorization: str | None = Header(default=None)
):

    require_customer(
        token_id,
        authorization
    )

    return services.messages(
        token_id,
        after
    )


# ============================================================
# CUSTOMER CANCEL
# ============================================================

@app.post("/cancel/{token_id}")
def cancel(
    token_id: int,
    authorization: str | None = Header(default=None)
):

    require_customer(
        token_id,
        authorization
    )

    return services.cancel(token_id)


# ============================================================
# CUSTOMER CONFIRMATION
# ============================================================

@app.post("/confirm/{token_id}")
def confirm(
    token_id: int,
    authorization: str | None = Header(default=None)
):

    require_customer(
        token_id,
        authorization
    )

    return services.confirm(token_id)


# ============================================================
# PUBLIC QUEUE
# ============================================================

@app.get("/queue/{venue_id}")
def queue(venue_id: str):

    return services.public_queue(venue_id)


# ============================================================
# STAFF QUEUE
# ============================================================

@app.get("/staff/queue/{venue_id}")
def staff_queue(
    venue_id: str,
    authorization: str | None = Header(default=None)
):

    require_role(
        authorization,
        {"staff", "admin"}
    )

    return services.staff_queue(venue_id)


# ============================================================
# CALL NEXT CUSTOMER
# ============================================================

@app.post("/call-next/{venue_id}")
def call_next(
    venue_id: str,
    authorization: str | None = Header(default=None)
):

    require_role(
        authorization,
        {"staff", "admin"}
    )

    return services.call_next(venue_id)


# ============================================================
# FINISH ONE CUSTOMER
# ============================================================

@app.post("/finish/{token_id}")
def finish(
    token_id: int,
    authorization: str | None = Header(default=None)
):

    require_role(
        authorization,
        {"staff", "admin"}
    )

    return services.finish_token(token_id)


# ============================================================
# CHANGE VENUE STATUS
# ============================================================

@app.post("/venues/{venue_id}/status")
def venue_status(
    venue_id: str,
    body: VenueSetting,
    authorization: str | None = Header(default=None)
):

    require_role(
        authorization,
        {"staff", "admin"}
    )

    if body.value not in ("open", "closed"):

        raise HTTPException(
            400,
            "Status must be open or closed"
        )

    return services.set_venue(
        venue_id,
        "status",
        body.value
    )


# ============================================================
# CHANGE VENUE NOTICE
# ============================================================

@app.post("/venues/{venue_id}/notice")
def venue_notice(
    venue_id: str,
    body: VenueSetting,
    authorization: str | None = Header(default=None)
):

    require_role(
        authorization,
        {"staff", "admin"}
    )

    return services.set_venue(
        venue_id,
        "notice",
        str(body.value)[:300]
    )


# ============================================================
# CHANGE DELAY
# ============================================================

@app.post("/venues/{venue_id}/delay")
def venue_delay(
    venue_id: str,
    body: VenueSetting,
    authorization: str | None = Header(default=None)
):

    require_role(
        authorization,
        {"staff", "admin"}
    )

    try:
        value = int(body.value)

    except (TypeError, ValueError):

        raise HTTPException(
            400,
            "Delay must be an integer"
        )

    if not 0 <= value <= 240:

        raise HTTPException(
            400,
            "Delay must be 0-240 minutes"
        )

    return services.set_venue(
        venue_id,
        "delay_min",
        value
    )


# ============================================================
# ADMIN SIMULATION
# ============================================================

@app.post("/simulate/{venue_id}")
def simulate(
    venue_id: str,
    n: int = 5,
    authorization: str | None = Header(default=None)
):

    require_role(
        authorization,
        {"admin"}
    )

    if not 1 <= n <= 50:

        raise HTTPException(
            400,
            "n must be 1-50"
        )

    created = []

    for i in range(n):

        result = services.join(
            venue_id,
            f"Demo Customer {i + 1}",
            f"90000{int(time.time()) % 100000:05d}{i % 10}",
            False,
            10
        )

        created.append(result["token_id"])

    return {
        "created": len(created),
        "token_ids": created
    }


# ============================================================
# DISABLED RESET
# ============================================================

@app.post("/admin/reset")
def reset(
    authorization: str | None = Header(default=None)
):

    require_role(
        authorization,
        {"admin"}
    )

    raise HTTPException(
        403,
        "Destructive reset is disabled in this build. "
        "Use normal token completion and 24-hour cleanup."
    )


# ============================================================
# FRONTEND
# ============================================================

app.mount(
    "/",
    StaticFiles(
        directory=str(ROOT / "web"),
        html=True
    ),
    name="web"
)
