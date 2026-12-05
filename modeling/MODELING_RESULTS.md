# Team 15 Modeling Results and Analysis

> Historical 2025 development-stage record. Supplemental validation, final 2026 testing and handoff were subsequently completed; see [the completion report](MODELING_COMPLETION_REPORT.md) for current status. References to an unused 2026 holdout below describe the original development protocol.

## 1. Main findings

- The winner under October-December 2025 validation Brier score, then Log loss, is **random_forest**: Brier **0.020344**, Log loss **0.076726**.
- Relative Brier improvement over the empirical delay-distribution baseline is **2.60%**. Positive improvement means lower error.
- The empirical baseline is more informative than a constant because it already uses historical delay and the allowable-delay threshold.
- This is a point-estimate ranking, not proof of a stable advantage. Findings concern Berkeley with a 30-minute airport allowance, not the entire Bay Area or actual savings.

## 2. Data and scenario

- Downtown Berkeley; 3-minute interchange buffer; 30-minute total gate-to-platform allowance.
- `catch_label = 1`: catch; `0`: miss. Actual delay constructs labels, never predictors.
- Eligibility requires verified regular arrival and available scheduled service. Cancellations, diversions and unresolved outcomes are excluded, not treated as safe flights.
- Eligible 2025 flights: 143,162; final development-validation rows: 36,299.
- Observed validation catch prevalence: **93.69%**; miss prevalence: **6.31%**.
- A majority-class classifier would already achieve **93.69%** accuracy, so accuracy is not the main metric.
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

| model | calibration | CV Brier | CV Log loss | parameters |
|---|---|---|---|---|
| logistic | sigmoid | 0.03642 | 0.13281 | {"C": 0.1} |
| cart | none | 0.02109 | 0.07942 | {"max_depth": 5, "min_samples_leaf": 50} |
| random_forest | none | 0.02096 | 0.07809 | {"n_estimators": 300, "max_depth": null, "min_samples_leaf": 200, "max_features": 0.5} |
| boosting | none | 0.02088 | 0.07943 | {"n_estimators": 100, "learning_rate": 0.03, "max_depth": 3, "min_samples_leaf": 50} |
| mlp | sigmoid | 0.03754 | 0.19298 | {"hidden_layer_sizes": [64, 32], "alpha": 0.001, "batch_size": 256} |

See [per-fold scores](results/cv_scores.csv). CV scores were used for selection and are not independent test results.

## 4. October-December 2025 comparison

| model | calibration | rows | flights | brier | log_loss | roc_auc | miss_pr_auc |
|---|---|---|---|---|---|---|---|
| random_forest | none | 36299 | 36299 | 0.02034 | 0.07673 | 0.97465 | 0.84866 |
| boosting | none | 36299 | 36299 | 0.02036 | 0.07962 | 0.97409 | 0.84744 |
| baseline_empirical | none | 36299 | 36299 | 0.02089 | 0.07964 | 0.97418 | 0.84593 |
| cart | none | 36299 | 36299 | 0.02095 | 0.07963 | 0.97236 | 0.82756 |
| logistic | sigmoid | 36299 | 36299 | 0.02206 | 0.09103 | 0.96458 | 0.84120 |
| mlp | sigmoid | 36299 | 36299 | 0.02618 | 0.11073 | 0.96671 | 0.82200 |
| baseline_constant | none | 36299 | 36299 | 0.05914 | 0.23562 | 0.50000 | 0.06309 |

Lower Brier and Log loss are better; higher ROC-AUC and miss-positive PR-AUC are better. Ranking quality does not establish calibration or lower costs. This validation period participates in model selection.

### Classroom-model interpretation

- **logistic:** Brier 0.022064; relative improvement over empirical baseline -5.63% (negative means worse); calibration: sigmoid.
- **cart:** Brier 0.020954; relative improvement over empirical baseline -0.32% (negative means worse); calibration: none.
- **random_forest:** Brier 0.020344; relative improvement over empirical baseline 2.60% (negative means worse); calibration: none.
- **boosting:** Brier 0.020358; relative improvement over empirical baseline 2.54% (negative means worse); calibration: none.
- **mlp:** Brier 0.026176; relative improvement over empirical baseline -25.32% (negative means worse); calibration: sigmoid.

