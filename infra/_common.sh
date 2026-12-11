#!/usr/bin/env bash
# Shared helpers: load .env and pick a working Python (Windows Git Bash ships a
# broken `python3` Microsoft Store alias, so fall back to `python`).
set -euo pipefail
if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi
PROJECT_ID="${PROJECT_ID:?Set PROJECT_ID in .env (copy .env.example first)}"
BQ_DATASET="${BQ_DATASET:-dropout_radar_ds}"
BQ_LOCATION="${BQ_LOCATION:-US}"
REGION="${REGION:-us-central1}"
if [[ -z "${PYTHON:-}" ]]; then
  if python3 -c "" >/dev/null 2>&1; then PYTHON=python3; else PYTHON=python; fi
fi
if [[ -x ".venv/Scripts/python.exe" ]]; then PYTHON=".venv/Scripts/python.exe"; fi
if [[ -x ".venv/bin/python" ]]; then PYTHON=".venv/bin/python"; fi
export PYTHON

# render_sql <file>: substitute {{PROJECT_ID}} / {{BQ_DATASET}} placeholders
render_sql() {
  sed -e "s/{{PROJECT_ID}}/${PROJECT_ID}/g" -e "s/{{BQ_DATASET}}/${BQ_DATASET}/g" "$1"
}
