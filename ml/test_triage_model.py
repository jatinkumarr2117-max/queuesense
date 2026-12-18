from ml.triage_predict import suggest_triage


def test_hardcoded_red_flag_escalation_is_applied():
    result = suggest_triage({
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
    assert result["available"] is True
    assert result["triage_level"] in (1, 2)
    assert result["department"] == "Emergency/Casualty"
    assert "RF_CHEST_PAIN_CARDIAC" in result["red_flag_codes"]
    assert result["rule_override"] is True


def test_uninformative_intake_abstains():
    result = suggest_triage({
        "chief_complaint": "?",
        "symptoms": "",
        "age_years": None,
        "vital_signs": {},
    })
    assert result["available"] is True
    assert result["abstained"] is True
    assert result["triage_level"] is None
