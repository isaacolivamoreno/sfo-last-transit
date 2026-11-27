# SFO flight data cleaning report

We combined monthly records from the U.S. Bureau of Transportation Statistics (BTS) into two CSVs of flights scheduled to arrive at San Francisco International Airport. Each row represents one scheduled flight, including flights that were canceled or diverted. The full 2025 file is for model development. The January–August 2026 file is set aside for the final test.

## Source files

- **January 2025:** The team’s nationwide BTS export, saved locally as `data/raw/bts_flights.csv`. It contains 539,747 records before filtering to SFO. [BTS custom download](https://www.transtats.bts.gov/DL_SelectFields.aspx?QO_fu146_anzr=b0-gvzr&gnoyr_VQ=FGJ)
- **February–December 2025 and January–August 2026:** The monthly Reporting Carrier On-Time Performance ZIPs, named `On_Time_Reporting_Carrier_On_Time_Performance_1987_present_<year>_<month>.zip`. Use an unpadded month in the archive name, such as `2025_2`. [BTS monthly archive](https://www.transtats.bts.gov/PREZIP/)

## Cleaning steps

1. **Filter to SFO.** Keep rows whose destination airport code is `SFO`. Retain canceled and diverted flights as distinct outcomes.
2. **Align the columns.** Rename the monthly archive fields to match the January export. For example, `FlightDate` becomes `FL_DATE`, `Reporting_Airline` becomes `OP_UNIQUE_CARRIER`, and `ArrDelay` becomes `ARR_DELAY`. Keep the 12 fields listed below.
3. **Standardize dates and clock times.** Convert flight dates to `YYYY-MM-DD`. Pad populated clock times to four digits, so `730` becomes `0730`. Clock times stay local to their airports. `FL_DATE` refers to the scheduled departure date, which matters when an arrival falls on the following day.
4. **Preserve the observed outcomes.** Keep arrival delays in minutes, with negative values indicating early arrivals. Leave blank delays empty and preserve the cancellation and diversion flags. The two flags explain the missing arrival delays in these files.
5. **Combine and sort by period.** Combine the standardized monthly records into one file per period. Sort by flight date and scheduled local departure time, with origin and flight number as tie breakers.

| Purpose | Columns kept |
|---|---|
| Flight identification and route | `FL_DATE`, `OP_UNIQUE_CARRIER`, `OP_CARRIER_FL_NUM`, `ORIGIN`, `DEST` |
| Scheduled timing | `CRS_DEP_TIME`, `CRS_ARR_TIME`, `CRS_ELAPSED_TIME` |
| Observed outcomes | `ARR_TIME`, `ARR_DELAY`, `CANCELLED`, `DIVERTED` |

## Verification results

| Check | January–December 2025 | January–August 2026 |
|---|---:|---:|
| Scheduled SFO arrivals | 144,519 | 100,072 |
| Calendar dates represented | 365 of 365 | 243 of 243 |
| Regular arrivals with a recorded delay | 143,165 | 98,683 |
| Regular arrivals with a missing delay | 0 | 0 |
| Canceled flights | 1,192 | 1,130 |
| Diverted flights | 162 | 259 |
| Rows headed to another airport | 0 | 0 |
| Extra rows with a repeated flight key | 0 | 0 |

The flight key combines flight date, operating airline, flight number, origin, destination, and scheduled departure time. We also checked that the regular arrivals, cancellations, and diversions add up to each file’s total.

## Using the data in the project

- `sfo_flights_2025.csv` contains January 1 through December 31, 2025. Use chronological splits within this file for model development and validation.
- `sfo_flights_2026-01_to_2026-08.csv` contains January 1 through August 31, 2026. Use it for the final test after choosing the model.
- For the arrival-delay model, use rows with `CANCELLED = 0`, `DIVERTED = 0`, and a recorded `ARR_DELAY`. Use scheduled information for prediction inputs and `ARR_DELAY` as the observed outcome.
- The [January exploration notebook](01_explore_flights.ipynb) shows how to inspect the starter export. The full-period CSVs extend that work with the additional monthly archives.
- The current connection test uses matching historical BART schedules for both January–December 2025 and January–August 2026. Notebook 04 prepares the daily departure deadlines. See [GTFS_CLEANING_REPORT.md](GTFS_CLEANING_REPORT.md) for the cleaning results and model handoff. The flight CSVs retain BTS origin departure dates, so reconstruct full SFO arrival dates before joining schedules.

## Updated destination scope

The dashboard will support cities mapped to specific BART or Caltrain stations, using direct BART journeys or at most one BART-to-BART or Millbrae BART-to-Caltrain transfer. Destination routing will use an adjustable 3-minute transfer buffer, with 5- and 10-minute sensitivity scenarios, to derive the latest feasible SFO departure. Notebook 05 now completes that routing stage. Notebook 06 enriches the original flight CSVs with verified full SFO arrival timestamps and an explicit default service-night date. See DATA_HANDOFF_REPORT.md for the current shared data, checks, and exceptions. See the GTFS cleaning report for implementation status.

## Separate baggage source

The new 2024–2025 baggage source is prepared separately by `07_clean_baggage_delivery.ipynb`. Its outputs are in `data/processed/baggage_inputs/`. No existing flight CSV has been changed or merged. See [BAGGAGE_CLEANING_REPORT.md](BAGGAGE_CLEANING_REPORT.md) for the cleaning audit, candidate merge fields, and unresolved definitions.
