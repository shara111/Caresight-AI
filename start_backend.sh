#!/bin/bash
# Sets up the backend on first run, then starts it on http://localhost:8000
set -e
cd "$(dirname "$0")/backend"
if [ ! -f .venv/.ready ]; then
  "${PYTHON:-python3.11}" -m venv .venv
  .venv/bin/python -m pip install -r requirements.txt
  touch .venv/.ready
fi
.venv/bin/python -m ml.download --pose-only
exec .venv/bin/python run.py
