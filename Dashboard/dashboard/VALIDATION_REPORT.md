# Dashboard verification

## Model integrity and runtime

The dashboard uses the frozen Random Forest model and the processed flight and transit schedules. The decision-ordering update preserves the model and schedule inputs.

- Model SHA-256: `be5109953be6051478279410d48ba0462d43ea912e6ebc9905e452838c16b34e`
- Evaluated dependencies: numpy 2.3.5, pandas 2.2.3, scikit-learn 1.9.1 and joblib 1.6.0
- Frozen example predictions match their reference values within an absolute tolerance of `1e-12`
- Inference uses booking-time flight information and verified scheduled transit fields

## Recorded checks

| Check | Result |
| --- | --- |
| Sorting and model/data/decision integration checks | 13 passed |
| Validated station, airport-time and transfer-buffer scenarios | All 10 scenarios covered |
| After-midnight service dates and UTC delay allowances | Verified |
| Missing Caltrain schedule coverage | Reported without generating a probability |
| Invalid prices, duplicate flights and mixed-origin/date requests | Rejected |
| Hosted dashboard and health check | Verified after deployment |
| Default Berkeley recommendation and airport-time adjustment | Verified through the hosted interface |
| Equal-price recommendation using flight ID | Verified through the hosted interface |

The integration suite also contains HTTP contract and static-file boundary checks. Run the complete suite from the repository root:

```bash
python -m unittest dashboard.test_dashboard -v
python modeling/test_handoff.py
```

The optional browser suite covers threshold failure, price edits, route changes, flight selection, CSV import/export, missing coverage, invalid-input recovery, responsive layouts and the reliability dialog. See `dashboard/README.md` for its commands.

## Decision ordering

| Policy | Selection order |
| --- | --- |
| Cheapest qualifying ticket | Ticket price, then `flight_id` |
| Highest-probability alternative when no flight qualifies | Catch probability descending, ticket price, then `flight_id` |
| Earliest arrival | Scheduled arrival UTC, then `flight_id` |
| Lowest conditional expected cost | Expected cost, ticket price, then `flight_id` |

The sensitivity matrix uses the same qualifying-ticket recommendation function.

A hosted regression example used UA 560 and OO 6260 on the 2025-12-01 LAX service night, both priced at $260. Both met the 90% threshold. The probability and cheapest-ticket rules selected OO 6260, which has the lower flight ID; the earliest-arrival rule selected UA 560.

## Agreement with the Berkeley decision analysis

Using the existing frozen predictions, the same candidate groups and the seeded simulated fares from `berkeley_decision_analysis.ipynb`:

| Measure | Result |
| --- | --- |
| Berkeley trips compared | 13,947 |
| Different flight selections | 0 |
| Missed scheduled connections | 148 |
| Miss rate | 1.0612% |
| Average simulated ticket fare | $190.9483 |

These results verify agreement between the dashboard selection function and the notebook's booking rule. They use existing frozen predictions; no model fitting, calibration or model selection was performed. Ticket fares are simulated assumptions, and the aggregate miss rate is not a guarantee for an individual itinerary.

The machine-readable record is `dashboard/CARINE_ALIGNMENT_CHECK.json`.
