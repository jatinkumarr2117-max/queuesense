"""Focused regression tests for H1 vital-sign threshold boundaries.

These tests verify software implementation only; they are not clinical validation.
"""
import unittest
from types import SimpleNamespace

from web.baseline.baseline import vitals_level


class H1FeverThresholdTests(unittest.TestCase):
    def test_high_fever_below_three_months_does_not_use_amber_rule(self):
        vitals = SimpleNamespace(sbp=float("nan"), dbp=float("nan"),
                                 hr=float("nan"), temp=37.0, spo2=float("nan"))
        self.assertEqual(vitals_level(2 / 12, "", vitals), 9)

    def test_high_fever_at_three_months_uses_amber_rule(self):
        vitals = SimpleNamespace(sbp=float("nan"), dbp=float("nan"),
                                 hr=float("nan"), temp=39.1, spo2=float("nan"))
        self.assertEqual(vitals_level(3 / 12, "", vitals), 3)

    def test_high_fever_in_adult_uses_amber_rule(self):
        vitals = SimpleNamespace(sbp=float("nan"), dbp=float("nan"),
                                 hr=float("nan"), temp=39.1, spo2=float("nan"))
        self.assertEqual(vitals_level(25, "", vitals), 3)


if __name__ == "__main__":
    unittest.main()
