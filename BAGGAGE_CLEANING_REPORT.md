# Baggage data cleaning and handoff

Prepared November 27, 2026. This is a separate preparation step for the team's airport-exit-time scenarios. No baggage model, flight merge, or passenger pickup assumption has been selected. The recommended joint-duration cleaning policy below is now applied.

## Source and reproduction

- Source supplied by Isaac: `Baggage delivery 24-25.xlsx`, renamed locally to `baggage_delivery_2024_2025.xlsx`. Provider/airport and field definitions still require confirmation.
- Store the workbook at `data/raw/baggage/baggage_delivery_2024_2025.xlsx`. Raw files are ignored by Git. Teammates can use the prepared CSV without the workbook; rerunning the cleaning requires the source workbook, shared separately if permitted.
- Open the repository root in VS Code, install `requirements.txt`, select that environment as the notebook kernel, and run `07_clean_baggage_delivery.ipynb` top-to-bottom. `PROJECT_ROOT = Path.cwd()` expects the notebook working directory to be the repository root. Change the visible paths if needed.
- The notebook uses pandas and openpyxl. It reads the source without modifying it and regenerates the files in `data/processed/baggage_inputs/`.
- All eleven code cells executed successfully through Python with saved table outputs. A live notebook viewer was not visually inspected.

## What was cleaned

The source has 162,522 records: 74,332 dated 2024 and 88,190 dated 2025, across all 24 months. Each row appears to represent a flight baggage-delivery event; that grain must be confirmed with the provider.

1. Preserve the Excel row number and assign `baggage_record_id` for traceability within this source version.
2. Restore airline, flight number, and city labels only within their actual Excel merged ranges. Do not blindly forward-fill unrelated blanks.
3. Keep original fields and add trimmed, uppercase labels. This combines variants such as Delta and DELTA without inventing airline-code mappings.
4. Parse arrival, first-bag, last-bag, and duplicate arrival timestamps. Leave them timezone-naive until the source timezone is confirmed.
5. Calculate first/last-bag minutes since recorded arrival and minutes between first and last bag.
6. Extract candidate carrier/flight-number fields, origin code, and local arrival date for a later merge. These are candidate keys, not validated BTS identifiers.
7. Preserve every row and flag missing values, invalid time ordering, long waits, duplicate candidate keys, and other issues. All source rows remain in the full prepared file. A separate joint-duration dataset applies the policy below; timestamps are not shifted and no model filter is selected.

The duplicate arrival column matches the original. `LONG_WAIT_MINUTES = 180` is a review threshold only. The main export retains longer waits. An optional under-three-hour comparison in the notebook truncates the tail and must not be mistaken for the final cleaned population.

## Quality findings

| Check | Flagged records |
|---|---:|
| Missing candidate merge key | 2 |
| Duplicate candidate key, counting all records involved | 4,192 |
| Missing or unparsed arrival/first/last timestamp | 379 |
| First bag before recorded arrival | 9,562 |
| Last bag before recorded arrival | 2,652 |
| Last bag before first bag | 3 |
| Last bag more than 180 minutes after recorded arrival | 2,230 |
| Mismatching duplicate arrival timestamp | 0 |
| Exact repeated event after restoring grouped source labels | 0 |

Flags overlap and must not be added together. The first-before-arrival count above comes from the executed notebook, which parses each timestamp independently; it supersedes the earlier exploratory count that checked only rows with all three timestamps present. Duplicate candidate keys are not proof of duplicate events.

## Files and meaning

All paths below are relative to `data/processed/baggage_inputs/`.

| File | Purpose |
|---|---|
| `baggage_delivery_prepared.csv.gz` | All source records, original values, normalized labels, durations, candidate keys, and flags |
| `baggage_records_for_review.csv.gz` | Records with at least one quality flag; not a list of mandatory exclusions |
| `baggage_quality_audit.csv` | Flag counts and percentages; counts overlap |
| `baggage_monthly_coverage.csv` | Monthly record counts and valid-timestamp-order counts |
| `baggage_column_types.csv` | In-memory column types before CSV export; CSV readers must restore types |

`timing_order_valid` requires three parsed timestamps and arrival <= first bag <= last bag. It does not exclude long waits or certify the arrival definition. `review_required` is true if any quality flag is true. A false review flag does not establish a valid flight match.

## Merge instructions for the next teammate

Use the timestamp-enriched 2025 flight file already shared in `data/processed/flight_timing_inputs/`. Do not overwrite its fields or stable `flight_id`.

