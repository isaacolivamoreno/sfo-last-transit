# Team 15 Modeling Design

**Purpose:** Compare models that estimate useful catch probabilities for flight choice and a dashboard. This document records the experimental design, not evidence that every proposed extension was implemented. See [development results](modeling/MODELING_RESULTS.md) and [final completion report](modeling/MODELING_COMPLETION_REPORT.md) for executed experiments. The final 2026 holdout has now been consumed.

## 1. Prediction target

Estimate the probability of catching the selected scheduled transit journey given a flight, destination, transfer rules and assumed airport duration.

- `catch_label = 1`: catch; `catch_label = 0`: miss.
- `predicted_miss_probability = 1 - predicted_catch_probability`.
- Labels combine actual flight delay and scheduled transit feasibility; they are not observations of passengers boarding trains.
- Conclusions are conditional on verified regular flight completion and available transit service. Handle cancellations/diversions separately; do not label them ordinary transit misses.

| Variable | Definition |
|---|---|
| `gate_to_train_minutes` | Last usable SFO departure minus scheduled gate arrival |
| `gate_to_platform_minutes` | Assumed total time for deplaning, baggage if applicable, and reaching first boarding |
| `allowable_delay_minutes` | Gate-to-train minutes minus gate-to-platform minutes; may be negative |
| `ARR_DELAY` | Historical signed arrival delay; label construction only |
| `catch_label` | 1 if arrival delay is no greater than allowable delay, otherwise 0 |

The model estimates **P(arrival delay <= allowance | booking-time flight information)**. It does not require a separate mean-delay prediction followed by a deterministic catch decision.

## 2. Data and initial scope

### Inputs

- `berkeley_example/booking_features.csv.gz`: booking/schedule fields and scenario settings.
- `berkeley_example/historical_outcomes.csv.gz`: outcomes and labels.
- Join one-to-one on `flight_id`; train only on nonmissing labels.
- Export other scenarios using `export_scenario.py` and `sfo_prepared.sqlite`.

### Initial experiment

- Downtown Berkeley; 3-minute interchange buffer; illustrative 30-minute airport allowance.
- Eligible flights: 106,863 in January-September 2025, 36,299 in October-December 2025, and 98,682 in the final 2026 cohort.
- Complete one end-to-end experiment before changing destinations and allowances simultaneously.

### Extensions

- Initially proposed airport durations: 20, 30, 50 and 70 minutes. The completed handoff validates 30/50 minutes only; 30 versus 50 can illustrate an extra 20-minute baggage assumption.
- Transfer buffers: 3, 5 and 10 minutes, distinct from airport duration.
- Evaluate representative destinations before claiming geographic generalization. Restrict dashboard scope if only a subset has been checked.
- Avoid a full Cartesian expansion. Choose auditable combinations and deduplicate identical flight/threshold events.
- Assign equal total training weight per original flight; scenario-row weight is the reciprocal of that flight's number of retained scenarios.
- Expanded rows do not create independent flight observations.

## 3. Features and leakage prevention

| Feature group | Fields | Treatment |
|---|---|---|
| Airline | `OP_UNIQUE_CARRIER` | Categorical encoding |
| Origin | `ORIGIN` | Categorical encoding; infrequent groups learned on fitting data |
| Scheduled clocks | `CRS_DEP_TIME`, `CRS_ARR_TIME` | Preserve HHMM zeros; derive minutes and optionally cyclical features |
| Calendar | Origin departure weekday/month; weekend or SFO scheduled-arrival weekday if justified | Booking-time date derivation |
| Scheduled duration | `CRS_ELAPSED_TIME` | Numeric |
| Time buffer | `allowable_delay_minutes` | Core numeric predictor |

- BTS `FL_DATE` is origin departure date, not automatically SFO arrival date. Use the documented split convention.
- Use verified full date-times for midnight/service-night differences, not arithmetic on HHMM integers.
- The initial model uses the allowance rather than all three redundant fields: gate-to-train time, airport time and their difference.
- Baggage affects the allowance, not an unknown individual realized pickup duration.
- Destination, journey type and absolute cutoff initially remain scenario/audit metadata; assess whether flight features plus allowance suffice.
- Flight number and rolling route-delay statistics are optional ablations. Retain only stable validation improvements; historical statistics must use records already available at the prediction time.

### Excluded predictors

