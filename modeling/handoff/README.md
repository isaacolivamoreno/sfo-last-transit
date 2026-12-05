# SFO Transit Catch Model Handoff

**Read [RELIABILITY_NOTES.md](RELIABILITY_NOTES.md) before using probabilities as a traveler risk threshold.** The 2026 test found local overconfidence; aggregate performance does not establish a hard success guarantee.

## Package contents

- `model.joblib`: frozen Random Forest pipeline, including encoding, imputation, monotone allowance-curve interpolation and chosen calibration method.
- `predictor.py`: the public inference wrapper and command-line entry point.
- `catch_model.py`: serialized class definitions. Keep this file beside `predictor.py`.
- `manifest.json`: frozen model, dataset and analysis identifiers; supported scenarios; fit/test periods.
- `requirements.txt`, `environment.json`: dependency versions used for evaluation.
- `example_input.csv`, `example_output.csv`: three 2025 booking-only example inputs and outputs.

Load joblib artifacts only from trusted sources. The package predicts without the database, original exports, training folders, or a GitHub connection. A harmless absolute project path retained inside training configuration is not accessed by inference.

## Supported scope

Four explicit station endpoints: Downtown Berkeley, Embarcadero, 12th Street Oakland City Center, and Palo Alto Caltrain. Airport duration options: 30 or 50 minutes. Minimum interchange: 3 minutes for those stations, plus 5 or 10 minutes for Berkeley at 30 minutes airport duration.

The wrapper rejects unvalidated combinations rather than silently claiming support for all Bay Area stations or arbitrary slider values. To expand scope, validate further 2025 scenarios and issue a documented new version; the 2026 final holdout has now been consumed for this version.

These scenarios are tested under fixed airport-time assumptions, not real passenger baggage observations. The 50-minute scenario includes a hypothetical extra 20 minutes; it does not estimate actual bag pickup time. Three BART endpoints share last-departure cutoffs in the evaluated settings, so their scores are not independent evidence of broad geographic generalization.

## Input contract

One row represents one candidate flight and one supported transit scenario.

| Field | Type and meaning |
|---|---|
| `flight_id` | Optional stable identifier, echoed in output |
| `FL_DATE` | Origin departure date, e.g. `2025-12-01`; not the SFO arrival date |
| `OP_UNIQUE_CARRIER` | Reporting/operating airline code consistent with BTS training source |
| `ORIGIN` | Departure airport code |
| `CRS_DEP_TIME` | Local departure clock, string HHMM such as `0830` |
| `CRS_ARR_TIME` | Local scheduled SFO arrival clock, string HHMM |
| `CRS_ELAPSED_TIME` | Positive scheduled flight duration in minutes |
| `destination_id` | Supported catalog ID, e.g. `BA:downtownberkeley` |
| `minimum_transfer_minutes` | Interchange assumption: 3, or Berkeley-specific 5/10 |
| `gate_to_platform_minutes` | Total SFO gate-to-first-boarding allowance: 30 or 50 |
| `allowable_delay_minutes` | Last feasible SFO departure minus scheduled gate arrival minus total airport allowance, in minutes |

Use full timezone-aware scheduled date-times in the transit integration to calculate allowance. Do not subtract HHMM values or treat BTS origin date as arrival date. Destination and buffer metadata must match the itinerary used to compute allowance; the model cannot verify a fabricated or mismatched timetable.

If a separate SFO boarding margin is desired, it must be consistently included in the total allowance or in the deadline construction and validated as a new scenario. The current 3/5/10-minute field is a transfer-station buffer, not that SFO boarding margin.

## Output contract

- `catch_probability`: float 0-1, probability arrival delay permits the specified scheduled transit journey.
- `miss_probability`: `1 - catch_probability`.
- `unseen_carrier`, `unseen_origin`: indicate a category not present in the fitted model. Treat such cases cautiously; the encoder can process them but this does not establish accuracy.
- `scope`: reminder of conditional assumptions.

No probability is a guarantee. Local calibration can differ by time buffer or station. Interpret alongside the validation and final-test reports. These probabilities exclude cancelled/diverted flights and actual train disruption risk; they are not unconditional booking success probabilities.

## Usage

With the pinned dependencies installed, run inside this package:

```bash
python predictor.py example_input.csv predictions.csv
```

For integration from Python:

```python
from predictor import TransitCatchPredictor
predictor = TransitCatchPredictor('/path/to/handoff')
probabilities = predictor.predict(booking_dataframe)
```

Make this package directory importable. Do not copy only the joblib file. The wrapper refuses an existing output file to avoid accidental overwrites.

## Responsibilities outside this model

- Transit team verifies available service date, destination, route, transfer feasibility and exact deadline. If unavailable or data coverage is missing, show that status instead of creating a catch label or calling this model.
- Decision team supplies the user's minimum probability or costs and chooses among comparable candidate flights. Catch vs miss probabilities must not be interchanged.
- Dashboard displays destination station, baggage/time assumptions and the conditional/scheduled nature of risk. It should not show a promise of catching actual trains.
- Prices and realized baggage outcomes are not model inputs. Actual arrival times/delays are forbidden at booking-time inference.

## Evaluation and version policy

Base model fit: January-August 2025. Configuration/calibration choices and all scope checks: 2025 only. The final test uses January-August 2026 origin-date flights and matching transit schedules, including boundary arrival dates. The model is not refit or selected again after the final test.

See `MODELING_COMPLETION_REPORT.md` in the parent modeling folder and the CSVs in `completion/` for actual metrics, exclusions and local reliability limitations. Do not replace the frozen model because another model happens to rank better on 2026. New development requires a new version and an honestly described evaluation protocol.
