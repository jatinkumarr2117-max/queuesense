import os
import time
import asyncio
import hmac
import threading

from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import (
    FastAPI,
    HTTPException,
    Header,
    Request,
    UploadFile,
    File
)

from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from dotenv import load_dotenv

from db import init, connect
from auth import (
    make_session,
    require_role,
    require_customer
)

import services
import capacity_intelligence
import observations
import advanced_operations
from assistant import router as assistant_router
from loop import alert_loop


ROOT = Path(__file__).resolve().parent.parent

load_dotenv(ROOT / ".env")

attempts = defaultdict(deque)
attempts_lock = threading.Lock()


def rate_limit(request, bucket, limit=10, window=60):
    ip = request.client.host if request.client else "unknown"
    key = (bucket, ip)
    current = time.monotonic()

    # Keep the in-memory limiter bounded during long-running demos.
    with attempts_lock:
        queue = attempts[key]
        while queue and current - queue[0] > window:
            queue.popleft()

        if len(queue) >= limit:
            raise HTTPException(429, "Too many attempts. Wait one minute.")

        queue.append(current)
        if len(attempts) > 2048:
            stale = [
                item for item, events in attempts.items()
                if not events or current - events[-1] > window
            ]
            for item in stale:
                attempts.pop(item, None)

        # Hard cap memory use even if many distinct client IPs appear at once.
        if len(attempts) > 4096:
            excess = len(attempts) - 4096
            for item in list(attempts)[:excess]:
                attempts.pop(item, None)


@asynccontextmanager
async def lifespan(app):
    init()

    task = asyncio.create_task(alert_loop())

    yield

    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title="QueueSense API",
    version="2.0.0",
    lifespan=lifespan
)

app.include_router(assistant_router)


