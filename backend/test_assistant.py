import pytest
from fastapi.testclient import TestClient

import auth
import db
import services


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "assistant-test.sqlite3"))
    monkeypatch.setenv("QS_AUTH_SECRET", "assistant-test-secret-at-least-32-characters")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("QS_STAFF_PASSWORD", "assistant-staff-password")
    monkeypatch.setenv("QS_ADMIN_PASSWORD", "assistant-admin-password")
    monkeypatch.setenv("QS_CLINICIAN_PASSWORD", "assistant-clinician-password")
    db.init()

    from main import app

    with TestClient(app) as test_client:
        yield test_client


def create_patient(client, phone="9990007001"):
    response = client.post(
        "/join",
        json={
            "venue_id": "govt-hospital-hyderabad",
            "name": "Assistant Test Patient",
            "phone": phone,
            "priority": False,
            "travel_min": 10,
        },
    )
    assert response.status_code == 200
    return response.json()


def test_public_assistant_returns_only_aggregate_queue_data(client):
    patient = create_patient(client)
    response = client.post(
        "/assistant/chat",
        json={
            "message": "How busy is the hospital?",
            "venue_id": "govt-hospital-hyderabad",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "public"
    assert "waiting" in data["reply"].lower()
    assert "Assistant Test Patient" not in data["reply"]
    assert str(patient["token_id"]) not in data["reply"]


def test_patient_assistant_is_scoped_to_authenticated_token(client):
    patient = create_patient(client)
    response = client.post(
        "/assistant/chat",
        headers={"Authorization": "Bearer " + patient["access_key"]},
        json={
            "message": "What is my token status?",
            "patient_token_id": str(patient["token_id"]),
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "patient"
    assert f"#{patient['number']}" in data["reply"]
    assert "estimated wait" in data["reply"].lower()


def test_patient_assistant_rejects_another_users_key(client):
    patient = create_patient(client, "9990007002")
    response = client.post(
        "/assistant/chat",
        headers={"Authorization": "Bearer incorrect-patient-key"},
        json={
            "message": "Show my status",
            "patient_token_id": str(patient["token_id"]),
        },
    )

    assert response.status_code == 403


@pytest.mark.parametrize("role", ["staff", "admin"])
def test_staff_and_admin_assistant_require_valid_role_sessions(client, role):
    create_patient(client, "9990007003" if role == "staff" else "9990007004")
    response = client.post(
        "/assistant/chat",
        headers={"Authorization": "Bearer " + auth.make_session(role)},
        json={
            "message": "Summarise the current queue",
            "venue_id": "govt-hospital-hyderabad",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == role
    assert "patients waiting" in data["reply"]


def test_clinician_assistant_returns_aggregate_review_counts_only(client):
    patient = create_patient(client, "9990007005")
    services.create_clinical_intake(
        patient["token_id"],
        {
            "chief_complaint": "Synthetic test complaint",
            "symptoms": "Synthetic test symptoms",
            "vital_signs": {},
        },
    )

    response = client.post(
        "/assistant/chat",
        headers={"Authorization": "Bearer " + auth.make_session("clinician")},
        json={"message": "Are there pending clinical reviews?"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "clinician"
    assert "pending review" in data["reply"].lower()
    assert "Assistant Test Patient" not in data["reply"]


def test_public_assistant_rejects_unconfigured_venue_ids(client):
    response = client.post(
        "/assistant/chat",
        json={"message": "How busy is this place?", "venue_id": "legacy-clinic"},
    )
    assert response.status_code == 404


def test_assistant_responses_are_not_cached(client):
    response = client.post(
        "/assistant/chat",
        json={"message": "How busy is the hospital?"},
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store, max-age=0"
    assert response.headers["pragma"] == "no-cache"

def test_assistant_safety_responses_bypass_the_llm(client, monkeypatch):
    import assistant

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(
        assistant, "_llm_answer",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("LLM must not run")),
    )
    response = client.post(
        "/assistant/chat",
        json={"message": "I have chest pain, what should I do?"},
    )
    assert response.status_code == 200
    assert response.json()["engine"] == "safety"
    assert "emergency services" in response.json()["reply"].lower()

    medical = client.post(
        "/assistant/chat",
        json={"message": "Can you diagnose my symptoms?"},
    )
    assert medical.status_code == 200
    assert medical.json()["engine"] == "safety"


def test_llm_receives_only_scoped_context_and_disables_provider_storage(monkeypatch):
    import sys
    from types import SimpleNamespace
    import assistant

    captured = {}

    class FakeResponses:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(output_text="There are two people waiting.")

    class FakeClient:
        def __init__(self, **kwargs):
            captured["client_options"] = kwargs
            self.responses = FakeResponses()

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeClient))
    answer = assistant._llm_answer(
        "How busy is it?",
        [],
        {"access_scope": "public aggregate queue information", "waiting_count": 2},
    )
    assert answer == "There are two people waiting."
    assert captured["store"] is False
    assert captured["max_output_tokens"] == 1200
    assert "general knowledge" in captured["instructions"]
    assert "permission-scoped JSON context" in captured["instructions"]
    assert "waiting_count" in captured["input"][0]["content"]
