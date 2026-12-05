# Supplemental Modeling Validation, 2026 Final Test, and Handoff

## 1. Completed scope and main findings

- Completed in order: local 2025 calibration, grid refinement, representative destination/airport-time checks, model freeze, and final 2026 testing.
- Frozen configuration: **random_forest_coarse**. Base fitting remains January-August 2025; all configuration/calibration choices use 2025 only. No model replacement, retraining or probability correction used 2026 outcomes.
- Berkeley, 30-minute allowance: validation Brier **0.020344**; final-test Brier **0.024002**. Prevalence differs, so score changes are not entirely attributable to drift.
- Coverage: four endpoints, 30/50-minute airport allowances and Berkeley 3/5/10-minute transfer buffers, not all 36 stations or the entire Bay Area.
- **Aggregate usefulness does not establish reliable probabilities everywhere.** In 2026 Berkeley near-deadline flights predicted at 85%-90%, mean prediction was 87.61%, observed catch 79.20%. Do not promise a strict success guarantee.
- Probabilities are conditional on verified regular arrival, available scheduled transit and assumed airport duration. Cancellations/diversions, actual rail disruptions and observed passenger pickup are outside scope.

## 2. Local calibration for consequential 2025 flights

Restrict allowable delay to -30 through 120 minutes, then inspect probability bands, rather than letting easy daytime flights dominate reliability conclusions.

| probability_low | probability_high | rows | mean_predicted | observed_catch | calibration_gap | gap_lower | gap_upper |
|---|---|---|---|---|---|---|---|
| 0.80000 | 0.85000 | 275 | 0.83250 | 0.79636 | -0.03614 | -0.09416 | 0.02447 |
| 0.85000 | 0.90000 | 509 | 0.87628 | 0.85855 | -0.01774 | -0.06455 | 0.02204 |
| 0.90000 | 0.95000 | 1861 | 0.92849 | 0.91994 | -0.00856 | -0.03235 | 0.01676 |
| 0.95000 | 0.99000 | 544 | 0.96057 | 0.96507 | 0.00450 | -0.01272 | 0.02074 |
| 0.99000 | 1.00000 | 0 | N/A | N/A | N/A | N/A | N/A |

`calibration_gap = observed catch rate - mean predicted probability`. Negative means optimistic; positive means conservative. Intervals use 500 date-cluster bootstrap repetitions; full CSVs include date counts. High catch rates among all predictions above 90% do not establish accuracy exactly at 90%. Multiple bins are exploratory, without multiplicity correction; these are not candidate-flight policy guarantees.

## 3. Allowance grids and raw probabilities

| model | grid_points | brier | log_loss | near_brier | near_log_loss |
|---|---|---|---|---|---|
| random_forest_coarse | 15 | 0.020344 | 0.076726 | 0.111836 | 0.369774 |
| random_forest_fine | 55 | 0.020388 | 0.076799 | 0.112173 | 0.370674 |
| random_forest_raw_diagnostic_only | 0 | 0.020371 | 0.077161 | 0.112017 | 0.370244 |
| boosting_coarse | 15 | 0.020358 | 0.079624 | 0.111660 | 0.371592 |
| boosting_fine | 55 | 0.020393 | 0.079676 | 0.111945 | 0.372214 |
| boosting_raw_diagnostic_only | 0 | 0.020373 | 0.079568 | 0.111820 | 0.372023 |
| baseline_empirical | 0 | 0.020888 | 0.079639 | 0.115913 | 0.389952 |

Coarse grid: 15 points. Fine grid: 55, adding 5-minute resolution from -60 through 180 minutes. This changes approximation, not fitted model weights. Unconstrained raw probabilities are diagnostic only, not deployment candidates.

Select using 2025 Berkeley validation Brier, then Log loss; the empirical baseline is eligible. Refinement did not improve validation, so retain the original grid. Reusing development validation for these choices does not create independent test evidence.

## 4. Other destinations and baggage assumptions in 2025

