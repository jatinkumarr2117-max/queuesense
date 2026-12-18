
import os
import sys
import json
import uuid
import tempfile
import traceback

from pathlib import Path


# ============================================================
# PROJECT PATHS
# ============================================================

BACKEND = Path(__file__).resolve().parent
ROOT = BACKEND.parent

sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(ROOT))


# ============================================================
# ISOLATED DATABASE
# ============================================================

temporary_directory = tempfile.TemporaryDirectory(
    prefix="queuesense_tests_"
)

TEST_DB = Path(temporary_directory.name) / "queue_test.db"

os.environ["QS_DB"] = str(TEST_DB)
os.environ["QS_AUTH_SECRET"] = (
    "queuesense_isolated_test_secret_"
    "never_use_in_production_2026"
)


# ============================================================
# TEST REPORT
# ============================================================

PASSED = []
FAILED = []
SKIPPED = []


def report(name, function):
    try:
        function()
        PASSED.append(name)
        print(f"PASS: {name}")

    except Exception as exc:
        FAILED.append((name, str(exc)))
        print(f"FAIL: {name} - {type(exc).__name__}: {exc}")
        traceback.print_exc()


def skip(name, reason):
    SKIPPED.append((name, reason))
    print(f"SKIP: {name} - {reason}")


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def unique_phone():
    import time
    return str(7000000000 + (time.time_ns() % 2999999999))


def expect_http_error(function, expected_status):
    from fastapi import HTTPException

    try:
        function()
    except HTTPException as exc:
        check(
            exc.status_code == expected_status,
            f"Expected HTTP {expected_status}, got "
            f"{exc.status_code}: {exc.detail}"
        )
        return exc

    raise AssertionError(
        f"Expected HTTPException status {expected_status}"
    )


# ============================================================
# IMPORT APPLICATION MODULES
# ============================================================

import db
import migrate
import auth
import services


# ============================================================
# DATABASE INITIALIZATION
# ============================================================

def test_database_initialization():
    db.init()

    check(TEST_DB.exists(), "Temporary database was not created")

    with db.connect() as conn:
        tables = {
            row["name"]
            for row in conn.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type='table'
                """
            ).fetchall()
        }

    required = {
        "venues",
        "tokens",
        "messages",
        "clinical_assessments"
    }

    check(
        required.issubset(tables),
        f"Missing database tables: {required - tables}"
    )


def test_database_migrations():
    migrate.apply_pending_migrations()

    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT version, name
            FROM schema_migrations
            ORDER BY version
            """
        ).fetchall()

    versions = [row["version"] for row in rows]

    check(
        versions == [1, 2, 3, 4],
        f"Unexpected migration history: {versions}"
    )


