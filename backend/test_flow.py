import pytest
from fastapi.testclient import TestClient

import db
import services
import observations


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "queuesense-test.sqlite3"))
    db.init()
    yield


def register(name, phone):
    return services.join("govt-hospital-hyderabad", name, phone, False, 10)


def submit_and_review(patient, level, department="General Medicine"):
    services.create_clinical_intake(
        patient["token_id"],
        {
            "chief_complaint": "Synthetic test complaint",
            "symptoms": "Synthetic test symptoms",
            "vital_signs": {},
        },
    )
    assessment = services.list_clinical_assessments("pending_review")[-1]
    return services.review_clinical_assessment(
        assessment["id"], level, department, [], "Test review", "", "clinician"
    )



def test_only_government_hospital_is_exposed(database):
    venues = services.venue_list()
    assert [venue["id"] for venue in venues] == ["govt-hospital-hyderabad"]
    assert venues[0]["name"] == "Government Hospital, Hyderabad"


def test_legacy_venue_is_not_open_for_new_registrations(database):
    with db.connect() as connection:
        connection.execute(
            """
            INSERT INTO venues(id, name, kind, counters, avg_service)
            VALUES (?, ?, ?, ?, ?)
            """,
            ("legacy-clinic", "Legacy Clinic", "Clinic", 1, 5),
        )
    with pytest.raises(Exception) as exc:
        services.join("legacy-clinic", "Legacy Patient", "9990001099")
    assert getattr(exc.value, "status_code", None) == 404

def test_patient_registration_and_duplicate_protection(database):
    patient = register("Test Patient", "9990001001")
    assert patient["token_id"]
    assert patient["access_key"]
    assert patient["number"] == 1

    with pytest.raises(Exception) as exc:
        register("Duplicate Patient", "9990001001")
    assert getattr(exc.value, "status_code", None) == 409


def test_clinician_reviewed_priority_controls_call_next(database):
    routine = register("Routine Patient", "9990001002")
    urgent = register("Urgent Patient", "9990001003")

    submit_and_review(routine, 4)
    submit_and_review(urgent, 1)

    queue = services.staff_queue("govt-hospital-hyderabad")
    waiting = [item for item in queue["tokens"] if item["status"] == "waiting"]
    assert waiting[0]["id"] == urgent["token_id"]
    assert waiting[0]["triage_level"] == 1
    assert waiting[0]["clinical_status"] == "reviewed"

    called = services.call_next("govt-hospital-hyderabad")
    assert called["called"]["id"] == urgent["token_id"]


def test_department_queue_calls_only_the_selected_department(database):
    medicine = register("Medicine Queue Patient", "9990001391")
    orthopaedics = register("Orthopaedics Queue Patient", "9990001392")
    submit_and_review(medicine, 4, "General Medicine")
    submit_and_review(orthopaedics, 3, "Orthopaedics")

    called = services.call_next("govt-hospital-hyderabad", "Orthopaedics")
    assert called["called"]["id"] == orthopaedics["token_id"]

    called = services.call_next("govt-hospital-hyderabad", "General Medicine")
    assert called["called"]["id"] == medicine["token_id"]


def test_pending_intake_is_not_misrepresented_as_triaged(database):
    patient = register("Pending Patient", "9990001004")
    services.create_clinical_intake(
        patient["token_id"],
        {"chief_complaint": "Synthetic complaint", "vital_signs": {}},
    )

    detail = services.get_clinical_assessment(
        services.list_clinical_assessments("pending_review")[0]["id"]
    )
    assert detail["assessment_status"] == "pending_review"
    assert detail["triage_level"] is None

    queue = services.staff_queue("govt-hospital-hyderabad")
    item = next(x for x in queue["tokens"] if x["id"] == patient["token_id"])
    assert item["clinical_status"] == "pending_review"
    assert item["triage_level"] is None


def test_clinician_reassessment_updates_live_queue_priority_and_audit(database):
    first = register("Reassessment Patient", "9990001491")
    second = register("Other Department Patient", "9990001492")
    submit_and_review(first, 4, "General Medicine")
    submit_and_review(second, 3, "Orthopaedics")

    target = next(
        item for item in services.list_clinical_assessments("reviewed")
        if item["token_number"] == first["number"]
    )
    updated = services.reassess_clinical_assessment(
        target["id"],
        1,
        "Emergency/Casualty",
        ["RF_CHEST_PAIN_CARDIAC"],
        "New concern recorded during reassessment.",
        "Clinician reassessed after reviewing new observations.",
        "clinician",
    )
    assert updated["triage_level"] == 1
    assert updated["department"] == "Emergency/Casualty"

    called = services.call_next("govt-hospital-hyderabad")
    assert called["called"]["id"] == first["token_id"]
    audit = services.clinical_assessment_audit(target["id"])
    assert any(event["action"] == "clinician_reassessed" for event in audit)


