# Cleaned project data handoff

Prepared November 10, 2026. The data supports flight choice for a supported Bay Area destination station, using direct BART, one BART-to-BART transfer, or BART-to-Caltrain at Millbrae.

## What is ready

- `05_prepare_destination_model_inputs.ipynb` contains the complete rail extraction, station mapping, transfer matching, coverage checks, and export code.
- `06_prepare_flight_timestamps.ipynb` contains the complete airport-timezone lookup, flight-date reconstruction, clock checks, and export code.
- The shared processed tables can be used directly for model and dashboard work. A compact rail schedule ZIP allows teammates to rerun destination routing without regional raw downloads.
- Raw source files remain locally available for audits. The original flight CSVs are retained alongside the new timestamp-enriched copies.

## Destination and transfer preparation

The editable catalog contains 36 city/station choices. San Jose has separate BART and Caltrain endpoints. A city selection always refers to its displayed station, such as Berkeley to Downtown Berkeley. The catalog is an initial selection, rather than a claim of coverage for every Bay Area city or address.

The pipeline reads BART and Caltrain trip patterns from 21 monthly regional feeds. The 20 core months cover January 2025 through August 2026. September 2026 was downloaded for boundary connections and five flights in the August-origin test file whose scheduled SFO arrival falls on September 1. The deadline table therefore covers 609 service dates, January 1, 2025 through September 1, 2026.

For each destination, the notebook checks the train's actual stop sequence. Direct journeys board at SFO and alight at the destination. Transfer journeys use an onward BART train at the same named station on a different line, or Caltrain boarding at Millbrae. Arrival, pickup/drop-off permissions, stop ordering, transfer wait, and destination arrival are checked. Each destination's latest feasible SFO departure becomes its flight-arrival deadline.

Platform IDs can change across feeds. The pipeline preserves original stop IDs while also normalizing named stations. BART and Caltrain can connect across agencies only at Millbrae in this version. Headline route names alone do not determine whether the train reaches a destination.

### Configurable assumptions

| Setting | Value in this handoff |
|---|---|
| Maximum transfers | One |
| Minimum transfer time | 3 minutes, with 5- and 10-minute scenarios also exported |
| Maximum waiting time at a transfer | 120 minutes |
| Latest destination arrival | 4 AM on the following calendar day |
| Transit operation | Scheduled service assumed to run on time |

The maximum wait and 4 AM horizon were chosen to avoid treating a wait for the next morning's service as a late-night connection. They are editable notebook parameters and are recorded in `routing_settings.json`. Transfer allowances are scenario assumptions rather than measured walking times.

### Rail results and coverage

There are 65,772 destination/date/buffer scenarios, from 609 dates × 36 station choices × 3 buffers. At each buffer value there are 21,924 scenarios.

| Default 3-minute scenario result | Rows |
|---|---:|
| Available direct BART journey | 8,518 |
| Available BART-to-BART journey | 6,681 |
| Available BART-to-Caltrain journey | 6,688 |
| No journey found under the configured rail-only rules | 26 |
| Insufficient Caltrain source coverage | 11 |

The January 2025 archive has no active Caltrain records on January 27. The 11 Caltrain destinations on that date are flagged `insufficient_caltrain_source_coverage`, across all three buffer scenarios. These rows must be excluded from catch/miss evaluation or repaired using another verified historical source. They do not establish that Caltrain actually did not operate that day.

The other unavailable destination/date cases occur in the recorded rail schedules on June 21–22, 2025, and several weekends in July–August 2026. Their status is `no_journey_under_configured_rules`. The pipeline does not substitute bus bridges or a second transfer. An unavailable row is preserved with empty journey timestamps, rather than a fabricated deadline.

## Verified flight timing data

BTS `FL_DATE` is the origin departure date. Notebook 06 localizes scheduled departure at the origin, adds scheduled elapsed time in UTC, and checks the resulting SFO clock against `CRS_ARR_TIME`. For regular arrivals, scheduled arrival plus signed `ARR_DELAY` supplies the actual arrival instant, which is checked against `ARR_TIME`.

