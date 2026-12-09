# Last Connection dashboard overview

## Hosted application

https://sfo-last-connection-dashboard.onrender.com/

The hosted application provides browser access without a local Python installation. The service uses the Render Free compute plan and may require a short startup period after inactivity.

## Components

| File or directory | Purpose |
| --- | --- |
| `dashboard/` | Frontend, Python APIs, integration checks, CSV example and detailed documentation |
| `run_dashboard.py` | Application entry point |
| `requirements-dashboard.txt` | Runtime dependencies using the evaluated model versions |
| `start_dashboard.command` | macOS environment setup and launcher |
| `Dockerfile`, `render.yaml`, `.python-version`, `.dockerignore`, `Procfile` | Cloud deployment configuration |
| `DASHBOARD_HANDOFF.md` | Application overview and hosted URL |

The application uses the repository's existing `modeling/handoff/` model and the flight and destination schedules under `data/processed/`. Model inference does not require training, database reconstruction or API keys.

## Local execution

Run from the repository root using Python 3.12:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dashboard.txt
python run_dashboard.py
```

Open http://127.0.0.1:8765 . On macOS, `bash start_dashboard.command` prepares the environment and starts the application. Detailed platform instructions are in `dashboard/README.md`.

## Demonstration scenario

Use **Reset Berkeley example**: origin LAX, service night 2025-12-01, Downtown Berkeley, airport allowance 30 minutes, transfer buffer 3 minutes and minimum catch estimate 90%.

The recommendation is UA 1299 at $220 with a model probability of approximately 92.64%. Increasing the airport allowance to 50 minutes changes its displayed probability from 92.6% to 92.0%. Ticket and transport prices are editable illustrative assumptions; the schedule dates are historical.

## Decision rules and verification

Equal ticket prices resolve by `flight_id` for the qualifying recommendation, cheapest-ticket rule and sensitivity matrix. If no flight qualifies, the alternative is selected by highest probability, then ticket price and `flight_id`. Identical scheduled arrival times resolve by `flight_id` for the earliest-arrival policy.

With the same frozen predictions and simulated fares, the dashboard selection function agrees with `berkeley_decision_analysis.ipynb` on all 13,947 Berkeley trips. Thirteen sorting and model/data/decision integration checks passed, and the hosted interface was verified using an equal-price regression example.

See `dashboard/VALIDATION_REPORT.md` for recorded results and `dashboard/CARINE_ALIGNMENT_CHECK.json` for the policy-agreement record.

## Deployment

The deployment configuration supports a Python 3.12 service listening on `0.0.0.0:$PORT`, with `/api/health` as its health-check endpoint. The root Dockerfile runs the application from unpacked repository source. A deployed service follows the source repository and branch configured in its hosting settings.

See `dashboard/README.md` for API contracts, supported scenarios, model interpretation and the complete demonstration sequence.
