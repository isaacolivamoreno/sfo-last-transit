# Flight Choice and Last Transit Connections from SFO

**IEOR 242A Team Proposal · Fall 2026**  
**Team members:** Isaac Oliva-Moreno, Ruoyu Yan, Yuxin Wu, Carine van Wiechen, Hanle Zhu  
**Proposal date:** November 10, 2026

## 1. Problem and goal

We help travelers choose which flight to book into SFO by balancing airfare against the probability of catching transit that reaches their selected destination station. Travelers enter candidate flights and fares, a supported destination city and station, an airport time allowance, and a minimum acceptable catch probability. The dashboard recommends the cheapest candidate meeting that threshold. If none qualifies, it reports that result and shows the highest-probability option.

The user selects a supported Bay Area city mapped to a specific destination station, such as Berkeley to Downtown Berkeley. Eligible journeys are direct BART, one BART-to-BART transfer, or one BART-to-Caltrain transfer at Millbrae. Each journey permits at most one transfer. Use an adjustable 3-minute minimum between scheduled arrival and connecting departure, and compare 5- and 10-minute buffers in sensitivity analysis. Recommendations end at the displayed destination station.

For each date and destination station, work backward through eligible trains to find the latest SFO BART departure that completes a feasible journey. Connecting trains must actually serve the selected destination. Retain the full itinerary, transfer station, departure and arrival timestamps, and transfer slack so the deadline can be audited. The final output should include one destination-specific deadline per service date, destination station, and transfer-buffer scenario, choosing the latest feasible SFO departure across eligible journeys. Report unavailable journeys explicitly.

## 2. Data

| Source | Period and use |
|---|---|
| Cleaned BTS SFO flight records | 144,519 scheduled flights in 2025 for development and chronological validation |
| Cleaned BTS SFO flight records | 100,072 scheduled flights in January–August 2026 for the held-out test |
| Historical regional GTFS from 511 | Matching monthly 2025 and January–August 2026 schedules to construct destination-specific SFO departure deadlines |
| Traveler and demonstration inputs | Candidate ticket prices, gate-to-platform time, and the probability threshold |

The flight cleaning report documents the existing CSVs. Notebook `04_prepare_bart_model_inputs.ipynb` prepares date-specific BART departures and a last-departure lookup. Its audit and coverage files document what was processed. The GTFS cleaning report explains the schedule interpretation and limitations. These BART outputs are completed preparation. Destination-specific direct routing, BART-to-BART transfer routing, and the full-period BART-to-Caltrain routing still need to be built. Notebook 03 is an initial 2025 Millbrae prototype and requires destination-stop checks before use.

## 3. Prediction target and model plan

For each candidate, allowable delay equals the latest SFO departure that reaches the selected station through an eligible itinerary, minus scheduled gate arrival minus the gate-to-platform allowance. Use full timestamps in SFO local time, preserving GTFS service-day offsets after midnight. Reconstruct scheduled SFO arrival dates from the flight records before joining schedules, because BTS `FL_DATE` is the departure date at the origin.

For completed, non-diverted historical flights, the catch outcome is 1 when observed arrival delay is at most the allowable delay. Cancellation and diversion risks need explicit handling when reporting an overall probability of a successful booking. Airport walking and baggage allowances are documented traveler scenarios.

Compare a historical delay baseline, regularized logistic regression, random forest, and an RBF support-vector classifier with probability calibration where needed. Predictors use booking-time information such as airline, origin, scheduled times, calendar variables, scheduled duration, and the allowable delay. Actual arrivals and realized delays are outcome information.

## 4. Validation and decision evaluation

Use chronological splits within 2025 for preprocessing, tuning, and calibration. Split original flights before expanding threshold or airport-time scenarios so the same flight cannot appear in both training and validation.

Reserve January–August 2026 for final evaluation using the matching 2026 destination-specific deadlines. Evaluate Brier score, log loss, calibration, and discrimination. Also report observed missed-connection rates among recommended flights, the fraction of scenarios with a qualifying option, and airfare differences relative to choosing the cheapest or earliest flight. Candidate comparisons should share an origin, intended SFO arrival night, and airport-time assumptions. Fare comparisons use explicit scenario prices unless historical booking prices are obtained.

Compare recommendations under different minimum catch probabilities, airport-time allowances, and 3-, 5-, and 10-minute transfer buffers. A 90% threshold is illustrative and adjustable. Static GTFS gives scheduled feasibility, so actual BART and Caltrain service disruptions remain a limitation. The predicted probability describes reaching the first SFO train in time for a schedule-feasible itinerary. Actual transfer success can also be affected by transit delays, so the displayed probability must identify that assumption.

## 5. Dashboard

| Traveler input | Displayed result |
|---|---|
| Travel date and supported city/station | Last feasible SFO departure and full direct or one-transfer itinerary |
| Candidate flights and fares | Estimated catch probability and whether each flight qualifies |
| Gate-to-platform allowance and baggage scenario | Allowable delay and sensitivity to the allowance |
| Adjustable transfer buffer | Transfer station, connection time, and sensitivity |
| Minimum catch probability | Cheapest qualifying option, or an explicit no-qualifying-option result |

For example, with a 90% threshold, recommend a $210 flight with a 94% catch probability over a $180 flight with an 82% probability. Candidate flights and prices may be entered manually for the proof of concept.

## 6. Work plan

The workstream owners below follow the team's latest assignments. Each member will review another workstream.

| Workstream | Deliverable | Owner |
|---|---|---|
| Flight data | Arrival-date reconstruction, outcome handling, and chronological splits | Isaac Oliva-Moreno |
| Transit data | City-to-station mapping, direct journeys, BART-to-BART and Millbrae BART-to-Caltrain routing, date coverage, and deadline checks | Yuxin Wu |
| Prediction | Baselines, model comparison, calibration, and held-out evaluation | Hanle Zhu |
| Decision analysis | Recommendation backtests and sensitivity analysis | Carine van Wiechen |
| Prototype | Dashboard integration, reproducibility instructions, and demonstration | Ruoyu Yan |

Complete data preparation first, then compare models, evaluate the held-out set, and integrate the dashboard. Confirm course submission dates against the assignment instructions.

## 7. AI use and sources

OpenAI Codex assisted with drafting, local data inspection, and data preparation. The team will review the text, calculations, source interpretations, and generated code and take responsibility for the submitted work.

- [BTS Reporting Carrier On-Time Performance](https://transtats.bts.gov/Fields.asp?gnoyr_VQ=FGJ)
- [511 historical regional GTFS](https://511.org/open-data/transit)
- [GTFS Schedule Reference](https://gtfs.org/documentation/schedule/reference/)