The airport lookup contains 85 airport timezone entries including SFO. Most come from [OpenFlights](https://openflights.org/data.php). Its missing Bishop airport timezone is filled from the [airportsdata dataset](https://github.com/mborsetti/airportsdata), which identifies BIH as America/Los_Angeles. The cleaned lookup records the source for each mapping. Timezone conversion checks both folds of a repeated daylight-saving hour and rejects an unresolved scheduled clock.

| Flight timing result | 2025 development | January–August 2026 origin-date test file |
|---|---:|---:|
| Flights retained | 144,519 | 100,072 |
| Verified scheduled timestamps | 144,516 | 100,071 |
| Verified regular actual arrivals | 143,162 | 98,682 |
| Unresolved scheduled clock | 3 | 1 |
| Cancellations | 1,192 | 1,130 |
| Diversions | 162 | 259 |

The four unresolved scheduled records are retained with `scheduled_timestamp_verified=False` and should be excluded from deadline joins pending review. They are three Delta flights on March 8, 2025, from JFK/MSP/ATL, and one Delta flight on January 4, 2026, from SLC. The source scheduled elapsed time and arrival clock cannot be reconciled through the available origin timezone information. No replacement time was guessed.

Scheduled SFO arrival date differs from the origin departure date for 8,211 verified flights. The enriched files include `transit_service_date`. Under the default convention, a scheduled arrival before 4 AM belongs to the preceding service night. This matches the routing horizon and is adjustable. All verified scheduled rows are within the resulting transit coverage after including September 1 deadlines.

## Files for teammates

| File or directory | Use |
|---|---|
| `data/processed/destination_model_inputs/destination_deadlines.csv.gz` | Destination deadlines and selected itinerary details, about 0.8 MiB |
| `destination_catalog.csv` in that directory | Supported cities and explicit station endpoints |
| `rail_schedule_cache.zip` in that directory | Compact rail patterns/calendars needed to rerun routing, about 52 MiB |
| `routing_settings.json`, manifests, station mapping, daily audit | Assumptions, source fingerprints, integrity, and coverage evidence |
| `data/processed/flight_timing_inputs/*_with_timestamps.csv.gz` | Original flight fields plus verified full timestamps and stable flight IDs, about 10.2 MiB combined |
| `airport_timezones.csv`, flight audit, manifest | Reusable timezone lookup and timing checks |

The core tables are small enough for teammates to work directly without the raw regional downloads. The rail ZIP is for rerunning routing. Notebook 05 safely expands it and verifies each cached file's checksum. The extracted cache folder can be regenerated locally and is excluded from Git. Raw GTFS, raw airport files, and API tokens remain outside the proposed upload.

## Verification and reproduction

The routing pipeline ran for all core service dates and the September 1 boundary date. It checked scenario-key uniqueness, time ordering, transfer bounds, one-transfer limits, destination stops, and that increasing the minimum transfer allowance never produces a later deadline. Seventy-two representative cases were also checked with an exhaustive train-pair join, independently of the fast sorted transfer join.

A clean-folder reproduction used the shared rail ZIP with no raw feeds. Six representative service dates, including daylight-saving dates, the Caltrain calendar-gap date, and the period boundary, reproduced 648 scenario rows with every column identical. The complete flight timing notebook was also rerun in a separate folder using only the shared original flight CSVs and cleaned timezone lookup. All 244,591 rows matched across every output column, without raw downloads. Notebook code was executed through Python and its saved outputs inspected; a live Jupyter UI was not visually inspected.

`source_manifest.csv` and cached source receipts identify monthly inputs and their SHA-256 fingerprints. `data_bundle_manifest.json` and `flight_timing_manifest.json` record the shared output checksums. The notebook records the runtime and routing parameters. The data guide provides loading examples.

## What the team does next

1. Choose destination and airport-time scenarios, keeping the default 3-minute transfer buffer or evaluating the supplied alternatives.
2. Use verified scheduled timestamps and `transit_service_date` to join flights to destination deadlines. Use `status='available'` for trainable connection scenarios. Resolve or exclude source-coverage gaps explicitly.
3. Calculate allowable delay in minutes from the UTC deadline minus scheduled gate arrival, then subtract the selected gate-to-platform allowance. That allowance includes deplaning and any baggage assumptions.
4. For verified regular arrivals, compare `ARR_DELAY` with the allowable delay to form the observed catch label. Treat cancellations and diversions explicitly. Keep actual timing and delay out of booking-time predictors.
5. Split original flights chronologically before repeating them across destinations or allowance scenarios. Select and calibrate models within 2025, then evaluate once on the 2026 origin-date test file. Only then integrate the predictions and fare comparison into the dashboard.

No models or scenario labels were fitted or generated in this preparation. The remaining work is modeling, scenario design, decision evaluation, and the dashboard, using the shared cleaned data.

## November 27 addition: baggage delivery

Notebook 07 and the preparation and policy files in `data/processed/baggage_inputs/` add a reproducible baggage preparation handoff. All 162,522 source rows are retained with traceable Excel row numbers, normalized labels, parsed timestamps, durations, candidate merge fields, and quality flags. The source covers 2024 and 2025; it does not supply observed 2026 baggage outcomes.

This addition does not change existing flight or transit tables. The next teammate must verify source definitions, resolve duplicate candidate keys, audit the 2025 match coverage, and agree on how to represent passenger baggage time. See [BAGGAGE_CLEANING_REPORT.md](BAGGAGE_CLEANING_REPORT.md) before merging or selecting filters. Actual baggage timestamps cannot be used as booking-time predictors, and any carried-forward baggage estimate for 2026 must be disclosed.

### Recommended baggage duration dataset

Notebook 07 now applies a documented joint-duration policy. Start duration exploration from `data/processed/baggage_inputs/baggage_duration_analysis.csv.gz`. Missing or inconsistent timestamp sequences are held in `baggage_duration_exclusions.csv.gz` with reasons. Long waits remain included. Separate merge-candidate and key-review files preserve the distinction between timing usability and verified flight matching. See BAGGAGE_CLEANING_REPORT.md for the complete output list and remaining definition checks.
