import pytest

import db
import services


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "queuesense-test.sqlite3"))
    db.init()
    yield


def register(name, phone):
    return services.join("clinic-raman", name, phone, False, 10)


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

    queue = services.staff_queue("clinic-raman")
    waiting = [item for item in queue["tokens"] if item["status"] == "waiting"]
    assert waiting[0]["id"] == urgent["token_id"]
    assert waiting[0]["triage_level"] == 1
    assert waiting[0]["clinical_status"] == "reviewed"

    called = services.call_next("clinic-raman")
    assert called["called"]["id"] == urgent["token_id"]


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

    queue = services.staff_queue("clinic-raman")
    item = next(x for x in queue["tokens"] if x["id"] == patient["token_id"])
    assert item["clinical_status"] == "pending_review"
    assert item["triage_level"] is None


def test_customer_wait_position_matches_clinical_priority(database):
    routine = register("Routine Patient", "9990001005")
    urgent = register("Urgent Patient", "9990001006")
    submit_and_review(routine, 5)
    submit_and_review(urgent, 2)

    assert services.customer_status(routine["token_id"])["people_ahead"] == 1
    assert services.customer_status(urgent["token_id"])["people_ahead"] == 0


def test_queue_lifecycle(database):
    patient = register("Lifecycle Patient", "9990001007")
    called = services.call_next("clinic-raman")
    assert called["called"]["id"] == patient["token_id"]
    assert services.customer_status(patient["token_id"])["status"] == "serving"

    assert services.finish_token(patient["token_id"])["ok"] is True
    assert services.customer_status(patient["token_id"])["status"] == "done"