| destination | transfer | airport_minutes | rows | brier | log_loss | observed_catch | near_rows | near_brier |
|---|---|---|---|---|---|---|---|---|
| BA:downtownberkeley | 3 | 30 | 36299 | 0.02034 | 0.07673 | 0.93691 | 5068 | 0.11184 |
| BA:downtownberkeley | 3 | 50 | 36299 | 0.02289 | 0.08449 | 0.92162 | 5239 | 0.12614 |
| BA:embarcadero | 3 | 30 | 36299 | 0.02034 | 0.07673 | 0.93691 | 5068 | 0.11184 |
| BA:embarcadero | 3 | 50 | 36299 | 0.02289 | 0.08449 | 0.92162 | 5239 | 0.12614 |
| BA:12thstreetoaklandcitycenter | 3 | 30 | 36299 | 0.02034 | 0.07673 | 0.93691 | 5068 | 0.11184 |
| BA:12thstreetoaklandcitycenter | 3 | 50 | 36299 | 0.02289 | 0.08449 | 0.92162 | 5239 | 0.12614 |
| CT:paloalto | 3 | 30 | 36299 | 0.02140 | 0.07860 | 0.94945 | 4305 | 0.13586 |
| CT:paloalto | 3 | 50 | 36299 | 0.02029 | 0.07641 | 0.93454 | 4838 | 0.11499 |
| BA:downtownberkeley | 5 | 30 | 36299 | 0.02071 | 0.07743 | 0.92914 | 5072 | 0.11517 |
| BA:downtownberkeley | 10 | 30 | 36299 | 0.02071 | 0.07743 | 0.92914 | 5072 | 0.11517 |

30/50 minutes are total airport-duration scenarios; the extra 20 is a baggage assumption, not a learned individual pickup time. Destinations change deadlines and delay allowances; station names are not modeled as causes of flight delay.

The three BART endpoints share selected SFO deadlines, labels and scores in these settings. They are not independent geographic generalization evidence. Palo Alto supplies a different Caltrain connection scenario. Different Berkeley buffers can also produce identical last departures.

### Baggage-time monotonicity

| destination | common_flights | violations |
|---|---|---|
| BA:downtownberkeley | 36299 | 0 |
| BA:embarcadero | 36299 | 0 |
| BA:12thstreetoaklandcitycenter | 36299 | 0 |
| CT:paloalto | 36299 | 0 |

For common flights, increasing airport time from 30 to 50 minutes must not increase catch probability. Passing this check confirms direction, not realistic baggage-duration distributions.

## 5. Freeze and final-test protocol

- Before final-test outcomes were used, record selection rule, scenarios, grid and model/database SHA-256 hashes.
- `completion/frozen/manifest.json` records the freeze; execution verifies model, database and runner hashes.
- The test directory is created once, without overwriting; start and completion markers record execution.
- Original classroom models retain their original configurations/grids and are compared separately. The deployment choice is not changed based on 2026 rankings.
- Current completion status is `completion/final_test_2026/test_completed.json`; the older flag in `results/selection.json` belongs to the original workflow.

## 6. Independent 2026 results

### Original classroom models and baselines, unchanged configurations

| model | rows | brier | log_loss | roc_auc | miss_pr_auc | near_brier |
|---|---|---|---|---|---|---|
| logistic | 98682 | 0.025826 | 0.100375 | 0.968393 | 0.848908 | 0.139490 |
| cart | 98682 | 0.024208 | 0.087930 | 0.973484 | 0.835750 | 0.130344 |
| random_forest | 98682 | 0.024002 | 0.086564 | 0.974675 | 0.851575 | 0.129019 |
| boosting | 98682 | 0.024043 | 0.089549 | 0.974577 | 0.853590 | 0.128787 |
| mlp | 98682 | 0.027145 | 0.098679 | 0.966340 | 0.822867 | 0.135383 |
| baseline_constant | 98682 | 0.067185 | 0.259952 | 0.500000 | 0.072414 | 0.267321 |
| baseline_empirical | 98682 | 0.025603 | 0.093523 | 0.974576 | 0.848382 | 0.139645 |

This reports frozen candidates on future data; it does not select a new winner after testing.

### Frozen model across representative scenarios

| destination | transfer | airport_minutes | rows | brier | log_loss | observed_catch | near_rows | near_brier |
|---|---|---|---|---|---|---|---|---|
| BA:downtownberkeley | 3 | 30 | 98682 | 0.02400 | 0.08656 | 0.92759 | 14630 | 0.12902 |
| BA:downtownberkeley | 3 | 50 | 98682 | 0.02922 | 0.10170 | 0.91053 | 15082 | 0.16039 |
| BA:embarcadero | 3 | 30 | 98682 | 0.02400 | 0.08656 | 0.92759 | 14630 | 0.12902 |
| BA:embarcadero | 3 | 50 | 98682 | 0.02922 | 0.10170 | 0.91053 | 15082 | 0.16039 |
| BA:12thstreetoaklandcitycenter | 3 | 30 | 98682 | 0.02400 | 0.08656 | 0.92759 | 14630 | 0.12902 |
| BA:12thstreetoaklandcitycenter | 3 | 50 | 98682 | 0.02922 | 0.10170 | 0.91053 | 15082 | 0.16039 |
| CT:paloalto | 3 | 30 | 98682 | 0.02244 | 0.08141 | 0.94173 | 12033 | 0.14007 |
| CT:paloalto | 3 | 50 | 98682 | 0.02443 | 0.08782 | 0.92559 | 14153 | 0.13489 |
| BA:downtownberkeley | 5 | 30 | 98682 | 0.02593 | 0.09202 | 0.92028 | 14482 | 0.14314 |
| BA:downtownberkeley | 10 | 30 | 98682 | 0.02597 | 0.09212 | 0.92021 | 14483 | 0.14336 |

