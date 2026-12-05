"""Generate the English 2025 development report using saved results only."""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"


def table(frame, digits=5):
    f = frame.copy()
    for c in f:
        f[c] = f[c].map(lambda v: "N/A" if pd.isna(v) else f"{v:.{digits}f}" if isinstance(v, float) else str(v))
    return "| " + " | ".join(f.columns) + " |\n|" + "|".join(["---"] * len(f.columns)) + "|\n" + "\n".join("| " + " | ".join(r) + " |" for r in f.to_numpy())


def main():
    c = pd.read_csv(RESULTS / "validation_comparison.csv")
    cv = pd.read_csv(RESULTS / "cv_summary.csv")
    cfg = json.loads((RESULTS / "config_snapshot.json").read_text())
    winner = json.loads((RESULTS / "selection.json").read_text())["selected_model"]
    audit = json.loads((RESULTS / "eligibility_audit_2025.json").read_text())
    env = json.loads((RESULTS / "environment.json").read_text())
    folder = RESULTS / "validation" / winner
    labels = pd.read_csv(folder / "predictions.csv.gz")
    best = c.loc[c.model.eq(winner)].iloc[0]
    empirical = c.loc[c.model.eq("baseline_empirical")].iloc[0]
    observed = labels.catch_label.mean()
    near_labels = labels.loc[labels.allowable_delay_minutes.between(-30, 120)]
    near = []
    for name in c.model:
        m = json.loads((RESULTS / "validation" / name / "metrics.json").read_text())
        near.append({"model": name, **m["near_deadline"]})
    near = pd.DataFrame(near)[["model", "rows", "brier", "log_loss", "roc_auc", "miss_pr_auc"]]
    rates = pd.DataFrame(json.loads((folder / "probability_requirement_diagnostics.json").read_text()))
    groups = pd.read_csv(folder / "group_metrics.csv")
    monthly = groups.loc[groups.group_type.eq("month"), ["group", "rows", "brier", "log_loss", "miss_pr_auc"]]
    origins = groups.loc[groups.group_type.eq("ORIGIN") & groups.rows.ge(500)].sort_values("brier", ascending=False)
    origins = origins[["group", "rows", "brier", "log_loss", "miss_pr_auc"]].head(8)
    cal = pd.read_csv(folder / "calibration_bins.csv")
    configs = []
    for name in cfg["models"]:
        s = cv.loc[cv.candidate.str.startswith(name + "_")].sort_values(["brier", "log_loss"]).iloc[0]
        k = int(s.candidate.rsplit("_", 1)[1])
        configs.append({"model": name, "calibration": s.method, "CV Brier": s.brier,
                        "CV Log loss": s.log_loss, "parameters": json.dumps(cfg["hyperparameters"][name][k])})
    interpretation = []
    for name in cfg["models"]:
        r = c.loc[c.model.eq(name)].iloc[0]
        improvement = 100*(empirical.brier-r.brier)/empirical.brier
        interpretation.append(f"- **{name}:** Brier {r.brier:.6f}; relative improvement over empirical baseline {improvement:.2f}% (negative means worse); calibration: {r.calibration}.")
    probe = json.loads((folder / "metrics.json").read_text())["monotonicity_probe"]
    warnings = [x for x in (ROOT / "development_run.log").read_text().splitlines()
                if "Warning" in x or "did not converge" in x]
    text = f'''# Team 15 Modeling Results and Analysis

> Historical 2025 development-stage record. Supplemental validation, final 2026 testing and handoff were subsequently completed; see [the completion report](MODELING_COMPLETION_REPORT.md) for current status. References to an unused 2026 holdout below describe the original development protocol.

## 1. Main findings

- The winner under October-December 2025 validation Brier score, then Log loss, is **{winner}**: Brier **{best.brier:.6f}**, Log loss **{best.log_loss:.6f}**.
- Relative Brier improvement over the empirical delay-distribution baseline is **{100*(empirical.brier-best.brier)/empirical.brier:.2f}%**. Positive improvement means lower error.
- The empirical baseline is more informative than a constant because it already uses historical delay and the allowable-delay threshold.
- This is a point-estimate ranking, not proof of a stable advantage. Findings concern Berkeley with a 30-minute airport allowance, not the entire Bay Area or actual savings.

## 2. Data and scenario

- Downtown Berkeley; 3-minute interchange buffer; 30-minute total gate-to-platform allowance.
- `catch_label = 1`: catch; `0`: miss. Actual delay constructs labels, never predictors.
- Eligibility requires verified regular arrival and available scheduled service. Cancellations, diversions and unresolved outcomes are excluded, not treated as safe flights.
- Eligible 2025 flights: {audit[0]['eligible']:,}; final development-validation rows: {len(labels):,}.
- Observed validation catch prevalence: **{observed:.2%}**; miss prevalence: **{1-observed:.2%}**.
- A majority-class classifier would already achieve **{max(observed,1-observed):.2%}** accuracy, so accuracy is not the main metric.
- All models use the same flights/scenario. No 2026 outcomes were used in development selection or calibration.

## 3. Training and validation

| Stage | Base fitting | Independent calibration | Parameter evaluation |
|---|---|---|---|
| Temporal CV 1 | Jan-Feb 2025 | March | April-May |
| Temporal CV 2 | Jan-Apr 2025 | May | June-July |
| Temporal CV 3 | Jan-Jun 2025 | July | August-September |
| Development validation | Jan-Aug 2025 | September | October-December |

- Compare Logistic Regression, CART, Random Forest, Gradient Boosting and a small MLP; two configurations each; no calibration versus independent sigmoid calibration.
- Select configurations by weighted CV Brier, then Log loss. Baselines are constant probability and empirical delay distribution.
- Features: carrier, origin, cyclical scheduled clocks, weekday/month, scheduled elapsed time and allowable delay.
- Fit encoding, imputation and scaling only on fitting data. MLP early stopping uses the final 14 days within its fitting period, separate from calibration.
- Predict on a fixed allowance grid, enforce nondecreasing probability, interpolate, then apply selected calibration. Grid approximation is part of the evaluated pipeline.
- Formal seed: 42. Winner seed checks are reported below.

### CV-selected configurations

{table(pd.DataFrame(configs))}

See [per-fold scores](results/cv_scores.csv). CV scores were used for selection and are not independent test results.

## 4. October-December 2025 comparison

{table(c)}

Lower Brier and Log loss are better; higher ROC-AUC and miss-positive PR-AUC are better. Ranking quality does not establish calibration or lower costs. This validation period participates in model selection.

### Classroom-model interpretation

{chr(10).join(interpretation)}

LR/CART provide interpretable references, ensembles test nonlinear interactions, and MLP tests a feedforward alternative. Differences also reflect representation, search budget, early stopping and interpolation; they do not establish a causal explanation. Unfavorable results are retained.

## 5. Near-deadline flights

Prespecified allowable delay: **-30 to 120 minutes**.

{table(near)}

This subset has {len(near_labels):,} flights ({len(near_labels)/len(labels):.2%} of validation rows), with miss rate {1-near_labels.catch_label.mean():.2%}, versus {1-observed:.2%} overall. Easy daytime flights can mask difficulty in consequential late-flight choices.

## 6. Probability reliability and monotonicity

### Winner calibration bins

{table(cal)}

Compare `mean_probability` with `observed_catch_rate`. Sample sizes and rare outcomes constrain interpretation.

### User probability requirements

{table(rates)}

These are qualifying-flight statistics, not selection of one flight per candidate set. High catch rates above a threshold may reflect many near-certain flights, not accurate probabilities exactly at the threshold. Actual policy evaluation needs comparable flights and prices.

The neighboring-threshold probe covered {probe['flights']} flights and found {probe['violations']} violations. Directional consistency is not proof of probability accuracy; configured curve/calibration constraints enforce order.

## 7. Monthly and airport differences

### Validation months

{table(monthly)}

### Highest Brier groups among origins with at least 500 flights

{table(origins)}

Differences also reflect flight times, allowance distributions and prevalence. They are not causal airport effects. Full groups are retained in each model's `group_metrics.csv`.

## 8. Uncertainty and stability

'''
    bootfile = RESULTS / "paired_bootstrap.json"
    if bootfile.exists():
        boot = json.loads(bootfile.read_text())
        rows = [{"model": Path(x["file"]).parent.name,
                 "Brier difference lower": x["brier_difference_95_interval"][0],
                 "Brier difference upper": x["brier_difference_95_interval"][1]} for x in boot["paired_vs_first"]]
        text += f"Paired date-cluster bootstrap: {boot['repetitions']} repetitions, {boot['date_clusters']} validation-date clusters, empirical baseline reference.\n\n" + table(pd.DataFrame(rows),6) + "\n\n"
        text += 'Differences are model Brier minus baseline Brier. Fully negative intervals support lower error over these dates; intervals containing zero do not reliably separate methods. Intervals concern fixed models, not retraining/selection uncertainty, and do not replace final testing.\n\n'
        for x in boot['paired_vs_first']:
            if Path(x['file']).parent.name == 'random_forest':
                lo,hi=x['brier_difference_95_interval']
                text += f'**Random Forest interval [{lo:.6f}, {hi:.6f}] includes zero: the 2025 point-estimate advantage does not establish stable superiority to the strong empirical baseline.**\n\n'
    pairfile=RESULTS/'rf_vs_boosting_bootstrap.json'
    if pairfile.exists():
        lo,hi=json.loads(pairfile.read_text())['paired_vs_first'][0]['brier_difference_95_interval']
        text += f'Boosting minus RF Brier interval: [{lo:.6f}, {hi:.6f}], including zero. Treat them as close candidates. These exploratory multiple comparisons have no multiplicity correction.\n\n'
    if (RESULTS/'seed_stability.csv').exists():
        text += '### Fixed winner across seeds\n\n'+table(pd.read_csv(RESULTS/'seed_stability.csv'))+'\n\nSeeds 42, 17 and 123 use unchanged parameters/calibration. The original seed-42 model remains official; the best-looking seed was not selected.\n\n'
    text += f'''## 9. Completed work and stage limitations

Completed at this stage: five synthetic checks including policy-cost/abstention checks; 6,000-row smoke run; five models, two configurations and three temporal folds; calibration comparisons; validation, saved artifacts, monotonicity checks, paired uncertainty and winner seed checks.

Not yet completed at that stage: comprehensive multiseed/L1/flight-number ablations, finer grids, other destinations and baggage times, candidate-flight cost policies, and final 2026 testing. Supplemental grid/scope checks and final testing were subsequently completed: see [the completion report](MODELING_COMPLETION_REPORT.md). Cost-policy analysis remains outside the modeling handoff.

The original experiment does not establish monetary savings, individual baggage durations or reliability for every destination. Complex models need not win for a useful project.

## 10. Reproducibility

- Python {env['python']}; scikit-learn {env['sklearn']}; pandas {env['pandas']}; NumPy {env['numpy']}.
- [Frozen configuration](results/config_snapshot.json), [input checksums](results/input_checksums.json), [eligibility audit](results/eligibility_audit_2025.json).
- [Validation comparison](results/validation_comparison.csv), [selection record](results/selection.json), [log](development_run.log).
- Artifacts: `results/validation/<model>/`. Load only trusted joblib files.
- Training-log warning records: {len(warnings)}. No warning is not proof of convergence or calibration quality.
- AI use: OpenAI Codex assisted implementation, execution and analysis. The team remains responsible for reviewing eligibility, code, metrics and claims.
'''
    (ROOT/'MODELING_RESULTS.md').write_text(text)
    print(ROOT/'MODELING_RESULTS.md')


if __name__ == '__main__': main()
