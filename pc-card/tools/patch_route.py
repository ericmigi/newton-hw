#!/usr/bin/env python3
"""Hand fixes for the autorouted board of 2026-12-01 (build/newton-card.pass7.kicad_pcb): the router left the
3.3 V of U1 pin 64 / C29 on an island of the chopped-up In2 plane.  A 3.9 mm jumper on the ground-plane layer
joins it to the via at R17.  Specific to that route: after a new route, look at DRC before using this.
Run with KiCad's Python, after tools/pour.py."""
import os, pcbnew
F = pcbnew.FromMM
path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "newton-card.kicad_pcb")
b = pcbnew.LoadBoard(path)
t = pcbnew.PCB_TRACK(b); t.SetStart(pcbnew.VECTOR2I(F(135.86), F(92.2))); t.SetEnd(pcbnew.VECTOR2I(F(133.06), F(89.52)))
t.SetLayer(pcbnew.In1_Cu); t.SetWidth(F(0.15)); t.SetNet(b.FindNet("+3V3")); b.Add(t)
for pad in b.FindFootprintByReference("J6").Pads():      # pin 1 of the probe header is ground now (tools/gen_sch.py)
    if pad.GetNumber() == "1": pad.SetNet(b.FindNet("GND"))
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(path, b)
