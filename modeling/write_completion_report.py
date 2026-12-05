"""Generate the English supplemental-validation and final-test report; no training."""
import json
from pathlib import Path
import pandas as pd
from write_results_report import table

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'completion'


def main():
    v,t=OUT/'validation_2025',OUT/'final_test_2026'
    if not (t/'test_completed.json').exists():
        raise RuntimeError('Final test incomplete; report generation blocked.')
    manifest=json.loads((OUT/'frozen/manifest.json').read_text())
    chosen=manifest['selection']['selected']
    grid=pd.read_csv(v/'grid_comparison.csv')
    original=pd.read_csv(t/'original_models_comparison.csv')
    val,test=pd.read_csv(v/'scenario_metrics.csv'),pd.read_csv(t/'scenario_metrics.csv')
    columns=['destination','transfer','airport_minutes','rows','brier','log_loss','observed_catch','near_rows','near_brier']
    vg,tg=val.loc[val.model.eq(chosen),columns],test.loc[test.model.eq(chosen),columns]
    bands,testbands=pd.read_csv(v/'local_calibration.csv'),pd.read_csv(t/'local_calibration.csv')
    def berkeley(frame):
        return frame.loc[frame.destination.eq('BA:downtownberkeley')&frame.transfer.eq(3)&frame.airport_minutes.eq(30)]
    local=berkeley(bands).loc[lambda x:x.scope.eq('near_deadline')]
    testlocal=berkeley(testbands).loc[lambda x:x.scope.eq('near_deadline')]
    cols=['probability_low','probability_high','rows','mean_predicted','observed_catch','calibration_gap','gap_lower','gap_upper']
    checks=pd.DataFrame(json.loads((v/'baggage_monotonicity.json').read_text()))
    a,b=berkeley(vg).iloc[0],berkeley(tg).iloc[0]
    comparisons=[]
    for dest in tg.destination.unique():
        for airport in [30,50]:
            z=test.loc[test.destination.eq(dest)&test.transfer.eq(3)&test.airport_minutes.eq(airport)]
            selected=z.loc[z.model.eq(chosen)].iloc[0]
            baseline=z.loc[z.model.eq('baseline_empirical')].iloc[0]
            comparisons.append({'destination':dest,'airport_minutes':airport,'selected_brier':selected.brier,
                                'empirical_brier':baseline.brier,'relative_improvement_percent':100*(baseline.brier-selected.brier)/baseline.brier})
    monthly=pd.read_csv(t/'monthly_metrics.csv')
    paired=json.loads((t/'paired_bootstrap.json').read_text())
    ci=paired['paired_vs_first'][0]['brier_difference_95_interval']
    reliability=testlocal.loc[testlocal.probability_low.eq(0.85)].iloc[0]
    flags=[]
    for label,frame in [('2025',bands),('2026',testbands)]:
        flagged=frame.loc[frame.scope.eq('near_deadline')&frame.rows.ge(100)&((frame.gap_lower>0)|(frame.gap_upper<0))]
        for row in flagged.itertuples():
            flags.append({'period':label,'destination':row.destination,'airport_minutes':row.airport_minutes,
                          'transfer':row.transfer,'probability_band':f'{row.probability_low:.2f}-{row.probability_high:.2f}',
                          'rows':row.rows,'gap':row.calibration_gap,'gap_lower':row.gap_lower,'gap_upper':row.gap_upper})
    flagtext=table(pd.DataFrame(flags)) if flags else 'No group with at least 100 rows had a gap interval excluding zero; smaller samples still do not establish reliability.'
    text=f'''# Supplemental Modeling Validation, 2026 Final Test, and Handoff

## 1. Completed scope and main findings

- Completed in order: local 2025 calibration, grid refinement, representative destination/airport-time checks, model freeze, and final 2026 testing.
- Frozen configuration: **{chosen}**. Base fitting remains January-August 2025; all configuration/calibration choices use 2025 only. No model replacement, retraining or probability correction used 2026 outcomes.
- Berkeley, 30-minute allowance: validation Brier **{a.brier:.6f}**; final-test Brier **{b.brier:.6f}**. Prevalence differs, so score changes are not entirely attributable to drift.
- Coverage: four endpoints, 30/50-minute airport allowances and Berkeley 3/5/10-minute transfer buffers, not all 36 stations or the entire Bay Area.
- **Aggregate usefulness does not establish reliable probabilities everywhere.** In 2026 Berkeley near-deadline flights predicted at 85%-90%, mean prediction was {reliability.mean_predicted:.2%}, observed catch {reliability.observed_catch:.2%}. Do not promise a strict success guarantee.
- Probabilities are conditional on verified regular arrival, available scheduled transit and assumed airport duration. Cancellations/diversions, actual rail disruptions and observed passenger pickup are outside scope.

## 2. Local calibration for consequential 2025 flights

Restrict allowable delay to -30 through 120 minutes, then inspect probability bands, rather than letting easy daytime flights dominate reliability conclusions.

{table(local[cols],5)}

`calibration_gap = observed catch rate - mean predicted probability`. Negative means optimistic; positive means conservative. Intervals use 500 date-cluster bootstrap repetitions; full CSVs include date counts. High catch rates among all predictions above 90% do not establish accuracy exactly at 90%. Multiple bins are exploratory, without multiplicity correction; these are not candidate-flight policy guarantees.

## 3. Allowance grids and raw probabilities

{table(grid[['model','grid_points','brier','log_loss','near_brier','near_log_loss']],6)}

Coarse grid: 15 points. Fine grid: 55, adding 5-minute resolution from -60 through 180 minutes. This changes approximation, not fitted model weights. Unconstrained raw probabilities are diagnostic only, not deployment candidates.

Select using 2025 Berkeley validation Brier, then Log loss; the empirical baseline is eligible. Refinement did not improve validation, so retain the original grid. Reusing development validation for these choices does not create independent test evidence.

## 4. Other destinations and baggage assumptions in 2025

{table(vg,5)}

30/50 minutes are total airport-duration scenarios; the extra 20 is a baggage assumption, not a learned individual pickup time. Destinations change deadlines and delay allowances; station names are not modeled as causes of flight delay.

The three BART endpoints share selected SFO deadlines, labels and scores in these settings. They are not independent geographic generalization evidence. Palo Alto supplies a different Caltrain connection scenario. Different Berkeley buffers can also produce identical last departures.

### Baggage-time monotonicity

{table(checks)}

For common flights, increasing airport time from 30 to 50 minutes must not increase catch probability. Passing this check confirms direction, not realistic baggage-duration distributions.

## 5. Freeze and final-test protocol

- Before final-test outcomes were used, record selection rule, scenarios, grid and model/database SHA-256 hashes.
- `completion/frozen/manifest.json` records the freeze; execution verifies model, database and runner hashes.
- The test directory is created once, without overwriting; start and completion markers record execution.
- Original classroom models retain their original configurations/grids and are compared separately. The deployment choice is not changed based on 2026 rankings.
- Current completion status is `completion/final_test_2026/test_completed.json`; the older flag in `results/selection.json` belongs to the original workflow.

## 6. Independent 2026 results

### Original classroom models and baselines, unchanged configurations

{table(original[['model','rows','brier','log_loss','roc_auc','miss_pr_auc','near_brier']],6)}

This reports frozen candidates on future data; it does not select a new winner after testing.

### Frozen model across representative scenarios

{table(tg,5)}

### Empirical-baseline comparison

{table(pd.DataFrame(comparisons),6)}

Positive improvement means lower frozen-model error. Scenarios repeat flights; do not sum their row counts as independent observations.

Berkeley 30-minute paired bootstrap: 500 repetitions over {paired['date_clusters']} date clusters. Random Forest minus empirical-baseline Brier 95% interval: **[{ci[0]:.6f}, {ci[1]:.6f}]**. This concerns fixed-model evaluation over observed dates, not retraining uncertainty.

### Monthly stability

{table(monthly[['model','month','rows','brier','log_loss','observed_catch']],6)}

Overall improvement does not mean improvement every month. Report early-year and summer differences, not only favorable months. Composition, allowance and actual miss prevalence also affect error.

### 2026 Berkeley near-deadline probability bands

{table(testlocal[cols],5)}

Test-period calibration gaps are limitations, not inputs to recalibration. Future corrections require a new development version and cannot treat this holdout as untouched again.

## 7. Local reliability warnings

Near-deadline groups with at least 100 rows whose date-cluster gap intervals exclude zero:

{flagtext}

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
'''
    (ROOT/'MODELING_COMPLETION_REPORT.md').write_text(text)
    print(ROOT/'MODELING_COMPLETION_REPORT.md')


if __name__=='__main__': main()
