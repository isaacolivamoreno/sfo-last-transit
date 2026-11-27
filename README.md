# Flight Choice and Last Transit Connections from SFO

We help travelers choose the cheapest candidate flight that meets their minimum acceptable probability of making a scheduled transit journey from SFO to a supported Bay Area destination station.

## Agreed destination and transfer scope

The user selects a supported Bay Area city mapped to a specific destination station, such as Berkeley to Downtown Berkeley. Eligible journeys are direct BART, one BART-to-BART transfer, or one BART-to-Caltrain transfer at Millbrae. Each journey permits at most one transfer. Use an adjustable 3-minute minimum between scheduled arrival and connecting departure, and compare 5- and 10-minute buffers in sensitivity analysis. Recommendations end at the displayed destination station.

For each date and destination station, work backward through eligible trains to find the latest SFO BART departure that completes a feasible journey. Connecting trains must actually serve the selected destination. Retain the full itinerary, transfer station, departure and arrival timestamps, and transfer slack so the deadline can be audited. The final output should include one destination-specific deadline per service date, destination station, and transfer-buffer scenario, choosing the latest feasible SFO departure across eligible journeys. Report unavailable journeys explicitly.

The probability calculation uses flight arrival uncertainty and scheduled transit feasibility. Actual BART or Caltrain delays can affect the onward connection. Show the station endpoint and this schedule-based assumption in the dashboard.

## Current evaluation plan

| Stage | Flights | Transit schedules |
|---|---|---|
| Development and chronological validation | January–December 2025 | Matching monthly 2025 GTFS |
| Final held-out connection test | January–August 2026 | Matching monthly 2026 GTFS |

Choose and calibrate the model using 2025 data. Reserve the 2026 flight outcomes for final evaluation. Keep all scenarios for the same original flight in the same split.

## Start with the shared cleaned data

After the data commit is reviewed and pushed, teammates can pull the timestamp-enriched flight CSVs and destination deadline table directly. The model/dashboard inputs total about 11 MiB. The optional compact rail schedule ZIP is about 52 MiB and allows routing to be reproduced without the multi-gigabyte raw regional downloads.

1. Open the repository root in VS Code, install requirements.txt in a Python environment, and select that environment as the notebook kernel.
2. Read [TEAM_DATA_GUIDE.md](TEAM_DATA_GUIDE.md) for the data paths, schema, and loading/join example.
3. Use the files in data/processed/flight_timing_inputs/ for full flight timestamps and the files in data/processed/destination_model_inputs/ for destination deadlines and itineraries.
4. To rerun routing, run 05_prepare_destination_model_inputs.ipynb from top to bottom. It can expand and verify the shared rail_schedule_cache.zip with no raw feeds.
5. To rerun flight timing, run 06_prepare_flight_timestamps.ipynb. It uses the original flight CSVs already in GitHub plus the shared airport timezone lookup.

Notebook 04 remains the earlier direction-level BART preparation. Notebook 03 remains an initial Millbrae prototype. Notebook 05 is the completed destination-routing workflow.

See [DATA_HANDOFF_REPORT.md](DATA_HANDOFF_REPORT.md) for results, source coverage, flagged exceptions, and reproduction checks.

## Raw transit inputs

Use the monthly historical regional GTFS archive for each month from `2025-01` through `2026-09`. An extracted feed should be stored at `data/raw/511_regional_gtfs_YYYY-MM/`, or its archive at `data/raw/511_regional_gtfs_YYYY-MM.zip`. The notebook can read ZIPs directly, avoiding full extraction of unrelated regional files. Existing extracted 2025 feeds occupy approximately 33 GB. Allow additional disk space for 2026 regional archives.