### Empirical-baseline comparison

| destination | airport_minutes | selected_brier | empirical_brier | relative_improvement_percent |
|---|---|---|---|---|
| BA:downtownberkeley | 30 | 0.024002 | 0.025603 | 6.253878 |
| BA:downtownberkeley | 50 | 0.029223 | 0.030633 | 4.600454 |
| BA:embarcadero | 30 | 0.024002 | 0.025603 | 6.253878 |
| BA:embarcadero | 50 | 0.029223 | 0.030633 | 4.600454 |
| BA:12thstreetoaklandcitycenter | 30 | 0.024002 | 0.025603 | 6.253878 |
| BA:12thstreetoaklandcitycenter | 50 | 0.029223 | 0.030633 | 4.600454 |
| CT:paloalto | 30 | 0.022445 | 0.023942 | 6.251883 |
| CT:paloalto | 50 | 0.024427 | 0.026063 | 6.277943 |

Positive improvement means lower frozen-model error. Scenarios repeat flights; do not sum their row counts as independent observations.

Berkeley 30-minute paired bootstrap: 500 repetitions over 243 date clusters. Random Forest minus empirical-baseline Brier 95% interval: **[-0.002086, -0.001137]**. This concerns fixed-model evaluation over observed dates, not retraining uncertainty.

### Monthly stability

| model | month | rows | brier | log_loss | observed_catch |
|---|---|---|---|---|---|
| random_forest_coarse | 2026-01 | 10817 | 0.025848 | 0.096061 | 0.948507 |
| random_forest_coarse | 2026-02 | 10163 | 0.021532 | 0.081827 | 0.947161 |
| random_forest_coarse | 2026-03 | 12028 | 0.019920 | 0.074231 | 0.937230 |
| random_forest_coarse | 2026-04 | 12294 | 0.020810 | 0.075229 | 0.923947 |
| random_forest_coarse | 2026-05 | 12993 | 0.022839 | 0.080546 | 0.924806 |
| random_forest_coarse | 2026-06 | 13287 | 0.032030 | 0.110421 | 0.906977 |
| random_forest_coarse | 2026-07 | 13655 | 0.029704 | 0.103825 | 0.908092 |
| random_forest_coarse | 2026-08 | 13445 | 0.018351 | 0.068614 | 0.933507 |
| baseline_empirical | 2026-01 | 10817 | 0.025508 | 0.098020 | 0.948507 |
| baseline_empirical | 2026-02 | 10163 | 0.020277 | 0.081041 | 0.947161 |
| baseline_empirical | 2026-03 | 12028 | 0.018411 | 0.068686 | 0.937230 |
| baseline_empirical | 2026-04 | 12294 | 0.022454 | 0.080425 | 0.923947 |
| baseline_empirical | 2026-05 | 12993 | 0.025172 | 0.089110 | 0.924806 |
| baseline_empirical | 2026-06 | 13287 | 0.036118 | 0.126906 | 0.906977 |
| baseline_empirical | 2026-07 | 13655 | 0.034371 | 0.121803 | 0.908092 |
| baseline_empirical | 2026-08 | 13445 | 0.020136 | 0.076089 | 0.933507 |

Overall improvement does not mean improvement every month. Report early-year and summer differences, not only favorable months. Composition, allowance and actual miss prevalence also affect error.

### 2026 Berkeley near-deadline probability bands

| probability_low | probability_high | rows | mean_predicted | observed_catch | calibration_gap | gap_lower | gap_upper |
|---|---|---|---|---|---|---|---|
| 0.80000 | 0.85000 | 830 | 0.83266 | 0.79518 | -0.03748 | -0.06889 | -0.00466 |
| 0.85000 | 0.90000 | 2101 | 0.87608 | 0.79200 | -0.08408 | -0.10959 | -0.06338 |
| 0.90000 | 0.95000 | 4589 | 0.92910 | 0.91371 | -0.01539 | -0.03332 | 0.00059 |
| 0.95000 | 0.99000 | 1484 | 0.95995 | 0.94272 | -0.01723 | -0.03558 | -0.00149 |
| 0.99000 | 1.00000 | 0 | N/A | N/A | N/A | N/A | N/A |

