# Modeling files for the team

## Start here

1. Read [MODELING_COMPLETION_REPORT.md](MODELING_COMPLETION_REPORT.md) for the frozen 2026 test and limitations.
2. Read [handoff/README.md](handoff/README.md) to connect the model to the dashboard.
3. Read [handoff/RELIABILITY_NOTES.md](handoff/RELIABILITY_NOTES.md) before describing probabilities as traveler risk thresholds.
4. Read [MODELING_DESIGN.md](MODELING_DESIGN.md) for the design and [MODELING_RESULTS.md](MODELING_RESULTS.md) for the earlier 2025 development record.

The model's aggregate performance improves on an empirical-delay baseline, but local probability overconfidence remains. It is not a certified 90%/95% success guarantee. Predictions are conditional on verified regular arrival and available scheduled transit.

## Dashboard use

The complete portable package is in `modeling/handoff/`. It contains fitted weights, required classes, inference wrapper, dependency versions, inputs/outputs, acceptance checks and scope metadata. It predicts without source data or the SQLite database. Keep its files together.

Only four station endpoints and specified airport/transfer assumptions were validated. The API rejects unvalidated combinations. Route lookup, deadline construction, service-availability checks and price decisions belong to other project components.

## Reproducing the original development

Use Python 3.12 and install `modeling/requirements-modeling.txt` in your own environment. The processed input files already in this repository are sufficient; no raw GTFS or original baggage workbook is needed for scenario export.

From the repository root:

```bash
python prepare_data.py data/processed sfo_prepared.sqlite
python export_scenario.py sfo_prepared.sqlite berkeley_example --destination BA:downtownberkeley --transfer-minutes 3 --gate-to-platform-minutes 30
```

Make a copy of `modeling/config.json` in the same directory and choose a fresh `output_dir`, for example `modeling/reproduced_results`, then run:

```bash
python modeling/run_modeling.py develop --config modeling/reproduction_config.json
```

The committed `results/` directory contains provenance and review evidence, so the training program intentionally refuses to overwrite it. The supplemental scripts describe the completed historical experiment and use the original result paths; adapt paths explicitly if performing a new reproduction in a fresh results directory.

**Do not rerun final testing to tune a model.** The 2026 holdout has already been consumed. A new modeling version needs an honestly documented evaluation protocol. The authoritative current status is `modeling/completion/final_test_2026/test_completed.json`, not the old workflow flag in `results/selection.json`.

## What is retained

- Source code, tests, configuration, requirements, English design and reports.
- Validation/final-test summary CSVs, calibration tables, bootstrap intervals, audit/provenance JSON and small logs.
- Classroom finalist model artifacts and the frozen portable model. Identical Git blobs are deduplicated by Git.
- Berkeley winner/reference prediction exports for key report regeneration and paired uncertainty checks. Remaining per-fold/per-scenario predictions can be regenerated and are not committed.

## What is excluded

Local `.venv`, Python caches, smoke-run data/results, large raw-grid caches, most repeated prediction exports, and the duplicate handoff ZIP. Raw project data are not uploaded again.

`UPLOAD_MANIFEST.json` lists the uploaded modeling files and their SHA-256 hashes. Historical frozen hashes identify the original local experiment, including its database and execution script; they are provenance, not an instruction to recreate identical filesystem paths on a teammate's computer.

## Validation performed

- Five synthetic unit checks and a complete small-data smoke run.
- Five classroom models, temporal CV, independent calibration comparisons and frozen 2026 evaluation.
- Representative destination/airport-time and monotonicity checks.
- Three portable interface checks and a clean-folder prediction without the database.
- No GitHub Actions workflow is added by this upload; local test evidence should not be described as automated remote CI.
