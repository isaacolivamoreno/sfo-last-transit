# Last Connection dashboard

Owner: Ruoyu Yan · IEOR 242A Team 15 · Prototype integration

## Run locally

Python 3.12 is recommended for the evaluated model environment.
Run from the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dashboard.txt
python run_dashboard.py
```

Windows: activate with `.venv\Scripts\activate` instead. Open
<http://127.0.0.1:8765>. Stop with Ctrl+C. If occupied, run
`python run_dashboard.py --port 8766`. The default server binds to localhost.
No database rebuild, notebook execution, GTFS download or API key is needed.
All frontend assets are local. Once dependencies are installed, runtime is offline.
The evaluated numpy/pandas/scikit-learn/joblib versions are checked at startup.

## Two-minute demonstration

1. Start with **Reset Berkeley example**. Origin LAX; service night December 1,
   2025; endpoint Downtown Berkeley; airport allowance 30 min; transfer buffer
   3 min; threshold 90%.
2. Three real historical scheduled flights are paired with explicitly illustrative
   ticket prices: SkyWest OO 6260 ($260), United UA 1299 ($220), United UA 2056
   ($165). Frozen model estimates are approximately 95.36%, 92.64%, and 77.21%.
   The rule selects UA 1299: the cheapest qualifying ticket, $55 above the cheapest
   candidate. These probabilities are model estimates, not guarantees.
3. Inspect the **00:00 departure on December 2**, associated with December 1's
   service night. Follow Yellow-N to MacArthur, then Orange-N to Downtown Berkeley.
   The route displays 3 min wait, 3 min required buffer, and 0 min spare.
4. Change the airport allowance to 50 min. The same train deadline leaves each
   flight 20 fewer minutes of allowable arrival delay. No retraining runs.
5. Return to 30 min; change the transfer buffer to 5 or 10 min. The backend looks up
   the actual matching route, rather than subtracting a buffer from the old route.
   On this night, the SFO departure becomes 23:50 and the transfer station changes.
6. Set the threshold to 99.9%. The banner explicitly reports **no qualifying
   option**. The highest-probability alternative is shown with an unmet threshold;
   it is never described as a qualifying recommendation.
7. Edit ticket prices; choose more flights; compare the decision policies. Adjust
   transit fare and fallback rideshare cost. These prices are scenario inputs, not
   historical ticket observations or live quotes.
8. Download the comparison CSV, which preserves timing assumptions, model checksum,
   prices, selected alternative and threshold status. Reset restores the demo.

For a missing-data demonstration, choose Palo Alto and January 27, 2025.
The known Caltrain calendar gap is displayed without a probability. It is not
encoded as a failed connection.

## Implemented functionality

- Same-origin, same-service-night candidate selection from verified schedules;
  add/remove candidates and edit prices. Direct flights to SFO from the supplied
  BTS schedule only; no live flight search or international-flight claim.
- Four model-validated endpoint stations, not all 36 stations in the transit catalog.
- Date-specific direct / one-transfer itineraries, including UTC-derived allowances,
  explicit local dates after midnight, train times and interchange slack.
- Primary rule: least expensive **ticket** with p(catch) at least the requested
  threshold. Equal ticket prices are resolved by stable flight ID, consistent with
  `berkeley_decision_analysis.ipynb`. If none qualifies,
  explicitly show no qualifying option and the highest-probability alternative
  (ticket price, then flight ID break probability ties).
- Four policy comparisons: cheapest ticket, earliest arrival, probability rule,
  and lowest conditional expected cost. Expected cost = ticket + p × transit fare
  + (1 − p) × rideshare cost. The last rule does not replace the primary rule.
  Earliest-arrival ties use flight ID; lowest-expected-cost ties use ticket price
  and then flight ID. The same price/ID order is used in the sensitivity matrix.
- Sensitivity matrix for every validated combination at the chosen station.
- Import candidate-price CSVs with `flight_id,ticket_price_usd`. Import replaces
  candidate selection; IDs must match the selected origin and service night.
- Comparison export includes model hash, conditional scope and price provenance.
- Responsive layout, accessible inputs/dialogs, loading/empty/error states, and
  cancellation of superseded requests.

## Scope and interpretation

Read `modeling/handoff/README.md` and `modeling/handoff/RELIABILITY_NOTES.md`. The model's manifest
is the authority for supported scenarios. All four stations allow airport time
30/50 min with a 3 min transfer buffer. Berkeley additionally permits a 5/10 min
buffer with airport time 30 min. Arbitrary slider scenarios are not advertised.

These are conditional estimates for verified regular arrivals and scheduled
transit. They exclude cancellation/diversion and real train disruption risk.
They cannot be read as unconditional booking-success probabilities. The 50 min
scenario adds a hypothetical 20 min; it does not estimate a measured baggage wait.
The endpoint is the station, not the traveler's front door. Costs are illustrative
and editable; no airfare, transit fare or rideshare quote service is connected.

The supplied schedules cover 2025 and Jan–Aug 2026, including boundary service
nights. This is a historical prototype, not a live journey planner. The data team's
04:00 SFO service-night boundary is retained. Origin `FL_DATE` is never treated
as the SFO arrival date. Allowances use timezone-aware UTC timestamps.

The frozen model has known local overconfidence. The interface links to the
85–90% and 95–99% band results reported in the model documentation. No model
fitting, calibration or model selection uses 2026 outcomes. The app reads only an
explicit allowlist of booking and verified-schedule fields, including in 2026.

## Source files and API

| File | Purpose |
| --- | --- |
| `dashboard/core.py` | Schedule lookup, model contract, validation, decision rules |
| `dashboard/app.py` | Standard-library HTTP server and static asset delivery |
| `dashboard/static/index.html` | Page, controls and accessible dialogs |
| `dashboard/static/style.css` | Responsive layout, no external fonts/assets |
| `dashboard/static/app.js` | Interactions, price import, export, request state |
| `dashboard/test_dashboard.py` | Integration, edge cases and API checks |
| `run_dashboard.py` | Root launcher |
| `requirements-dashboard.txt` | References unchanged model dependency pins |

`GET /api/meta` lists validated scenarios, covered service nights and origins.
`GET /api/flights?service_date=2025-12-01&origin=LAX` returns booking-only schedules.
`POST /api/evaluate` accepts:

```json
{
  "service_date": "2025-12-01",
  "origin": "LAX",
  "destination_id": "BA:downtownberkeley",
  "gate_to_platform_minutes": 30,
  "minimum_transfer_minutes": 3,
  "minimum_probability": 0.9,
  "transit_fare_usd": 12.5,
  "rideshare_cost_usd": 95,
  "candidates": [
    {"flight_id": "0cb0888209b524cf099f", "ticket_price_usd": 260},
    {"flight_id": "f3164a390c7fcccdd9bd", "ticket_price_usd": 220},
    {"flight_id": "ef0766232f987780119e", "ticket_price_usd": 165}
  ]
}
```

Response includes itinerary, flight probabilities/allowances, decision and its
explicit threshold status, policy comparisons, sensitivity and model hash.
`status: unavailable` has no scores or recommendation. Invalid scenarios, mixed
origin/nights, duplicate IDs, invalid prices and missing fields return HTTP 400.

Inputs read from the unchanged repository:

- `data/processed/flight_timing_inputs/*_with_timestamps.csv.gz` (booking allowlist)
- `data/processed/destination_model_inputs/destination_catalog.csv`
- `data/processed/destination_model_inputs/destination_deadlines.csv.gz`
- `modeling/handoff/` (unchanged; all wrapper/class files remain together)

## Verification

```bash
python -m unittest dashboard.test_dashboard -v
python modeling/test_handoff.py
```

Integration tests cover frozen reference predictions (1e-12 tolerance), absence
of outcome fields, primary/fallback policy, after-midnight dates, airport allowance
monotonicity, buffer-dependent routes, all ten manifest scenarios, mixed-candidate
rejection, missing Caltrain coverage, expected costs, and HTTP validation.

Optional browser smoke check (Playwright is a development-only dependency):

```bash
python -m pip install playwright
python -m playwright install chromium
python -m dashboard.browser_smoke
```

The browser check covers the default recommendation, no-qualifier behavior,
editable prices, route changes, candidate selection, CSV import/export, schedule
gaps, invalid-input recovery, four viewport widths, and the reliability dialog.
It starts and stops its own temporary server; it does not require the launcher
to be running. A system Chromium can be supplied with `--chromium /path/to/binary`.
