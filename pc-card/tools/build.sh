#!/bin/sh
# Schematic -> ERC -> netlist check -> board.  tools/build.sh
set -e; cd "$(dirname "$0")/.."
K=${KICAD_APP:-$HOME/Applications/KiCad/KiCad.app}/Contents
KC=$K/MacOS/kicad-cli; mkdir -p build
KICAD_SYMBOL_DIR=$K/SharedSupport/symbols .venv/bin/python tools/gen_sch.py
$KC sch erc --severity-error --exit-code-violations -o build/erc.rpt newton-card.kicad_sch 2>&1 | grep -v Fontconfig || { grep -A3 "^\[" build/erc.rpt | head -40; }
$KC sch export netlist --format kicadsexpr -o build/newton-card.net newton-card.kicad_sch >/dev/null 2>&1
python3 tools/check_netlist.py
KICAD_FOOTPRINT_DIR=$K/SharedSupport/footprints $K/Frameworks/Python.framework/Versions/3.9/bin/python3 tools/gen_pcb.py 2>&1 | grep -v wxApp
