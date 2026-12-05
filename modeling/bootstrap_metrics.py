"""Date-cluster bootstrap on fixed saved predictions; does not retrain models."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


def bootstrap(prediction_files, output, repetitions=500, seed=42):
    if Path(output).exists():
        raise FileExistsError(output)
    tables = [pd.read_csv(p) for p in prediction_files]
    if repetitions < 1:
        raise ValueError("Repetitions must be positive.")
    key = ["flight_id", "scenario_id", "destination_id", "allowable_delay_minutes"]
    reference = tables[0].sort_values(key).reset_index(drop=True)
    dates = pd.to_datetime(reference.flight_date).dt.strftime("%Y-%m-%d")
    unique_dates = dates.unique()
    if len(unique_dates) < 2:
        raise ValueError("At least two dates are needed.")
    daily = []
    for table in tables:
        table = table.sort_values(key).reset_index(drop=True)
        if not table[key + ["catch_label", "flight_date"]].equals(reference[key + ["catch_label", "flight_date"]]):
            raise ValueError("Paired comparisons require identical evaluation rows and labels.")
        p = table.predicted_catch_probability.clip(1e-7, 1 - 1e-7).to_numpy()
        y, w = table.catch_label.to_numpy(), table.evaluation_weight.to_numpy()
        a = pd.DataFrame({"date": dates, "weight": w, "brier": w * (y - p) ** 2,
                          "log_loss": -w * (y * np.log(p) + (1 - y) * np.log1p(-p))})
        daily.append(a.groupby("date").sum().reindex(unique_dates))
    rng = np.random.default_rng(seed)
    estimates = [[] for _ in tables]
    for _ in range(repetitions):
        draw = rng.integers(0, len(unique_dates), size=len(unique_dates))
        for i, summary in enumerate(daily):
            sampled = summary.iloc[draw].sum()
            estimates[i].append([sampled.brier / sampled.weight, sampled.log_loss / sampled.weight])
    report = {"date_clusters": len(unique_dates), "repetitions": repetitions,
              "seed": seed, "scope": "fixed models, no retraining", "models": [], "paired_vs_first": []}
    for i, (path, samples) in enumerate(zip(prediction_files, estimates)):
        ci = np.quantile(samples, [0.025, 0.975], axis=0)
        report["models"].append({"file": str(path), "brier_95_interval": ci[:, 0].tolist(),
                                 "log_loss_95_interval": ci[:, 1].tolist()})
        if i:
            differences = np.asarray(samples) - np.asarray(estimates[0])
            ci = np.quantile(differences, [0.025, 0.975], axis=0)
            report["paired_vs_first"].append({"file": str(path), "direction": "this minus first",
                                              "brier_difference_95_interval": ci[:, 0].tolist(),
                                              "log_loss_difference_95_interval": ci[:, 1].tolist()})
    Path(output).write_text(json.dumps(report, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predictions", nargs="+", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--repetitions", type=int, default=500)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    bootstrap(args.predictions, args.output, args.repetitions, args.seed)


if __name__ == "__main__":
    main()