Get a personal token from [511](https://511.org/open-data/token). The public endpoint is `https://api.511.org/transit/datafeeds` with `operator_id=RG`, `historic=YYYY-MM`, and your `api_key`. Historical archive access and the default API request limit are described in the [511 transit documentation](https://511.org/open-data/transit). Keep authenticated URLs private.

Raw inputs, the older generated BART tables, and the expanded cleaned rail cache are ignored by Git. The final destination tables, compact schedule ZIP, timestamp-enriched flights, and small lookups are prepared for the data upload. Teammates can rerun from those shared cleaned inputs without an API token.

## Completed preparation

- 36 editable city/station choices, including direct BART, one BART-to-BART transfer, and BART-to-Caltrain at Millbrae.
- 609 service dates through September 1, 2026, including the boundary date needed for late-August flights.
- 65,772 destination/date/buffer scenarios, with transfer buffers of 3, 5, and 10 minutes.
- A 120-minute maximum transfer wait and destination arrival by 4 AM the following day. These are configurable routing assumptions.
- Original flight rows retained with full arrival timestamps, a default overnight service-date mapping, and explicit validation flags.
- Source and output checksums, a compact schedule bundle, audit files, and documented clean-folder reproduction checks.

The January 27, 2025 Caltrain source gap and four inconsistent flight timing records remain flagged. Follow the handoff report when excluding these records or repairing them from another verified source.

## Use in the model and dashboard

Select the latest SFO departure that reaches the chosen station through an eligible itinerary. Subtract scheduled gate arrival and the gate-to-platform allowance from that departure. The resulting number of minutes is the allowable flight delay. Compare historical arrival delay with that allowance to construct the catch outcome using the timestamp-enriched flight files and their verification flags. BTS `FL_DATE` is the origin departure date, so it must not be treated automatically as the SFO arrival date.

The later model will estimate catch probability from booking-time flight information and the allowable delay. The dashboard will recommend the cheapest flight meeting the traveler's probability threshold. Static schedules provide the planned deadline. Actual BART disruptions, airport walking time, baggage time, and prices require explicit assumptions or separate data.

### Optional backup ride comparison

Alongside the cheapest flight that meets the traveler's transit probability threshold, the dashboard could show the flight with the lowest expected total cost when the traveler is willing to take a backup ride. For each candidate flight:

`Expected total cost = airfare + p × transit fare + (1 − p) × backup ride fare`

Here, `p` is the estimated probability of making the scheduled transit journey. Use the same destination endpoint for both fares. For the demo, travelers can enter estimated fares for transit and a backup ride, such as Waymo or another rideshare service where available. Treat these as scenario inputs. Handle cancellations and diversions separately from the scenario where the flight reaches SFO and the traveler misses transit.

## Baggage delivery preparation

Notebook [07_clean_baggage_delivery.ipynb](07_clean_baggage_delivery.ipynb) prepares the supplied 2024–2025 baggage records. Teammates can load the preparation and policy outputs in `data/processed/baggage_inputs/` directly. To rerun, place `baggage_delivery_2024_2025.xlsx` in `data/raw/baggage/`, install the updated requirements, and run the notebook from the repository root.

All records are retained with quality flags and candidate flight keys. This is not yet a merged or model-ready baggage dataset. Confirm the airport, arrival-event definition, timezone, and codeshare identifiers before matching to the 2025 flights. Actual baggage observations must not become booking-time prediction inputs. See [BAGGAGE_CLEANING_REPORT.md](BAGGAGE_CLEANING_REPORT.md) for the audit, merge instructions, and open choices. There are no 2026 baggage observations.

### Recommended baggage duration dataset

Notebook 07 now applies a documented joint-duration policy. Start duration exploration from `data/processed/baggage_inputs/baggage_duration_analysis.csv.gz`. Missing or inconsistent timestamp sequences are held in `baggage_duration_exclusions.csv.gz` with reasons. Long waits remain included. Separate merge-candidate and key-review files preserve the distinction between timing usability and verified flight matching. See BAGGAGE_CLEANING_REPORT.md for the complete output list and remaining definition checks.
