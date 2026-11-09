# Flight Choice and Last Transit Connections from SFO

**IEOR 242A Team Proposal · Fall 2026**  
**Team members:** Isaac Oliva-Moreno, Ruoyu Yan, Yuxin Wu, Carine van Wiechen, Hanle Zhu  
**Proposal deadline:** November 10, 2026

## 1. Problem and Project Goals

We will help travelers decide whether a cheaper, later flight into SFO is worth the risk of missing public transportation and paying for rideshare.

- **Intended users:** Travelers comparing candidate flights arriving at SFO.
- **Prediction:** The probability that an arriving flight leaves too little time to catch the last feasible departure for a selected itinerary.
- **Decision:** Which flight and transit itinerary offers the lowest expected total monetary cost.
- **Scope:** The standard 2025 backtest covers selected destinations served by direct BART or bus trips from SFO. We will include trips via Caltrain once we verify the SFO connector to Millbrae, its interchange time, and the combined fare; this is the only transfer in scope. Overnight routes are excluded. A January-only run is an optional quick pilot.
- **Comparison endpoint:** The destination transit stop, so transit and rideshare costs cover the same journey.

**Build sequence.** First, develop and validate the BTS flight-delay model with chronological splits in 2025, then evaluate flight-delay prediction on January–August 2026. Separately, use all 12 monthly 2025 transit schedules to construct connection scenarios and evaluate missed-connection probabilities using out-of-sample flight predictions. January-only is an optional quick run.

## 2. Data and Feasibility

### Data already accessed and inspected

| Source | Inspection findings | Main uses |
|---|---|---|
| BTS nationwide export, January 2025 pilot | 539,747 records and 18 fields; 10,832 SFO arrivals across 9 carriers and 74 origins | Flight features and historical outcome labels |
| Cleaned BTS data, January–December 2025 | 144,519 scheduled SFO arrivals, including 143,165 regular arrivals with recorded delays | Model development and chronological validation |
| Cleaned BTS data, January–August 2026 | 100,072 scheduled SFO arrivals, including 98,683 regular arrivals with recorded delays | Final flight-delay evaluation |
| Regional GTFS, January–December 2025 | 12 monthly historical feeds downloaded and checked locally; the January feed has 688 routes, 205,561 trips, and 7,006,308 stop-time records | Date-specific routes, boarding stops, and last usable departures across 2025 |

**January 2025 sample flight checks**

- Excluding 94 cancellations and 6 diversions leaves **10,732 completed, non-diverted SFO arrivals**.
- These records have no missing actual arrival times or arrival delays; **3,803** are scheduled at or after 18:00.
- No exact duplicate SFO rows were found.
- Available variables include carrier, flight number, origin, scheduled departure and arrival, actual arrival, signed arrival delay, and scheduled elapsed time.

**Transit preparation and remaining checks**

- Join `trips`, `stop_times`, `stops`, `routes`, and `calendar_dates` to identify active trips, boarding permissions, and downstream destination stops.
- Verify Caltrain connections through Millbrae; do not treat Caltrain as departing directly from SFO.
- Handle GTFS times beyond `24:00`, flight arrival dates, and time zones; manually check sample itineraries.
- Check eligible destination coverage and the proportion of missed connections after constructing labels.
- The project data contains flight and transit timing. Traveler baggage status, baggage pickup time, and fares are supplied through traveler inputs or documented scenario assumptions.
- We have full-year 2025 flight records and all 12 matching 2025 historical GTFS feeds. The January subset remains available as an optional quick run. January–August 2026 is reserved for the flight-delay test only, so 2026 GTFS is outside the current scope. See the [data cleaning report](DATA_CLEANING_REPORT.md) for the flight file checks.

## 3. Prediction Task and Models

### Constructing the target

For flight-model training, each example pairs a historical flight with a prespecified delay threshold in minutes. The target is 1 when the recorded signed arrival delay exceeds that threshold and 0 otherwise. This uses the full 2025 flight dataset without requiring a transit itinerary for every training flight. For the connection backtest, each example pairs a flight with a selected itinerary and baggage scenario. Use full date-times in SFO local time to handle midnight and GTFS service-day offsets.

