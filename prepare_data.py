"""Build the analytics database from notebooks 05–07 processed outputs."""

import argparse
import json
import sqlite3
from pathlib import Path

import pandas as pd

EPOCH = pd.Timestamp("1970-01-01", tz="UTC")
FLIGHT_STRINGS = dict.fromkeys(["CRS_DEP_TIME", "CRS_ARR_TIME", "ARR_TIME"], "string")
BAG_KEYS = ["arrival_date_local", "carrier", "flight_number", "origin"]
STOP_IDS = ["sfo_stop_id", "destination_stop_id", "first_alight_stop_id", "second_board_stop_id"]


def timestamp_seconds(series):
    dates = pd.to_datetime(series, utc=True)
    return ((dates - EPOCH) / pd.Timedelta(seconds=1)).astype("Int64")


def provisional_baggage(flights, folder):
    # Count collisions across both eligible records and records held for review.
    columns = ["baggage_record_id", "arrival_date_local", "carrier_code_candidate",
               "flight_number_candidate", "origin_candidate", "arrival_time_local",
               "first_bag_minutes", "last_bag_minutes", "delivery_span_minutes"]
    rename = dict(zip(columns[2:5], BAG_KEYS[1:]))
    complete = pd.read_csv(folder / "baggage_delivery_prepared.csv.gz", usecols=columns)
    complete = complete.rename(columns=rename)
    eligible = pd.read_csv(folder / "baggage_merge_candidates.csv.gz", usecols=["baggage_record_id"])
    actual = pd.to_datetime(flights.actual_gate_arrival_utc, utc=True).dt.tz_convert("America/Los_Angeles")
    flight_keys = flights[["flight_id", "OP_UNIQUE_CARRIER", "OP_CARRIER_FL_NUM", "ORIGIN"]].rename(
        columns=dict(zip(["OP_UNIQUE_CARRIER", "OP_CARRIER_FL_NUM", "ORIGIN"], BAG_KEYS[1:]))
    )
    flight_keys["arrival_date_local"] = actual.dt.strftime("%Y-%m-%d")
    flight_keys["actual_gate_local"] = actual.dt.tz_localize(None)
    flight_keys = flight_keys.loc[
        flights.actual_timestamp_verified & actual.dt.year.eq(2025) & flights.split.eq("development")
    ].dropna(subset=BAG_KEYS)
    unique_flights = flight_keys.loc[~flight_keys.duplicated(BAG_KEYS, keep=False)]
    unique_bags = complete.dropna(subset=BAG_KEYS)
    unique_bags = unique_bags.loc[~unique_bags.duplicated(BAG_KEYS, keep=False)]
    unique_bags = unique_bags.loc[unique_bags.baggage_record_id.isin(eligible.baggage_record_id)]
    matches = unique_flights.merge(unique_bags, on=BAG_KEYS, validate="one_to_one")
    matches["baggage_minus_bts_gate_minutes"] = (
        (pd.to_datetime(matches.arrival_time_local) - matches.actual_gate_local)
        / pd.Timedelta(minutes=1)
    )
    matches["match_status"] = "provisional_exact_key"
    coverage = flights.loc[flights.split.eq("development"), ["flight_id", "FL_DATE", "OP_UNIQUE_CARRIER"]].copy()
    coverage["origin_departure_month"] = coverage.FL_DATE.str[:7]
    coverage["provisional_match"] = coverage.flight_id.isin(matches.flight_id)
    coverage = coverage.groupby(["origin_departure_month", "OP_UNIQUE_CARRIER"], as_index=False).agg(
        flights=("flight_id", "size"), provisional_matches=("provisional_match", "sum")
    )
    coverage["match_rate"] = coverage.provisional_matches / coverage.flights
    return matches, coverage


