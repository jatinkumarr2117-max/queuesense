from ml.predict import predict_wait


def test_wait_model_predicts_nonnegative_minutes():
    result = predict_wait(
        hour=13,
        weekday=0,
        queue_length=12,
        counters=2,
        priority_share=0.2,
        recent_service_time=7.0,
    )
    assert isinstance(result, int)
    assert result >= 0


def test_triage_model_trains_and_keeps_safety_escalation():
    from pathlib import Path

    model_path = Path(__file__).resolve().with_name("triage_model.joblib")
    if not model_path.is_file():
        try:
            from .triage_train import main
        except ImportError:
            from triage_train import main
        main()

    try:
        from .triage_predict import suggest_triage
    except ImportError:
        from triage_predict import suggest_triage

    suggestion = suggest_triage({
        "chief_complaint": "chest pain and sweating",
        "symptoms": "new chest heaviness",
        "age_years": 62,
        "sex": "male",
        "pregnant": "not_applicable",
        "arrival_mode": "walk-in",
        "vital_signs": {
            "bp_systolic": 130,
            "bp_diastolic": 80,
            "pulse_bpm": 120,
            "temp_c": 37,
            "spo2_pct": 98,
        },
    })
    assert suggestion["available"] is True
    assert suggestion["triage_level"] in (1, 2)
    assert suggestion["department"] == "Emergency/Casualty"
    assert "RF_CHEST_PAIN_CARDIAC" in suggestion["red_flag_codes"]
    assert suggestion["rule_override"] is True


def test_triage_model_abstains_on_uninformative_intake():
    try:
        from .triage_predict import suggest_triage
    except ImportError:
        from triage_predict import suggest_triage

    suggestion = suggest_triage({
        "chief_complaint": "?",
        "symptoms": "",
        "age_years": None,
        "vital_signs": {},
    })
    assert suggestion["available"] is True
    assert suggestion["abstained"] is True
    assert suggestion["triage_level"] is None