| Variable name | Definition and unit | Role |
|---|---|---|
| `scheduled_gate_arrival_datetime` | Scheduled date and time the flight reaches its gate at SFO | Booking-time information; used to construct the time allowance |
| `actual_gate_arrival_datetime` | Historical actual date and time the flight reaches its gate at SFO | Observed outcome for connection backtests |
| `has_checked_baggage` | Traveler-selected scenario: checked bag or carry-on only | Dashboard input used to adjust the gate-to-transit time |
| `gate_to_transit_boarding_minutes` | Assumed total minutes to deplane, collect baggage if applicable, and reach the first SFO transit boarding location | Scenario input used to construct the time allowance and label |
| `last_feasible_sfo_departure_datetime` | Last scheduled departure from SFO that can reach the selected destination using the permitted itinerary | Derived from the transit schedule and service date |
| `transit_boarding_buffer_minutes` | Extra minutes required to be at the boarding location before departure | Adjustable scenario assumption |
| `latest_safe_boarding_datetime` | Last feasible SFO departure minus the boarding buffer | Derived cutoff used to construct the time allowance and label |
| `allowable_flight_arrival_delay_minutes` | Latest safe boarding time minus scheduled gate arrival time and gate-to-boarding duration, expressed in minutes | Delay threshold supplied to the model; can be negative |
| `miss_last_transit_connection` | 1 if actual gate arrival plus gate-to-boarding duration exceeds the latest safe boarding time; otherwise 0 | Observed outcome for the scenario backtest |
| `predicted_miss_connection_probability` | Model-estimated probability of missing the selected connection, from 0 to 1 | Prediction used in the cost calculation |

The construction follows three steps:

1. **Latest safe boarding time** = last feasible SFO departure − boarding buffer.
2. **Allowable flight arrival delay** = latest safe boarding time − scheduled gate arrival time − gate-to-boarding duration.
3. **Missed-connection label** = 1 if actual gate arrival time + gate-to-boarding duration > latest safe boarding time; otherwise 0.

- For Caltrain, derive `last_feasible_sfo_departure_datetime` by working backward from the onward train to the latest feasible SFO connector, including an interchange buffer at Millbrae. That interchange buffer is separate from the SFO boarding buffer.
- For the checked-bag scenario, start with an **illustrative 20-minute pickup allowance** added to `gate_to_transit_boarding_minutes`. Let travelers adjust the allowance, and compare both baggage scenarios in sensitivity analysis.
- The classifier estimates the probability that flight delay exceeds each threshold. The dashboard evaluates that probability at the itinerary’s allowable delay, including the assumed time for checked baggage. If the selected itinerary has no scheduled departure on that service date, show it as unavailable.
- **Predicted catch probability** = 1 − `predicted_miss_connection_probability`. No separate point prediction of delay is required.

### Features and model comparison

- **Column names:** The cleaned CSVs retain their existing BTS column names. The modeling notebook will document how source columns such as `CRS_ARR_TIME` (scheduled arrival clock time) and `ARR_DELAY` (observed arrival delay in minutes) map to readable Python variables. Derived fields such as `allowable_flight_arrival_delay_minutes` are calculated in the notebook.
- **Predictors:** Carrier, origin, scheduled times, calendar features, scheduled elapsed time, and `allowable_flight_arrival_delay_minutes`. Retain flight number only if sample support and validation justify it.
- **Information timing:** Use booking-time flight information and the delay threshold as model inputs. Actual arrival and realized delay define historical outcomes. Baggage status affects the model input only through the scenario’s allowable delay.
- **Simple baseline:** Training-set proportion of flights whose arrival delay exceeds `allowable_flight_arrival_delay_minutes`.
- **Three model types:** Regularized logistic regression, random forest, and an RBF support-vector classifier, with validation-based probability calibration where needed.

### Evaluation

- Use chronological training and validation splits within 2025. Reserve January–August 2026 for final flight-delay evaluation. Split original flights before expanding them into threshold or itinerary scenarios, keeping all examples from a flight together.
- Fit preprocessing, tuning, and probability calibration using the 2025 development data. Evaluate **Brier score, log loss, calibration, and discrimination** on held-out flights and comparable delay thresholds.
- Make the final probabilities nonincreasing as allowable delay grows. If grid predictions violate that ordering, apply a monotone adjustment across the grid and evaluate the adjusted probabilities. A longer gate-to-transit time should increase or leave unchanged the predicted miss risk.
- Use the full 2025 GTFS set for the standard connection backtest. Generate chronological out-of-sample predictions for evaluated 2025 flights so each flight is scored by a model not trained on its outcome. January-only remains an optional quick run. The 2026 test evaluates flight-delay prediction only.
- Select models based on probability quality, stability, interpretability, and decision costs.

## 4. Decision Analysis and Robustness

### Objective and policy

For each flight and preselected transit itinerary:

