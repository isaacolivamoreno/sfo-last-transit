"""Export one destination and transfer scenario with booking features and separate outcomes."""

import argparse
import math
import sqlite3
from pathlib import Path

import pandas as pd


def export(database, output, destination, transfer, airport_minutes):
    if not math.isfinite(airport_minutes) or airport_minutes < 0:
        raise ValueError("Gate-to-platform minutes must be finite and nonnegative.")
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        if db.execute("SELECT 1 FROM destination_catalog WHERE destination_id = ?", (destination,)).fetchone() is None:
            raise ValueError(f"Unknown destination: {destination}")
        scenario = pd.read_sql_query("""
            SELECT * FROM flight_transit_scenarios
            WHERE destination_id = ? AND minimum_transfer_minutes = ?
            ORDER BY FL_DATE, flight_id
        """, db, params=(destination, transfer))
    outcome_columns = ["CANCELLED", "DIVERTED", "actual_timestamp_verified", "ARR_DELAY"]
    outcomes = scenario[["flight_id", "analysis_split", "deadline_status", *outcome_columns]].copy()
    features = scenario.drop(columns=outcome_columns)
    features["gate_to_platform_minutes"] = airport_minutes
    features["allowable_delay_minutes"] = features.gate_to_train_minutes - airport_minutes

    available = outcomes.deadline_status.eq("available")
    cancelled = outcomes.CANCELLED.eq(1)
    diverted = outcomes.DIVERTED.eq(1)
    eligible = (available & outcomes.CANCELLED.eq(0) & outcomes.DIVERTED.eq(0)
                & outcomes.actual_timestamp_verified.eq(1) & outcomes.ARR_DELAY.notna())
    outcomes["outcome_status"] = "unverified_arrival"
    outcomes.loc[eligible, "outcome_status"] = "verified_regular_arrival"
    outcomes.loc[diverted, "outcome_status"] = "diverted"
    outcomes.loc[cancelled, "outcome_status"] = "cancelled"
    outcomes.loc[~available, "outcome_status"] = outcomes.loc[~available, "deadline_status"]
    outcomes["catch_label"] = pd.Series(pd.NA, index=outcomes.index, dtype="Int8")
    outcomes.loc[eligible, "catch_label"] = (
        outcomes.loc[eligible, "ARR_DELAY"] <= features.loc[eligible, "allowable_delay_minutes"]
    ).astype("Int8")
    assert features.flight_id.is_unique and outcomes.flight_id.is_unique
    assert outcomes.catch_label.notna().equals(eligible)
    output.mkdir(parents=True, exist_ok=True)
    features.to_csv(output / "booking_features.csv.gz", index=False)
    outcomes.to_csv(output / "historical_outcomes.csv.gz", index=False)
    print(outcomes.groupby(["analysis_split", "outcome_status"]).size().to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--destination", required=True)
    parser.add_argument("--transfer-minutes", type=int, choices=(3, 5, 10), default=3)
    parser.add_argument("--gate-to-platform-minutes", type=float, required=True)
    args = parser.parse_args()
    export(args.database, args.output_dir, args.destination, args.transfer_minutes, args.gate_to_platform_minutes)
