"""Repeat a frozen validation winner with two prespecified seeds; no test data."""
import copy
import json
from pathlib import Path

import joblib
import pandas as pd

from catch_model import CatchModel, evaluate, load_data, temporal_parts


def main():
    root = Path(__file__).resolve().parent
    results = root / "results"
    selection = json.loads((results / "selection.json").read_text())
    name = selection["selected_model"]
    frozen = joblib.load(results / "validation" / name / "model.joblib")
    if name.startswith("baseline_") or name == "logistic":
        (results / "seed_stability_note.txt").write_text(
            "Winner is deterministic for this configuration; no stochastic seed repeats needed.\n")
        return
    data, _ = load_data(frozen.cfg, 2025)
    fit, cal, val = temporal_parts(data, "2025-09-01", "2025-10-01", "2026-01-01")
    out = results / "seed_stability"
    out.mkdir(exist_ok=False)
    comparison = pd.read_csv(results / "validation_comparison.csv")
    base = comparison.loc[comparison.model.eq(name)].iloc[0].to_dict()
    rows = [{"seed": 42, **base}]
    for seed in [17, 123]:
        cfg = copy.deepcopy(frozen.cfg)
        cfg["seed"] = seed
        model = CatchModel(name, frozen.parameters, cfg).fit(fit).calibrate(cal, frozen.calibration_method)
        score = evaluate(val, model, out / str(seed))
        rows.append({"seed": seed, "model": name, "calibration": frozen.calibration_method, **score})
    pd.DataFrame(rows).to_csv(results / "seed_stability.csv", index=False)


if __name__ == "__main__":
    main()