LR/CART provide interpretable references, ensembles test nonlinear interactions, and MLP tests a feedforward alternative. Differences also reflect representation, search budget, early stopping and interpolation; they do not establish a causal explanation. Unfavorable results are retained.

## 5. Near-deadline flights

Prespecified allowable delay: **-30 to 120 minutes**.

| model | rows | brier | log_loss | roc_auc | miss_pr_auc |
|---|---|---|---|---|---|
| random_forest | 5068 | 0.11184 | 0.36977 | 0.85866 | 0.76719 |
| boosting | 5068 | 0.11166 | 0.37159 | 0.85408 | 0.76087 |
| baseline_empirical | 5068 | 0.11591 | 0.38995 | 0.85285 | 0.75192 |
| cart | 5068 | 0.11603 | 0.38923 | 0.83738 | 0.72811 |
| logistic | 5068 | 0.12035 | 0.41611 | 0.85184 | 0.74685 |
| mlp | 5068 | 0.14930 | 0.55692 | 0.83478 | 0.72788 |
| baseline_constant | 5068 | 0.22875 | 0.74839 | 0.50000 | 0.25967 |

This subset has 5,068 flights (13.96% of validation rows), with miss rate 25.97%, versus 6.31% overall. Easy daytime flights can mask difficulty in consequential late-flight choices.

## 6. Probability reliability and monotonicity

### Winner calibration bins

| bin | rows | mean_probability | observed_catch_rate |
|---|---|---|---|
| (0.002792, 0.9079] | 3631 | 0.44839 | 0.45607 |
| (0.9079, 0.9693] | 3630 | 0.94471 | 0.94242 |
| (0.9693, 0.985] | 3629 | 0.97869 | 0.98292 |
| (0.985, 0.9963] | 3632 | 0.99148 | 0.99284 |
| (0.9963, 0.9988] | 3631 | 0.99777 | 0.99807 |
| (0.9988, 0.9994] | 3629 | 0.99917 | 0.99917 |
| (0.9994, 0.9996] | 3633 | 0.99951 | 0.99835 |
| (0.9996, 0.9998] | 3626 | 0.99970 | 0.99945 |
| (0.9998, 0.9999] | 3629 | 0.99987 | 1.00000 |
| (0.9999, 1.0] | 3629 | 0.99997 | 1.00000 |

Compare `mean_probability` with `observed_catch_rate`. Sample sizes and rare outcomes constrain interpretation.

### User probability requirements

| minimum_probability | qualifying_rows | coverage | observed_catch_rate |
|---|---|---|---|
| 0.80000 | 33606 | 0.92581 | 0.98622 |
| 0.90000 | 32822 | 0.90421 | 0.98979 |
| 0.95000 | 30541 | 0.84137 | 0.99463 |

These are qualifying-flight statistics, not selection of one flight per candidate set. High catch rates above a threshold may reflect many near-certain flights, not accurate probabilities exactly at the threshold. Actual policy evaluation needs comparable flights and prices.

The neighboring-threshold probe covered 256 flights and found 0 violations. Directional consistency is not proof of probability accuracy; configured curve/calibration constraints enforce order.

## 7. Monthly and airport differences

### Validation months

| group | rows | brier | log_loss | miss_pr_auc |
|---|---|---|---|---|
| 2025-10 | 12699 | 0.01673 | 0.06481 | 0.86548 |
| 2025-11 | 11785 | 0.01994 | 0.07478 | 0.84414 |
| 2025-12 | 11815 | 0.02463 | 0.09147 | 0.84030 |

### Highest Brier groups among origins with at least 500 flights

