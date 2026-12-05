"""Acceptance checks on the packaged model, using only 2025 example features."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from predictor import TransitCatchPredictor

ROOT = Path(__file__).resolve().parent


class HandoffChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.predictor = TransitCatchPredictor(ROOT / "handoff")
        cls.rows = pd.read_csv(ROOT / "handoff/example_input.csv",
                               dtype={"CRS_DEP_TIME": "string", "CRS_ARR_TIME": "string"})

    def test_probabilities_and_baggage_direction(self):
        a = self.predictor.predict(self.rows)
        b = self.rows.copy()
        b["gate_to_platform_minutes"] = 50
        b["allowable_delay_minutes"] -= 20
        p = self.predictor.predict(b)
        np.testing.assert_allclose(a.catch_probability + a.miss_probability, 1)
        self.assertTrue(a.catch_probability.between(0, 1).all())
        self.assertTrue((p.catch_probability <= a.catch_probability + 1e-10).all())

    def test_outcome_fields_and_unsupported_scenario_rejected(self):
        bad = self.rows.copy()
        bad["ARR_DELAY"] = 10
        with self.assertRaises(ValueError): self.predictor.predict(bad)
        bad = self.rows.copy()
        bad["gate_to_platform_minutes"] = 45
        with self.assertRaises(ValueError): self.predictor.predict(bad)

    def test_invalid_clocks_and_unknown_category(self):
        bad = self.rows.copy()
        bad["CRS_ARR_TIME"] = "1265"
        with self.assertRaises(ValueError): self.predictor.predict(bad)
        unknown = self.rows.copy()
        unknown["ORIGIN"] = "UNSEEN_AIRPORT"
        self.assertTrue(self.predictor.predict(unknown).unseen_origin.all())


if __name__ == "__main__": unittest.main()
