#!/bin/bash
# Double-click this file in Finder to run the whole CAMS test campaign on macOS.
cd "$(dirname "$0")" || exit 1

if [ ! -x .venv/bin/python ]; then
  echo "First run: setting up Python environment..."
  python3 -m venv .venv && .venv/bin/pip install -q customtkinter==5.2.2 pillow || {
    echo "Setup failed - is Python 3.10+ from python.org installed?"; read -n1 -p "Press any key to close..."; exit 1; }
fi

echo "Running tests - the CAMS window will open and close by itself. Don't click it."
.venv/bin/python testing/run_all.py
.venv/bin/python testing/build_results_table.py
open testing/TEST_RESULTS.md

echo
read -n1 -p "Done. Results opened. Press any key to close..."
