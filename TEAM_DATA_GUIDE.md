# Using the cleaned project data

Start from the repository root after pulling the approved data commit. Install `requirements.txt` in your Python environment and select it as the notebook kernel.

## Model and decision-analysis work

Read the timestamp-enriched flight files in `data/processed/flight_timing_inputs/` and `destination_deadlines.csv.gz` in `data/processed/destination_model_inputs/`. Pandas reads these compressed CSVs directly.

```python
from pathlib import Path
import pandas as pd

data_dir = Path('data/processed')
flights = pd.read_csv(
    data_dir / 'flight_timing_inputs/sfo_flights_2025_with_timestamps.csv.gz',
    dtype={'CRS_DEP_TIME': 'string', 'CRS_ARR_TIME': 'string', 'ARR_TIME': 'string'},
)
id_columns = ['sfo_stop_id', 'destination_stop_id', 'first_alight_stop_id', 'second_board_stop_id']
deadlines = pd.read_csv(
    data_dir / 'destination_model_inputs/destination_deadlines.csv.gz',
    dtype={column: 'string' for column in id_columns},
)

# Select the destination and transfer scenario before joining.
berkeley = deadlines.loc[
    deadlines.destination_id.eq('BA:downtownberkeley')
    & deadlines.minimum_transfer_minutes.eq(3)
    & deadlines.status.eq('available')
].copy()
flights = flights.loc[flights.scheduled_timestamp_verified].copy()
joined = flights.merge(
    berkeley, left_on='transit_service_date', right_on='service_date',
    how='left', validate='many_to_one', indicator='deadline_join_status',
)
joined['scheduled_gate_arrival_utc'] = pd.to_datetime(joined.scheduled_gate_arrival_utc, utc=True)
joined['sfo_departure_utc'] = pd.to_datetime(joined.sfo_departure_utc, utc=True)
```

The example only loads and aligns data. Choose the gate-to-platform allowance before creating an allowable-delay field or label. Keep unmatched rows visible and inspect their status. Missing deadlines and the flagged January 27 Caltrain calendar gap should not silently become flight failures.

For the held-out test, use `sfo_flights_2026-01_to_2026-08_with_timestamps.csv.gz`. Reserve those outcomes for final evaluation. A stable `flight_id` keeps the same flight together across repeated scenarios.

## Dashboard work

Use `destination_catalog.csv` for the city/station dropdown. Query deadlines by `service_date`, `destination_id`, and `minimum_transfer_minutes`. Each available row contains the first SFO departure, destination arrival, trip and route identifiers, transfer station, second departure if applicable, and transfer slack. Display the explicit station endpoint and the schedule-based assumptions.

## Rerunning the preparation

- Notebook 05 contains the full extraction and transfer code. With `rail_schedule_cache.zip` in the shared data directory, it can rerun without any raw feeds. It expands the cache locally and verifies checksums. To rebuild the cache from original GTFS, supply the matching monthly folders/ZIPs and a personal token for any missing downloads.
- Notebook 06 contains the full flight timestamp code. It reruns from the two original flight CSVs already in GitHub and the shared `airport_timezones.csv`. Raw airport downloads are unnecessary when that lookup is present.
- Routing settings use 3-, 5-, and 10-minute transfer buffers, a 120-minute maximum transfer wait, and arrival by 4 AM the following day. Flight service-night mapping also uses 4 AM. Keep the settings aligned if you change them.
- Detailed results, exceptions, source credits, and reproduction checks are documented in `DATA_HANDOFF_REPORT.md` at the repository root.

## Baggage handoff

Use `data/processed/baggage_inputs/baggage_delivery_prepared.csv.gz` as the complete prepared source. `baggage_records_for_review.csv.gz` is the flagged subset; it is not a separate population to append. The remaining three CSVs contain the quality audit, monthly coverage, and column types.

Notebook 07 restores labels within actual merged Excel ranges, standardizes names, parses timestamps, calculates durations, and flags questionable records without deleting them. To reproduce, obtain the source workbook separately if sharing is permitted and put it at `data/raw/baggage/baggage_delivery_2024_2025.xlsx`. Install the updated `requirements.txt` and run notebook 07 from the repository root.

Before merging, read [BAGGAGE_CLEANING_REPORT.md](BAGGAGE_CLEANING_REPORT.md). It explains candidate keys, overnight dates, duplicate-key handling, codeshares, missing records, and leakage. Preserve `flight_id` and unmatched flights. No merge or baggage-time policy has been chosen yet.

### Recommended baggage duration dataset

Notebook 07 now applies a documented joint-duration policy. Start duration exploration from `data/processed/baggage_inputs/baggage_duration_analysis.csv.gz`. Missing or inconsistent timestamp sequences are held in `baggage_duration_exclusions.csv.gz` with reasons. Long waits remain included. Separate merge-candidate and key-review files preserve the distinction between timing usability and verified flight matching. See BAGGAGE_CLEANING_REPORT.md for the complete output list and remaining definition checks.