- Actual arrival, `ARR_DELAY`, actual departure delay or actual flight duration.
- `CANCELLED`, `DIVERTED`, `actual_timestamp_verified`, `outcome_status`, `catch_label`.
- Individual realized baggage timestamps/durations.
- Identifiers and split fields such as `flight_id`, `analysis_split`.
- Realized weather or delay-cause information unknown at booking.

### Preprocessing

- Impute numeric missingness with fitting-period medians; consider missing indicators when justified. Exclude unverified essential timing under the eligibility policy.
- Represent missing categorical values explicitly; unseen categories must not crash inference and should be flagged.
- One-hot encode categories. Standardize numeric features for LR, MLP and optional SVM; tree models do not require scaling.
- Learn all imputation, scaling, category dictionaries and infrequency thresholds inside each fitting fold.
- Do not default to SMOTE or class reweighting: probability estimation should preserve the evaluation prevalence.

## 4. Models and baselines

### Predictive baselines

| Baseline | Definition | Purpose |
|---|---|---|
| Constant probability | Fitting-period overall catch prevalence | Minimal reference |
| Empirical delay distribution | Proportion of fitting-period arrival delays below the requested allowance | Strong threshold-aware reference without airline/route features |

Use only past fitting data. Never include an evaluated flight's realized delay in its reference distribution.

### Five classroom models

The syllabus and lectures cover Logistic Regression, CART, Random Forest, Boosting, regularization and feedforward networks. Prioritize those methods; SVM remains optional. Search ranges below are design suggestions, not claims that every combination was run. Actual configurations are in `modeling/results/config_snapshot.json`.

| Model | Role | Suggested initial search |
|---|---|---|
| Regularized Logistic Regression | Interpretable linear log-odds reference | Primarily L2; C 0.01, 0.1, 1, 10; optional L1/nonlinear-allowance ablation |
| CART classifier | Explainable rules; leaf catch fractions provide probabilities | Depth 3, 5, 8; minimum leaf 50/200; temporal selection of pruning |
| Random Forest | Nonlinear airline/origin/time interactions and variance reduction | Around 300 trees; depth 8/16/unlimited; leaf 50/200; features sqrt/0.5 |
| Gradient Boosting classifier | Sequential correction using binary Log loss | Trees 100/300; rate 0.03/0.1; depth 1/3; leaf 50/200 |
| Small feedforward MLP | Classroom neural-network comparison for tabular data | Hidden layers (32) or (64,32); ReLU; rate around 0.001; L2 0.0001/0.001; batch 128/256 |

Screen a small prespecified set, then refine promising regions only within development data. Save unsuccessful configurations and runtime; do not expand searches after inspecting final tests.

### Training details

- **LR:** encode and scale. L1 and L2 are variants of the same model family, not separate substantive model types. Ordinary linear-regression outputs are not automatically valid probabilities.
- **CART:** can output probabilities, not just 0/1. Limit depth/leaf size, consider pruning and inspect calibration. New predictions do not require retraining.
- **RF:** use temporal CV as primary evaluation. OOB does not enforce past-to-future order, and other scenarios of the same flight may remain in a tree's fitting sample.
- **Boosting:** start with the classroom gradient-boosting framework rather than adding XGBoost immediately. Disclose histogram acceleration if used. Tune rate and tree count jointly. AdaBoost is an optional comparison, not required.
- **MLP:** use binary cross-entropy, scaled features and Adam or minibatch SGD. Keep the network small; implementations must support the same scenario weights.
- **Early stopping:** hold out a chronological tail inside the base fitting period, not the calibration or CV evaluation period. Do not use a default random internal split. Initial budget: about 100 epochs with patience 10; inspect convergence without looking ahead.
- **Seeds:** fix one seed for selection, then check prespecified additional seeds for stochastic finalists. Do not pick the luckiest seed.
- **Priority:** complete LR/CART/RF/boosting first, then MLP. Extra models must not crowd out probability validation and decision analysis.

### Optional SVM budget

- Exact RBF-SVM can be expensive. Start with approximately 5,000 original fitting flights; increase to 10,000-20,000 if feasible, preserving monthly/carrier/origin coverage.
- Sample without looking at errors or labels; keep all scenarios of each original flight together. Calibration/evaluation periods remain independent.
- Do not substitute SVC's default internal probability CV for chronological calibration.
- Report common-sample algorithm comparisons separately from full-data results, disclosing training-size differences.
- Disclose and validate any kernel approximation such as Nystrom rather than silently replacing exact RBF-SVM.
- SVM is not required for the classroom-focused implementation. CART/RF/boosting use distinct mechanisms, but tuning variants alone cannot satisfy model-diversity requirements; retain LR and preferably MLP.