def test_clinical_schema():
    with db.connect() as conn:
        intake_columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(clinical_intakes)"
            ).fetchall()
        }

        assessment_columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(clinical_assessments)"
            ).fetchall()
        }

        clinician_columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(clinicians)"
            ).fetchall()
        }

        audit = conn.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type='table'
            AND name='clinical_assessment_audit'
            """
        ).fetchone()

    required_intake = {
        "token_id",
        "chief_complaint",
        "vital_signs",
        "age_years",
        "age_months",
        "sex",
        "pregnant",
        "arrival_mode",
        "triage_status"
    }

    required_assessment = {
        "token_id",
        "triage_level",
        "department",
        "red_flag_codes",
        "confidence",
        "model_version",
        "assessment_status",
        "original_triage_level",
        "reviewed_by",
        "reviewed_at",
        "model_output_json"
    }

    required_clinician = {
        "id",
        "username",
        "password_hash",
        "full_name",
        "is_active"
    }

    check(
        required_intake.issubset(intake_columns),
        "Clinical intake schema is incomplete"
    )

    check(
        required_assessment.issubset(assessment_columns),
        "Clinical assessment schema is incomplete"
    )

    check(
        required_clinician.issubset(clinician_columns),
        "Clinician schema is incomplete"
    )

    check(audit is not None, "Clinical audit table missing")


# ============================================================
# AUTHENTICATION TESTS
# ============================================================

def test_password_security():
    password = "QueueSense-Test-Password-2026!"

    stored_hash = auth.hash_clinician_password(password)

    check(stored_hash != password, "Password was not hashed")

    check(
        auth.verify_clinician_password(password, stored_hash),
        "Correct password was rejected"
    )

    check(
        not auth.verify_clinician_password(
            "Wrong-Password",
            stored_hash
        ),
        "Incorrect password was accepted"
    )


def test_session_authorization():
    token = auth.make_session("staff")

    payload = auth.verify_session(token, {"staff"})

    check(payload["role"] == "staff", "Wrong session role")

    expect_http_error(
        lambda: auth.verify_session(token, {"admin"}),
        401
    )

    expect_http_error(
        lambda: auth.require_role(None, {"staff"}),
        401
    )


# ============================================================
# CLINICIAN SETUP
# ============================================================

CLINICIAN_ID = str(uuid.uuid4())
CLINICIAN_USERNAME = "isolated_test_clinician"
CLINICIAN_PASSWORD = "QueueSense-Clinician-Test-2026!"
CLINICIAN_SESSION = None


def create_test_clinician():
    global CLINICIAN_SESSION

    password_hash = auth.hash_clinician_password(
        CLINICIAN_PASSWORD
    )

    with db.connect(immediate=True) as conn:
        conn.execute(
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
                CLINICIAN_ID,
                CLINICIAN_USERNAME,
                password_hash,
                "Isolated Test Clinician"
            )
        )

    CLINICIAN_SESSION = auth.make_session(
        "clinician",
        clinician_id=CLINICIAN_ID
    )

    check(
        auth.verify_clinician_password(
            CLINICIAN_PASSWORD,
            password_hash
        ),
        "Clinician password verification failed"
    )

    payload = auth.verify_session(
        CLINICIAN_SESSION,
        {"clinician"}
    )

    check(
        payload.get("clinician_id") == CLINICIAN_ID,
        "Clinician session has incorrect ID"
    )


# ============================================================
# SYNTHETIC PATIENT CREATION
# ============================================================

def create_patient(name="Synthetic Test Patient"):
    venues = services.venue_list()

    check(bool(venues), "No venues available")

    result = services.join(
        venue_id=venues[0]["id"],
        name=name,
        phone=unique_phone(),
        travel_min=10
    )

    check(result.get("token_id") is not None, "Token ID missing")
    check(result.get("access_key"), "Customer access key missing")

    return result


def test_synthetic_patient_creation():
    patient = create_patient()

    with db.connect() as conn:
        row = conn.execute(
            """
            SELECT id, access_key_hash, status
            FROM tokens
            WHERE id=?
            """,
            (patient["token_id"],)
        ).fetchone()

    check(row is not None, "Synthetic patient not stored")
    check(row["status"] == "waiting", "Incorrect patient status")

    check(
        row["access_key_hash"] is not None,
        "Customer access key hash not stored"
    )

    check(
        row["access_key_hash"] != patient["access_key"],
        "Plain-text access key was stored"
    )


# ============================================================
# CLINICAL INTAKE TESTS
# ============================================================

INTAKE_PATIENT = None
INTAKE_RESULT = None


def test_customer_authentication():
    global INTAKE_PATIENT

    INTAKE_PATIENT = create_patient(
        "Clinical Intake Test Patient"
    )

    auth.require_customer(
        INTAKE_PATIENT["token_id"],
        "Bearer " + INTAKE_PATIENT["access_key"]
    )

    expect_http_error(
        lambda: auth.require_customer(
            INTAKE_PATIENT["token_id"],
            "Bearer definitely-wrong-key"
        ),
        401
    )


def test_clinical_intake_persistence():
    global INTAKE_RESULT

    patient = INTAKE_PATIENT

    check(patient is not None, "Intake patient was not created")

    auth.require_customer(
        patient["token_id"],
        "Bearer " + patient["access_key"]
    )

    INTAKE_RESULT = services.create_clinical_intake(
        token_id=patient["token_id"],
        chief_complaint="Fever and headache",
        symptoms="Fever, headache and weakness",
        symptom_duration="Two days",
        medical_history="No known chronic conditions",
        current_medications="None",
        allergies="None known",
        vital_signs={
            "pulse_bpm": 90,
            "temp_c": 38.2,
            "spo2_pct": 98
        },
        age_years=30,
        age_months=None,
        sex="unspecified",
        pregnant=None,
        arrival_mode="walk_in"
    )

    check(
        INTAKE_RESULT["status"] == "submitted",
        "Clinical intake was not submitted"
    )

    check(
        INTAKE_RESULT["triage_status"] in (
            "completed",
            "unavailable"
        ),
        "Unexpected triage status"
    )

    with db.connect() as conn:
        row = conn.execute(
            """
            SELECT *
            FROM clinical_intakes
            WHERE token_id=?
            """,
            (patient["token_id"],)
        ).fetchone()

    check(row is not None, "Clinical intake was not persisted")

    check(
        row["chief_complaint"] == "Fever and headache",
        "Chief complaint was not saved"
    )

    check(
        row["triage_status"] == INTAKE_RESULT["triage_status"],
        "Saved triage status does not match response"
    )


def test_duplicate_intake_rejection():
    patient = INTAKE_PATIENT

    expect_http_error(
        lambda: services.create_clinical_intake(
            token_id=patient["token_id"],
            chief_complaint="Duplicate test complaint"
        ),
        409
    )

    with db.connect() as conn:
        count = conn.execute(
            """
            SELECT COUNT(*) AS n
            FROM clinical_intakes
            WHERE token_id=?
            """,
            (patient["token_id"],)
        ).fetchone()["n"]

    check(count == 1, "Duplicate intake was inserted")


# ============================================================
# CLINICAL ASSESSMENT CREATION
# ============================================================

def create_assessment(triage_level="3"):
    patient = create_patient("Clinical Review Test Patient")

    with db.connect(immediate=True) as conn:
        cursor = conn.execute(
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
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                patient["token_id"],
                triage_level,
                "General Medicine",
                json.dumps([]),
                0.85,
                "ISOLATED_TEST",
                "pending_review",
                services.now(),
                json.dumps({
                    "triage_level": triage_level,
                    "prediction_source": "ISOLATED_TEST",
                    "confidence": 0.85
                })
            )
        )

        assessment_id = cursor.lastrowid

    check(assessment_id is not None, "Assessment was not created")

    return assessment_id, patient


# ============================================================
# CLINICAL REVIEW ENDPOINT
# ============================================================

def review_assessment(assessment_id, body):
    import main

    return main.review_clinical_assessment(
        assessment_id,
        body,
        "Bearer " + CLINICIAN_SESSION
    )


def test_review_requires_rejection_reason():
    from main import ClinicalReview

    assessment_id, patient = create_assessment()

    body = ClinicalReview(action="rejected")

    expect_http_error(
        lambda: review_assessment(assessment_id, body),
        422
    )

    with db.connect() as conn:
        row = conn.execute(
            """
            SELECT assessment_status
            FROM clinical_assessments
            WHERE id=?
            """,
            (assessment_id,)
        ).fetchone()

    check(
        row["assessment_status"] == "pending_review",
        "Invalid rejection unexpectedly changed assessment"
    )


def test_clinician_approval():
    from main import ClinicalReview

    assessment_id, patient = create_assessment()

    result = review_assessment(
        assessment_id,
        ClinicalReview(action="approved")
    )

    check(result is not None, "Approval returned no result")

    with db.connect() as conn:
        row = conn.execute(
            """
            SELECT assessment_status, reviewed_by
            FROM clinical_assessments
            WHERE id=?
            """,
            (assessment_id,)
        ).fetchone()

    check(
        row["assessment_status"] == "approved",
        f"Unexpected approval status: {row['assessment_status']}"
    )

    check(
        row["reviewed_by"] == CLINICIAN_ID,
        "Approval was not associated with the clinician"
    )


# ============================================================
# CLINICIAN REJECTION
# ============================================================

def test_clinician_rejection():
    from main import ClinicalReview

    assessment_id, patient = create_assessment()

    rejection_reason = "Isolated test rejection"

    result = review_assessment(
        assessment_id,
        ClinicalReview(
            action="rejected",
            reason=rejection_reason
        )
    )

    check(result is not None, "Rejection returned no result")

    with db.connect() as conn:

        assessment = conn.execute(
            """
            SELECT assessment_status
            FROM clinical_assessments
            WHERE id=?
            """,
            (assessment_id,)
        ).fetchone()

        audit = conn.execute(
            """
            SELECT action, reason, clinician_id
            FROM clinical_assessment_audit
            WHERE assessment_id=?
            ORDER BY id DESC
            LIMIT 1
            """,
            (assessment_id,)
        ).fetchone()

    check(
        assessment is not None,
        "Rejected assessment was not found"
    )

    check(
        assessment["assessment_status"] == "rejected",
        "Rejection status was not saved"
    )

    check(
        audit is not None,
        "Rejection audit record was not created"
    )

    check(
        audit["action"] == "rejected",
        "Audit action was not recorded as rejected"
    )

    check(
        audit["reason"] == rejection_reason,
        "Rejection reason was not saved in clinical audit history"
    )

    check(
        audit["clinician_id"] == CLINICIAN_ID,
        "Rejection audit has incorrect clinician ID"
    )


# ============================================================
# CLINICIAN OVERRIDE
# ============================================================

def test_clinician_override():
    from main import ClinicalReview

    assessment_id, patient = create_assessment("3")

    result = review_assessment(
        assessment_id,
        ClinicalReview(
            action="overridden",
            triage_level="2",
            reason="Isolated test clinical override"
        )
    )

    check(result is not None, "Override returned no result")

    with db.connect() as conn:
        row = conn.execute(
            """
            SELECT
                triage_level,
                original_triage_level,
                assessment_status,
                override_reason
            FROM clinical_assessments
            WHERE id=?
            """,
            (assessment_id,)
        ).fetchone()

    check(
        row["triage_level"] == "2",
        "Override triage level was not saved"
    )

    check(
        row["original_triage_level"] == "3",
        "Original triage level was not preserved"
    )

    check(
        row["assessment_status"] == "overridden",
        "Override status was not saved"
    )

    check(
        row["override_reason"] == "Isolated test clinical override",
        "Override reason was not saved"
    )


# ============================================================
# DUPLICATE REVIEW PROTECTION
# ============================================================

def test_duplicate_review_protection():
    from main import ClinicalReview

    assessment_id, patient = create_assessment()

    review_assessment(
        assessment_id,
        ClinicalReview(action="approved")
    )

    expect_http_error(
        lambda: review_assessment(
            assessment_id,
            ClinicalReview(action="approved")
        ),
        409
    )


# ============================================================
# CLINICAL AUDIT HISTORY
# ============================================================

def test_clinical_audit_history():
    assessment_id, patient = create_assessment()

    from main import ClinicalReview

    review_assessment(
        assessment_id,
        ClinicalReview(
            action="overridden",
            triage_level="2",
            reason="Audit verification"
        )
    )

    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM clinical_assessment_audit
            WHERE assessment_id=?
            ORDER BY id
            """,
            (assessment_id,)
        ).fetchall()

    check(
        len(rows) >= 1,
        "Clinical audit history was not recorded"
    )

    check(
        rows[-1]["clinician_id"] == CLINICIAN_ID,
        "Audit record has incorrect clinician ID"
    )


