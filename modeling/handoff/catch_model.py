"""Time-ordered catch-probability experiments. Nothing runs on import.

Explicit stages: develop, final-test (requires an additional flag), predict.
All paths in config.json are relative to its parent project directory.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import logging
import platform
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.isotonic import isotonic_regression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, brier_score_loss,
                             log_loss, roc_auc_score)
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

LOG = logging.getLogger(__name__)
CAT = ["carrier", "origin"]
NUM = ["departure_sin", "departure_cos", "arrival_sin", "arrival_cos",
       "weekday_sin", "weekday_cos", "month_sin", "month_cos",
       "scheduled_elapsed_minutes", "allowable_delay_minutes"]
REQUIRED = ["flight_id", "analysis_split", "FL_DATE", "OP_UNIQUE_CARRIER",
            "ORIGIN", "CRS_DEP_TIME", "CRS_ARR_TIME", "CRS_ELAPSED_TIME",
            "allowable_delay_minutes", "destination_id", "minimum_transfer_minutes",
            "gate_to_platform_minutes", "deadline_status"]
FORBIDDEN = {"ARR_DELAY", "ARR_TIME", "CANCELLED", "DIVERTED",
             "actual_timestamp_verified", "catch_label", "outcome_status"}


def save_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def read_config(path):
    path = Path(path).resolve()
    cfg = json.loads(path.read_text())
    cfg["project_root"] = str(path.parent.parent)
    grid = np.asarray(cfg["threshold_grid_minutes"], dtype=float)
    if len(grid) < 2 or not np.isfinite(grid).all() or np.any(np.diff(grid) <= 0):
        raise ValueError("Threshold grid must be finite and strictly increasing.")
    return cfg


def source_path(cfg, relative):
    return Path(cfg["project_root"]) / relative


def fingerprint_inputs(cfg):
    result = {}
    for folder in cfg["scenario_dirs"]:
        for name in ["booking_features.csv.gz", "historical_outcomes.csv.gz"]:
            path = source_path(cfg, folder) / name
            result[f"{folder}/{name}"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def load_data(cfg, year):
    """Filter the requested cohort BEFORE reading outcome values into analysis.

    CSV parsing necessarily reads the file bytes; only allowed flight IDs and
    outcome columns enter the returned modeling table.
    """
    parts, audit = [], []
    for i, folder in enumerate(cfg["scenario_dirs"]):
        base = source_path(cfg, folder)
        f = pd.read_csv(base / "booking_features.csv.gz",
                        dtype={"CRS_DEP_TIME": "string", "CRS_ARR_TIME": "string"})
        if not set(REQUIRED).issubset(f.columns) or FORBIDDEN.intersection(f.columns):
            raise ValueError(f"Invalid feature schema: {folder}")
        if not f.flight_id.is_unique:
            raise ValueError("Duplicate flight IDs within one export.")
        f["flight_date"] = pd.to_datetime(f.FL_DATE, errors="raise").dt.normalize()
        expected = np.where(f.flight_date.dt.year.eq(2026), "test_2026",
                            np.where(f.flight_date.ge("2025-10-01"),
                                     "validation_2025", "train_2025"))
        if not np.array_equal(expected, f.analysis_split):
            raise ValueError("Exported split disagrees with the documented date rule.")
        f = f.loc[f.flight_date.dt.year.eq(year)].copy()
        o = pd.read_csv(base / "historical_outcomes.csv.gz",
                        usecols=["flight_id", "analysis_split", "catch_label",
                                 "outcome_status", "ARR_DELAY"])
        if not o.flight_id.is_unique:
            raise ValueError("Duplicate outcome IDs.")
        o = o.loc[o.flight_id.isin(f.flight_id)].copy()
        o = o.rename(columns={"analysis_split": "outcome_split"})
        d = f.merge(o, on="flight_id", how="left", validate="one_to_one", indicator=True)
        if not d._merge.eq("both").all() or not d.analysis_split.eq(d.outcome_split).all():
            raise ValueError("Feature/outcome join or split mismatch.")
        audit.append({"scenario": folder, "year": year, "rows": len(d),
                      "eligible": int(d.catch_label.notna().sum()),
                      "status_counts": d.outcome_status.value_counts().to_dict()})
        d = d.loc[d.catch_label.notna()].copy()
        if not d.catch_label.isin([0, 1]).all():
            raise ValueError("Invalid catch label.")
        if not d.deadline_status.eq("available").all():
            raise ValueError("Labeled row without an available itinerary.")
        if not np.isfinite(d[["ARR_DELAY", "allowable_delay_minutes"]].to_numpy()).all():
            raise ValueError("Nonfinite delay or threshold.")
        if not np.array_equal(d.catch_label.astype(int),
                              (d.ARR_DELAY <= d.allowable_delay_minutes).astype(int)):
            raise ValueError("Catch labels do not match signed arrival delays.")
        d["scenario_id"] = f"scenario_{i}"
        parts.append(d.drop(columns=["_merge", "outcome_split"]))
    data = pd.concat(parts, ignore_index=True)
    if data.empty:
        raise ValueError(f"No eligible records for {year}.")
    # Same flight and threshold represents the same prediction event, regardless
    # of how many destination/baggage exports generated it.
    data = data.drop_duplicates(["flight_id", "allowable_delay_minutes"]).reset_index(drop=True)
    if data.groupby("flight_id").flight_date.nunique().max() != 1:
        raise ValueError("Flight ID has conflicting dates.")
    return data, audit


def weights(data):
    return 1.0 / data.groupby("flight_id").flight_id.transform("size").to_numpy()


def clock_minutes(series):
    x = pd.to_numeric(series, errors="coerce")
    hours, minutes = x // 100, x % 100
    valid = (hours.between(0, 23) & minutes.between(0, 59)) | x.eq(2400)
    return (hours * 60 + minutes).where(valid) % 1440


def features(data):
    """Explicit allowlist: outcome and identifier fields cannot leak in."""
    x = pd.DataFrame(index=data.index)
    x["carrier"] = data.OP_UNIQUE_CARRIER.fillna("Unknown").astype(str)
    x["origin"] = data.ORIGIN.fillna("Unknown").astype(str)
    for name, values, period in [
        ("departure", clock_minutes(data.CRS_DEP_TIME), 1440),
        ("arrival", clock_minutes(data.CRS_ARR_TIME), 1440),
        ("weekday", data.flight_date.dt.dayofweek, 7),
        ("month", data.flight_date.dt.month - 1, 12),
    ]:
        x[name + "_sin"] = np.sin(2 * np.pi * values / period)
        x[name + "_cos"] = np.cos(2 * np.pi * values / period)
    x["scheduled_elapsed_minutes"] = pd.to_numeric(data.CRS_ELAPSED_TIME, errors="coerce")
    x["allowable_delay_minutes"] = pd.to_numeric(data.allowable_delay_minutes, errors="raise")
    return x[CAT + NUM]


def preprocessor(scale):
    numeric = [("impute", SimpleImputer(strategy="median", keep_empty_features=True))]
    if scale:
        numeric.append(("scale", StandardScaler()))
    return ColumnTransformer([
        ("num", Pipeline(numeric), NUM),
        ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=20,
                               sparse_output=False), CAT),
    ])


class CatchModel:
    def __init__(self, name, parameters, cfg):
        self.name, self.parameters, self.cfg = name, parameters, cfg
        self.calibrator = None

    def fit(self, data):
        if data.catch_label.nunique() != 2:
            raise ValueError("Training requires both labels; widen chronological fit window.")
        if self.name.startswith("baseline_"):
            # Deduplicate repeated scenario outcomes into original flights.
            flights = data.drop_duplicates("flight_id")
            self.delays = np.sort(flights.ARR_DELAY.to_numpy())
            self.constant = float(np.average(data.catch_label, weights=weights(data)))
            return self
        params, seed = dict(self.parameters), self.cfg["seed"]
        if self.name == "logistic":
            estimator = LogisticRegression(max_iter=2000, random_state=seed, **params)
        elif self.name == "cart":
            estimator = DecisionTreeClassifier(random_state=seed, **params)
        elif self.name == "random_forest":
            estimator = RandomForestClassifier(random_state=seed, n_jobs=-1, **params)
        elif self.name == "boosting":
            estimator = GradientBoostingClassifier(loss="log_loss", random_state=seed, **params)
        elif self.name == "mlp":
            params["hidden_layer_sizes"] = tuple(params["hidden_layer_sizes"])
            estimator = MLPClassifier(activation="relu", solver="adam", learning_rate_init=0.001,
                                     early_stopping=False, random_state=seed, **params)
        else:
            raise ValueError(f"Unknown model {self.name}")
        self.preprocessor = preprocessor(self.name in {"logistic", "mlp"})
        if self.name != "mlp":
            a = self.preprocessor.fit_transform(features(data))
            self.estimator = estimator.fit(a, data.catch_label.astype(int), sample_weight=weights(data))
            return self
        # Internal temporal early-stop set is INSIDE the base fit period, never
        # the probability calibration or CV evaluation period.
        cutoff = data.flight_date.max() - pd.Timedelta(days=self.cfg["mlp_early_stop_days"] - 1)
        fit, stop = data.loc[data.flight_date < cutoff], data.loc[data.flight_date >= cutoff]
        if fit.empty or stop.empty or fit.catch_label.nunique() != 2:
            raise ValueError("Insufficient temporal data for neural-network early stopping.")
        a = self.preprocessor.fit_transform(features(fit))
        v = self.preprocessor.transform(features(stop))
        best, best_loss, patience = None, float("inf"), 0
        for epoch in range(self.cfg["mlp_max_epochs"]):
            estimator.partial_fit(a, fit.catch_label.astype(int), classes=np.array([0, 1]),
                                  sample_weight=weights(fit))
            loss = log_loss(stop.catch_label, estimator.predict_proba(v),
                            labels=[0, 1], sample_weight=weights(stop))
            if loss < best_loss - 1e-5:
                best_loss, best, patience = loss, copy.deepcopy(estimator), 0
                self.best_epoch = epoch + 1
            else:
                patience += 1
            if patience >= self.cfg["mlp_patience"]:
                break
        self.estimator = best
        return self

    def raw(self, x):
        if self.name == "baseline_constant":
            return np.full(len(x), self.constant)
        if self.name == "baseline_empirical":
            return np.searchsorted(self.delays, x.allowable_delay_minutes, side="right") / len(self.delays)
        return self.estimator.predict_proba(self.preprocessor.transform(x))[:, 1]

    def base_probability(self, data):
        x = features(data)
        if not self.cfg["monotone_probabilities"] or self.name.startswith("baseline_"):
            return np.clip(self.raw(x), 1e-7, 1 - 1e-7)
        grid = np.asarray(self.cfg["threshold_grid_minutes"], float)
        thresholds = x.allowable_delay_minutes.to_numpy()
        if np.any((thresholds < grid[0]) | (thresholds > grid[-1])):
            raise ValueError("Requested allowance outside configured prediction grid; review support first.")
        result = np.empty(len(x))
        batch = self.cfg["prediction_batch_size"]
        for start in range(0, len(x), batch):
            block = x.iloc[start:start + batch]
            expanded = block.iloc[np.repeat(np.arange(len(block)), len(grid))].copy()
            expanded["allowable_delay_minutes"] = np.tile(grid, len(block))
            curves = self.raw(expanded).reshape(len(block), len(grid))
            for j, curve in enumerate(curves):
                curve = isotonic_regression(curve, increasing=True)
                result[start + j] = np.interp(thresholds[start + j], grid, curve)
        return np.clip(result, 1e-7, 1 - 1e-7)

    def calibrate(self, data, method):
        self.calibrator = None
        self.calibration_method = method
        if method == "none":
            return self
        if data.catch_label.nunique() != 2:
            raise ValueError("Sigmoid calibration requires both labels.")
        p = self.base_probability(data)
        score = np.log(p / (1 - p)).reshape(-1, 1)
        cal = LogisticRegression(C=1000, max_iter=2000)
        cal.fit(score, data.catch_label.astype(int), sample_weight=weights(data))
        if cal.coef_[0, 0] < 0:
            raise ValueError("Calibration reverses catch ordering; inspect model and data.")
        self.calibrator = cal
        return self

    def predict(self, data):
        p = self.base_probability(data)
        if self.calibrator is not None:
            p = self.calibrator.predict_proba(np.log(p / (1 - p)).reshape(-1, 1))[:, 1]
        return np.clip(p, 1e-7, 1 - 1e-7)


def metrics(data, p):
    if data.empty:
        return {"rows": 0, "flights": 0, "brier": None, "log_loss": None,
                "roc_auc": None, "miss_pr_auc": None}
    y, w = data.catch_label.astype(int), weights(data)
    both = y.nunique() == 2
    return {"rows": len(data), "flights": int(data.flight_id.nunique()),
            "brier": float(brier_score_loss(y, p, sample_weight=w)),
            "log_loss": float(log_loss(y, p, labels=[0, 1], sample_weight=w)),
            "roc_auc": float(roc_auc_score(y, p, sample_weight=w)) if both else None,
            "miss_pr_auc": float(average_precision_score(1 - y, 1 - p, sample_weight=w)) if both else None}


def predictions(data, p):
    columns = ["flight_id", "analysis_split", "flight_date", "scenario_id", "destination_id",
               "minimum_transfer_minutes", "gate_to_platform_minutes", "allowable_delay_minutes",
               "OP_UNIQUE_CARRIER", "ORIGIN", "catch_label"]
    out = data[columns].copy()
    out["predicted_catch_probability"] = p
    out["predicted_miss_probability"] = 1 - p
    out["evaluation_weight"] = weights(data)
    return out


def diagnostics(data, p, folder):
    folder.mkdir(parents=True, exist_ok=True)
    predictions(data, p).to_csv(folder / "predictions.csv.gz", index=False)
    stats = {"overall": metrics(data, p)}
    z = pd.DataFrame({"p": p, "y": data.catch_label.to_numpy(), "w": weights(data)})
    z["bin"] = pd.qcut(z.p, 10, duplicates="drop")
    rows = []
    for name, part in z.groupby("bin", observed=True):
        rows.append({"bin": str(name), "rows": len(part),
                     "mean_probability": float(np.average(part.p, weights=part.w)),
                     "observed_catch_rate": float(np.average(part.y, weights=part.w))})
    pd.DataFrame(rows).to_csv(folder / "calibration_bins.csv", index=False)
    grouped = []
    for key in ["ORIGIN", "OP_UNIQUE_CARRIER", "scenario_id"]:
        for value, group in data.groupby(key):
            idx = data.index.get_indexer(group.index)
            grouped.append({"group_type": key, "group": str(value), **metrics(group, p[idx])})
    for month, group in data.groupby(data.flight_date.dt.to_period("M")):
        idx = data.index.get_indexer(group.index)
        grouped.append({"group_type": "month", "group": str(month), **metrics(group, p[idx])})
    pd.DataFrame(grouped).to_csv(folder / "group_metrics.csv", index=False)
    rates = []
    for threshold in [0.8, 0.9, 0.95]:
        keep = p >= threshold
        rates.append({"minimum_probability": threshold, "qualifying_rows": int(keep.sum()),
                      "coverage": float(np.average(keep, weights=weights(data))),
                      "observed_catch_rate": float(np.average(data.catch_label[keep],
                                                   weights=weights(data)[keep])) if keep.any() else None})
    save_json(folder / "probability_requirement_diagnostics.json", rates)
    return stats


def temporal_parts(data, fit_end, calibration_end, evaluation_end):
    a, b, c = map(pd.Timestamp, [fit_end, calibration_end, evaluation_end])
    if not pd.Timestamp("2025-01-01") < a < b < c <= pd.Timestamp("2026-01-01"):
        raise ValueError("Invalid development boundaries.")
    fit = data.loc[data.flight_date < a].reset_index(drop=True)
    cal = data.loc[(data.flight_date >= a) & (data.flight_date < b)].reset_index(drop=True)
    val = data.loc[(data.flight_date >= b) & (data.flight_date < c)].reset_index(drop=True)
    if any(d.empty for d in [fit, cal, val]):
        raise ValueError("Empty chronological partition.")
    return fit, cal, val


def evaluate(data, model, folder):
    p = model.predict(data)
    report = diagnostics(data, p, folder)
    lo, hi = model.cfg["late_buffer_range"]
    keep = data.allowable_delay_minutes.between(lo, hi).to_numpy()
    report["near_deadline"] = metrics(data.loc[keep], p[keep])
    # Verify the complete model (including calibration) on a bounded subset
    # without selecting rows by their outcomes.
    probe = data.drop_duplicates("flight_id").head(256).copy()
    increments = [-30, 0, 30]
    curves = []
    lower, upper = model.cfg["threshold_grid_minutes"][0], model.cfg["threshold_grid_minutes"][-1]
    for change in increments:
        q = probe.copy()
        q["allowable_delay_minutes"] = (q.allowable_delay_minutes + change).clip(lower, upper)
        curves.append(model.predict(q))
    violations = int((np.diff(np.column_stack(curves), axis=1) < -1e-10).any(axis=1).sum())
    report["monotonicity_probe"] = {"flights": len(probe), "violations": violations}
    if model.cfg["monotone_probabilities"] and violations:
        raise ValueError("Final probability pipeline violates monotonicity.")
    save_json(folder / "metrics.json", report)
    return report["overall"]


def develop(cfg):
    out = source_path(cfg, cfg["output_dir"])
    if out.exists():
        raise FileExistsError("Results already exist. Use a fresh output_dir; no overwriting experiments.")
    out.mkdir(parents=True)
    data, audit = load_data(cfg, 2025)
    save_json(out / "config_snapshot.json", cfg)
    save_json(out / "input_checksums.json", fingerprint_inputs(cfg))
    save_json(out / "eligibility_audit_2025.json", audit)
    save_json(out / "environment.json", {"python": platform.python_version(),
              "sklearn": sklearn.__version__, "pandas": pd.__version__, "numpy": np.__version__})
    candidates = {}
    cv_records = []
    for name in cfg["models"]:
        for k, params in enumerate(cfg["hyperparameters"][name]):
            candidate = f"{name}_{k}"
            for fold in cfg["folds"]:
                LOG.info("CV %s %s", candidate, fold["name"])
                fit, cal, val = temporal_parts(data, fold["fit_end"],
                                               fold["calibration_end"], fold["evaluation_end"])
                base = CatchModel(name, params, cfg).fit(fit)
                for method in cfg["calibration_methods"]:
                    model = base.calibrate(cal, method)
                    score = evaluate(val, model, out / "cv" / candidate / fold["name"] / method)
                    cv_records.append({"candidate": candidate, "model": name, "method": method,
                                       "fold": fold["name"], **score})
            candidates[candidate] = {"name": name, "parameters": params}
    cv = pd.DataFrame(cv_records)
    cv.to_csv(out / "cv_scores.csv", index=False)
    summary = []
    for (candidate, method), g in cv.groupby(["candidate", "method"]):
        summary.append({"candidate": candidate, "method": method,
                        "brier": float(np.average(g.brier, weights=g.flights)),
                        "log_loss": float(np.average(g.log_loss, weights=g.flights))})
    summary = pd.DataFrame(summary)
    summary.to_csv(out / "cv_summary.csv", index=False)
    finalist_scores = []
    fit, cal, val = temporal_parts(data, "2025-09-01", "2025-10-01", "2026-01-01")
    for name in cfg["models"]:
        eligible = summary.loc[summary.candidate.map(lambda c: candidates[c]["name"] == name)]
        choice = eligible.sort_values(["brier", "log_loss"]).iloc[0]
        spec = candidates[choice.candidate]
        model = CatchModel(name, spec["parameters"], cfg).fit(fit).calibrate(cal, choice.method)
        folder = out / "validation" / name
        score = evaluate(val, model, folder)
        joblib.dump(model, folder / "model.joblib")
        finalist_scores.append({"model": name, "calibration": choice.method, **score})
    for name in ["baseline_constant", "baseline_empirical"]:
        model = CatchModel(name, {}, cfg).fit(fit).calibrate(cal, "none")
        folder = out / "validation" / name
        score = evaluate(val, model, folder)
        joblib.dump(model, folder / "model.joblib")
        finalist_scores.append({"model": name, "calibration": "none", **score})
    scores = pd.DataFrame(finalist_scores).sort_values(["brier", "log_loss"])
    scores.to_csv(out / "validation_comparison.csv", index=False)
    # Selection is transparent and includes baselines; never force a complex winner.
    save_json(out / "selection.json", {"selected_model": scores.iloc[0].model,
              "selection_rule": "2025 Oct-Dec Brier score, then log loss; includes baselines",
              "final_test_run": False})
    LOG.info("Development finished. Review validation and policy diagnostics before final test.")


def final_test(cfg, allowed):
    if not allowed:
        raise PermissionError("Final test requires --allow-final-test after freezing design.")
    out = source_path(cfg, cfg["output_dir"])
    frozen = json.loads((out / "config_snapshot.json").read_text())
    if cfg != frozen or fingerprint_inputs(cfg) != json.loads((out / "input_checksums.json").read_text()):
        raise ValueError("Configuration or input files changed since development; do not reuse this test.")
    target = out / "final_test_2026"
    target.mkdir(exist_ok=False)  # A second test run cannot silently overwrite the first.
    data, audit = load_data(cfg, 2026)
    save_json(target / "eligibility_audit.json", audit)
    scores = []
    # Evaluate all frozen candidates, without reselecting on 2026 results.
    for folder in sorted((out / "validation").iterdir()):
        if not (folder / "model.joblib").exists():
            continue
        model = joblib.load(folder / "model.joblib")
        scores.append({"model": folder.name, **evaluate(data, model, target / folder.name)})
    pd.DataFrame(scores).to_csv(target / "comparison.csv", index=False)
    selection = json.loads((out / "selection.json").read_text())
    selection["final_test_run"] = True
    save_json(out / "selection.json", selection)


def predict_file(cfg, model_path, input_path, output_path):
    if Path(output_path).exists():
        raise FileExistsError(output_path)
    d = pd.read_csv(input_path, dtype={"CRS_DEP_TIME": "string", "CRS_ARR_TIME": "string"})
    if FORBIDDEN.intersection(d.columns):
        raise ValueError("Prediction input must contain booking features only.")
    d["flight_date"] = pd.to_datetime(d.FL_DATE, errors="raise").dt.normalize()
    model = joblib.load(model_path)  # Only load artifacts you created/trust.
    d["predicted_catch_probability"] = model.predict(d)
    d["predicted_miss_probability"] = 1 - d.predicted_catch_probability
    d.to_csv(output_path, index=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["develop", "final-test", "predict"])
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("config.json"))
    parser.add_argument("--allow-final-test", action="store_true")
    parser.add_argument("--model", type=Path)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = read_config(args.config)
    if args.stage == "develop":
        develop(cfg)
    elif args.stage == "final-test":
        final_test(cfg, args.allow_final_test)
    else:
        if any(x is None for x in [args.model, args.input, args.output]):
            parser.error("predict requires --model, --input, --output")
        predict_file(cfg, args.model, args.input, args.output)


if __name__ == "__main__":
    main()
