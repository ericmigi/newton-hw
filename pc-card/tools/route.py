#!/usr/bin/env python3
"""Autoroute newton-card.kicad_pcb with Freerouting, then fill zones.  Run with KiCad's Python.
tools/bin/freerouting.jar is Freerouting 2.6.0 (github.com/freerouting/freerouting), needs Java 25+.
Tracks copied from the Raspberry Pi reference are locked; In1.Cu is a ground plane the router may not use."""
import os, subprocess, sys
import pcbnew
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.environ.get("JAVA", "/opt/homebrew/opt/openjdk/bin/java")
pcb, dsn, ses = (os.path.join(ROOT, f) for f in ("newton-card.kicad_pcb", "build/card.dsn", "build/card.ses"))
def locked(b): return sum(1 for t in b.GetTracks() if t.IsLocked())
def on(b, layer): return sum(t.GetLength() for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() == layer)
board = pcbnew.LoadBoard(pcb)
before = locked(board)
assert pcbnew.ExportSpecctraDSN(board, dsn), "DSN export failed"
subprocess.run([JAVA, "-jar", os.path.join(ROOT, "tools/bin/freerouting.jar"), "-de", dsn, "-do", ses,
                "-mp", os.environ.get("PASSES", "30"), "--gui.enabled=false"], check=True)
assert pcbnew.ImportSpecctraSES(board, ses), "SES import failed"
pcbnew.SaveBoard(pcb, board)
board = pcbnew.LoadBoard(pcb)
print(f"tracks: {len(board.GetTracks())}; locked reference tracks {before} -> {locked(board)}; "
      f"on the ground plane layer: {pcbnew.ToMM(on(board, pcbnew.In1_Cu)):.1f} mm")
