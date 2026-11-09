# Last Transit from SFO

We estimate the chance that a flight delay leaves a traveler too late
to catch the last public transit connection from SFO to their destination.

## Project phases

1. **Model flight delays.** Use `data/processed/sfo_flights_2025.csv` for development and chronological validation. Reserve `data/processed/sfo_flights_2026-01_to_2026-08.csv` for the final flight-delay test.
2. **Evaluate transit connections.** Use all 12 monthly 2025 Regional GTFS feeds for the standard connection backtest. January-only is an optional quick run. Start with direct BART and bus trips, and include Caltrain via Millbrae once its connector and transfer time are verified. The departure cutoff and assumed gate-to-transit time determine how much flight delay the traveler can afford.

## Data

- BTS On-Time Performance provides historical flight arrivals and delays.
- 511 Regional GTFS provides schedules for BART, Caltrain, and buses.
- The standard matched flight-and-transit analysis uses January–December 2025. Store original downloads in `data/raw/`.

### Download the 2025 regional transit schedules

1. Request a free API token from [511 SF Bay](https://511.org/open-data/token).
2. Replace `YOUR_TOKEN` with your own token. The `RG` option selects the regional feed, which includes BART, Caltrain, and bus schedules. 511 provides one historic archive per request, so download each month from `2025-01` through `2025-12` by changing the `historic=YYYY-MM` value. The URL below shows January as an example.

   ```text
   https://api.511.org/transit/datafeeds?api_key=YOUR_TOKEN&operator_id=RG&historic=2025-01
   ```

3. Unzip each download into its own folder, `data/raw/511_regional_gtfs_YYYY-MM/`. For example, January's `stop_times.txt` should be at `data/raw/511_regional_gtfs_2025-01/stop_times.txt`. Check that `stops.txt`, `routes.txt`, `trips.txt`, and `calendar_dates.txt` are present in every monthly folder.

Each teammate should download their own copy. The project owner has downloaded and checked all 12 months locally, but Git ignores `data/raw/` so the large raw feeds are not uploaded to GitHub. The extracted 2025 set uses about 33 GB of disk space; use the optional January-only quick run if you cannot spare that space. Keep your token and any download URL containing it private. [511 Regional GTFS download documentation](https://511.org/open-data/transit)

### Evaluation periods

| Use | Data |
|---|---|
| Flight-model development and chronological validation | 2025 BTS flight records |
| Final flight-delay model test | January–August 2026 BTS flight records; no 2026 transit schedules in the current scope |
| Standard transit-connection backtest | All 12 monthly 2025 regional GTFS feeds |
| Optional quick run | January 2025 GTFS only |

Use chronological, out-of-sample flight predictions for the 2025 connection backtest so an evaluated flight is not scored by a model trained on its outcome. The 2026 flight set evaluates flight-delay prediction only. No 2026 GTFS download is needed for the current project scope.

Match each itinerary to its GTFS service date. For trips around midnight, use full arrival and departure dates and handle GTFS times after `24:00:00`. If a boundary itinerary depends on a service date outside 2025, obtain that adjacent-month archive or exclude the affected boundary case.
