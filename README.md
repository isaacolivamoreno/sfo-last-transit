# Last Transit from SFO

We estimate the chance that a flight delay leaves a traveler too late
to catch the last public transit connection from SFO to their destination.

## Project phases

1. **Model flight delays.** Use `data/processed/sfo_flights_2025.csv` for development and chronological validation. Reserve `data/processed/sfo_flights_2026-01_to_2026-08.csv` for the final flight-delay test.
2. **Apply the model to the trip home.** Use January 2025 Regional GTFS to find the last feasible departure from SFO for a selected destination. Start with direct BART and bus trips, and include a Caltrain trip via Millbrae once its connector and transfer time are verified. The departure cutoff and assumed time from the gate to transit determine how much flight delay the traveler can afford.

## Data

- BTS On-Time Performance provides historical flight arrivals and delays.
- 511 Regional GTFS provides schedules for BART, Caltrain, and buses.
- The matched flight-and-transit pilot uses January 2025. Store original downloads in `data/raw/`.

### Download the January 2025 regional transit schedules

1. Request a free API token from [511 SF Bay](https://511.org/open-data/token).
2. Replace `YOUR_TOKEN` in the URL below with your own token and open the resulting URL in your browser. The `RG` option selects the regional feed, which includes BART, Caltrain, and bus schedules. The `historic=2025-01` option matches the flight data used in the January connection pilot.

   ```text
   https://api.511.org/transit/datafeeds?api_key=YOUR_TOKEN&operator_id=RG&historic=2025-01
   ```

3. Unzip the download and put the extracted files directly inside `data/raw/511_regional_gtfs_2025-01/` in your local clone. For example, `stop_times.txt` should be at `data/raw/511_regional_gtfs_2025-01/stop_times.txt`. Check that `stops.txt`, `routes.txt`, `trips.txt`, and `calendar_dates.txt` are alongside it.

Each teammate can download their own copy. Git ignores `data/raw/`. Keep your token and any download URL containing it private. [511 Regional GTFS download documentation](https://511.org/open-data/transit)

### Match transit schedules to the evaluation period

| Use | GTFS months to download |
|---|---|
| January connection pilot | `2025-01` |
| Connection backtest across all of 2025 | `2025-01` through `2025-12` |
| Connection backtest on the 2026 flight test set | `2026-01` through `2026-08` |

Download one archive per month by changing the `historic` value in the URL above. Extract each archive into its own `data/raw/511_regional_gtfs_YYYY-MM/` folder. The January 2025 archive is already available locally on the project owner's machine. A full 2025 connection backtest requires 11 additional archives, and the 2026 connection backtest requires eight.

The flight-delay model can train and validate on the 2025 BTS file and be tested on the January–August 2026 BTS file using recorded delays. Matching GTFS is needed when the evaluation uses actual schedule cutoffs to construct missed-connection labels.

Match each itinerary to its GTFS service date. For trips around midnight, use full arrival and departure dates and handle GTFS times after `24:00:00`. Include the adjacent month’s archive when a boundary itinerary uses its service dates.