def test_clinician_reassessment_requires_a_reason(database):
    patient = register("Reassessment Reason Patient", "9990001493")
    submit_and_review(patient, 4)
    target = next(
        item for item in services.list_clinical_assessments("reviewed")
        if item["token_number"] == patient["number"]
    )
    with pytest.raises(Exception) as exc:
        services.reassess_clinical_assessment(
            target["id"], 3, "General Medicine", [], "", "", "clinician"
        )
    assert getattr(exc.value, "status_code", None) == 400


def test_customer_wait_position_matches_clinical_priority(database):
    routine = register("Routine Patient", "9990001005")
    urgent = register("Urgent Patient", "9990001006")
    submit_and_review(routine, 5)
    submit_and_review(urgent, 2)

    assert services.customer_status(routine["token_id"])["people_ahead"] == 1
    assert services.customer_status(urgent["token_id"])["people_ahead"] == 0


def test_queue_lifecycle(database):
    patient = register("Lifecycle Patient", "9990001007")
    called = services.call_next("govt-hospital-hyderabad")
    assert called["called"]["id"] == patient["token_id"]
    assert services.customer_status(patient["token_id"])["status"] == "serving"

    assert services.finish_token(patient["token_id"])["ok"] is True
    assert services.customer_status(patient["token_id"])["status"] == "done"

def test_legacy_integer_id_database_remains_compatible(database):
    import sqlite3

    # Recreate the earlier production-like schema that existed before the
    # UUID/new-audit migration. Existing venue rows are retained.
    with sqlite3.connect(db.DB_PATH) as connection:
        connection.executescript(
            """
            DROP TABLE messages;
            DROP TABLE clinical_assessment_audit;
            DROP TABLE clinical_assessments;
            DROP TABLE tokens;

            CREATE TABLE tokens(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                venue_id TEXT NOT NULL,
                number INTEGER NOT NULL,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                priority INTEGER DEFAULT 0,
                travel_min INTEGER DEFAULT 15,
                status TEXT NOT NULL DEFAULT 'waiting',
                joined_at TEXT NOT NULL,
                called_at TEXT,
                finished_at TEXT,
                alerted_leave INTEGER DEFAULT 0,
                asked_still INTEGER DEFAULT 0,
                asked_at TEXT,
                access_key_hash TEXT
            );

            CREATE TABLE messages(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token_id INTEGER NOT NULL,
                venue_id TEXT NOT NULL,
                text TEXT NOT NULL,
                kind TEXT DEFAULT 'info',
                created_at TEXT NOT NULL
            );

            CREATE TABLE clinical_assessments(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token_id INTEGER NOT NULL,
                triage_level TEXT NOT NULL
                    CHECK(triage_level IN ('1','2','3','4','5','ABSTAIN')),
                department TEXT,
                red_flag_codes TEXT NOT NULL DEFAULT '[]',
                confidence REAL,
                model_version TEXT,
                assessment_status TEXT NOT NULL DEFAULT 'pending_review',
                override_reason TEXT,
                created_at TEXT NOT NULL,
                original_triage_level TEXT,
                reviewed_by TEXT,
                reviewed_at TEXT,
                model_output_json TEXT,
                intake_json TEXT,
                updated_at TEXT,
                reviewer_role TEXT,
                reviewer_note TEXT
            );

            CREATE TABLE clinical_assessment_audit(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                assessment_id INTEGER NOT NULL,
                clinician_id TEXT,
                action TEXT NOT NULL,
                previous_triage_level TEXT,
                new_triage_level TEXT,
                reason TEXT,
                created_at TEXT NOT NULL
            );
            """
        )

    patient = register("Legacy Schema Patient", "9990001008")
    assert isinstance(patient["token_id"], int)

    intake = services.create_clinical_intake(
        patient["token_id"],
        {"chief_complaint": "Synthetic legacy test", "vital_signs": {}},
    )
    assert isinstance(intake["assessment_id"], int)
    assert intake["triage_level"] is None

    pending = services.get_clinical_assessment(intake["assessment_id"])
    assert pending["assessment_status"] == "pending_review"
    assert pending["triage_level"] is None

    services.review_clinical_assessment(
        intake["assessment_id"], 4, "General Medicine",
        ["RF_TEST"], "Legacy database review", "", "clinician"
    )
    audit = services.clinical_assessment_audit(intake["assessment_id"])
    assert audit[-1]["actor_role"] == "clinician"
    assert audit[-1]["details"]["new_triage_level"] == 4

    urgent = register("Legacy Urgent Patient", "9990001009")
    urgent_intake = services.create_clinical_intake(
        urgent["token_id"],
        {"chief_complaint": "Synthetic urgent test", "vital_signs": {}},
    )
    services.review_clinical_assessment(
        urgent_intake["assessment_id"], 1, "Emergency/Casualty",
        [], "Level one", "", "clinician"
    )

    called = services.call_next("govt-hospital-hyderabad")
    assert called["called"]["id"] == urgent["token_id"]



