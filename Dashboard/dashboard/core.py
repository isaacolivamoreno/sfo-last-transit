"""Booking-only integration, timetable lookup, and transparent decision rules.

No training or historical outcome columns are loaded by this module. The date
selector means SFO transit service night, with the data team's 04:00 boundary.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import math
import sys
import threading
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
BOOKING_COLUMNS = ["flight_id", "FL_DATE", "OP_UNIQUE_CARRIER", "ORIGIN",
                   "CRS_DEP_TIME", "CRS_ARR_TIME", "CRS_ELAPSED_TIME"]
SCHEDULE_COLUMNS = ["OP_CARRIER_FL_NUM", "scheduled_gate_arrival_utc",
                    "scheduled_gate_arrival_local", "transit_service_date",
                    "scheduled_timestamp_verified"]
MODEL_COLUMNS = BOOKING_COLUMNS + ["destination_id", "minimum_transfer_minutes",
                                   "gate_to_platform_minutes", "allowable_delay_minutes"]
AIRLINES = {"UA": "United", "OO": "SkyWest", "DL": "Delta", "AA": "American",
            "WN": "Southwest", "AS": "Alaska", "F9": "Frontier", "B6": "JetBlue",
            "HA": "Hawaiian", "QX": "Horizon", "YX": "Republic", "MQ": "Envoy",
            "YV": "Mesa", "OH": "PSA", "G4": "Allegiant"}
DEMO_IDS = ["0cb0888209b524cf099f", "f3164a390c7fcccdd9bd", "ef0766232f987780119e"]
SCOPE = ("Conditional model estimates for completed, non-diverted flights and scheduled "
         "transit, with an assumed airport duration. Cancellations, diversions and train "
         "disruptions are excluded. A probability threshold is not a success guarantee.")


def number(value, label, low=0, high=None):
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a number.")
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a number.") from None
    if not math.isfinite(result) or result < low or (high is not None and result > high):
        raise ValueError(f"{label} is outside its allowed range.")
    return result


def clean_records(frame):
    # Pandas handles nullable scalars and numpy types without emitting NaN JSON.
    return json.loads(frame.to_json(orient="records"))


def choose(rows, threshold):
    """Match the decision notebook: ticket price, then stable flight ID."""
    order = lambda r: (r["ticket_price_usd"], r["flight_id"])
    qualifying = [r for r in rows if r["catch_probability"] >= threshold]
    if qualifying:
        selected = min(qualifying, key=order)
        return {"status": "qualifying", "selected_flight_id": selected["flight_id"],
                "qualifying_count": len(qualifying), "threshold_met": True}
    selected = min(rows, key=lambda r: (-r["catch_probability"], *order(r)))
    return {"status": "no_qualifying_option", "selected_flight_id": selected["flight_id"],
            "qualifying_count": 0, "threshold_met": False}


class DashboardService:
    def __init__(self, root=ROOT):
        self.root = Path(root)
        handoff = self.root / "modeling/handoff"
        for requirement in (handoff / "requirements.txt").read_text().splitlines():
            if "==" in requirement:
                package, expected = requirement.strip().split("==")
                actual = importlib.metadata.version(package)
                if actual != expected:
                    raise RuntimeError(f"{package} {actual} differs from the evaluated version {expected}. "
                                       "Install requirements-dashboard.txt in your active environment.")
        self.manifest = json.loads((handoff / "manifest.json").read_text())
        self.model_hash = hashlib.sha256((handoff / "model.joblib").read_bytes()).hexdigest()
        if self.model_hash != self.manifest["model_sha256"]:
            raise ValueError("Model checksum differs from the handoff manifest.")
        sys.path.insert(0, str(handoff))
        from predictor import TransitCatchPredictor
        self.predictor = TransitCatchPredictor(handoff)
        self.lock = threading.RLock()
        self.scenarios = [tuple(x) for x in self.manifest["supported_scenarios"]]
        folder = self.root / "data/processed"
        self.catalog = pd.read_csv(folder / "destination_model_inputs/destination_catalog.csv")
        self.catalog = self.catalog[self.catalog.destination_id.isin({s[0] for s in self.scenarios})]
        self.deadlines = pd.read_csv(folder / "destination_model_inputs/destination_deadlines.csv.gz",
                                     low_memory=False, dtype={c: "string" for c in
                                     ["sfo_stop_id", "destination_stop_id", "first_alight_stop_id", "second_board_stop_id"]})
        self.deadlines = self.deadlines[self.deadlines.destination_id.isin(self.catalog.destination_id)]
        if self.deadlines.duplicated(["service_date", "destination_id", "minimum_transfer_minutes"]).any():
            raise ValueError("Duplicate transit deadlines.")
        # Read an explicit booking-only allowlist, including in the 2026 file.
        paths = ["sfo_flights_2025_with_timestamps.csv.gz",
                 "sfo_flights_2026-01_to_2026-08_with_timestamps.csv.gz"]
        self.flights = pd.concat([pd.read_csv(folder / "flight_timing_inputs" / name,
            usecols=BOOKING_COLUMNS + SCHEDULE_COLUMNS,
            dtype={"CRS_DEP_TIME": "string", "CRS_ARR_TIME": "string"}) for name in paths], ignore_index=True)
        self.flights = self.flights[self.flights.scheduled_timestamp_verified.eq(True)].copy()
        if not self.flights.flight_id.is_unique:
            raise ValueError("Duplicate flight identifiers.")
        self.flights["flight_label"] = (self.flights.OP_UNIQUE_CARRIER + " " +
                                       self.flights.OP_CARRIER_FL_NUM.astype(int).astype(str))
        self.flights["airline"] = self.flights.OP_UNIQUE_CARRIER.map(AIRLINES).fillna(self.flights.OP_UNIQUE_CARRIER)
        self.indexed = self.flights.set_index("flight_id", drop=False)
        self.service_dates = sorted(self.flights.transit_service_date.unique())
        self.date_set = set(self.service_dates)

    def metadata(self):
        catalog = clean_records(self.catalog)
        catalog.sort(key=lambda r: (r["destination_id"] != "BA:downtownberkeley", r["city"]))
        return {"destinations": catalog, "scenarios": self.scenarios,
                "origins": sorted(self.flights.ORIGIN.unique()),
                "service_dates": self.service_dates,
                "date_min": self.service_dates[0], "date_max": self.service_dates[-1],
                "default_date": "2025-12-01", "default_origin": "LAX",
                "default_flight_ids": DEMO_IDS, "scope": SCOPE,
                "model": "Frozen Random Forest", "model_sha256": self.model_hash,
                "price_scope": "Illustrative editable prices; no live airfare, transit fare, or rideshare quotes."}

    def list_flights(self, service_date, origin):
        if not isinstance(service_date, str) or not isinstance(origin, str):
            raise ValueError("Choose a service night and origin airport.")
        rows = self.flights[self.flights.transit_service_date.eq(service_date) & self.flights.ORIGIN.eq(origin)]
        columns = BOOKING_COLUMNS + ["flight_label", "airline", "scheduled_gate_arrival_local",
                                     "scheduled_gate_arrival_utc", "transit_service_date"]
        return {"flights": clean_records(rows.sort_values(["scheduled_gate_arrival_utc", "flight_id"])[columns]),
                "date_in_coverage": service_date in self.date_set}

    def deadline(self, date, destination, transfer):
        match = self.deadlines[self.deadlines.service_date.eq(date) &
                              self.deadlines.destination_id.eq(destination) &
                              self.deadlines.minimum_transfer_minutes.eq(transfer)]
        if match.empty:
            return {"status": "missing_schedule_coverage", "service_date": date,
                    "destination_id": destination, "minimum_transfer_minutes": transfer}
        return clean_records(match)[0]

    def score(self, flights, deadline, destination, transfer, airport):
        inputs = flights[BOOKING_COLUMNS].copy().reset_index(drop=True)
        inputs["destination_id"] = destination
        inputs["minimum_transfer_minutes"] = transfer
        inputs["gate_to_platform_minutes"] = airport
        arrivals = pd.to_datetime(flights.scheduled_gate_arrival_utc, utc=True).reset_index(drop=True)
        inputs["allowable_delay_minutes"] = ((pd.Timestamp(deadline["sfo_departure_utc"]) - arrivals)
                                            .dt.total_seconds() / 60 - airport)
        with self.lock:
            output = self.predictor.predict(inputs[MODEL_COLUMNS])
        return inputs, output

    def evaluate(self, request):
        if not isinstance(request, dict):
            raise ValueError("Request must be a JSON object.")
        date, origin = request.get("service_date"), request.get("origin")
        if not isinstance(date, str) or not isinstance(origin, str):
            raise ValueError("Choose a service night and origin airport.")
        destination = request.get("destination_id")
        transfer = number(request.get("minimum_transfer_minutes"), "Transfer buffer")
        airport = number(request.get("gate_to_platform_minutes"), "Airport duration")
        if (destination, transfer, airport) not in self.scenarios:
            raise ValueError("This station / airport duration / transfer buffer combination has not been validated.")
        threshold = number(request.get("minimum_probability", .9), "Probability threshold", high=1)
        transit_fare = number(request.get("transit_fare_usd", 12.5), "Transit fare")
        rideshare = number(request.get("rideshare_cost_usd", 95), "Rideshare cost")
        options = request.get("candidates")
        if not isinstance(options, list) or not 1 <= len(options) <= 40:
            raise ValueError("Choose between 1 and 40 candidate flights.")
        ids, prices = [], []
        for option in options:
            if not isinstance(option, dict) or not isinstance(option.get("flight_id"), str):
                raise ValueError("Each candidate needs a flight ID and ticket price.")
            ids.append(option["flight_id"])
            prices.append(number(option.get("ticket_price_usd"), "Ticket price"))
        if len(set(ids)) != len(ids):
            raise ValueError("A flight can appear only once in a comparison.")
        if any(fid not in self.indexed.index for fid in ids):
            raise ValueError("Unknown flight ID. Choose flights from the supplied schedule.")
        selected = self.indexed.loc[ids].reset_index(drop=True)
        if not selected.ORIGIN.eq(origin).all() or not selected.transit_service_date.eq(date).all():
            raise ValueError("All candidates must share the selected origin and SFO service night.")
        deadline = self.deadline(date, destination, transfer)
        base = {"itinerary": deadline, "scope": SCOPE, "minimum_probability": threshold,
                "service_date": date, "destination_id": destination,
                "gate_to_platform_minutes": airport, "minimum_transfer_minutes": transfer,
                "model_sha256": self.model_hash}
        if deadline["status"] != "available":
            return {**base, "status": "unavailable", "flights": [], "sensitivity": [], "decision": None}
        inputs, output = self.score(selected, deadline, destination, transfer, airport)
        columns = ["flight_id", "flight_label", "airline", "ORIGIN", "FL_DATE", "CRS_DEP_TIME",
                   "scheduled_gate_arrival_local", "scheduled_gate_arrival_utc"]
        rows = clean_records(selected[columns])
        for i, row in enumerate(rows):
            p = float(output.catch_probability.iloc[i])
            row.update(ticket_price_usd=prices[i], catch_probability=p, miss_probability=1-p,
                       allowable_delay_minutes=float(inputs.allowable_delay_minutes.iloc[i]),
                       meets_threshold=p >= threshold,
                       unseen_carrier=bool(output.unseen_carrier.iloc[i]),
                       unseen_origin=bool(output.unseen_origin.iloc[i]),
                       expected_total_cost_usd=prices[i] + p * transit_fare + (1-p) * rideshare,
                       transit_fare_usd=transit_fare, rideshare_cost_usd=rideshare)
        decision = choose(rows, threshold)
        price_order = lambda r: (r["ticket_price_usd"], r["flight_id"])
        cheapest = min(rows, key=price_order)
        earliest = min(rows, key=lambda r: (r["scheduled_gate_arrival_utc"], r["flight_id"]))
        min_cost = min(rows, key=lambda r: (r["expected_total_cost_usd"], *price_order(r)))
        pick = next(r for r in rows if r["flight_id"] == decision["selected_flight_id"])
        decision["premium_over_cheapest_usd"] = pick["ticket_price_usd"] - cheapest["ticket_price_usd"]
        policies = [{"policy": name, "flight_id": row["flight_id"], "flight_label": row["flight_label"],
                     "catch_probability": row["catch_probability"], "ticket_price_usd": row["ticket_price_usd"],
                     "expected_total_cost_usd": row["expected_total_cost_usd"],
                     "threshold_met": row["catch_probability"] >= threshold}
                    for name, row in [("Cheapest ticket", cheapest), ("Earliest arrival", earliest),
                                      ("Probability rule", pick), ("Lowest expected cost", min_cost)]]
        sensitivity = []
        for dest, buf, gate in self.scenarios:
            if dest != destination:
                continue
            route = self.deadline(date, dest, buf)
            scenario = {"minimum_transfer_minutes": buf, "gate_to_platform_minutes": gate,
                        "status": route["status"], "sfo_departure_local": route.get("sfo_departure_local")}
            if route["status"] == "available":
                if buf == transfer and gate == airport:
                    sx, sy = inputs, output
                else:
                    sx, sy = self.score(selected, route, dest, buf, gate)
                sx_rows = [{**row, "catch_probability": float(sy.catch_probability.iloc[i])}
                           for i, row in enumerate(rows)]
                scenario["flights"] = [{"flight_id": r["flight_id"], "catch_probability": r["catch_probability"],
                                       "allowable_delay_minutes": float(sx.allowable_delay_minutes.iloc[i])}
                                      for i, r in enumerate(sx_rows)]
                scenario["decision"] = choose(sx_rows, threshold)
            sensitivity.append(scenario)
        return {**base, "status": "available", "flights": rows, "decision": decision,
                "policies": policies, "sensitivity": sensitivity}
