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

## Run the data preparation

1. Clone the repository and open its root folder in VS Code.
2. Create a Python environment and install `requirements.txt`. Select that environment as the notebook kernel.
3. Download the two cleaned flight CSVs from the team's agreed shared location into `data/processed/`. Their filenames are `sfo_flights_2025.csv` and `sfo_flights_2026-01_to_2026-08.csv`.
4. Open `04_prepare_bart_model_inputs.ipynb` and run the cells from top to bottom. The notebook finds existing extracted feeds or ZIP archives in `data/raw/`. It can download missing months when `download_missing` is True. Enter your own free 511 token in the hidden prompt. The token is never written to the notebook.
5. Inspect the audit and date-coverage outputs before using the deadline lookup.

The existing flight exploration and broader transit notebooks remain available. Notebook 04 prepares the completed BART departure inputs for the routing stage and can run directly from raw GTFS without running notebooks 02 or 03.

## Raw transit inputs

Use the monthly historical regional GTFS archive for each month from `2025-01` through `2026-08`. An extracted feed should be stored at `data/raw/511_regional_gtfs_YYYY-MM/`, or its archive at `data/raw/511_regional_gtfs_YYYY-MM.zip`. The notebook can read ZIPs directly, avoiding full extraction of unrelated regional files. Existing extracted 2025 feeds occupy approximately 33 GB. Allow additional disk space for 2026 regional archives.

Get a personal token from [511](https://511.org/open-data/token). The public endpoint is `https://api.511.org/transit/datafeeds` with `operator_id=RG`, `historic=YYYY-MM`, and your `api_key`. Historical archive access and the default API request limit are described in the [511 transit documentation](https://511.org/open-data/transit). Keep authenticated URLs private.

Raw inputs and generated BART tables are ignored by Git. Each teammate can reproduce the outputs using the notebook and their own token.

## Completed preparation and remaining routing

The tables below contain SFO BART departures and direction-level deadlines. Destination-specific direct journeys and the two permitted transfer types are the next routing step. Notebook 03 provides an initial 2025 Millbrae prototype; it does not yet verify which destination stops the matched Caltrain serves. The raw regional feeds already contain the BART and Caltrain schedules needed for both evaluation periods.

## Generated tables

Outputs are saved in `data/processed/bart_model_inputs/`.

| File | Meaning |
|---|---|
| `bart_sfo_departures_2025_2026.csv.gz` | Usable scheduled BART departures from SFO with an onward station |
| `bart_sfo_last_departures_2025_2026.csv` | Last usable departure by service date, route label, headsign, and terminal |
| `bart_daily_coverage.csv` | Every requested service date and whether usable BART service was found |
| `bart_cleaning_audit.csv` | Monthly source paths, record counts, and cleaning checks |

See [GTFS_CLEANING_REPORT.md](GTFS_CLEANING_REPORT.md) for the observed results, assumptions, and model handoff.

## Use in the model and dashboard

After destination routing is implemented, select the latest SFO departure that reaches the chosen station through an eligible itinerary. Subtract scheduled gate arrival and the gate-to-platform allowance from that departure. The resulting number of minutes is the allowable flight delay. Compare historical arrival delay with that allowance to construct the catch outcome once full flight arrival dates are reconstructed. BTS `FL_DATE` is the origin departure date, so it must not be treated automatically as the SFO arrival date.

The later model will estimate catch probability from booking-time flight information and the allowable delay. The dashboard will recommend the cheapest flight meeting the traveler's probability threshold. Static schedules provide the planned deadline. Actual BART disruptions, airport walking time, baggage time, and prices require explicit assumptions or separate data.
