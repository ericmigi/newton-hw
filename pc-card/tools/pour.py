#!/usr/bin/env python3
"""After routing: pour GND on the two outer layers as well and refill all zones.  Run with KiCad's Python.
The autorouter puts signals on the inner plane layers, which cuts them up; outer pours stitch ground back together."""
import os, pcbnew
from pcbnew import FromMM, VECTOR2I
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
path = os.path.join(ROOT, "newton-card.kicad_pcb")
b = pcbnew.LoadBoard(path)
gnd = b.FindNet("GND")
# whole-board pours only (priority 0): the reference's small top-layer ground pour does not count
have = {b.GetLayerName(z.GetLayer()) for z in b.Zones() if z.GetNetCode() == gnd.GetNetCode() and z.GetAssignedPriority() == 0 and not z.GetIsRuleArea()}
for layer in ("F.Cu", "B.Cu"):
    if layer in have: continue
    z = pcbnew.ZONE(b); z.SetLayer(b.GetLayerID(layer)); z.SetNet(gnd)
    o = z.Outline(); o.NewOutline()
    for x, y in ((99, 39), (155, 39), (155, 148), (99, 148)):
        o.Append(VECTOR2I(FromMM(x), FromMM(y)))
    z.SetLocalClearance(FromMM(0.2)); z.SetMinThickness(FromMM(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetAssignedPriority(0)
    b.Add(z)
# Keep-outs that only existed to steer the router (tools/gen_pcb.py).
ro = [z for z in b.Zones() if z.GetZoneName() == "ROUTER_ONLY"]
if ro:                                   # Remove() leaves this binding's track list unusable: save and start again
    for z in ro: b.Remove(z)
    pcbnew.SaveBoard(path, b); import sys; os.execv(sys.executable, [sys.executable] + sys.argv)
# The router necks a few tracks below JLC's 0.09 mm.
thin = [t for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T and t.GetWidth() < FromMM(0.09)]
for t in thin: t.SetWidth(FromMM(0.09))
print("widened to 0.09 mm:", len(thin))
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(path, b)
print("zones:", len(list(b.Zones())))