| Variable name | Definition and unit |
|---|---|
| `flight_ticket_price_usd` | Price of the candidate flight in US dollars; user input or scenario value |
| `public_transit_itinerary_fare_usd` | Total fare for the selected itinerary in US dollars, including any Caltrain connector fare |
| `fallback_rideshare_cost_usd` | Assumed rideshare cost from SFO to the same destination stop in US dollars |
| `expected_total_trip_cost_usd` | Airfare plus probability-weighted ground transportation cost in US dollars |

**Expected total trip cost = flight ticket price + (1 − predicted miss-connection probability) × public transit itinerary fare + predicted miss-connection probability × fallback rideshare cost.**

- Include any Caltrain connector fare in transit cost.
- For each selected itinerary, assume the traveler takes it when feasible and uses a rideshare otherwise. A later bus or train on another itinerary can be evaluated as a separate option.
- Compare other eligible itineraries as separate options; do not assume their failure probabilities are independent.
- Keep optional inconvenience penalties separate from monetary costs.

### Decision evaluation

- Form candidate flight pairs sharing an origin and departure date and serving the same SFO arrival night. Compare the same destination and baggage assumptions across options.
- Compare model-based choices against **always choosing the cheaper flight** and **always choosing the earlier-arriving flight**.
- Use identical assumed airfare differences and rideshare prices across models and policies; historical labels determine simulated transport costs.
- Report average total cost, rideshare frequency, expensive outcomes, and uncertainty grouped by date.
- Interpret results as **scenario-based backtests**, not demonstrated savings for real travelers.

### Sensitivity and limitations

- Vary fare savings, rideshare prices, baggage/transfer times, boarding buffers, and plausible probability error.
- Identify break-even fare differences and when recommendations reverse.
- Static GTFS describes scheduled service, not actual transit disruptions.
- Predictions are conditional on flight completion without diversion; cancellation and diversion costs are excluded.
- Static historical GTFS does not capture actual transit disruptions; 2026 transit connections are outside scope. Uncertain baggage time, weather, correlated delays, and traveler risk preferences also limit the analysis. Predictive associations will not be interpreted causally.

## 5. Interactive Dashboard

| User controls | Dashboard outputs |
|---|---|
| Supported destination and service date | Itinerary and last feasible SFO departure |
| Candidate flights and airfare | Time buffers and catch/miss probabilities |
| Baggage option and transfer-time assumptions | Transit fare and expected total cost |
| Rideshare cost estimate | Preferred option and break-even sensitivity view |

The prototype will run locally and clearly label the 2025 data as a historical backtest. January-only is available as a quick run. Assumed costs, transfer times, excluded overnight services, and missing real-time disruption information will be visible.

## 6. Work Plan and Responsibilities

Individual owners remain unassigned. Each member will review a second workstream and prepare to explain the overall project.

| Workstream | Initial responsibility | Owner |
|---|---|---|
| Flight data | Audit, arrival dates, features, and chronological splits | TBD |
| Transit data | GTFS itineraries, Caltrain access, and cutoffs | TBD |
| Prediction | Baselines, model comparison, and calibration | TBD |
| Decision analysis | Cost policies, backtests, and robustness | TBD |
| Prototype and integration | Dashboard, reproducibility, and submission editing | TBD |

| Date | Milestone |
|---|---|
| November 10 | Submit proposal and assign owners |
| November 11–15 | Prepare flight features, delay thresholds, and baselines |
| November 16–24 | Attend TA check-in, compare flight models, and verify sample 2025 transit itineraries |
| November 25–December 6 | Complete the held-out flight test, full-year 2025 connection backtest, sensitivity analysis, and dashboard |
| December 18 | Submit final report, code, prototype, and run instructions |

**Contingencies:** If labels are sparse, narrow destinations or pool sparse categories. If Caltrain connections cannot be verified, begin with direct BART/bus routes and discuss the scope change with course staff.

## 7. AI Use

OpenAI Codex assisted with drafting, local data inspection, and methodological planning. The team will verify the final text, calculations, source interpretations, and generated code and take responsibility for the submitted work.

## References

1. [BTS Reporting Carrier On-Time Performance field definitions](https://transtats.bts.gov/Fields.asp?gnoyr_VQ=FGJ)
2. [511 SF Bay Transit Data and historical regional GTFS](https://511.org/open-data/transit)
3. [GTFS Schedule Reference](https://gtfs.org/documentation/schedule/reference/)
4. [Caltrain Bay Area Airports information](https://www.caltrain.com/rider-information/bay-area-airports-caltrain)