## 5. Temporal cross-validation

### Why not random K-fold

The task predicts future flights from past data. Random shuffling can leak later periods or distribute a flight's repeated scenarios across folds. Use explicit monthly expanding windows rather than arbitrary row-count splits.

Partition original flights first, then generate scenarios. Keep complete dates and all scenarios of a flight together.

### Stage 1: Select parameters within January-September 2025

| Fold | Base fitting | Independent calibration | CV evaluation |
|---|---|---|---|
| 1 | Jan-Feb 2025 | March | April-May |
| 2 | Jan-Apr 2025 | May | June-July |
| 3 | Jan-Jun 2025 | July | August-September |

- Repeat each candidate over all folds; report per-fold and sample-weighted summary metrics.
- Refit preprocessing, model and calibration from scratch. Never carry a future-informed object back to an earlier fold.
- Inspect month differences, sparse origins and near-deadline performance, not only averages.
- If misses are scarce, preserve chronology; merge neighboring evaluation periods if necessary and disclose the change instead of switching to random stratification.
- Group scenarios by flight ID; assess shared daily delay effects with date-level uncertainty analysis.
- If future features require delayed publication, use information-availability gaps. Do not add an arbitrary gap mechanically for the current fixed booking features.

### Stage 2: October-December 2025 development validation

1. Fix each model's candidate configuration after temporal CV.
2. Fit January-August, reserving September for independent probability calibration.
3. Evaluate October-December probabilities, subgroups and relevant decision outcomes.
4. This period participates in selection, so call it development validation, not independent final testing.
5. Freeze model, features, scenarios, calibration, monotonic adjustment and intended policies before 2026.

### Stage 3: Final 2026 evaluation

- Keep the fitted model and its matched calibration object; evaluate January-August 2026 without refitting.
- An alternative Jan-Nov fit/December calibration protocol could be prespecified before testing, but its refitted version lacks a later independent 2025 validation period. The completed version retained the simpler fixed protocol.
- Do not choose airports, thresholds, models or calibration using 2026 outcomes.
- Report monthly behavior, unseen categories and drift. Any later correction is a new version, not a continuation using an untouched 2026 holdout.

## 6. Calibration and monotonicity

### Calibration

- Inspect uncalibrated reliability, then compare no calibration with sigmoid calibration.
- Consider isotonic probability calibration only with sufficient independent events; rare misses can produce unstable steps.
- Optional SVM scores need external probability calibration; LR is not assumed calibrated by default.
- Choose calibration in 2025. Calibration data must not fit the base model or serve as the independent evaluation for the same fold.

### Consistency across time allowances

For identical flight information, increasing allowable delay must not decrease catch probability; increasing airport duration must not increase it.

- Evaluate a prespecified allowance grid.
- If necessary, project each flight's curve to nondecreasing probabilities, then interpolate. This uses predictions, not that flight's outcome label.
- Evaluate the complete sequence: raw scores, monotone adjustment, monotone probability calibration and final outputs. Freeze and validate any different ordering.
- Restrict or flag unsupported/extrapolated thresholds; the grid alone does not establish training support.
- Monotonicity and calibration are distinct properties.

## 7. Metrics and imbalance

| Category | Metrics | Purpose |
|---|---|---|
| Primary probability error | Brier score, Log loss | Error and overconfidence |
| Calibration | Reliability bins, observed catch rates, sample sizes | Whether probabilities such as 90% are trustworthy |
| Ranking | ROC-AUC, miss-positive PR-AUC | Separation of high-risk flights |
| User thresholds | Observed catch rate and intervals among qualifying flights | Reliability relevant to decisions |
| Decision outcomes | Cost, miss/rideshare rate, recommendation coverage | Practical usefulness |

- Examine 2025 prevalence first. Daytime flights may nearly always catch; accuracy is not the primary metric.
- Prespecify a near-deadline range, such as -30 to 120 minutes, rather than choosing favorable subgroups after results.
- Report sample sizes by origin, carrier, month, airport duration and destination; avoid strong claims for sparse groups.
- Report scenarios separately. Any combined score needs prespecified weights; the number of simulated rows is not customer demand.
- Do not optimize accuracy at 0.5 as the dashboard rule. User requirements such as 90%/95% belong to the decision layer and are not guarantees merely because a model exceeds them.

