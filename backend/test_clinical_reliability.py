
"""
QueueSense clinical triage reliability tests.

Runs without touching the main database.
Tests ML failure, invalid predictions, safety preservation,
and normal prediction behaviour.
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml.triage import triage_service


class ClinicalReliabilityTests(unittest.TestCase):

    def setUp(self):
        self.record = {
            "chief_complaint": "chest pain",
            "age_years": 35,
            "age_months": None,
            "sex": "UNKNOWN",
            "known_conditions": "",
            "current_medications": "",
        }

        self.vitals = {
            "bp_systolic_clean": 120,
            "bp_diastolic_clean": 80,
            "pulse_clean": 90,
            "temp_c_clean": 37,
            "spo2_clean": 98,
        }

        self.red_flags = [
            "RF_CHEST_PAIN_CARDIAC"
        ]

        self.safety = {
            "safety_level": 2,
            "safety_triggers": [
                "VITAL_SAFETY_TEST"
            ],
        }

        self.complaint_safety = {
            "complaint_safety_level": 1,
            "complaint_safety_triggers": [
                "COMPLAINT_SAFETY_TEST"
            ],
        }

        self.patches = [
            patch.object(
                triage_service,
                "clean_vitals",
                return_value=self.vitals,
            ),
            patch.object(
                triage_service,
                "detect_red_flags",
                return_value=self.red_flags,
            ),
            patch.object(
                triage_service,
                "validate_red_flags",
                return_value=True,
            ),
            patch.object(
                triage_service,
                "evaluate_vital_safety",
                return_value=self.safety,
            ),
            patch.object(
                triage_service,
                "evaluate_complaint_safety",
                return_value=self.complaint_safety,
            ),
        ]

        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def test_model_exception_preserves_safety(self):

        with patch.object(
            triage_service,
            "predict_patient",
            side_effect=RuntimeError("Model unavailable"),
        ):
            result = triage_service.assess_patient(
                self.record
            )

        self.assertEqual(result["triage_level"], "ABSTAIN")
        self.assertEqual(
            result["abstain_reason"],
            "MODEL_UNAVAILABLE",
        )

        self.assertEqual(
            result["red_flags"],
            self.red_flags,
        )

        self.assertEqual(
            result["safety_level"],
            2,
        )

        self.assertEqual(
            result["complaint_safety_level"],
            1,
        )

        self.assertIn(
            "VITAL_SAFETY_TEST",
            result["reason_codes"],
        )

        self.assertIn(
            "COMPLAINT_SAFETY_TEST",
            result["reason_codes"],
        )

        self.assertTrue(
            result["requires_clinician_review"]
        )

        self.assertTrue(
            result["safety_check_required"]
        )

        self.assertFalse(result["model_only"])

    def test_invalid_model_level_abstains(self):

        invalid_prediction = {
            "triage_level": 9,
            "department": "Cardiology",
            "triage_confidence": 0.95,
            "department_confidence": 0.90,
        }

        with patch.object(
            triage_service,
            "predict_patient",
            return_value=invalid_prediction,
        ):
            result = triage_service.assess_patient(
                self.record
            )

        self.assertEqual(result["triage_level"], "ABSTAIN")
        self.assertEqual(
            result["abstain_reason"],
            "INVALID_MODEL_OUTPUT",
        )
        self.assertEqual(
            result["red_flags"],
            self.red_flags,
        )
        self.assertEqual(result["safety_level"], 2)
        self.assertEqual(result["complaint_safety_level"], 1)

    def test_invalid_confidence_abstains(self):

        invalid_prediction = {
            "triage_level": 3,
            "department": "Cardiology",
            "triage_confidence": float("nan"),
            "department_confidence": 0.90,
        }

        with patch.object(
            triage_service,
            "predict_patient",
            return_value=invalid_prediction,
        ):
            result = triage_service.assess_patient(
                self.record
            )

        self.assertEqual(result["triage_level"], "ABSTAIN")
        self.assertEqual(
            result["abstain_reason"],
            "INVALID_MODEL_OUTPUT",
        )
        self.assertEqual(result["red_flags"], self.red_flags)

    def test_valid_prediction_preserves_existing_flow(self):

        prediction = {
            "triage_level": 3,
            "department": "Cardiology",
            "triage_confidence": 0.92,
            "department_confidence": 0.88,
        }

        with patch.object(
            triage_service,
            "predict_patient",
            return_value=prediction,
        ):
            result = triage_service.assess_patient(
                self.record
            )

        # Complaint safety Level 1 takes priority.
        self.assertEqual(result["triage_level"], "1")
        self.assertEqual(
            result["prediction_source"],
            "COMPLAINT_SAFETY_OVERRIDE",
        )
        self.assertEqual(
            result["department"],
            "Emergency/Casualty",
        )

        self.assertEqual(result["red_flags"], self.red_flags)
        self.assertTrue(result["requires_clinician_review"])

    def test_invalid_department_abstains(self):

        prediction = {
            "triage_level": 3,
            "department": "Unknown Department",
            "triage_confidence": 0.92,
            "department_confidence": 0.88,
        }

        with patch.object(
            triage_service,
            "predict_patient",
            return_value=prediction,
        ):
            result = triage_service.assess_patient(
                self.record
            )

        self.assertEqual(result["triage_level"], "ABSTAIN")
        self.assertEqual(
            result["abstain_reason"],
            "INVALID_MODEL_OUTPUT",
        )


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        ClinicalReliabilityTests
    )

    result = unittest.TextTestRunner(
        verbosity=2
    ).run(suite)

    print("\n===================================")
    print(" QUEUESENSE CLINICAL RELIABILITY")
    print("===================================")
    print("Passed:", result.testsRun - len(result.failures) - len(result.errors))
    print("Failed:", len(result.failures) + len(result.errors))

    sys.exit(0 if result.wasSuccessful() else 1)
