"""Integration checks using booking-only 2025 schedules and the frozen handoff.

Run: python -m unittest dashboard.test_dashboard -v
"""
import copy
import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

from .app import handler_for
from .core import BOOKING_COLUMNS, DEMO_IDS, ROOT, DashboardService, choose


class TieBreakChecks(unittest.TestCase):
    def test_flight_id_breaks_qualifying_and_fallback_ties(self):
        rows = [
            {"flight_id": "z", "ticket_price_usd": 200, "catch_probability": .8,
             "scheduled_gate_arrival_utc": "2025-12-02T03:00:00+00:00"},
            {"flight_id": "a", "ticket_price_usd": 200, "catch_probability": .8,
             "scheduled_gate_arrival_utc": "2025-12-02T05:00:00+00:00"},
        ]
        for threshold in [.7, .9]:
            for candidates in [rows, rows[::-1]]:
                with self.subTest(threshold=threshold, first=candidates[0]["flight_id"]):
                    result = choose(candidates, threshold)
                    self.assertEqual(result["selected_flight_id"], "a")
                    self.assertEqual(result["threshold_met"], threshold == .7)


class DashboardChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = DashboardService()
        cls.request = {"service_date": "2025-12-01", "origin": "LAX",
            "destination_id": "BA:downtownberkeley", "minimum_transfer_minutes": 3,
            "gate_to_platform_minutes": 30, "minimum_probability": .9,
            "transit_fare_usd": 12.5, "rideshare_cost_usd": 95,
            "candidates": [{"flight_id": f, "ticket_price_usd": price}
                           for f, price in zip(DEMO_IDS, [260, 220, 165])]}

    def test_01_frozen_reference_predictions(self):
        reference = pd.read_csv(ROOT / "modeling/handoff/example_input.csv",
            dtype={"CRS_DEP_TIME": "string", "CRS_ARR_TIME": "string"})
        expected = pd.read_csv(ROOT / "modeling/handoff/example_output.csv")
        result = self.service.predictor.predict(reference)
        np.testing.assert_allclose(result.catch_probability, expected.catch_probability, atol=1e-12, rtol=0)

    def test_02_booking_only_data_and_predictor_boundary(self):
        forbidden = {"ARR_DELAY", "ARR_TIME", "CANCELLED", "DIVERTED", "catch_label"}
        self.assertFalse(forbidden.intersection(self.service.flights.columns))
        self.assertFalse(any(c.startswith("actual_") for c in self.service.flights.columns))
        observed = []
        original = self.service.predictor.predict
        def inspect(frame):
            observed.extend(frame.columns)
            self.assertFalse(forbidden.intersection(frame.columns))
            self.assertFalse(any(c.startswith("actual_") for c in frame.columns))
            return original(frame)
        self.service.predictor.predict = inspect
        try:
            self.service.evaluate(self.request)
        finally:
            self.service.predictor.predict = original
        self.assertTrue(set(BOOKING_COLUMNS).issubset(observed))

    def test_03_cheapest_qualifying_and_explicit_fallback(self):
        result = self.service.evaluate(self.request)
        self.assertEqual(result["decision"]["selected_flight_id"], DEMO_IDS[1])
        self.assertTrue(result["decision"]["threshold_met"])
        request = copy.deepcopy(self.request)
        request["minimum_probability"] = .999
        fallback = self.service.evaluate(request)["decision"]
        self.assertEqual(fallback["status"], "no_qualifying_option")
        self.assertFalse(fallback["threshold_met"])
        self.assertEqual(fallback["selected_flight_id"], DEMO_IDS[0])

    def test_04_utc_allowance_and_after_midnight_itinerary(self):
        result = self.service.evaluate(self.request)
        self.assertEqual(result["itinerary"]["sfo_departure_local"][:10], "2025-12-02")
        self.assertEqual([r["allowable_delay_minutes"] for r in result["flights"]], [122., 100., 31.])
        # A real flight arriving after midnight must remain on the previous service night.
        candidates = self.service.flights.loc[
            self.service.flights.FL_DATE.str.startswith("2025") &
            (self.service.flights.scheduled_gate_arrival_local.str[:10] != self.service.flights.transit_service_date)]
        flight = candidates.iloc[0]
        request = copy.deepcopy(self.request)
        request.update(service_date=flight.transit_service_date, origin=flight.ORIGIN,
                       candidates=[{"flight_id": flight.flight_id, "ticket_price_usd": 200}])
        result = self.service.evaluate(request)
        expected = (pd.Timestamp(result["itinerary"]["sfo_departure_utc"]) -
                    pd.Timestamp(flight.scheduled_gate_arrival_utc)).total_seconds() / 60 - 30
        self.assertAlmostEqual(result["flights"][0]["allowable_delay_minutes"], expected)

    def test_05_airport_sensitivity_and_real_transfer_route(self):
        result = self.service.evaluate(self.request)
        base = next(s for s in result["sensitivity"] if s["gate_to_platform_minutes"] == 30 and s["minimum_transfer_minutes"] == 3)
        bags = next(s for s in result["sensitivity"] if s["gate_to_platform_minutes"] == 50)
        for a, b in zip(base["flights"], bags["flights"]):
            self.assertEqual(a["allowable_delay_minutes"] - b["allowable_delay_minutes"], 20)
            self.assertLessEqual(b["catch_probability"], a["catch_probability"] + 1e-12)
        request = {**self.request, "minimum_transfer_minutes": 5}
        route = self.service.evaluate(request)["itinerary"]
        self.assertEqual(route["transfer_station"], "12th Street / Oakland City Center")
        self.assertNotEqual(route["sfo_departure_utc"], result["itinerary"]["sfo_departure_utc"])
        self.assertGreaterEqual(route["transfer_wait_minutes"], 5)

    def test_06_reject_mixed_nights_origins_and_duplicate_options(self):
        for patch in [{"service_date": "2025-12-02"}, {"origin": "JFK"},
                      {"candidates": [self.request["candidates"][0]] * 2},
                      {"candidates": [{"flight_id": "unknown", "ticket_price_usd": 20}]}]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.service.evaluate({**self.request, **patch})

    def test_07_reject_unvalidated_scenarios_and_bad_prices(self):
        for patch in [{"gate_to_platform_minutes": 45}, {"minimum_transfer_minutes": 5, "gate_to_platform_minutes": 50},
                      {"destination_id": "CT:mountainview"}, {"minimum_probability": 1.01},
                      {"rideshare_cost_usd": float("nan")}, {"transit_fare_usd": -1},
                      {"gate_to_platform_minutes": True},
                      {"candidates": [{"flight_id": DEMO_IDS[0], "ticket_price_usd": float("inf")}]}]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.service.evaluate({**self.request, **patch})

    def test_08_missing_caltrain_coverage_does_not_become_failure_probability(self):
        flight = self.service.list_flights("2025-01-27", "LAX")["flights"][0]
        request = {**self.request, "service_date": "2025-01-27", "destination_id": "CT:paloalto",
                   "candidates": [{"flight_id": flight["flight_id"], "ticket_price_usd": 200}]}
        result = self.service.evaluate(request)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["itinerary"]["status"], "insufficient_caltrain_source_coverage")
        self.assertEqual(result["flights"], [])
        self.assertIsNone(result["decision"])
        self.assertEqual(self.service.deadline("2027-01-01", "BA:downtownberkeley", 3)["status"], "missing_schedule_coverage")

    def test_09_all_ten_manifest_scenarios_run(self):
        for dest, buffer, airport in self.service.scenarios:
            with self.subTest(dest=dest, buffer=buffer, airport=airport):
                result = self.service.evaluate({**self.request, "destination_id": dest,
                    "minimum_transfer_minutes": buffer, "gate_to_platform_minutes": airport})
                self.assertEqual(result["status"], "available")
                self.assertTrue(all(0 <= r["catch_probability"] <= 1 for r in result["flights"]))

    def test_10_conditional_expected_cost(self):
        result = self.service.evaluate(self.request)
        for row in result["flights"]:
            expected = row["ticket_price_usd"] + row["catch_probability"] * 12.5 + (1-row["catch_probability"]) * 95
            self.assertAlmostEqual(row["expected_total_cost_usd"], expected)

    def test_11_http_contract_errors_and_static_boundary(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(self.service))
        server.daemon_threads = True
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with urlopen(base + "/api/health") as response:
                self.assertEqual(json.load(response)["status"], "ok")
            request = Request(base + "/api/evaluate", data=json.dumps(self.request).encode(), headers={"Content-Type": "application/json"})
            with urlopen(request) as response:
                self.assertTrue(json.load(response)["decision"]["threshold_met"])
            for path in ["/../modeling/handoff/model.joblib", "/data/processed/sfo_flights_2025.csv"]:
                with self.assertRaises(HTTPError) as caught:
                    urlopen(base + path)
                self.assertEqual(caught.exception.code, 404)
            request = Request(base + "/api/evaluate", data=b"[]", headers={"Content-Type": "application/json"})
            with self.assertRaises(HTTPError) as caught:
                urlopen(request)
            self.assertEqual(caught.exception.code, 400)
        finally:
            server.shutdown(); server.server_close(); thread.join()

    def test_12_same_price_matches_carine_and_sensitivity(self):
        # UA 560 arrives earlier, but the qualifying OO flight has the lower ID.
        options = [{"flight_id": "57d846d769bdf44912f6", "ticket_price_usd": 200},
                   {"flight_id": DEMO_IDS[0], "ticket_price_usd": 200}]
        for candidates in [options, options[::-1]]:
            result = self.service.evaluate({**self.request, "candidates": candidates})
            self.assertEqual(result["decision"]["selected_flight_id"], DEMO_IDS[0])
            policies = {row["policy"]: row for row in result["policies"]}
            self.assertEqual(policies["Cheapest ticket"]["flight_id"], DEMO_IDS[0])
            self.assertEqual(policies["Earliest arrival"]["flight_id"], options[0]["flight_id"])
            for scenario in result["sensitivity"]:
                self.assertEqual(scenario["decision"]["selected_flight_id"], DEMO_IDS[0])

    def test_13_earliest_arrival_tie_uses_id_before_price(self):
        # These real AUS flights share a scheduled arrival; AS has the lower ID.
        options = [{"flight_id": "84d4d02a6a88913a0509", "ticket_price_usd": 300},
                   {"flight_id": "ee3f17fd4596dfaec37a", "ticket_price_usd": 100}]
        result = self.service.evaluate({**self.request, "service_date": "2025-09-26",
            "origin": "AUS", "candidates": options})
        self.assertEqual(result["flights"][0]["scheduled_gate_arrival_utc"],
                         result["flights"][1]["scheduled_gate_arrival_utc"])
        policies = {row["policy"]: row for row in result["policies"]}
        self.assertEqual(policies["Earliest arrival"]["flight_id"], options[0]["flight_id"])
        self.assertEqual(policies["Cheapest ticket"]["flight_id"], options[1]["flight_id"])


if __name__ == "__main__":
    unittest.main()
