# Catch model implementation for review

**Current status:** supplemental validation, frozen 2026 final testing, and portable model handoff are complete. Read [MODELING_COMPLETION_REPORT.md](MODELING_COMPLETION_REPORT.md) and [handoff/README.md](handoff/README.md). The 2026 holdout is now consumed; do not rerun the older final-test command below or use its results to tune this version. The earlier status and commands below document the original development workflow.

**Status: 2025 development and validation completed after approval.** Five synthetic checks, a 6,000-row smoke run, five-model temporal CV, validation, paired date bootstrap and winner seed checks have run successfully. See [MODELING_RESULTS.md](MODELING_RESULTS.md) for results. The 2026 final test has NOT run and still requires separate confirmation. Commands below document reproducibility; use a fresh output directory for new development runs.

## Files

| File | Purpose |
|---|---|
| `run_modeling.py` | Entry point; keeps saved model classes importable |
| `catch_model.py` | Data checks, feature allowlist, models, temporal CV, calibration, evaluation, prediction |
| `config.json` | Berkeley example, three chronological folds, hyperparameter candidates, output location |
| `requirements-modeling.txt` | Modeling dependencies; scikit-learn >= 1.7 needed for neural-network sample weights |
| `decision_analysis.py` | Policy comparison using externally supplied candidate sets and prices |
| `bootstrap_metrics.py` | Paired date-cluster intervals using saved predictions |
| `test_modeling.py` | Unexecuted synthetic tests: features, dates, weights and empirical probabilities |

## Implemented experimental sequence

1. Load 2025 eligible rows only for development; validate one-to-one joins and label definitions. Each flight receives equal total weight across its distinct threshold scenarios.
2. Build booking-only features: carrier, origin, cyclical scheduled clocks, weekday/month, scheduled elapsed time, allowable delay. Actual outcomes are excluded from the feature transformer.
3. Run temporal folds: fit Jan-Feb / calibrate Mar / evaluate Apr-May; fit Jan-Apr / calibrate May / evaluate Jun-Jul; fit Jan-Jun / calibrate Jul / evaluate Aug-Sep.
4. Compare two configurations each for LR, CART, RF, gradient boosting, and small MLP. Compare uncalibrated vs sigmoid-calibrated probabilities. SVM is deliberately not required in this classroom-focused implementation.
5. Select each model's configuration using CV Brier score, with Log loss as tie-breaker.
6. Refit on Jan-Aug 2025, calibrate on September, evaluate on October-December. Compare two simple baselines as well. Save each fitted model and select the lowest validation Brier score; baselines may win.
7. Review calibration, subgroup/near-deadline performance, probability-threshold diagnostics, decision performance, and model complexity before approving the separately gated 2026 test.
8. Test all frozen models on 2026 without reselecting the winner. The model and September calibration are not refit before this test.

MLP uses a final 14-day slice inside each fitting window for early stopping. The preprocessor is fit before that slice, and the probability calibration/evaluation sets remain separate. Epoch count and patience are configurable. All models use a fixed seed by default; repeat whole development runs in fresh output directories with additional seeds if desired. Do not select the luckiest seed.

## Probability consistency

By default, the program predicts a curve over the configured allowance grid, projects it to a nondecreasing curve without labels, interpolates the requested allowance, and then applies monotone sigmoid calibration. Calibration and evaluation use this same full process. A negative calibration slope is rejected. Inputs beyond the configured grid fail rather than silently extrapolate.

This process may be computationally expensive for forests: each original row produces several grid predictions. Batch size controls peak memory, not total work. The grid is an initial computational choice, not proof of training support; examine its coverage and interpolation quality in 2025 validation before accepting dashboard slider predictions. The first approved execution should be a small development smoke experiment, followed by the full run once checks pass.

## Commands for a later approved run

Run from the parent `Model Training` folder using your chosen Python environment:

```bash
python -m pip install -r modeling/requirements-modeling.txt
python modeling/run_modeling.py develop --config modeling/config.json
```

The program refuses to overwrite an existing results directory. For retries or seed sensitivity, copy the configuration and use a new `output_dir`. Keep configuration copies in the `modeling` directory so project-relative paths resolve as intended.

After reviewing and freezing the design, a **separate approval** should precede:

```bash
python modeling/run_modeling.py final-test --config modeling/config.json --allow-final-test
```

It checks frozen configuration and input hashes, and refuses to overwrite an existing final-test directory. A failed partial run also requires inspection; do not delete the evidence and rerun casually. Reading/checksumming the shared CSV bytes is not model selection; the development loader filters to 2025 before using labels and does not summarize 2026 targets.

For dashboard-style inference after an approved training run:

```bash
python modeling/run_modeling.py predict --model modeling/results/validation/logistic/model.joblib --input berkeley_example/booking_features.csv.gz --output predicted_berkeley.csv.gz
```

Only load trusted joblib files. Use `run_modeling.py` for training so its saved classes resolve as `catch_model`, rather than saving a class under `__main__`. A dashboard must have the `modeling` folder on its import path.

## Expected outputs

- Frozen config, input checksums, environment versions, eligibility audit.
- `cv_scores.csv`, `cv_summary.csv`, and per-fold predictions/metrics.
- `validation_comparison.csv`, each model's `model.joblib`, and `selection.json`.
- Predictions include catch and miss probabilities, flight/scenario IDs, labels and evaluation weights.
- Probability calibration-bin tables, subgroup/month metrics, near-deadline metrics and monotonicity probes.
- Diagnostics at user probability thresholds 0.8, 0.9 and 0.95. These are qualifying-flight statistics, not the performance of choosing one flight per candidate set.
- A separate `final_test_2026` directory only after the explicit final-test stage.

## Decision and uncertainty analysis

`decision_analysis.py` requires a supplied candidate CSV with prices and comparable flight sets. Its module documentation lists the required schema. Use the same candidate file across models. It checks destination/airport-time/transfer consistency, but the caller must also verify common origin and arrival night; these are not inferred from arbitrary IDs. Historical labels determine realized scenario costs. It does not invent ticket quotes or promote simulated savings to real-world savings.

Policies: cheapest ticket, earliest scheduled arrival, lowest expected total cost, and cheapest ticket meeting the minimum catch probability. Report abstention coverage; cost among recommended options is conditional and cannot be compared as an unconditional population cost when some options receive no recommendation.

`bootstrap_metrics.py` accepts one or more saved prediction files and `--output`. It uses identical date draws for paired model comparisons and refuses nonmatching evaluation rows. Its intervals cover Brier score and Log loss of fixed models, not model-training uncertainty. Full candidate-policy cost intervals and price sensitivity should be assessed on candidate decisions, not by treating every flight as an independent purchase.

## Remaining validation before accepting results

- Syntax/import checks and dependency versions: not yet run.
- Small synthetic checks for midnight clock handling, forbidden features, temporal boundaries, grouped scenarios, probability order and constant/single-class bins.
- Confirm all configured chronological windows contain both labels.
- Check threshold-grid coverage, interpolation and compute time; review errors rather than silently disabling consistency rules.
- Check weighting if several exports overlap: training drops duplicate flight/threshold events, so scenario-level reports describe the retained unique-event sample, not population destination demand. Use separate exports for policy evaluation where needed.
- Inspect MLP convergence, multi-seed stability, sparse subgroup support and final model choice. The current automatic selector uses prediction scores; choosing on a broader decision criterion requires freezing an explicit revised rule before the 2026 test.
- No actual baggage durations enter booking features. Changing baggage assumptions requires a correctly relabeled export, not a change to probability values after prediction.
