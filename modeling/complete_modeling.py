"""Ordered, auditable validation -> freeze -> 2026 test -> portable handoff."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import logging
import shutil
import sqlite3
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.isotonic import isotonic_regression

from catch_model import features, metrics, predictions, save_json

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
OUT = ROOT / "completion"
GRID = sorted(set([-1440, -180, -60, -30, 0, 15, 30, 60, 90, 120, 180, 360, 720, 1440, 2880]
                  + list(range(-60, 181, 5))))
DESTINATIONS = ["BA:downtownberkeley", "BA:embarcadero", "BA:12thstreetoaklandcitycenter", "CT:paloalto"]
SCENARIOS = [(d, 3, g) for d in DESTINATIONS for g in [30, 50]] + [
    ("BA:downtownberkeley", t, 30) for t in [5, 10]]
LOG = logging.getLogger(__name__)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def connect():
    return sqlite3.connect((PROJECT / "sfo_prepared.sqlite").resolve().as_uri() + "?mode=ro", uri=True)


def load_cohort(year):
    # Only the requested period is returned by SQLite. No 2026 query during validation.
    with connect() as db:
        data = pd.read_sql_query("SELECT * FROM flights WHERE FL_DATE >= ? AND FL_DATE < ? "
                                 "AND scheduled_timestamp_verified = 1 ORDER BY flight_id", db,
                                 params=(f"{year}-10-01" if year == 2025 else "2026-01-01",
                                         f"{year+1}-01-01"))
    data["flight_date"] = pd.to_datetime(data.FL_DATE).dt.normalize()
    data["allowable_delay_minutes"] = 0.0
    data["row_position"] = np.arange(len(data))
    return data


def scenario(data, destination, transfer, airport):
    with connect() as db:
        deadlines = pd.read_sql_query("SELECT service_date,status,sfo_departure_epoch,journey_type "
                                      "FROM deadlines WHERE destination_id=? AND minimum_transfer_minutes=?",
                                      db, params=(destination, transfer))
    d = data.merge(deadlines, left_on="transit_service_date", right_on="service_date",
                   how="left", validate="many_to_one")
    d["status"] = d.status.fillna("missing_deadline")
    available = d.status.eq("available")
    eligible = available & d.CANCELLED.eq(0) & d.DIVERTED.eq(0) & d.actual_timestamp_verified.eq(1) & d.ARR_DELAY.notna()
    audit = {"destination": destination, "transfer": transfer, "airport_minutes": airport,
             "scheduled_flights": len(d), "labeled_flights": int(eligible.sum()),
             "schedule_status": d.status.value_counts().to_dict()}
    d = d.loc[eligible].copy().reset_index(drop=True)
    d["allowable_delay_minutes"] = (d.sfo_departure_epoch - d.scheduled_gate_epoch) / 60 - airport
    d["catch_label"] = (d.ARR_DELAY <= d.allowable_delay_minutes).astype(int)
    d["destination_id"], d["minimum_transfer_minutes"] = destination, transfer
    d["gate_to_platform_minutes"] = airport
    d["scenario_id"] = name_of(destination, transfer, airport)
    return d, audit


def name_of(destination, transfer, airport):
    return f"{destination.replace(':', '_')}_transfer{transfer}_airport{airport}"


def raw_curves(model, data, grid):
    x = features(data)
    answer = np.empty((len(x), len(grid)), dtype=np.float64)
    for start in range(0, len(x), 256):
        block = x.iloc[start:start+256]
        expanded = block.iloc[np.repeat(np.arange(len(block)), len(grid))].copy()
        expanded["allowable_delay_minutes"] = np.tile(grid, len(block))
        answer[start:start+len(block)] = model.raw(expanded).reshape(len(block), len(grid))
        if start % 8192 == 0:
            LOG.info("%s curves %d / %d", model.name, start, len(x))
    return answer


def monotone_curves(raw):
    return np.vstack([isotonic_regression(row, increasing=True) for row in raw])


def probability(model, data, grid, curves):
    threshold = data.allowable_delay_minutes.to_numpy()
    if not np.isfinite(threshold).all() or np.any((threshold < grid[0]) | (threshold > grid[-1])):
        raise ValueError("Allowance beyond the frozen grid.")
    p = np.array([np.interp(t, grid, curves[int(i)]) for i, t in zip(data.row_position, threshold)])
    p = np.clip(p, 1e-7, 1-1e-7)
    if model.calibrator is not None:
        p = model.calibrator.predict_proba(np.log(p/(1-p)).reshape(-1, 1))[:, 1]
    return np.clip(p, 1e-7, 1-1e-7)


def scoped_metrics(data, p):
    near = data.allowable_delay_minutes.between(-30, 120).to_numpy()
    return {**metrics(data, p), "observed_catch": float(data.catch_label.mean()),
            "near_rows": int(near.sum()), "near_brier": metrics(data.loc[near], p[near])["brier"],
            "near_log_loss": metrics(data.loc[near], p[near])["log_loss"]}


def calibration_bands(data, p, context):
    output = []
    selections = [("all", np.ones(len(data), bool)),
                  ("near_deadline", data.allowable_delay_minutes.between(-30, 120).to_numpy())]
    for scope, eligible in selections:
        for low, high in [(0.80, 0.85), (0.85, 0.90), (0.90, 0.95), (0.95, 0.99), (0.99, 1.000001)]:
            keep = eligible & (p >= low) & (p < high)
            q, pred = data.loc[keep], p[keep]
            item = {**context, "scope": scope, "probability_low": low, "probability_high": min(high, 1),
                    "rows": len(q), "date_clusters": int(q.flight_date.nunique())}
            if len(q):
                item.update(mean_predicted=float(pred.mean()), observed_catch=float(q.catch_label.mean()),
                            calibration_gap=float(q.catch_label.mean()-pred.mean()))
                daily = pd.DataFrame({"date": q.flight_date.to_numpy(), "y": q.catch_label.to_numpy(),
                                      "p": pred, "n": 1}).groupby("date").sum()
                if len(daily) >= 2:
                    rng = np.random.default_rng(42)
                    rates, gaps = [], []
                    for _ in range(500):
                        sample = daily.iloc[rng.integers(len(daily), size=len(daily))].sum()
                        rates.append(sample.y/sample.n)
                        gaps.append((sample.y-sample.p)/sample.n)
                    item["catch_lower"], item["catch_upper"] = np.quantile(rates, [0.025, 0.975])
                    item["gap_lower"], item["gap_upper"] = np.quantile(gaps, [0.025, 0.975])
            output.append(item)
    return output


def validation():
    target = OUT / "validation_2025"
    target.mkdir(parents=True, exist_ok=False)
    data = load_cohort(2025)
    berkeley, _ = scenario(data, "BA:downtownberkeley", 3, 30)
    grid_scores, models, curve_cache = [], {}, {}
    for name in ["random_forest", "boosting"]:
        model = joblib.load(ROOT / "results/validation" / name / "model.joblib")
        raw = raw_curves(model, data, GRID)
        for variant, grid in [("coarse", model.cfg["threshold_grid_minutes"]), ("fine", GRID)]:
            subset = raw[:, [GRID.index(t) for t in grid]]
            curve = monotone_curves(subset)
            p = probability(model, berkeley, grid, curve)
            tag = name + "_" + variant
            grid_scores.append({"model": tag, "grid_points": len(grid), **scoped_metrics(berkeley, p)})
            models[tag] = copy.deepcopy(model)
            models[tag].cfg["threshold_grid_minutes"] = list(grid)
            curve_cache[tag] = curve
        pd.DataFrame(raw).to_csv(target / f"{name}_raw_grid.csv.gz", index=False)
        native = model.raw(features(berkeley))
        if model.calibrator is not None:
            native = np.clip(native, 1e-7, 1-1e-7)
            native = model.calibrator.predict_proba(np.log(native/(1-native)).reshape(-1, 1))[:, 1]
        grid_scores.append({"model": name+"_raw_diagnostic_only", "grid_points": 0,
                            **scoped_metrics(berkeley, np.clip(native, 1e-7, 1-1e-7))})
    empirical = joblib.load(ROOT / "results/validation/baseline_empirical/model.joblib")
    grid_scores.append({"model": "baseline_empirical", "grid_points": 0,
                        **scoped_metrics(berkeley, empirical.predict(berkeley))})
    models["baseline_empirical"] = empirical
    scores = pd.DataFrame(grid_scores)
    scores.to_csv(target / "grid_comparison.csv", index=False)
    # Pre-test selection uses 2025 only. Raw unadjusted curves are a diagnostic,
    # not deployment candidates because they do not enforce probability order.
    allowed = scores.loc[~scores.model.str.endswith("diagnostic_only")]
    selected = allowed.sort_values(["brier", "log_loss"]).iloc[0].model
    chosen = models[selected]
    save_json(target / "selection.json", {"selected": selected,
              "rule": "2025 Berkeley 30min validation Brier, log loss tie-break; empirical baseline eligible",
              "candidates": allowed.model.tolist(), "test_data_used": False})
    joblib.dump(chosen, target / "selected_model.joblib")
    all_scores, bands, audits = [], [], []
    for dest, transfer, airport in SCENARIOS:
        d, audit = scenario(data, dest, transfer, airport)
        audits.append(audit)
        context = {"destination": dest, "transfer": transfer, "airport_minutes": airport}
        for tag in [selected, "baseline_empirical"]:
            if tag == "baseline_empirical":
                p = empirical.predict(d)
            else:
                p = probability(chosen, d, chosen.cfg["threshold_grid_minutes"], curve_cache[selected])
            all_scores.append({"model": tag, **context, **scoped_metrics(d, p)})
            if tag == selected:
                bands.extend(calibration_bands(d, p, context))
                folder = target / "scenarios" / name_of(dest, transfer, airport)
                folder.mkdir(parents=True)
                predictions(d, p).to_csv(folder / "predictions.csv.gz", index=False)
    pd.DataFrame(all_scores).to_csv(target / "scenario_metrics.csv", index=False)
    pd.DataFrame(bands).to_csv(target / "local_calibration.csv", index=False)
    save_json(target / "scenario_audit.json", audits)
    # All common flights must have lower/equal catch probabilities with more
    # airport time. Validate using saved outputs rather than changing labels.
    checks = []
    for dest in DESTINATIONS:
        a = pd.read_csv(target / "scenarios" / name_of(dest, 3, 30) / "predictions.csv.gz")
        b = pd.read_csv(target / "scenarios" / name_of(dest, 3, 50) / "predictions.csv.gz")
        both = a.merge(b, on="flight_id", suffixes=("_30", "_50"), validate="one_to_one")
        checks.append({"destination": dest, "common_flights": len(both), "violations": int(
            (both.predicted_catch_probability_50 > both.predicted_catch_probability_30+1e-10).sum())})
    save_json(target / "baggage_monotonicity.json", checks)
    if any(x["violations"] for x in checks):
        raise ValueError("Baggage monotonicity failed; do not freeze.")


def freeze():
    target = OUT / "frozen"
    target.mkdir(exist_ok=False)
    source = OUT / "validation_2025"
    selection = json.loads((source / "selection.json").read_text())
    model = joblib.load(source / "selected_model.joblib")
    checks = json.loads((source / "baggage_monotonicity.json").read_text())
    if any(x["violations"] for x in checks):
        raise ValueError("Cannot freeze failed model.")
    shutil.copy2(source / "selected_model.joblib", target / "model.joblib")
    manifest = {"selection": selection, "supported_scenarios": [list(x) for x in SCENARIOS],
                "grid": model.cfg["threshold_grid_minutes"], "fit_period": "2025-01 through 2025-08",
                "calibration_period": "2025-09 (method may be none)",
                "development_validation": "2025-10 through 2025-12",
                "final_test": "2026-01 through 2026-08, including boundary arrivals",
                "database_sha256": digest(PROJECT / "sfo_prepared.sqlite"),
                "model_sha256": digest(target / "model.joblib"),
                "runner_sha256": digest(__file__),
                "test_outcomes_used_for_selection": False,
                "conditional_scope": "verified regular arrivals, available scheduled itinerary"}
    save_json(target / "manifest.json", manifest)


def final_test():
    frozen = OUT / "frozen"
    manifest = json.loads((frozen / "manifest.json").read_text())
    for expected, actual in [(manifest["database_sha256"], digest(PROJECT / "sfo_prepared.sqlite")),
                             (manifest["model_sha256"], digest(frozen / "model.joblib")),
                             (manifest["runner_sha256"], digest(__file__))]:
        if expected != actual:
            raise ValueError("Frozen inputs/code changed. Final test blocked.")
    target = OUT / "final_test_2026"
    target.mkdir(exist_ok=False)
    save_json(target / "test_started.json", {"frozen_manifest_sha256": digest(frozen / "manifest.json")})
    model = joblib.load(frozen / "model.joblib")
    empirical = joblib.load(ROOT / "results/validation/baseline_empirical/model.joblib")
    data = load_cohort(2026)
    grid = model.cfg["threshold_grid_minutes"]
    curves = None if model.name.startswith("baseline_") else monotone_curves(raw_curves(model, data, grid))
    scores, bands, audits = [], [], []
    for dest, transfer, airport in SCENARIOS:
        d, audit = scenario(data, dest, transfer, airport)
        audits.append(audit)
        context = {"destination": dest, "transfer": transfer, "airport_minutes": airport}
        for label, m in [(manifest["selection"]["selected"], model), ("baseline_empirical", empirical)]:
            p = m.predict(d) if m.name.startswith("baseline_") else probability(m, d, grid, curves)
            scores.append({"model": label, **context, **scoped_metrics(d, p)})
            if label == manifest["selection"]["selected"]:
                bands.extend(calibration_bands(d, p, context))
            folder = target / "scenarios" / name_of(dest, transfer, airport) / label
            folder.mkdir(parents=True, exist_ok=False)
            predictions(d, p).to_csv(folder / "predictions.csv.gz", index=False)
    pd.DataFrame(scores).to_csv(target / "scenario_metrics.csv", index=False)
    pd.DataFrame(bands).to_csv(target / "local_calibration.csv", index=False)
    save_json(target / "scenario_audit.json", audits)
    # Other classroom models retain their ORIGINAL frozen grids/calibrators.
    # No re-ranking/retraining is performed on these final-test comparisons.
    original = []
    base, _ = scenario(data, "BA:downtownberkeley", 3, 30)
    for name in ["logistic", "cart", "random_forest", "boosting", "mlp", "baseline_constant", "baseline_empirical"]:
        LOG.info("Original-grid final test: %s", name)
        m = joblib.load(ROOT / "results/validation" / name / "model.joblib")
        p = m.predict(base)
        original.append({"model": name, **scoped_metrics(base, p)})
        folder = target / "original_models" / name
        folder.mkdir(parents=True)
        predictions(base, p).to_csv(folder / "predictions.csv.gz", index=False)
    pd.DataFrame(original).to_csv(target / "original_models_comparison.csv", index=False)
    save_json(target / "test_completed.json", {"complete": True, "model_reselected": False,
              "manifest_sha256": digest(frozen / "manifest.json")})


def handoff():
    target = ROOT / "handoff"
    target.mkdir(exist_ok=False)
    frozen = OUT / "frozen"
    for filename in ["model.joblib", "manifest.json"]:
        shutil.copy2(frozen / filename, target / filename)
    for filename in ["catch_model.py", "predictor.py"]:
        shutil.copy2(ROOT / filename, target / filename)
    save_json(target / "environment.json", json.loads((ROOT / "results/environment.json").read_text()))
    (target / "requirements.txt").write_text("numpy==2.3.5\npandas==2.2.3\nscikit-learn==1.9.1\njoblib==1.6.0\n")
    f = pd.read_csv(PROJECT / "berkeley_example/booking_features.csv.gz",
                    dtype={"CRS_DEP_TIME": "string", "CRS_ARR_TIME": "string"})
    f = f.loc[f.analysis_split.eq("validation_2025")].head(3)
    columns = ["flight_id", "FL_DATE", "OP_UNIQUE_CARRIER", "ORIGIN", "CRS_DEP_TIME", "CRS_ARR_TIME",
               "CRS_ELAPSED_TIME", "destination_id", "minimum_transfer_minutes", "gate_to_platform_minutes",
               "allowable_delay_minutes"]
    f[columns].to_csv(target / "example_input.csv", index=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["validate", "freeze", "final-test", "handoff"])
    parser.add_argument("--allow-final-test", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if args.stage == "validate": validation()
    elif args.stage == "freeze": freeze()
    elif args.stage == "final-test":
        if not args.allow_final_test:
            parser.error("Explicit --allow-final-test required.")
        final_test()
    else: handoff()


if __name__ == "__main__":
    main()
