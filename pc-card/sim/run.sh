#!/bin/sh
# Re-run every simulation: writes sim/out/*.csv (and the per-case decks and logs in sim/out/decks).
# Needs ngspice (batch mode) and python3 (standard library only).
cd "$(dirname "$0")" && exec python3 run.py "$@"