## 8. Decision evaluation and role boundaries

The repository's primary policy selects the cheapest candidate meeting a user-specified minimum catch probability. Evaluate 80%, 90%, 95% scenarios before final testing; do not pick the best-looking cutoff on test costs. If none qualifies, show no qualifying option instead of silently relaxing the constraint.

Compare only flights with common origin, departure date, SFO arrival night, station endpoint and airport-time assumptions. Report recommendation coverage, observed catch, ticket cost and misses. Decision-policy evaluation needs candidate sets and prices and is separate from the modeling handoff.

Optional expected-cost policy:

**Expected total cost = ticket price + catch probability x transit fare + miss probability x fallback rideshare cost.**

- Compare cheapest, earliest and empirical-distribution policies.
- Use identical candidates, price assumptions and endpoints across methods. Missing historical quotes require explicit scenario prices, not claims of observed real savings.
- Use historical outcome labels for realized scenario costs, not only the model's own expected costs.
- Vary fare difference, backup price, airport time, transfer buffer and probability error; identify recommendation reversals.
- Keep unavailable service, source gaps, cancellations and diversions distinct; do not fabricate binary labels.

### Uncertainty

- Cluster-bootstrap fixed evaluation predictions by date, for example 500 repetitions, keeping each date's flights/scenarios together.
- Use identical date draws for paired comparisons. Repeated scenarios are not independent samples.
- Cluster model metrics by their evaluation dates. For candidate-policy costs, preserve entire decision sets and cluster by decision date.
- Disclose that bootstrap does not retrain models and omits training/selection uncertainty.

## 9. Model selection and stopping

1. Exclude leakage, invalid temporal splits, reversed probability order and clearly invalid probability estimates.
2. Select parameters using 2025 temporal CV, primarily Brier with Log loss, calibration and near-deadline checks.
3. Compare finalists on October-December 2025 reliability, practical usefulness and computational cost.
4. Prefer simplicity when complex improvements are unstable; do not assume RF or SVM must win.
5. Freeze before one final 2026 evaluation and report unfavorable outcomes honestly.

## 10. Ablations and deliverables

### Priority ablations

- Empirical threshold-only distribution versus added flight features.
- Base features versus flight number; historical route statistics only if safely time-aligned.
- Before/after calibration and monotonic adjustment.
- Fixed Berkeley allowance versus multiple airport durations, then representative destinations.
- Coarse versus fine allowance grid.

### Deliverables

- Eligibility/split tables, search records and per-fold metrics.
- Classroom-model and baseline comparisons on validation/test data.
- Calibration tables or plots, uncertainty, monthly stability and monotonicity checks.
- Complete preprocessing/model/curve/calibration pipeline and versioned field definitions.
- Dashboard input/output contract: booking information and allowance in; catch/miss probabilities out. Prices stay in the decision layer.
- Source identifiers, seeds, software versions, exclusion reasons and AI disclosure.
- Candidate-policy and sensitivity results belong to the decision workflow when prices and candidate sets are available.

## 11. Implementation order

| Stage | Work | Completion criterion |
|---|---|---|
| A | Berkeley scenario, 2025 eligibility checks, baselines | Auditable labels, splits, allowances and exclusions |
| B | Classroom models and temporal CV | Selected configurations; recorded metrics and cost of computation |
| C | Independent calibration, monotonicity and scenario checks | Evaluated complete pipeline on later 2025 data |
| D | Freeze model, scenarios and intended policy | No subsequent selection using 2026 |
| E | Final 2026 evaluation and handoff | Reproducible results and explicit limitations |

Complete the end-to-end chain before expanding scope. Numerous unvalidated destinations do not substitute for reliable evaluation. The executed version's scope and local overconfidence warnings are documented in the completion report.

## References

- [scikit-learn Cross-validation](https://scikit-learn.org/stable/modules/cross_validation.html)
- [scikit-learn Probability calibration](https://scikit-learn.org/stable/modules/calibration.html)
- [scikit-learn Support Vector Machines](https://scikit-learn.org/stable/modules/svm.html)

Month boundaries, parameter ranges and budgets are project design choices, not defaults required by these references. Proposed analyses are not claims of completed experiments.
