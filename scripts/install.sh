#!/usr/bin/env bash
set -euo pipefail

PYTHON_BIN="${1:-python3}"
echo "Creating virtual environment in .venv..."
"$PYTHON_BIN" -m venv .venv
source .venv/bin/activate

echo "Installing dependencies..."
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

echo "Building Max for Live device (.maxpat / .amxd)..."
python scripts/build_amxd.py

echo "Setup complete. Start the local engine with: source .venv/bin/activate && python -m engine.main serve"

