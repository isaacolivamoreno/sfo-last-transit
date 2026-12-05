"""Optional decision comparison using caller-supplied candidate sets and prices.

This does not create candidate pairs or invent airfare/rideshare quotes.
Candidate CSV columns:
candidate_set_id, flight_id, decision_date, scheduled_gate_arrival_datetime,
destination_id, gate_to_platform_minutes, minimum_transfer_minutes,
flight_ticket_price_usd, public_transit_itinerary_fare_usd,
fallback_rideshare_cost_usd

Prediction CSV is one scenario's predictions.csv.gz from catch_model.py.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def compare(prediction_path, candidate_path, output_dir, minimum_probability=0.9):
    if not 0 <= minimum_probability <= 1:
        raise ValueError("Minimum probability must lie in [0, 1].")
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=False)
    predictions = pd.read_csv(prediction_path)
    candidates = pd.read_csv(candidate_path)
    keys = ["flight_id", "destination_id", "gate_to_platform_minutes", "minimum_transfer_minutes"]
    required = keys + ["candidate_set_id", "decision_date", "scheduled_gate_arrival_datetime",
                       "flight_ticket_price_usd", "public_transit_itinerary_fare_usd",
                       "fallback_rideshare_cost_usd"]
    if not set(required).issubset(candidates.columns):
        raise ValueError(f"Candidate file needs columns: {required}")
    if candidates.duplicated(["candidate_set_id", *keys]).any():
        raise ValueError("Duplicate option within candidate set.")
    if predictions.duplicated(keys).any():
        raise ValueError("Prediction rows must have unique flight/scenario keys.")
    keep = keys + ["predicted_catch_probability", "catch_label"]
    d = candidates.merge(predictions[keep], on=keys, how="left", validate="many_to_one", indicator=True)
    if not d._merge.eq("both").all() or d.catch_label.isna().any():
        raise ValueError("Every evaluation option must have a prediction and eligible historical label.")
    money = ["flight_ticket_price_usd", "public_transit_itinerary_fare_usd", "fallback_rideshare_cost_usd"]
    if not np.isfinite(d[money].to_numpy()).all() or (d[money] < 0).any().any():
        raise ValueError("Prices must be finite and nonnegative.")
    p = d.predicted_catch_probability
    if not p.between(0, 1).all() or not d.catch_label.isin([0, 1]).all():
        raise ValueError("Invalid probabilities or labels.")
    d["expected_total_cost_usd"] = (d.flight_ticket_price_usd + p * d.public_transit_itinerary_fare_usd
                                    + (1 - p) * d.fallback_rideshare_cost_usd)
    d["realized_scenario_cost_usd"] = (d.flight_ticket_price_usd + d.catch_label * d.public_transit_itinerary_fare_usd
                                       + (1 - d.catch_label) * d.fallback_rideshare_cost_usd)
    d["scheduled_gate_arrival_datetime"] = pd.to_datetime(d.scheduled_gate_arrival_datetime, utc=True)
    d["decision_date"] = pd.to_datetime(d.decision_date).dt.normalize()
    rows = []
    for set_id, group in d.groupby("candidate_set_id"):
        for field in ["decision_date", "destination_id", "gate_to_platform_minutes", "minimum_transfer_minutes"]:
            if group[field].nunique(dropna=False) != 1:
                raise ValueError(f"Candidate set {set_id} mixes {field}.")
        if len(group) < 2:
            raise ValueError("Each decision set must have at least two candidates.")
        policies = {
            "cheapest": group.sort_values(["flight_ticket_price_usd", "flight_id"]),
            "earliest": group.sort_values(["scheduled_gate_arrival_datetime", "flight_id"]),
            "minimum_expected_cost": group.sort_values(["expected_total_cost_usd", "flight_id"]),
            "cheapest_meeting_probability": group.loc[p.loc[group.index] >= minimum_probability]
                .sort_values(["flight_ticket_price_usd", "flight_id"]),
        }
        for policy, options in policies.items():
            record = {"candidate_set_id": set_id, "decision_date": str(group.decision_date.iloc[0].date()),
                      "policy": policy, "recommended": not options.empty,
                      "minimum_probability": minimum_probability}
            if not options.empty:
                chosen = options.iloc[0]
                for field in ["flight_id", "predicted_catch_probability", "catch_label",
                              "flight_ticket_price_usd", "expected_total_cost_usd", "realized_scenario_cost_usd"]:
                    record[field] = chosen[field]
            rows.append(record)
    choices = pd.DataFrame(rows)
    choices.to_csv(output / "policy_choices.csv", index=False)
    summary = []
    for policy, part in choices.groupby("policy"):
        selected = part.loc[part.recommended]
        summary.append({"policy": policy, "candidate_sets": len(part),
                        "recommendation_coverage": float(part.recommended.mean()),
                        "mean_realized_cost_usd_among_recommended": selected.realized_scenario_cost_usd.mean(),
                        "observed_catch_rate_among_recommended": selected.catch_label.mean()})
    pd.DataFrame(summary).to_csv(output / "policy_summary.csv", index=False)
    # Costs conditional on recommendation must not be presented as costs for
    # the entire population when probability-constrained policy abstains.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predictions", type=Path)
    parser.add_argument("candidates", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--minimum-probability", type=float, default=0.9)
    args = parser.parse_args()
    compare(args.predictions, args.candidates, args.output_dir, args.minimum_probability)


if __name__ == "__main__":
    main()
