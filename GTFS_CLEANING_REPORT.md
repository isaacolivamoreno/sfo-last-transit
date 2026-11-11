# GTFS cleaning and model handoff

Prepared November 10, 2026 for the SFO flight-choice project.

## Purpose

The dashboard will recommend the cheapest candidate flight whose estimated probability of making a scheduled journey to the selected destination station meets the traveler's threshold. GTFS supplies the scheduled BART deadline. Historical flight records supply the observed arrival delay and booking-time predictors.

The completed preparation covers usable BART departures from SFO and direction-level last departures. The agreed project scope now also includes city-to-station destination selection, direct BART journeys, one BART-to-BART transfer, and one BART-to-Caltrain transfer at Millbrae. Destination-specific routing has now been completed in notebook 05. See DATA_HANDOFF_REPORT.md for the updated outputs and validation. This report retains the earlier BART extraction results as preparation history. The completed counts below describe the BART cleaning run.

The user selects a supported Bay Area city mapped to a specific destination station, such as Berkeley to Downtown Berkeley. Eligible journeys are direct BART, one BART-to-BART transfer, or one BART-to-Caltrain transfer at Millbrae. Each journey permits at most one transfer. Use an adjustable 3-minute minimum between scheduled arrival and connecting departure, and compare 5- and 10-minute buffers in sensitivity analysis. Recommendations end at the displayed destination station.

For each date and destination station, work backward through eligible trains to find the latest SFO BART departure that completes a feasible journey. Connecting trains must actually serve the selected destination. Retain the full itinerary, transfer station, departure and arrival timestamps, and transfer slack so the deadline can be audited. The final output should include one destination-specific deadline per service date, destination station, and transfer-buffer scenario, choosing the latest feasible SFO departure across eligible journeys. Report unavailable journeys explicitly.

## Sources and periods