# ============================================================
# ML MODULE DIAGNOSTIC
# ============================================================

def test_ml_module():
    module_path = ROOT / "ml" / "triage" / "triage_service.py"

    if not module_path.exists():
        raise ModuleNotFoundError(
            f"ML module not found at {module_path}"
        )

    from ml.triage.triage_service import assess_patient

    check(
        callable(assess_patient),
        "assess_patient is not callable"
    )


# ============================================================
# SQLITE INTEGRITY
# ============================================================

def test_sqlite_integrity():
    with db.connect() as conn:
        result = conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        foreign_key_errors = conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

    check(
        result == "ok",
        f"SQLite integrity check failed: {result}"
    )

    check(
        len(foreign_key_errors) == 0,
        f"Foreign key violations: {foreign_key_errors}"
    )


# ============================================================
# QUEUE FLOW TESTS
# ============================================================

def test_queue_flow():
    from test_flow import run

    check(run() is True, "Queue flow tests did not complete")


# ============================================================
# MAIN TEST EXECUTION
# ============================================================

def main():
    print("\n======================================")
    print(" QUEUESENSE ISOLATED TEST RUNNER")
    print("======================================")
    print("Temporary database:", TEST_DB)
    print("Main database will NOT be used.\n")

    report(
        "Database initialization",
        test_database_initialization
    )

    report(
        "Database migrations",
        test_database_migrations
    )

    report(
        "Clinical and queue schema",
        test_clinical_schema
    )

    report(
        "Password hashing and session authorization",
        lambda: (
            test_password_security(),
            test_session_authorization()
        )
    )

    report(
        "Synthetic patient creation",
        test_synthetic_patient_creation
    )

    report(
        "Existing queue-flow tests",
        test_queue_flow
    )

    report(
        "Clinician account creation",
        create_test_clinician
    )

    report(
        "Customer access-key authentication",
        test_customer_authentication
    )

    report(
        "Clinical intake persistence",
        test_clinical_intake_persistence
    )

    report(
        "Duplicate clinical intake rejection",
        test_duplicate_intake_rejection
    )

    report(
        "Review requires rejection reason",
        test_review_requires_rejection_reason
    )

    report(
        "Clinician approval workflow",
        test_clinician_approval
    )

    report(
        "Clinician rejection workflow",
        test_clinician_rejection
    )

    report(
        "Clinician override workflow",
        test_clinician_override
    )

    report(
        "Duplicate review protection",
        test_duplicate_review_protection
    )

    report(
        "Clinical audit history",
        test_clinical_audit_history
    )

    report(
        "SQLite database integrity",
        test_sqlite_integrity
    )

    try:
        test_ml_module()
        PASSED.append("ML triage module availability")
        print("PASS: ML triage module availability")

    except ModuleNotFoundError as exc:
        skip("ML triage module availability", str(exc))

    except Exception as exc:
        FAILED.append(
            ("ML triage module availability", str(exc))
        )
        print(
            "FAIL: ML triage module availability - "
            f"{type(exc).__name__}: {exc}"
        )
        traceback.print_exc()

    print("\n======================================")
    print(" FINAL TEST REPORT")
    print("======================================")

    print("PASSED :", len(PASSED))
    print("FAILED :", len(FAILED))
    print("SKIPPED:", len(SKIPPED))

    if FAILED:
        print("\nFailed tests:")
        for name, reason in FAILED:
            print(f" - {name}: {reason}")

    if SKIPPED:
        print("\nSkipped tests:")
        for name, reason in SKIPPED:
            print(f" - {name}: {reason}")

    print("\nTemporary database will now be removed.")
    print("Main database was NOT used.")

    if FAILED:
        print("\nRESULT: TESTS FAILED")
    else:
        print("\nRESULT: ALL EXECUTED TESTS PASSED")

    return len(FAILED) == 0


if __name__ == "__main__":
    success = False

    try:
        success = main()

    except Exception:
        traceback.print_exc()

    finally:
        temporary_directory.cleanup()

    sys.exit(0 if success else 1)
