#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
if ! .venv/bin/python -c 'from importlib.metadata import version; assert all(version(k)==v for k,v in [("numpy","2.3.5"),("pandas","2.2.3"),("scikit-learn","1.9.1"),("joblib","1.6.0")])' 2>/dev/null; then
  .venv/bin/python -m pip install -r requirements-dashboard.txt
fi
.venv/bin/python run_dashboard.py "$@"