1. Confirm that this source describes SFO arrivals, `City` is the origin airport, timestamps are SFO local time, and `Actual Aod Time` is gate arrival versus landing. These affect matching and prevent double-counting taxi time.
2. Candidate baggage keys are `arrival_date_local`, `carrier_code_candidate`, `flight_number_candidate`, and `origin_candidate`.
3. For BTS, derive the actual local arrival date from `actual_gate_arrival_utc` after converting to `America/Los_Angeles`. Do not use `FL_DATE` directly: it is the origin departure date, and delayed/overnight arrivals can fall on another date. Review unverified actual flight timestamps separately.
4. Compare the carrier candidate with `OP_UNIQUE_CARRIER`, numeric flight number with `OP_CARRIER_FL_NUM`, and origin candidate with `ORIGIN`. Confirm marketing/operating codes and codeshares before accepting the match.
5. Resolve duplicate keys on both sides before merging. Keep ambiguous rows for review. Once uniqueness is established, use an explicit pandas `validate` rule appropriate to the intended grain, normally `one_to_one` for one baggage event per flight. Do not permit an accidental many-to-many join.
6. Preserve unmatched flight records with a left join and a match indicator. Report coverage by carrier and month, matched timestamp differences, ambiguous keys, and exclusions. Do not automatically match to the nearest timestamp or move an arrival to the adjacent day.
7. Limit the overlap merge to 2025. The baggage source has no 2026 observations, and its 2024 rows do not have a corresponding flight file in our current shared bundle.

Example loading code (does not perform the merge):

```python
from pathlib import Path
import pandas as pd

folder = Path('data/processed/baggage_inputs')
baggage = pd.read_csv(
    folder / 'baggage_delivery_prepared.csv.gz',
    dtype={'carrier_code_candidate': 'string',
           'flight_number_candidate': 'Int64',
           'origin_candidate': 'string', 'arrival_date_local': 'string'},
)
# The timezone remains unconfirmed; these source values are intentionally naive.
for column in ['arrival_time_local', 'first_bag_time_local', 'last_bag_time_local']:
    baggage[column] = pd.to_datetime(baggage[column], errors='coerce')
```

## Decisions that remain open

- First and last bag times describe the flight's delivery window, not an individual passenger's pickup time. Choose and justify a passenger scenario rather than treating either as exact pickup time.
- Investigate negative durations and the long tail with the provider before correcting or excluding them. Keep a record of any later decisions.
- For travelers without checked bags, use a separate airport-exit-time scenario. For checked bags, combine baggage availability with deplaning/walking time without adding overlapping time twice.
- For future-flight recommendations, use estimates based on information available at the time of prediction. Actual baggage timestamps are outcomes, not booking-time inputs.
- Fit any baggage estimates inside the permitted training window only. Respect chronological validation and keep 2026 flight outcomes held out. If earlier baggage data is carried into 2026 evaluation, disclose that assumption; the source cannot validate actual 2026 baggage waits.

## Proposed GitHub handoff

Include notebook 07, this report, updated README/data guides/requirements, and the five processed baggage outputs. Do not include the raw workbook, credentials, or unrelated edits. The raw workbook is already covered by `data/raw/` in `.gitignore`. No team-proposal changes are needed because the proposal has already been submitted.

## Recommended cleaning policy applied in notebook 07

The November 27 follow-up applies an explicit duration-analysis policy and retains the complete prepared source. Exclude missing/unparsed timestamps and inconsistent arrival/first/last ordering from the joint-duration dataset, with row-level exclusion reasons. Keep long waits and zero-minute durations. Remove only additional exact repeated event rows, if found; the current data has none. These rules assume the source event definitions imply arrival <= first bag <= last bag and remain subject to provider confirmation.

Additional files in `data/processed/baggage_inputs/`:

| File | Purpose |
|---|---|
| `baggage_duration_analysis.csv.gz` | Recommended joint first/last-bag duration population, including long waits |
| `baggage_duration_exclusions.csv.gz` | Excluded records and all applicable reasons |
| `baggage_merge_candidates.csv.gz` | Usable durations with complete, unique candidate keys; source definitions and flight-side matching still need verification |
| `baggage_merge_key_review.csv.gz` | Usable durations held aside because candidate flight keys need review |
| `baggage_cleaning_policy_counts.csv` | Reconciled inclusion/exclusion and merge-review counts |
| `baggage_policy_by_airline.csv`, `baggage_policy_by_month.csv` | Exclusion rates to assess selection bias |

The original five preparation files remain available. The duration cohort does not imply confirmed merge eligibility or exact passenger pickup time. Do not add the review subsets back to their parent files. Notebook 07 includes the reasons for each choice and a presentation-ready explanation.