def test_http_api_end_to_end(database, monkeypatch):
    monkeypatch.setenv("QS_AUTH_SECRET", "ci-secret-value-that-is-long-enough-for-hmac")
    monkeypatch.setenv("QS_STAFF_PASSWORD", "test-staff-password")
    monkeypatch.setenv("QS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setenv("QS_CLINICIAN_PASSWORD", "test-clinician-password")

    from fastapi.testclient import TestClient
    import main

    with TestClient(main.app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["database"] == "connected"
        assert health.headers["x-content-type-options"] == "nosniff"

        joined = client.post(
            "/join",
            json={
                "venue_id": "govt-hospital-hyderabad",
                "name": "API Workflow Patient",
                "phone": "9990001010",
                "priority": False,
                "travel_min": 10,
            },
        )
        assert joined.status_code == 200
        patient = joined.json()
        patient_headers = {"Authorization": "Bearer " + patient["access_key"]}

        import fitz
        pdf = fitz.open()
        page = pdf.new_page()
        page.insert_text((72, 72), "Synthetic slip complaint: patient reports mild cough")
        slip_response = client.post(
            f"/clinical/intake/{patient['token_id']}/slip",
            headers=patient_headers,
            files={"file": ("general-slip.pdf", pdf.tobytes(), "application/pdf")},
        )
        assert slip_response.status_code == 200
        assert "mild cough" in slip_response.json()["extracted_text"]

        intake = client.post(
            f"/clinical/intake/{patient['token_id']}",
            headers=patient_headers,
            json={
                "chief_complaint": "Synthetic API test complaint",
                "symptoms": "Synthetic test symptoms",
                "vital_signs": {"spo2_pct": 98},
            },
        )
        assert intake.status_code == 200

        clinician_login = client.post(
            "/auth/clinician/login",
            json={"password": "test-clinician-password"},
        )
        assert clinician_login.status_code == 200
        clinician_headers = {
            "Authorization": "Bearer " + clinician_login.json()["access_token"]
        }

        worklist = client.get(
            "/clinician/assessments?status=pending_review",
            headers=clinician_headers,
        )
        assert worklist.status_code == 200
        assessment_id = worklist.json()[0]["id"]

        suggestion = client.get(
            f"/clinician/assessments/{assessment_id}/suggestion",
            headers=clinician_headers,
        )
        assert suggestion.status_code == 200
        assert "available" in suggestion.json()

        reviewed = client.post(
            f"/clinician/assessments/{assessment_id}/review",
            headers=clinician_headers,
            json={
                "triage_level": 2,
                "department": "Emergency/Casualty",
                "red_flag_codes": ["RF_TEST"],
                "reviewer_note": "Synthetic clinician review",
                "override_reason": "",
            },
        )
        assert reviewed.status_code == 200

        staff_login = client.post(
            "/auth/staff/login",
            json={"password": "test-staff-password"},
        )
        assert staff_login.status_code == 200
        staff_headers = {
            "Authorization": "Bearer " + staff_login.json()["access_token"]
        }

        queue = client.get(
            "/staff/queue/govt-hospital-hyderabad", headers=staff_headers
        )
        assert queue.status_code == 200
        assert queue.json()["tokens"][0]["triage_level"] == 2

        capacity = client.get(
            "/operations/capacity/govt-hospital-hyderabad",
            headers=staff_headers,
        )
        assert capacity.status_code == 200
        assert capacity.json()["waiting"] == 1
        assert capacity.json()["serving"] == 0

        scenario = client.post(
            "/operations/simulate/govt-hospital-hyderabad",
            headers=staff_headers,
            json={
                "horizon_minutes": 60,
                "counters": 5,
                "avg_service_min": 15,
                "arrival_rate_per_hour": 10,
                "surge_factor": 2,
                "break_minutes": 0,
            },
        )
        assert scenario.status_code == 200
        assert scenario.json()["simulation_only"] is True
        assert scenario.json()["live_queue_modified"] is False

        called = client.post(
            "/call-next/govt-hospital-hyderabad", headers=staff_headers
        )
        assert called.status_code == 200
        assert called.json()["called"]["id"] == patient["token_id"]

        finished = client.post(
            f"/finish/{patient['token_id']}", headers=staff_headers
        )
        assert finished.status_code == 200
        status = client.get(
            f"/status/{patient['token_id']}", headers=patient_headers
        )
        assert status.status_code == 200
        assert status.json()["status"] == "done"

def test_call_next_pauses_until_pending_intake_is_reviewed(database):
    pending_patient = register("Pending Review Patient", "9990001011")
    routine_patient = register("Routine Patient", "9990001012")
    services.create_clinical_intake(
        pending_patient["token_id"],
        {"chief_complaint": "Synthetic complaint", "vital_signs": {}},
    )

    queue = services.staff_queue("govt-hospital-hyderabad")
    assert queue["pending_review_count"] == 1
    assert queue["tokens"][0]["id"] == pending_patient["token_id"]
    assert queue["tokens"][0]["triage_level"] is None
    assert services.customer_status(routine_patient["token_id"])["people_ahead"] == 1

    paused = services.call_next("govt-hospital-hyderabad")
    assert paused["called"] is None
    assert paused["pending_reviews"] == 1

    assessment = services.list_clinical_assessments("pending_review")[0]
    services.review_clinical_assessment(
        assessment["id"], 2, "Emergency/Casualty",
        ["RF_TEST"], "Synthetic review", "", "clinician"
    )
    called = services.call_next("govt-hospital-hyderabad")
    assert called["called"]["id"] == pending_patient["token_id"]



def test_login_rate_limiter_rejects_excess_attempts(database):
    import main
    from starlette.requests import Request

    request = Request({
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/",
        "raw_path": b"/",
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 1234),
        "server": ("testserver", 80),
    })
    key = ("test-rate-limit", "127.0.0.1")
    main.attempts.pop(key, None)

    main.rate_limit(request, "test-rate-limit", limit=2, window=60)
    main.rate_limit(request, "test-rate-limit", limit=2, window=60)
    with pytest.raises(Exception) as exc:
        main.rate_limit(request, "test-rate-limit", limit=2, window=60)
    assert getattr(exc.value, "status_code", None) == 429


def test_clinical_intake_reports_missing_information_without_filling_values(database):
    patient = register("Incomplete Intake Patient", "9990001013")
    result = services.create_clinical_intake(
        patient["token_id"],
        {
            "chief_complaint": "Synthetic test complaint",
            "symptoms": "",
            "age_years": None,
            "vital_signs": {"spo2_pct": 98},
        },
    )
    quality = result["intake_quality"]
    assert quality["complete"] is False
    assert "age_years" in quality["missing_information"]
    assert "vital_signs.bp_systolic" in quality["missing_information"]
    assert "vital_signs.pulse_bpm" in quality["missing_information"]

    detail = services.get_clinical_assessment(result["assessment_id"])
    assert detail["intake"].get("age_years") is None
    assert detail["intake_quality"] == quality


@pytest.mark.parametrize(
    "vitals",
    [
        {"spo2_pct": 101},
        {"pulse_bpm": -1},
        {"temp_c": 99},
        {"bp_systolic": 80, "bp_diastolic": 100},
        {"pulse_bpm": "not-a-number"},
        {"respiratory_rate": float("inf")},
    ],
)
def test_clinical_intake_rejects_implausible_or_malformed_vitals(database, vitals):
    from fastapi import HTTPException

    patient = register("Invalid Vitals Patient", "9990001014")
    with pytest.raises(HTTPException) as exc:
        services.create_clinical_intake(
            patient["token_id"],
            {"chief_complaint": "Synthetic test", "vital_signs": vitals},
        )
    assert exc.value.status_code == 400


def test_clinical_intake_accepts_broadly_plausible_measurements(database):
    patient = register("Valid Vitals Patient", "9990001015")
    result = services.create_clinical_intake(
        patient["token_id"],
        {
            "chief_complaint": "Synthetic test",
            "age_years": 35,
            "vital_signs": {
                "bp_systolic": 120,
                "bp_diastolic": 80,
                "pulse_bpm": 72,
                "temp_c": 36.8,
                "spo2_pct": 98,
                "respiratory_rate": 16,
            },
        },
    )
    assert result["intake_quality"]["complete"] is True
    assert result["intake_quality"]["missing_information"] == []


def test_clinician_must_explain_override_of_concrete_model_suggestion(database):
    from fastapi import HTTPException

    patient = register("Override Reason Patient", "9990001016")
    intake = services.create_clinical_intake(
        patient["token_id"],
        {"chief_complaint": "Synthetic complaint", "age_years": 30, "vital_signs": {}},
    )
    suggestion = {
        "available": True,
        "triage_level": 3,
        "department": "General Medicine",
        "abstained": False,
        "prediction_source": "synthetic_ml_model",
    }
    with pytest.raises(HTTPException) as exc:
        services.review_clinical_assessment(
            intake["assessment_id"], 4, "General Medicine", [],
            "Clinician review", "", "clinician", suggestion
        )
    assert exc.value.status_code == 400
    assert "override reason" in exc.value.detail.lower()

    result = services.review_clinical_assessment(
        intake["assessment_id"], 4, "General Medicine", [],
        "Clinician review", "Clinical reassessment supports level 4",
        "clinician", suggestion
    )
    assert result["assessment_status"] == "reviewed"
    audit = services.clinical_assessment_audit(intake["assessment_id"])
    assert audit[-1]["details"]["model_suggestion"] == suggestion
    assert audit[-1]["details"]["override_reason"] == "Clinical reassessment supports level 4"


def test_structured_slip_extraction_returns_unverified_source_grounded_candidates():
    from document_extraction import extract_structured_fields

    result = extract_structured_fields(
        "Chief complaint: Fever\nAge: 34 years\nBP: 120/80 mmHg\n"
        "Pulse: 88 bpm\nTemperature: 37.2 C\nSpO2: 98%\n"
        "Medications: Paracetamol"
    )
    fields = result["fields"]
    assert fields["chief_complaint"]["value"] == "Fever"
    assert fields["age_years"]["value"] == 34
    assert fields["blood_pressure"]["value"] == {
        "systolic": 120, "diastolic": 80
    }
    assert fields["pulse_bpm"]["value"] == 88
    assert fields["temperature_c"]["value"] == 37.2
    assert fields["spo2_pct"]["value"] == 98
    assert fields["medications"]["value"] == "Paracetamol"
    assert all(
        item is None or item["verified"] is False
        for item in fields.values()
    )
    assert "triage_level" in result["not_extracted"]
    assert result["all_candidates_unverified"] is True


def test_structured_slip_extraction_does_not_guess_missing_fields():
    from document_extraction import extract_structured_fields

    result = extract_structured_fields("Patient attended outpatient department.")
    assert all(value is None for value in result["fields"].values())
    assert result["all_candidates_unverified"] is True


def test_batch_assessment_overview_is_bounded_and_makes_no_clinical_decisions(database):
    patient = register("Batch Patient", "9990001091")
    intake = services.create_clinical_intake(
        patient["token_id"],
        {"chief_complaint": "Synthetic batch test", "vital_signs": {}},
    )
    result = services.batch_assessment_overview([intake["assessment_id"]])
    assert result["count"] == 1
    assert result["items"][0]["available"] is True
    assert result["items"][0]["patient_name"] == "Batch Patient"
    assert result["items"][0]["intake_complete"] is False
    assert result["items"][0]["requires_individual_clinician_review"] is True
    assert result["clinical_decisions_made"] is False

    with pytest.raises(Exception) as duplicate:
        services.batch_assessment_overview([
            intake["assessment_id"], intake["assessment_id"]
        ])
    assert getattr(duplicate.value, "status_code", None) == 400

    with pytest.raises(Exception) as oversized:
        services.batch_assessment_overview(list(range(51)))
    assert getattr(oversized.value, "status_code", None) == 400


def test_patient_observation_watch_records_measurements_and_manual_concern(database):
    patient = register("Observation Patient", "9990001291")
    recorded = observations.record_observation(
        patient["token_id"],
        {"pulse_bpm": 92, "spo2_pct": 97},
        "Repeat observations recorded by staff.",
        True,
        "Staff requests clinician reassessment.",
        "staff",
    )
    assert recorded["staff_concern"] is True
    assert recorded["acknowledged"] is False

    watch = observations.observation_watch()
    item = next(x for x in watch["items"] if x["id"] == recorded["id"])
    assert item["vital_signs"]["pulse_bpm"] == 92
    assert item["patient_name"] == "Observation Patient"
    assert watch["automated_deterioration_detection"] is False

    acknowledged = observations.acknowledge_observation(recorded["id"], "clinician")
    assert acknowledged["acknowledged"] is True
    refreshed = observations.observation_watch()
    item = next(x for x in refreshed["items"] if x["id"] == recorded["id"])
    assert item["acknowledged"] is True
    assert item["acknowledged_by"] == "clinician"


def test_patient_observation_rejects_unexplained_concern_and_invalid_vitals(database):
    patient = register("Observation Validation Patient", "9990001292")
    with pytest.raises(Exception) as concern:
        observations.record_observation(
            patient["token_id"], {"pulse_bpm": 80}, "", True, "", "staff"
        )
    assert getattr(concern.value, "status_code", None) == 400

    with pytest.raises(Exception) as vital:
        observations.record_observation(
            patient["token_id"], {"spo2_pct": 150}, "", False, "", "staff"
        )
    assert getattr(vital.value, "status_code", None) == 400


def test_capacity_snapshot_reports_aggregate_workload_without_patient_identifiers(database):
    first = register("Capacity Patient One", "9990001191")
    second = register("Capacity Patient Two", "9990001192")
    services.create_clinical_intake(
        first["token_id"],
        {"chief_complaint": "Synthetic complaint", "vital_signs": {}},
    )
    snapshot = __import__("capacity_intelligence").capacity_snapshot(
        "govt-hospital-hyderabad"
    )
    assert snapshot["waiting"] == 2
    assert snapshot["serving"] == 0
    assert snapshot["configured_counters"] == 5
    assert snapshot["service_sample_count"] == 0
    assert snapshot["departments"][0]["estimate_basis"] == "venue_configured_fallback"
    assert "patient_name" not in snapshot
    assert "token_id" not in snapshot


def test_capacity_snapshot_includes_optional_experimental_ml_estimate(database, monkeypatch):
    import capacity_intelligence

    register("ML Wait Patient", "9990001294")
    monkeypatch.setattr(
        capacity_intelligence,
        "_experimental_ml_wait",
        lambda waiting, counters, priority_share, service_time: 17,
    )
    snapshot = capacity_intelligence.capacity_snapshot("govt-hospital-hyderabad")
    assert snapshot["experimental_ml_wait_min"] == 17
    assert "synthetic queue simulations" in snapshot["experimental_ml_wait_notice"]


def test_capacity_simulation_is_read_only_and_bounds_projected_backlog(database):
    patient = register("Simulation Patient", "9990001193")
    before = services.public_queue("govt-hospital-hyderabad")
    result = __import__("capacity_intelligence").simulate_capacity(
        "govt-hospital-hyderabad",
        60, 2, 10, 20, 2, 0,
    )
    after = services.public_queue("govt-hospital-hyderabad")
    assert result["simulation_only"] is True
    assert result["live_queue_modified"] is False
    assert result["projected_arrivals"] == 40
    assert result["projected_backlog"] == 29
    assert before["waiting"] == after["waiting"] == 1
    assert patient["token_id"]


def test_capacity_simulation_handles_zero_arrivals_and_breaks(database):
    result = __import__("capacity_intelligence").simulate_capacity(
        "govt-hospital-hyderabad",
        60, 5, 15, 0, 1, 60,
    )
    assert result["projected_arrivals"] == 0
    assert result["estimated_service_capacity"] == 0
    assert result["projected_backlog"] == 0
    assert result["projected_utilization_pct"] == 0

def test_security_headers_support_voice_input_and_block_geolocation(database):
    from main import app

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["permissions-policy"] == (
        "camera=(self), microphone=(self), geolocation=()"
    )
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
