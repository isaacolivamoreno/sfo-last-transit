# Flight Choice and Last Transit Connections from SFO

**IEOR 242A Team Proposal · Fall 2026**  
**Team members:** Isaac Olivia-Moreno, Ruoyu Yan, Yuxin Wu, Carine van Wiechen, Hanle Zhu  
**Proposal deadline:** November 10, 2026

## 1. Problem and Project Goals

We will help travelers decide whether a cheaper, later flight into SFO is worth the risk of missing public transportation and paying for rideshare.

- **Intended users:** Travelers comparing candidate flights arriving at SFO.
- **Prediction:** The probability of missing the last usable public transit connection; its complement is the probability of catching it.
- **Decision:** Which flight and transit itinerary offers the lowest expected total monetary cost.
- **Scope:** Selected destinations reachable by one BART, Caltrain, or bus ride. Airport access to Caltrain at Millbrae is an explicit exception: we will include the connector schedule, interchange time, and fare. Other transfers and overnight routes are excluded.
- **Comparison endpoint:** The destination transit stop, so transit and rideshare costs cover the same journey.

## 2. Data and Feasibility

### Data already accessed and inspected

| Source | Inspection findings | Main uses |
|---|---|---|
| BTS flight data, January 2025 | 539,747 records and 18 fields; 10,832 SFO arrivals across 9 carriers and 74 origins | Flight features and historical outcome labels |
| Regional GTFS, January 2025 | 688 routes, 205,561 trips, and 7,006,308 stop-time records | Date-specific routes, boarding stops, and last usable departures |

**Flight feasibility checks**

- Excluding 94 cancellations and 6 diversions leaves **10,732 completed, non-diverted SFO arrivals**.
- These records have no missing actual arrival times or arrival delays; **3,803** are scheduled at or after 18:00.
- No exact duplicate SFO rows were found.
- Available variables include carrier, flight number, origin, scheduled departure and arrival, actual arrival, signed arrival delay, and scheduled elapsed time.

**Transit preparation and remaining checks**

- Join `trips`, `stop_times`, `stops`, `routes`, and `calendar_dates` to identify active trips, boarding permissions, and downstream destination stops.
- Verify Caltrain connections through Millbrae; do not treat Caltrain as departing directly from SFO.
- Handle GTFS times beyond `24:00`, flight arrival dates, and time zones; manually check sample itineraries.
- Check eligible destination coverage and the proportion of missed connections after constructing labels.
- Fare quotes and individual baggage times are absent. Costs will be user inputs or documented scenarios; transfer times will be explicit assumptions.
- One month supports an initial experiment but limits seasonal conclusions. More matched flight/GTFS months are a contingency if available.

## 3. Prediction Task and Models

### Constructing the target

Each record represents one historical flight paired with a destination, service date, and baggage scenario. All arrival and boarding date-times will use the SFO local time zone, with full dates to handle midnight correctly.

| Variable name | Definition and unit | Role |
|---|---|---|
| `scheduled_gate_arrival_datetime` | Scheduled date and time the flight reaches its gate at SFO | Booking-time information; used to construct the time allowance |
| `actual_gate_arrival_datetime` | Historical actual date and time the flight reaches its gate at SFO | Label construction only; never a predictor |
| `has_checked_baggage` | Baggage scenario: 1 = checked baggage; 0 = no checked baggage | User input determining the transfer-time assumption |
| `gate_to_transit_boarding_minutes` | Assumed total minutes to deplane, collect baggage if applicable, and reach the first SFO transit boarding location | Scenario input used to construct the time allowance and label |
| `last_feasible_sfo_departure_datetime` | Last scheduled departure from SFO that can reach the selected destination using the permitted itinerary | Derived from the transit schedule and service date |
| `transit_boarding_buffer_minutes` | Extra minutes required to be at the boarding location before departure | Adjustable scenario assumption |
| `latest_safe_boarding_datetime` | Last feasible SFO departure minus the boarding buffer | Derived cutoff used to construct the time allowance and label |
| `allowable_flight_arrival_delay_minutes` | Latest safe boarding time minus scheduled gate arrival time and gate-to-boarding duration, expressed in minutes | **Constructed model feature**; may be negative |
| `miss_last_transit_connection` | 1 if actual gate arrival plus gate-to-boarding duration exceeds the latest safe boarding time; otherwise 0 | **Binary target** under the specified scenario |
| `predicted_miss_connection_probability` | Model-estimated probability of missing the selected connection, from 0 to 1 | Prediction used in the cost calculation |

The construction follows three steps:

1. **Latest safe boarding time** = last feasible SFO departure − boarding buffer.
2. **Allowable flight arrival delay** = latest safe boarding time − scheduled gate arrival time − gate-to-boarding duration.
3. **Missed-connection label** = 1 if actual gate arrival time + gate-to-boarding duration > latest safe boarding time; otherwise 0.