Test-period calibration gaps are limitations, not inputs to recalibration. Future corrections require a new development version and cannot treat this holdout as untouched again.

## 7. Local reliability warnings

Near-deadline groups with at least 100 rows whose date-cluster gap intervals exclude zero:

| period | destination | airport_minutes | transfer | probability_band | rows | gap | gap_lower | gap_upper |
|---|---|---|---|---|---|---|---|---|
| 2025 | BA:downtownberkeley | 50 | 3 | 0.80-0.85 | 313 | -0.06894 | -0.11924 | -0.01208 |
| 2025 | BA:downtownberkeley | 50 | 3 | 0.85-0.90 | 482 | -0.07205 | -0.12457 | -0.02379 |
| 2025 | BA:downtownberkeley | 50 | 3 | 0.90-0.95 | 2260 | -0.03307 | -0.06092 | -0.00281 |
| 2025 | BA:embarcadero | 50 | 3 | 0.80-0.85 | 313 | -0.06894 | -0.11924 | -0.01208 |
| 2025 | BA:embarcadero | 50 | 3 | 0.85-0.90 | 482 | -0.07205 | -0.12457 | -0.02379 |
| 2025 | BA:embarcadero | 50 | 3 | 0.90-0.95 | 2260 | -0.03307 | -0.06092 | -0.00281 |
| 2025 | BA:12thstreetoaklandcitycenter | 50 | 3 | 0.80-0.85 | 313 | -0.06894 | -0.11924 | -0.01208 |
| 2025 | BA:12thstreetoaklandcitycenter | 50 | 3 | 0.85-0.90 | 482 | -0.07205 | -0.12457 | -0.02379 |
| 2025 | BA:12thstreetoaklandcitycenter | 50 | 3 | 0.90-0.95 | 2260 | -0.03307 | -0.06092 | -0.00281 |
| 2025 | BA:downtownberkeley | 30 | 5 | 0.85-0.90 | 470 | -0.05750 | -0.10703 | -0.01178 |
| 2025 | BA:downtownberkeley | 30 | 10 | 0.85-0.90 | 470 | -0.05750 | -0.10703 | -0.01178 |
| 2026 | BA:downtownberkeley | 30 | 3 | 0.80-0.85 | 830 | -0.03748 | -0.06889 | -0.00466 |
| 2026 | BA:downtownberkeley | 30 | 3 | 0.85-0.90 | 2101 | -0.08408 | -0.10959 | -0.06338 |
| 2026 | BA:downtownberkeley | 30 | 3 | 0.95-0.99 | 1484 | -0.01723 | -0.03558 | -0.00149 |
| 2026 | BA:downtownberkeley | 50 | 3 | 0.80-0.85 | 1022 | -0.15630 | -0.19259 | -0.12244 |
| 2026 | BA:downtownberkeley | 50 | 3 | 0.85-0.90 | 1821 | -0.18822 | -0.21900 | -0.16176 |
| 2026 | BA:downtownberkeley | 50 | 3 | 0.90-0.95 | 5593 | -0.05542 | -0.07724 | -0.03736 |
| 2026 | BA:downtownberkeley | 50 | 3 | 0.95-0.99 | 2946 | -0.03345 | -0.05169 | -0.01630 |
| 2026 | BA:embarcadero | 30 | 3 | 0.80-0.85 | 830 | -0.03748 | -0.06889 | -0.00466 |
| 2026 | BA:embarcadero | 30 | 3 | 0.85-0.90 | 2101 | -0.08408 | -0.10959 | -0.06338 |
| 2026 | BA:embarcadero | 30 | 3 | 0.95-0.99 | 1484 | -0.01723 | -0.03558 | -0.00149 |
| 2026 | BA:embarcadero | 50 | 3 | 0.80-0.85 | 1022 | -0.15630 | -0.19259 | -0.12244 |
| 2026 | BA:embarcadero | 50 | 3 | 0.85-0.90 | 1821 | -0.18822 | -0.21900 | -0.16176 |
| 2026 | BA:embarcadero | 50 | 3 | 0.90-0.95 | 5593 | -0.05542 | -0.07724 | -0.03736 |
| 2026 | BA:embarcadero | 50 | 3 | 0.95-0.99 | 2946 | -0.03345 | -0.05169 | -0.01630 |
| 2026 | BA:12thstreetoaklandcitycenter | 30 | 3 | 0.80-0.85 | 830 | -0.03748 | -0.06889 | -0.00466 |
| 2026 | BA:12thstreetoaklandcitycenter | 30 | 3 | 0.85-0.90 | 2101 | -0.08408 | -0.10959 | -0.06338 |
| 2026 | BA:12thstreetoaklandcitycenter | 30 | 3 | 0.95-0.99 | 1484 | -0.01723 | -0.03558 | -0.00149 |
| 2026 | BA:12thstreetoaklandcitycenter | 50 | 3 | 0.80-0.85 | 1022 | -0.15630 | -0.19259 | -0.12244 |
| 2026 | BA:12thstreetoaklandcitycenter | 50 | 3 | 0.85-0.90 | 1821 | -0.18822 | -0.21900 | -0.16176 |
| 2026 | BA:12thstreetoaklandcitycenter | 50 | 3 | 0.90-0.95 | 5593 | -0.05542 | -0.07724 | -0.03736 |
| 2026 | BA:12thstreetoaklandcitycenter | 50 | 3 | 0.95-0.99 | 2946 | -0.03345 | -0.05169 | -0.01630 |
| 2026 | CT:paloalto | 30 | 3 | 0.85-0.90 | 2093 | -0.01797 | -0.03832 | -0.00076 |
| 2026 | CT:paloalto | 50 | 3 | 0.80-0.85 | 867 | -0.04129 | -0.07243 | -0.00802 |
| 2026 | CT:paloalto | 50 | 3 | 0.85-0.90 | 2069 | -0.09571 | -0.12080 | -0.07406 |
| 2026 | CT:paloalto | 50 | 3 | 0.90-0.95 | 4814 | -0.01871 | -0.03639 | -0.00355 |
| 2026 | CT:paloalto | 50 | 3 | 0.95-0.99 | 1679 | -0.02008 | -0.03790 | -0.00241 |
| 2026 | BA:downtownberkeley | 30 | 5 | 0.80-0.85 | 953 | -0.07674 | -0.10921 | -0.04267 |
| 2026 | BA:downtownberkeley | 30 | 5 | 0.85-0.90 | 1991 | -0.12028 | -0.14769 | -0.09520 |
| 2026 | BA:downtownberkeley | 30 | 5 | 0.90-0.95 | 5228 | -0.03249 | -0.05184 | -0.01520 |
| 2026 | BA:downtownberkeley | 30 | 5 | 0.95-0.99 | 2304 | -0.02084 | -0.03765 | -0.00599 |
| 2026 | BA:downtownberkeley | 30 | 10 | 0.80-0.85 | 954 | -0.07854 | -0.11138 | -0.04416 |
| 2026 | BA:downtownberkeley | 30 | 10 | 0.85-0.90 | 1991 | -0.12128 | -0.14913 | -0.09548 |
| 2026 | BA:downtownberkeley | 30 | 10 | 0.90-0.95 | 5230 | -0.03265 | -0.05180 | -0.01533 |
| 2026 | BA:downtownberkeley | 30 | 10 | 0.95-0.99 | 2317 | -0.02052 | -0.03751 | -0.00551 |