The notebook uses 20 monthly historical regional GTFS feeds from [511 SF Bay](https://511.org/open-data/transit). The source endpoint supports historical regional archives using `operator_id=RG` and `historic=YYYY-MM`.

- January–December 2025 uses the existing extracted monthly folders in `data/raw/`.
- January–August 2026 was downloaded during this preparation and retained as eight ZIP archives in `data/raw/`. Together those ZIPs occupy approximately 4.44 GiB. Reading them directly avoids extracting unrelated regional data.
- Monthly archives are schedule history. They do not establish that a train actually operated or arrived on time.

Notebook `04_prepare_bart_model_inputs.ipynb` records the code, parameters, processing results, and relative source paths. The downloader prompts for a teammate's personal API token only when feeds are missing. Tokens and authenticated URLs are excluded from saved notebook contents.

## How the raw files were cleaned

1. Read `agency.txt`, `routes.txt`, `trips.txt`, and `stops.txt`, preserving IDs as text. Verify uniqueness of primary IDs and confirm BART's agency timezone is `America/Los_Angeles`.
2. Identify Bay Area Rapid Transit and keep rail routes with `route_type=1`. This selects BART rather than the bus, ferry, Caltrain, or airport shuttle operators in the regional feed.
3. Identify SFO station stops by the airport's stop name or its airport parent-station record. Apply the BART trip filter before using these stops, so other airport services cannot enter the output.
4. Read large `stop_times.txt` files in chunks and retain BART rows. Check for duplicate trip/stop-sequence keys and unmatched stop IDs.
5. Require regular passenger pickup at SFO. Require a later non-SFO station allowing regular passenger drop-off. Trains that terminate at SFO cannot count as onward departures.
6. Some trip patterns contain more than one SFO stop-time record around a dwell. Retain the last boardable airport record before the onward stop for each trip. The audit records how many candidate records were collapsed. This avoids representing an earlier airport dwell time as the train's final departure.
7. Expand trips onto active service dates. Where `calendar.txt` is provided, apply the weekly calendar first. Apply `calendar_dates.txt` additions and removals. In a calendar-dates-only feed, the additions define the full active service calendar. Restrict each source to its requested month.
8. Preserve raw service-day clock strings such as `24:35:00`. Convert times using the GTFS noon-minus-12-hours service-day rule, with America/Los_Angeles timezone handling, and retain both UTC timestamps and local timestamps with explicit UTC offsets. This handles overnight departures and daylight-saving transitions. The time convention comes from the [GTFS Schedule Reference](https://gtfs.org/documentation/schedule/reference/).
9. Keep route labels, headsigns, and the final station actually represented in the trip's stop sequence. For each service date, route label, headsign, and final station name, select the latest usable SFO departure.
10. Write each output through a temporary file before replacing the previous complete output. Raw source files remain the inputs to the process.

The cleaner raises an error if frequency-based BART trips are encountered, because such trips require separate frequency expansion. No frequency-based BART service was encountered in this run. Airport AirTrain frequency tables are outside the BART filter.

## Results

| Check or output | 2025 development period | January–August 2026 test period | Total |
|---|---:|---:|---:|
| Monthly feeds processed | 12 | 8 | 20 |
| Service dates with usable BART departures | 365 | 243 | 608 |
| Usable SFO departure events | 69,359 | 46,037 | 115,396 |
| Last-departure lookup rows | 2,066 | 1,385 | 3,451 |

All 608 requested service dates have at least one usable BART departure. This verifies daily overall coverage, rather than guaranteeing every route operates every day. There are 3,262 departure events whose local calendar date falls after their GTFS service date.

The saved-output checks confirmed unique service-date/trip departure events, unique daily lookup keys, no missing parsed departure timestamps, consistency between UTC and local timestamps, and equality of every deadline with its group's maximum departure timestamp. All retained origins are SFO and every retained trip has an onward non-SFO station. The four retained route labels are `Red-N`, `Red-S`, `Yellow-N`, and `Yellow-S`.

### Route-label review findings

Raw route headsigns are informative labels rather than a complete routing guarantee. There are 2,390 retained events whose headsign names SFO even though the recorded onward terminal is Millbrae. There are also 212 events with an Antioch headsign whose recorded final station is Walnut Creek. The outputs preserve the actual final stop separately. Destination-specific recommendations must check the stops served, rather than inferring reachability from a route label or headsign alone.

The deadline lookup groups headsign variants separately to preserve source distinctions. When choosing a direction-level boarding deadline across equivalent headsign variants, take the maximum timestamp among the eligible rows. For a particular terminal, also filter the actual final station. The existing output is suitable for the initial direction-level SFO boarding question.

## Generated files

All outputs are under `data/processed/bart_model_inputs/` and together occupy approximately 3.1 MiB.

| File | One row represents | Main use |
|---|---|---|
| `bart_sfo_departures_2025_2026.csv.gz` | One active service date and usable train trip from SFO | Inspect departures and select eligible service |
| `bart_sfo_last_departures_2025_2026.csv` | One service date, route label, headsign, and recorded terminal | Retrieve a scheduled boarding deadline |
| `bart_daily_coverage.csv` | One requested service date | Confirm period coverage and development/test designation |
| `bart_cleaning_audit.csv` | One monthly source feed | Inspect source paths and cleaning counts |

Important columns include `service_date`, `route_short_name`, `trip_headsign`, `sfo_stop_id`, `last_stop_id`, `last_stop_name`, and `sfo_departure_time`. In the departure table, `departure_datetime_local` is the full local timestamp and `departure_datetime_utc` is the same instant in UTC. In the deadline table, the local timestamp is renamed `last_usable_sfo_departure_datetime_local`; the UTC field remains `departure_datetime_utc` for the selected event.

IDs can change between feeds. Keep `feed_month` with IDs when auditing across months. A GTFS service date remains the operating-day label even if the final train leaves after midnight on the next calendar date.

## How we will use the cleaned data

### Training and validation

Using the destination-routing outputs from notebook 05, choose the intended service date, destination station, and transfer-buffer scenario. Retrieve the latest SFO departure that completes a permitted direct or one-transfer itinerary. For each historical 2025 flight and airport-time scenario, calculate

`allowable_delay_minutes = (BART_deadline - scheduled_SFO_gate_arrival).total_seconds() / 60 - gate_to_platform_minutes`

For completed, non-diverted flights, the catch label is 1 when `ARR_DELAY <= allowable_delay_minutes`. If an extra boarding margin is desired, include it explicitly in the gate-to-platform allowance or subtract it separately once. The model will use booking-time flight information and the allowable delay to estimate catch probability. Actual arrival and realized delay define outcomes.

Split original flights chronologically within 2025 before generating repeated scenarios. Fit preprocessing, tuning, and calibration only on the relevant training split. The probability threshold chosen by the traveler, such as 90%, is applied to model predictions in the recommendation rule. It is distinct from the allowable delay measured in minutes.

### Held-out test

After choosing the model with 2025 data, score January–August 2026 flights using the corresponding 2026 schedule deadlines. Evaluate probability calibration and observed catch outcomes, then assess the recommendations. Matching 2026 transit schedules makes the test reflect the dashboard decision.

### Dashboard

Users supply candidate flights and ticket prices, travel date and a supported city mapped to a displayed station, an adjustable transfer buffer, a gate-to-platform time allowance, and a minimum acceptable catch probability. The completed routing step uses GTFS to determine the destination-specific schedule deadline for each scenario. The prediction accounts for flight arrival uncertainty while onward transit is assumed to operate on schedule. The model estimates the probability of meeting it. The dashboard chooses the cheapest candidate above the selected probability threshold and reports when no candidate qualifies.

## Handoff items before constructing flight labels

- Destination routing is completed in notebook 05, with checks and scope documented in DATA_HANDOFF_REPORT.md. For future changes, Validate the city-to-station mapping, stops served, BART interchange platforms, and Millbrae Caltrain boarding platforms for each monthly feed. A connection must satisfy connecting departure >= arriving train arrival + the selected transfer buffer. Compare eligible journeys and keep the latest feasible SFO departure. Verify the result with manual examples for both 2025 and 2026. Transfer buffers represent an assumption, with 3 minutes as the default and 5 or 10 minutes as sensitivity scenarios.

- Full scheduled SFO arrival dates are prepared in notebook 06. Use the verification flags. BTS `FL_DATE` is the origin departure date. A direct join from that field to GTFS service date can mislabel overnight flights. Account for the origin timezone, scheduled elapsed time, and the intended SFO travel night.
- Convert the flight timestamps to a common timezone or UTC before subtracting them from the cleaned GTFS timestamps. Local timestamps contain seasonal UTC offsets, so use `pd.to_datetime(column, utc=True)` when loading them for duration calculations.
- Decide the gate-to-platform and optional baggage allowances. These have not been measured in GTFS, and no scenario values have been imposed on the cleaned schedules.
- Choose explicit treatment of cancellations and diversions. The cleaned flight CSVs retain those outcomes. They should not silently become ordinary catch or miss labels for completed flights.
- Travel scenarios requiring service dates outside the covered period need the corresponding adjacent archive. The December 2025 service-day schedules can include January 1, 2026 departures because offsets above 24 hours are retained.

No models, scenario labels, or dashboard recommendations were created during this cleaning task.

## Reproduction

Install the versions allowed by `requirements.txt`, open the repository root in VS Code, select the Python environment, and run notebook 04 from top to bottom. Missing archives can be downloaded through the hidden token prompt. Existing folders or ZIP files are reused. Check the audit and coverage files after the run. The notebook was executed successfully from beginning to end using the local Python environment, and its saved table outputs were checked independently. A Jupyter UI rendering was not inspected.