| group | rows | brier | log_loss | miss_pr_auc |
|---|---|---|---|---|
| BOS | 1123 | 0.04377 | 0.14914 | 0.92711 |
| DFW | 1003 | 0.03246 | 0.10959 | 0.84750 |
| EWR | 1091 | 0.03226 | 0.12229 | 0.74191 |
| JFK | 1666 | 0.03111 | 0.10852 | 0.95055 |
| SLC | 831 | 0.03021 | 0.10912 | 0.84737 |
| DEN | 1348 | 0.02647 | 0.09146 | 0.88846 |
| SEA | 1684 | 0.02568 | 0.09102 | 0.75337 |
| ATL | 853 | 0.02547 | 0.08935 | 0.92296 |

Differences also reflect flight times, allowance distributions and prevalence. They are not causal airport effects. Full groups are retained in each model's `group_metrics.csv`.

## 8. Uncertainty and stability

Paired date-cluster bootstrap: 500 repetitions, 92 validation-date clusters, empirical baseline reference.

| model | Brier difference lower | Brier difference upper |
|---|---|---|
| logistic | 0.000877 | 0.001485 |
| cart | -0.000519 | 0.000671 |
| random_forest | -0.001213 | 0.000114 |
| boosting | -0.001036 | -0.000040 |
| mlp | 0.004404 | 0.006193 |

Differences are model Brier minus baseline Brier. Fully negative intervals support lower error over these dates; intervals containing zero do not reliably separate methods. Intervals concern fixed models, not retraining/selection uncertainty, and do not replace final testing.

**Random Forest interval [-0.001213, 0.000114] includes zero: the 2025 point-estimate advantage does not establish stable superiority to the strong empirical baseline.**

Boosting minus RF Brier interval: [-0.000147, 0.000193], including zero. Treat them as close candidates. These exploratory multiple comparisons have no multiplicity correction.

### Fixed winner across seeds

| seed | model | calibration | rows | flights | brier | log_loss | roc_auc | miss_pr_auc |
|---|---|---|---|---|---|---|---|---|
| 42 | random_forest | none | 36299 | 36299 | 0.02034 | 0.07673 | 0.97465 | 0.84866 |
| 17 | random_forest | none | 36299 | 36299 | 0.02034 | 0.07668 | 0.97480 | 0.84877 |
| 123 | random_forest | none | 36299 | 36299 | 0.02036 | 0.07669 | 0.97493 | 0.84838 |

Seeds 42, 17 and 123 use unchanged parameters/calibration. The original seed-42 model remains official; the best-looking seed was not selected.

## 9. Completed work and stage limitations

Completed at this stage: five synthetic checks including policy-cost/abstention checks; 6,000-row smoke run; five models, two configurations and three temporal folds; calibration comparisons; validation, saved artifacts, monotonicity checks, paired uncertainty and winner seed checks.

Not yet completed at that stage: comprehensive multiseed/L1/flight-number ablations, finer grids, other destinations and baggage times, candidate-flight cost policies, and final 2026 testing. Supplemental grid/scope checks and final testing were subsequently completed: see [the completion report](MODELING_COMPLETION_REPORT.md). Cost-policy analysis remains outside the modeling handoff.

The original experiment does not establish monetary savings, individual baggage durations or reliability for every destination. Complex models need not win for a useful project.

## 10. Reproducibility

- Python 3.12.16; scikit-learn 1.9.1; pandas 2.2.3; NumPy 2.3.5.
- [Frozen configuration](results/config_snapshot.json), [input checksums](results/input_checksums.json), [eligibility audit](results/eligibility_audit_2025.json).
- [Validation comparison](results/validation_comparison.csv), [selection record](results/selection.json), [log](development_run.log).
- Artifacts: `results/validation/<model>/`. Load only trusted joblib files.
- Training-log warning records: 0. No warning is not proof of convergence or calibration quality.
- AI use: OpenAI Codex assisted implementation, execution and analysis. The team remains responsible for reviewing eligibility, code, metrics and claims.