def build(source, destination):
    flight_folder = source / "flight_timing_inputs"
    rail_folder = source / "destination_model_inputs"
    bag_folder = source / "baggage_inputs"
    flights = pd.concat([
        pd.read_csv(flight_folder / filename, dtype=FLIGHT_STRINGS)
        for filename in ["sfo_flights_2025_with_timestamps.csv.gz",
                         "sfo_flights_2026-01_to_2026-08_with_timestamps.csv.gz"]
    ], ignore_index=True)
    assert flights.flight_id.is_unique
    flights["analysis_split"] = "test_2026"
    development = flights.split.eq("development")
    flights.loc[development, "analysis_split"] = "train_2025"
    flights.loc[development & flights.FL_DATE.ge("2025-10-01"), "analysis_split"] = "validation_2025"
    flights["scheduled_gate_epoch"] = timestamp_seconds(flights.scheduled_gate_arrival_utc)
    deadlines = pd.read_csv(rail_folder / "destination_deadlines.csv.gz",
                            dtype=dict.fromkeys(STOP_IDS, "string"))
    deadlines["sfo_departure_epoch"] = timestamp_seconds(deadlines.sfo_departure_utc)
    keys = ["service_date", "destination_id", "minimum_transfer_minutes"]
    assert not deadlines.duplicated(keys).any()
    assert deadlines.sfo_departure_epoch.notna().eq(deadlines.status.eq("available")).all()
    assert flights.loc[flights.scheduled_timestamp_verified, "transit_service_date"].isin(
        deadlines.service_date
    ).all()
    catalog = pd.read_csv(rail_folder / "destination_catalog.csv")
    assert catalog.destination_id.is_unique
    assert len(deadlines) == deadlines.service_date.nunique() * len(catalog) * 3
    matches, coverage = provisional_baggage(flights, bag_folder)

    with sqlite3.connect(destination) as db:
        flights.to_sql("flights", db, index=False, if_exists="replace")
        deadlines.to_sql("deadlines", db, index=False, if_exists="replace")
        catalog.to_sql("destination_catalog", db, index=False, if_exists="replace")
        matches.to_sql("provisional_baggage_matches_2025", db, index=False, if_exists="replace")
        coverage.to_sql("baggage_match_coverage_2025", db, index=False, if_exists="replace")
        pd.read_csv(bag_folder / "baggage_delivery_prepared.csv.gz").to_sql(
            "baggage_prepared", db, index=False, if_exists="replace"
        )
        for filename in ["baggage_cleaning_policy_counts", "baggage_monthly_coverage",
                         "baggage_quality_audit"]:
            pd.read_csv(bag_folder / f"{filename}.csv").to_sql(filename, db, index=False, if_exists="replace")
        db.executescript(Path(__file__).with_name("model_views.sql").read_text())
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        route_checks = pd.read_sql_query("""
            SELECT analysis_split, deadline_status, count(*) AS rows
            FROM flight_transit_scenarios GROUP BY analysis_split, deadline_status
        """, db)
        assert route_checks.rows.sum() == int(flights.scheduled_timestamp_verified.sum()) * 108
        assert "missing_deadline" not in route_checks.deadline_status.values
        assert matches.flight_id.is_unique and matches.baggage_record_id.is_unique
    route_checks.to_csv(destination.with_name("transit_join_audit.csv"), index=False)
    coverage.to_csv(destination.with_name("baggage_match_coverage_2025.csv"), index=False)
    summary = {
        "flights_by_split": flights.analysis_split.value_counts().to_dict(),
        "unverified_scheduled_flights": int((~flights.scheduled_timestamp_verified).sum()),
        "deadline_rows_by_status": deadlines.status.value_counts().to_dict(),
        "flight_transit_scenario_rows": int(route_checks.rows.sum()),
        "2025_provisional_baggage_matches": len(matches),
        "provisional_baggage_timestamp_gap_minutes": matches.baggage_minus_bts_gate_minutes.describe(
            percentiles=[.01, .05, .25, .5, .75, .95, .99]
        ).dropna().to_dict(),
    }
    destination.with_name("validation_summary.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("processed_dir", type=Path)
    parser.add_argument("output_db", type=Path)
    args = parser.parse_args()
    build(args.processed_dir, args.output_db)
