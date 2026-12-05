"""Small checks to run only after approval. No real project data is read."""
import unittest
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from catch_model import CatchModel, features, temporal_parts, weights, clock_minutes
from decision_analysis import compare


def synthetic():
    return pd.DataFrame({
        "flight_id": ["a", "b", "c", "d", "e", "f"],
        "flight_date": pd.to_datetime(["2025-01-01", "2025-02-01", "2025-03-01",
                                       "2025-04-01", "2025-04-02", "2025-05-01"]),
        "OP_UNIQUE_CARRIER": ["XX"] * 6, "ORIGIN": ["AAA"] * 6,
        "CRS_DEP_TIME": ["0800"] * 6, "CRS_ARR_TIME": ["2300"] * 6,
        "CRS_ELAPSED_TIME": [120] * 6, "allowable_delay_minutes": [30] * 6,
        "catch_label": [0, 1, 0, 1, 1, 0], "ARR_DELAY": [60, 0, 45, 15, 5, 90],
    })


class ModelingChecks(unittest.TestCase):
    def test_policy_cost_and_abstention_on_synthetic_prices(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scenario = {"destination_id": ["demo", "demo"],
                        "gate_to_platform_minutes": [30, 30],
                        "minimum_transfer_minutes": [3, 3], "flight_id": ["a", "b"]}
            predictions = pd.DataFrame({**scenario, "predicted_catch_probability": [0.9, 0.6],
                                        "catch_label": [1, 0]})
            options = pd.DataFrame({**scenario, "candidate_set_id": ["pair", "pair"],
                                   "decision_date": ["2025-12-01"] * 2,
                                   "scheduled_gate_arrival_datetime": ["2025-12-01T21:00:00-08:00", "2025-12-01T22:00:00-08:00"],
                                   "flight_ticket_price_usd": [230, 200],
                                   "public_transit_itinerary_fare_usd": [10, 10],
                                   "fallback_rideshare_cost_usd": [100, 100]})
            predictions.to_csv(root / "predictions.csv", index=False)
            options.to_csv(root / "options.csv", index=False)
            compare(root / "predictions.csv", root / "options.csv", root / "results", 0.95)
            result = pd.read_csv(root / "results/policy_choices.csv").set_index("policy")
            self.assertEqual(result.loc["minimum_expected_cost", "flight_id"], "b")
            self.assertAlmostEqual(result.loc["minimum_expected_cost", "realized_scenario_cost_usd"], 300)
            self.assertFalse(result.loc["cheapest_meeting_probability", "recommended"])

    def test_hhmm_conversion(self):
        answer = clock_minutes(pd.Series(["0030", "2359", "2400", "1260", None]))
        np.testing.assert_allclose(answer.iloc[:3], [30, 1439, 0])
        self.assertTrue(answer.iloc[3:].isna().all())

    def test_feature_allowlist_ignores_outcomes(self):
        data = synthetic()
        a = features(data)
        data["ARR_DELAY"] = 999999
        data["catch_label"] = 1 - data.catch_label
        pd.testing.assert_frame_equal(a, features(data))
        self.assertNotIn("flight_id", a.columns)
        self.assertNotIn("catch_label", a.columns)

    def test_time_boundaries_and_group_weights(self):
        data = synthetic()
        fit, cal, val = temporal_parts(data, "2025-03-01", "2025-04-01", "2025-06-01")
        self.assertEqual(set(fit.flight_id), {"a", "b"})
        self.assertEqual(set(cal.flight_id), {"c"})
        self.assertEqual(set(val.flight_id), {"d", "e", "f"})
        expanded = pd.concat([data, data.iloc[:1]], ignore_index=True)
        total = pd.Series(weights(expanded)).groupby(expanded.flight_id).sum()
        np.testing.assert_allclose(total, 1)

    def test_empirical_baseline_is_monotone_and_catch_oriented(self):
        data = synthetic()
        model = CatchModel("baseline_empirical", {}, {"monotone_probabilities": True}).fit(data)
        query = pd.concat([data.iloc[:1]] * 4, ignore_index=True)
        query["allowable_delay_minutes"] = [-10, 0, 30, 100]
        p = model.predict(query)
        self.assertTrue((np.diff(p) >= 0).all())
        self.assertLess(p[0], 1e-5)
        self.assertGreater(p[-1], 1 - 1e-5)


if __name__ == "__main__":
    unittest.main()