These are exploratory multiple comparisons; identical BART cases repeat evidence. Good aggregate Brier scores do not guarantee reliability for every station, cutoff or future date. Display conditional estimates, not guaranteed catches.

## 8. Portable model handoff

- `handoff/model.joblib`: frozen model, preprocessing, monotone interpolation and selected calibration.
- `handoff/predictor.py`: public interface for booking features, scenario metadata and verified allowance.
- `handoff/catch_model.py`: class definitions; prediction needs no database/source exports.
- `manifest.json`, `environment.json`, `requirements.txt`: versions, scope and reproducibility.
- `example_input.csv`, `example_output.csv`: runnable three-row example.
- `README.md`, `RELIABILITY_NOTES.md`: integration and reliability guidance.
- Three artifact-level interface tests passed; prediction also succeeded in a clean folder without database/source exports. See `acceptance_checks.json`.

The model does not look up routes, construct deadlines, accept realized arrival/delay fields or calculate prices. Verify service first; show unavailable service as unavailable instead of inventing a catch probability.

## 9. Remaining scope and version policy

This modeling version completed frozen testing and handoff. It does not cover every station, arbitrary airport time, actual rail disruption or cost policies. Additional development requires a new documented version; this version's 2026 holdout has been consumed.

The original [MODELING_RESULTS.md](MODELING_RESULTS.md) remains the 2025-stage record. This report covers supplemental analysis and final testing. Exclusions/route assumptions are retained in each stage's `scenario_audit.json`. OpenAI Codex assisted implementation and analysis; the team remains responsible for reviewing all claims.