origins = [
    item.strip()
    for item in os.getenv(
        "QS_CORS_ORIGINS",
        "http://127.0.0.1:8000,http://localhost:8000,http://127.0.0.1:5173,http://localhost:5173"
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


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(self), microphone=(self), geolocation=()"
    if request.url.path.startswith((
        "/auth/", "/join", "/status/", "/messages/",
        "/clinical/", "/clinician/", "/staff/", "/operations/",
        "/observations/", "/assistant/", "/call-next/", "/finish/"
    )):
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


# -------------------------
# REQUEST MODELS
# -------------------------

class Login(BaseModel):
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

    priority: bool = False

    travel_min: int = Field(
        default=15,
        ge=0,
        le=180
    )


class VenueSetting(BaseModel):
    value: str | int


class ClinicalIntake(BaseModel):
    chief_complaint: str = Field(min_length=1, max_length=12000)
    symptoms: str = Field(default="", max_length=4000)
    symptom_duration: str = Field(default="", max_length=100)
    medical_history: str = Field(default="", max_length=3000)
    medications: str = Field(default="", max_length=2000)
    allergies: str = Field(default="", max_length=1000)
    age_years: int | None = Field(default=None, ge=0, le=120)
    sex: str = Field(default="unknown", max_length=30)
    pregnant: str = Field(default="unknown", max_length=20)
    arrival_mode: str = Field(default="walk-in", max_length=40)
    vital_signs: dict = Field(default_factory=dict)


class ClinicalReview(BaseModel):
    triage_level: int = Field(ge=1, le=5)
    department: str = Field(min_length=2, max_length=100)
    red_flag_codes: list[str] = Field(default_factory=list, max_length=30)
    reviewer_note: str = Field(default="", max_length=2000)
    override_reason: str = Field(default="", max_length=1000)
    model_suggestion: dict | None = None



class ClinicalAlertAcknowledge(BaseModel):
    assessment_id: str = Field(min_length=1, max_length=100)
    alert_code: str = Field(min_length=1, max_length=80)

class ObservationRequest(BaseModel):
    vital_signs: dict = Field(default_factory=dict)
    note: str = Field(default="", max_length=1000)
    staff_concern: bool = False
    concern_note: str = Field(default="", max_length=1000)

class ClinicalReassessment(BaseModel):
    triage_level: int = Field(ge=1, le=5)
    department: str = Field(min_length=1, max_length=100)
    red_flag_codes: list[str] = Field(default_factory=list, max_length=30)
    reviewer_note: str = Field(default="", max_length=2000)
    reason: str = Field(min_length=1, max_length=1000)


class BulkPatientRecord(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    phone: str = Field(min_length=7, max_length=15)
    travel_min: int = Field(default=15, ge=0, le=180)


class BulkRegistrationRequest(BaseModel):
    records: list[BulkPatientRecord] = Field(min_length=1, max_length=50)


class DepartmentTransferRequest(BaseModel):
    department: str = Field(min_length=2, max_length=100)
    reason: str = Field(min_length=5, max_length=1000)


class BatchAssessmentRequest(BaseModel):
    assessment_ids: list[str | int] = Field(min_length=1, max_length=50)


class CapacitySimulationRequest(BaseModel):
    horizon_minutes: int = Field(default=60, ge=15, le=480)
    counters: int = Field(default=5, ge=1, le=30)
    avg_service_min: float = Field(default=15, gt=0, le=180)
    arrival_rate_per_hour: float = Field(default=8, ge=0, le=300)
    surge_factor: float = Field(default=1, ge=0.25, le=5)
    break_minutes: int = Field(default=0, ge=0, le=120)




# -------------------------
# HEALTH CHECK
# -------------------------

@app.get("/health")
def health():
    """Liveness/readiness check: report healthy only when SQLite responds."""
    try:
        with connect() as connection:
            connection.execute("SELECT 1").fetchone()
    except Exception as exc:
        raise HTTPException(503, "Database is unavailable") from exc

    return {
        "ok": True,
        "service": "QueueSense",
        "database": "connected"
    }


# -------------------------
# VENUES
# -------------------------

@app.get("/venues")
def venues():
    return services.venue_list()


# -------------------------
# STAFF LOGIN
# -------------------------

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

    if not expected or not hmac.compare_digest(body.password.encode('utf-8'), expected.encode('utf-8')):
        raise HTTPException(
            401,
            "Incorrect staff password or staff password is not configured"
        )

    return {
        "access_token": make_session("staff"),
        "token_type": "bearer",
        "expires_in": 28800
    }


# -------------------------
# ADMIN LOGIN
# -------------------------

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

    if not expected or not hmac.compare_digest(body.password.encode('utf-8'), expected.encode('utf-8')):
        raise HTTPException(
            401,
            "Incorrect admin password or admin password is not configured"
        )

    return {
        "access_token": make_session("admin"),
        "token_type": "bearer",
        "expires_in": 28800
    }


# -------------------------
# CUSTOMER JOIN
# -------------------------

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
        body.venue_id,
        body.name,
        body.phone,
        body.priority,
        body.travel_min
    )


# -------------------------
# CUSTOMER STATUS
# -------------------------

@app.get("/status/{token_id}")
def status(
    token_id: str,
    authorization: str | None = Header(default=None)
):
    require_customer(
        token_id,
        authorization
    )

    return services.customer_status(token_id)


# -------------------------
# CUSTOMER MESSAGES
# -------------------------

@app.get("/messages/{token_id}")
def get_messages(
    token_id: str,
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


# -------------------------
# CUSTOMER CANCEL
# -------------------------

@app.post("/cancel/{token_id}")
def cancel(
    token_id: str,
    authorization: str | None = Header(default=None)
):
    require_customer(
        token_id,
        authorization
    )

    return services.cancel(token_id)


# -------------------------
# CUSTOMER CONFIRMATION
# -------------------------

@app.post("/confirm/{token_id}")
def confirm(
    token_id: str,
    authorization: str | None = Header(default=None)
):
    require_customer(
        token_id,
        authorization
    )

    return services.confirm(token_id)


# -------------------------
# PUBLIC QUEUE
# -------------------------

@app.get("/queue/{venue_id}")
def queue(venue_id: str):
    return services.public_queue(venue_id)


# -------------------------
# STAFF QUEUE
# -------------------------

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


# -------------------------
# CALL NEXT CUSTOMER
# -------------------------

@app.post("/call-next/{venue_id}")
def call_next(
    venue_id: str,
    department: str | None = None,
    authorization: str | None = Header(default=None)
):
    require_role(
        authorization,
        {"staff", "admin"}
    )
    if department is not None and (not department.strip() or len(department) > 100):
        raise HTTPException(400, "Department filter must be between 1 and 100 characters")

    return services.call_next(venue_id, department)


# -------------------------
# FINISH ONE CUSTOMER
# -------------------------

@app.post("/finish/{token_id}")
def finish(
    token_id: str,
    authorization: str | None = Header(default=None)
):
    require_role(
        authorization,
        {"staff", "admin"}
    )

    return services.finish_token(token_id)


# -------------------------
# CHANGE VENUE STATUS
# -------------------------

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


# -------------------------
# CHANGE VENUE NOTICE
# -------------------------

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


# -------------------------
# CHANGE DELAY
# -------------------------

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

    value = int(body.value)

    if not 0 <= value <= 240:
        raise HTTPException(
            400,
            "Delay must be 0–240 minutes"
        )

    return services.set_venue(
        venue_id,
        "delay_min",
        value
    )


# -------------------------
# OPERATIONAL CAPACITY INTELLIGENCE
# -------------------------

@app.get("/operations/capacity/{venue_id}")
def operations_capacity(
    venue_id: str,
    authorization: str | None = Header(default=None)
):
    require_role(authorization, {"staff", "admin"})
    return capacity_intelligence.capacity_snapshot(venue_id)


@app.post("/operations/simulate/{venue_id}")
def operations_capacity_simulation(
    venue_id: str,
    body: CapacitySimulationRequest,
    authorization: str | None = Header(default=None)
):
    require_role(authorization, {"staff", "admin"})
    return capacity_intelligence.simulate_capacity(
        venue_id,
        body.horizon_minutes,
        body.counters,
        body.avg_service_min,
        body.arrival_rate_per_hour,
        body.surge_factor,
        body.break_minutes,
    )


# -------------------------
# ADVANCED OPERATIONAL WORKFLOWS
# -------------------------

@app.post("/staff/bulk-register/{venue_id}")
def staff_bulk_register(
    venue_id: str,
    body: BulkRegistrationRequest,
    request: Request,
    authorization: str | None = Header(default=None)
):
    require_role(authorization, {"staff", "admin"})
    rate_limit(request, "bulk-register", 3)
    return advanced_operations.bulk_register(venue_id, body.records)


@app.get("/operations/history/{venue_id}")
def operations_history(
    venue_id: str,
    days: int = 30,
    authorization: str | None = Header(default=None)
):
    require_role(authorization, {"staff", "admin"})
    return advanced_operations.operational_history(venue_id, days)


@app.post("/clinician/assessments/{assessment_id}/transfer")
def clinician_department_transfer(
    assessment_id: str,
    body: DepartmentTransferRequest,
    authorization: str | None = Header(default=None)
):
    session = require_role(authorization, {"clinician", "admin"})
    return advanced_operations.transfer_department(
        assessment_id, body.department, body.reason, session["role"]
    )


# -------------------------
# ADMIN SIMULATION
# -------------------------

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
            "n must be 1–50"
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


# -------------------------
# DISABLED RESET
# -------------------------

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
        "Complete tokens through the normal workflow; retention is operator-managed."
    )




@app.post("/auth/clinician/login")
def clinician_login(body: Login, request: Request):
    rate_limit(request, "clinician-login", 5)
    expected = os.getenv("QS_CLINICIAN_PASSWORD", "")
    if not expected or not hmac.compare_digest(body.password.encode('utf-8'), expected.encode('utf-8')):
        raise HTTPException(401, "Clinician password is incorrect or not configured")
    return {
        "access_token": make_session("clinician"),
        "token_type": "bearer",
        "expires_in": 28800
    }


@app.post("/clinical/intake/{token_id}")
def clinical_intake(
    token_id: str,
    body: ClinicalIntake,
    authorization: str | None = Header(default=None)
):
    require_customer(token_id, authorization)
    return services.create_clinical_intake(token_id, body.model_dump())


@app.post("/clinical/intake/{token_id}/slip")
async def clinical_slip_extract(
    token_id: str,
    file: UploadFile = File(...),
    authorization: str | None = Header(default=None)
):
    require_customer(token_id, authorization)
    from slip_ocr import MAX_UPLOAD_BYTES, extract_document_text

    content = await file.read(MAX_UPLOAD_BYTES + 1)
    await file.close()
    try:
        extracted_text = extract_document_text(content, file.filename or "upload")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc

    return {
        "extracted_text": extracted_text,
        "warning": (
            "OCR can misread names, medicines, numbers and vital signs. "
            "Check the original slip and correct this text before submitting."
        )
    }


@app.post("/clinical/intake/{token_id}/slip/structured")
async def clinical_slip_extract_structured(
    token_id: str,
    file: UploadFile = File(...),
    authorization: str | None = Header(default=None)
):
    require_customer(token_id, authorization)
    from slip_ocr import MAX_UPLOAD_BYTES, extract_document_text
    from document_extraction import extract_structured_fields

    content = await file.read(MAX_UPLOAD_BYTES + 1)
    await file.close()
    try:
        extracted_text = extract_document_text(content, file.filename or "upload")
        structured = extract_structured_fields(extracted_text)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc

    return {
        "extracted_text": extracted_text,
        "structured_draft": structured,
        "warning": structured["warning"],
    }


@app.get("/clinician/me")
def clinician_me(authorization: str | None = Header(default=None)):
    session = require_role(authorization, {"clinician", "admin"})
    return {"role": session["role"]}





@app.get("/clinician/alerts")
def clinician_alerts(
    authorization: str | None = Header(default=None)
):
    require_role(authorization, {"clinician", "admin"})
    return services.clinical_alert_feed()


@app.post("/clinician/alerts/acknowledge")
def clinician_alert_acknowledge(
    body: ClinicalAlertAcknowledge,
    authorization: str | None = Header(default=None)
):
    session = require_role(authorization, {"clinician", "admin"})
    return services.acknowledge_clinical_alert(
        body.assessment_id, body.alert_code, session["role"]
    )


@app.post("/observations/{token_id}")
def add_patient_observation(
    token_id: str,
    body: ObservationRequest,
    authorization: str | None = Header(default=None)
):
    session = require_role(authorization, {"staff", "clinician", "admin"})
    return observations.record_observation(
        token_id, body.vital_signs, body.note, body.staff_concern,
        body.concern_note, session["role"]
    )


@app.get("/observations/watch")
def patient_observation_watch(
    limit: int = 100,
    authorization: str | None = Header(default=None)
):
    require_role(authorization, {"staff", "clinician", "admin"})
    return observations.observation_watch(limit)


@app.post("/observations/{observation_id}/acknowledge")
def acknowledge_patient_observation(
    observation_id: str,
    authorization: str | None = Header(default=None)
):
    session = require_role(authorization, {"clinician", "admin"})
    return observations.acknowledge_observation(observation_id, session["role"])


@app.get("/clinician/assessments")
def clinician_assessments(
    status: str = "pending_review",
    authorization: str | None = Header(default=None)
):
    require_role(authorization, {"clinician", "admin"})
    if status not in {"pending_review", "reviewed", "all"}:
        raise HTTPException(400, "Invalid status filter")
    return services.list_clinical_assessments(status)


@app.post("/clinician/assessments/batch")
def clinician_assessments_batch(
    body: BatchAssessmentRequest,
    authorization: str | None = Header(default=None)
):
    require_role(authorization, {"clinician", "admin"})
    return services.batch_assessment_overview(body.assessment_ids)


@app.get("/clinician/assessments/{assessment_id}")
def clinician_assessment_detail(
    assessment_id: str,
    authorization: str | None = Header(default=None)
):
    require_role(authorization, {"clinician", "admin"})
    return services.get_clinical_assessment(assessment_id)


@app.get("/clinician/assessments/{assessment_id}/suggestion")
def clinician_assessment_suggestion(
    assessment_id: str,
    authorization: str | None = Header(default=None)
):
    require_role(authorization, {"clinician", "admin"})
    assessment = services.get_clinical_assessment(assessment_id)
    quality = assessment.get("intake_quality") or {}
    missing = quality.get("missing_information") or []

    # The current experimental baseline requires age for its rule calculations.
    # Do not pass an incomplete record into it or silently impute an age.
    if "age_years" in missing:
        return {
            "available": True,
            "triage_level": None,
            "department": None,
            "red_flag_codes": [],
            "confidence": None,
            "department_confidence": None,
            "model_version": None,
            "prediction_source": "abstained_before_model",
            "reason_codes": ["MISSING_REQUIRED_AGE"],
            "safety_triggers": [],
            "abstained": True,
            "abstention_reason": "Age is missing; the experimental baseline cannot safely evaluate this record.",
            "missing_information": missing,
            "message": "Insufficient information. Obtain and verify the missing information; clinician assessment is required."
        }

    try:
        from ml.triage_predict import suggest_triage
        suggestion = suggest_triage(assessment["intake"])
        suggestion["missing_information"] = missing
        suggestion["intake_complete"] = quality.get("complete", False)
        suggestion["clinical_validation"] = (
            "Synthetic-data decision support only; not clinically validated. "
            "Model probability is not clinical certainty."
        )
        return suggestion
    except (FileNotFoundError, ModuleNotFoundError) as exc:
        return {
            "available": False,
            "prediction_source": "model_unavailable",
            "abstained": True,
            "abstention_reason": "The experimental model artifact is unavailable.",
            "missing_information": missing,
            "message": str(exc)
        }


@app.post("/clinician/assessments/{assessment_id}/review")
def clinician_assessment_review(
    assessment_id: str,
    body: ClinicalReview,
    authorization: str | None = Header(default=None)
):
    session = require_role(authorization, {"clinician", "admin"})
    return services.review_clinical_assessment(
        assessment_id,
        body.triage_level,
        body.department,
        body.red_flag_codes,
        body.reviewer_note,
        body.override_reason,
        session["role"],
        body.model_suggestion
    )


@app.post("/clinician/assessments/{assessment_id}/reassess")
def clinician_assessment_reassess(
    assessment_id: str,
    body: ClinicalReassessment,
    authorization: str | None = Header(default=None)
):
    session = require_role(authorization, {"clinician", "admin"})
    return services.reassess_clinical_assessment(
        assessment_id,
        body.triage_level,
        body.department,
        body.red_flag_codes,
        body.reviewer_note,
        body.reason,
        session["role"],
    )


@app.get("/clinician/assessments/{assessment_id}/audit")
def clinician_assessment_audit(
    assessment_id: str,
    authorization: str | None = Header(default=None)
):
    require_role(authorization, {"clinician", "admin"})
    return services.clinical_assessment_audit(assessment_id)


# -------------------------
# PRODUCTION FRONTEND
# -------------------------
# Vite serves the frontend during development. Build with `npm run build`
# before deployment; only the generated distribution is mounted here.
FRONTEND_DIST = ROOT / "web" / "frontend" / "dist"
if FRONTEND_DIST.is_dir():
    app.mount(
        "/",
        StaticFiles(directory=str(FRONTEND_DIST), html=True),
        name="web"
    )