- For Caltrain, derive `last_feasible_sfo_departure_datetime` by working backward from the onward train to the latest feasible SFO connector, including an interchange buffer at Millbrae. That interchange buffer is separate from the SFO boarding buffer.
- Initially, checked baggage adds an **assumed 20 minutes** to `gate_to_transit_boarding_minutes`. Generate both baggage scenarios and vary this assumption in sensitivity analysis.
- The unified binary model estimates `predicted_miss_connection_probability` from booking-time flight features and `allowable_flight_arrival_delay_minutes`. Baggage affects the prediction through this time allowance; it does not require a separate baggage predictor.
- **Predicted catch probability** = 1 − `predicted_miss_connection_probability`. No separate point prediction of delay is required.

### Features and model comparison

- **Predictors:** Carrier, origin, scheduled times, calendar features, scheduled elapsed time, and `allowable_flight_arrival_delay_minutes`. Retain flight number only if sample support and validation justify it.
- **Information timing:** Use only booking-time information. Actual arrival, realized delay, and post-booking weather outcomes cannot be predictors.
- **Simple baseline:** Training-set proportion of flights whose arrival delay exceeds `allowable_flight_arrival_delay_minutes`.
- **Three model types:** Regularized logistic regression, random forest, and an RBF support-vector classifier, with validation-based probability calibration where needed.

### Evaluation

- Split original flights chronologically into training, validation, and test sets **before** generating destination/baggage scenarios.
- Keep all scenarios of a flight in the same split; fit preprocessing, tuning, and calibration without using the test set.
- Evaluate **Brier score, log loss, calibration plots, and discrimination**, including checks by origin, time buffer, and baggage scenario.
- Check that increased transfer time does not reduce predicted risk.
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
- Assume travelers take the selected itinerary when feasible and rideshare otherwise.
- Compare other eligible itineraries as separate options; do not assume their failure probabilities are independent.
- Keep optional inconvenience penalties separate from monetary costs.

### Decision evaluation

- Form candidate flight pairs sharing an origin and departure date, both arriving at SFO.
- Compare model-based choices against **always choosing the cheaper flight** and **always choosing the earlier-arriving flight**.
- Use identical assumed airfare differences and rideshare prices across models and policies; historical labels determine simulated transport costs.
- Report average total cost, rideshare frequency, expensive outcomes, and uncertainty grouped by date.
- Interpret results as **scenario-based backtests**, not demonstrated savings for real travelers.

### Sensitivity and limitations

- Vary fare savings, rideshare prices, baggage/transfer times, boarding buffers, and plausible probability error.
- Identify break-even fare differences and when recommendations reverse.
- Static GTFS describes scheduled service, not actual transit disruptions.
- Predictions are conditional on flight completion without diversion; cancellation and diversion costs are excluded.
- One-month coverage, uncertain baggage time, weather, correlated delays, and traveler risk preferences limit conclusions. Predictive associations will not be interpreted causally.

## 5. Interactive Dashboard

| User controls | Dashboard outputs |
|---|---|
| Supported destination and service date | Itinerary and last feasible SFO departure |
| Candidate flights and airfare | Time buffers and catch/miss probabilities |
| Baggage option and transfer-time assumptions | Transit fare and expected total cost |
| Rideshare cost estimate | Preferred option and break-even sensitivity view |

The prototype will run locally and clearly label the January 2025 data as a historical demonstration. Assumed costs, transfer times, excluded overnight services, and missing real-time disruption information will be visible.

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
| November 11–15 | Finalize data joins, labels, and baselines |
| November 16–24 | Attend TA check-in and compare models |
| November 25–December 6 | Complete backtests, sensitivity analysis, and dashboard; prepare for earliest presentation window |
| December 18 | Submit final report, code, prototype, and run instructions |

**Contingencies:** If labels are sparse, narrow destinations, pool sparse categories, or obtain more matched months. If Caltrain connections cannot be verified, begin with direct BART/bus routes and discuss the scope change with course staff.

## 7. AI Use

OpenAI Codex assisted with drafting, local data inspection, and methodological planning. The team will verify the final text, calculations, source interpretations, and generated code and take responsibility for the submitted work.

## References

1. [BTS Reporting Carrier On-Time Performance field definitions](https://transtats.bts.gov/Fields.asp?gnoyr_VQ=FGJ)
2. [511 SF Bay Transit Data and historical regional GTFS](https://511.org/open-data/transit)
3. [GTFS Schedule Reference](https://gtfs.org/documentation/schedule/reference/)
4. [Caltrain Bay Area Airports information](https://www.caltrain.com/rider-information/bay-area-airports-caltrain)
