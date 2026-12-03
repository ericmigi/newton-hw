#!/usr/bin/env python3
"""Build newton-card.kicad_pcb (outline, placement, nets, zones) from build/newton-card.net.

Run with KiCad's own Python (tools/build.sh does):
  <KiCad>/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 tools/gen_pcb.py
Unrouted except for the processor's surroundings, which are copied from Raspberry Pi's own
RP2350B reference board (reference/rp2350/RP2350B-Minimal-KiCAD): the core regulator, crystal,
USB resistors and decoupling keep that board's placement, tracks, vias and copper areas.
tools/route.py routes the rest.  Coordinates are millimetres from the PCB's front-left corner
(x across the 54 mm width, y from the connector edge towards the part outside the slot).
The connector's mating face is about 4 mm in front of y = 0 (95622 drawing), so a standard
85.6 mm card ends at y = 81.6.
"""
import json, math, os, re, sys
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KFP = os.environ["KICAD_FOOTPRINT_DIR"]
REF_PCB = os.path.join(ROOT, "reference/rp2350/RP2350B-Minimal-KiCAD/RPI-RP2350B-MINIMAL_R4-S1_public/"
                             "RPI-RP2350B-MINIMAL_R4-S1.kicad_pcb")
OX, OY = 100.0, 40.0
P = lambda x, y: VECTOR2I(FromMM(OX + x), FromMM(OY + y))
END = 109.8                                  # far edge of the head
CARD_END, TALL_FROM = 81.6, 91.6             # nominal card end; taller-than-2 mm parts allowed from here

U1_AT, U1_ROT = (27.0, 47.0), 270
FIX = {   # one-off parts: (x, y, rotation)
    "J1": (27, 4.5, 0),
    "U5": (5.5, 15, 180), "U6": (13.5, 15, 180), "U7": (21.5, 15, 180), "U8": (29.5, 15, 180),
    "U9": (37.5, 15, 180), "U10": (45.4, 15, 180), "JP1": (49.8, 25.2, 90),
    "U13": (50.6, 18.6, 90), "Q2": (50.6, 22.0, 90),
    "U14": (14, 31, 0), "U15": (24.4, 27.4, 0), "U17": (5, 34.5, 0),   # FPGA, its 1.2 V regulator, the core-rail detector
    "U1": (*U1_AT, U1_ROT), "U4": (42.5, 45, 0),
    "D1": (7, 58.5, 0), "U2": (13, 58.5, 0), "L2": (17.6, 58.5, 0), "D2": (40.5, 63.5, 0),
    "J6": (4.5, 65.4, 90), "J5": (41, 75.3, 0), "U16": (26.5, 69.3, 0),
    # head, outside the slot
    "U3": (17.75, END - 10.6, 180), "D3": (33, 89, 0),
    "SW1": (41, 90.5, 0), "SW2": (49, 90.5, 0), "J3": (3.6, 94.8, 270), "J4": (3.6, 101.3, 270),
    "J2": (46, END - 4.8, 0), "U12": (38.3, END - 7.4, 90),
}
def col(x, y0, n, dy=1.45, rot=0): return [(x, y0 + i * dy, rot) for i in range(n)]
def rw(y, xs, rot=90): return [(x, y, rot) for x in xs]
# Passives are placed by the group gen_sch.py listed them in, in that order, per size class:
# N = 4-resistor array, S = 0402, M = 0603/0805.
SLOTS = {
    "hostpull": {"N": rw(7.2, [5 + 2.9 * i for i in range(10)], 0), "S": rw(7.2, [34.6, 36, 37.4]), "M": rw(7.2, [39.3])},
    "xcvrR": {"N": rw(20.6, [4.5, 8.5], 0),
              "S": rw(20.6, [11.2 + 1.35 * i for i in range(16)])                               # buffers, status outputs
                   + rw(25.2, [9.6 + 1.35 * i for i in range(7)])                              # FPGA supply decoupling
                   + col(20.3, 28.6, 3)                                                         # PLL filter
                   + [(7.7, 29.4, 0), (7.7, 30.9, 0), (20.3, 27.1, 0)]                          # CDONE, CRESET pulls, clock series
                   + [(24.4, 30.4, 0), (5, 37, 0), (7.4, 37, 0), (9.8, 37, 0)]},                          # regulator input; rail switch
    "mcucap": {"S": rw(60, [32, 33.5, 35, 36.5, 38, 39.5]), "M": rw(60, [27, 29.6])},
    "xtal": {"S": [(41.5, 40.6, 0), (17.5, 53.2, 0), (44.6, 42.3, 0), (45.2, 45, 90)] + rw(60, [41, 42.5, 44])},
    "radio": {"S": col(27.5, 94.6, 3) + [(27.5, 93.1, 0), (30, 89, 0)] + col(19, 72.4, 6),
              "M": [(28, 99.4, 0)]},
    "io": {"S": [(26.5, 71.6, 0)] + col(30.2, 71.4, 5) + [(30.2, 78.8, 0), (30.2, 80.25, 0)]
                + [(40.2, END - 9.9, 90), (51.8, END - 9.9, 90)] + rw(60, [45.5, 47])
                + [(8.4, 100.3, 0), (8.4, 101.8, 0)]},
    "pwr": {"S": [(15, 61.6, 0), (17.2, 61.6, 0), (9.5, 55.6, 0), (9.8, 61.6, 0), (42.6, END - 11.4, 0)],
            "M": [(21.4, 58.5, 90), (23.9, 58.5, 90)]},
}
OUTLINE = [(1.6, 0), (52.4, 0), (52.4, 4.6), (52.5, 4.6), (52.5, 82.3), (49.5, 82.3), (49.5, 87),
           (54, 87), (54, END), (0, END), (0, 87), (4.5, 87), (4.5, 82.3), (1.5, 82.3),
           (1.5, 4.6), (1.6, 4.6)]
# Connector locating holes: 95622 drawing sheet 2, dia 1.2 on 48.0 centres; 2.3 mm in from the
# tongue edge as on the Sakura board.  NOT verified for a connector salvaged from a CF adapter.
HOLES = [(3.0, 2.3), (51.0, 2.3)]
ANTENNA_KEEPOUT = (0, END - 5, 35.5, END)   # RM2 datasheet figure 6: no metal beside the antenna
TALL = {"U3": 2.55, "J2": 3.3, "J3": 2.9, "J4": 2.9}     # parts over 2.0 mm

# Raspberry Pi reference net -> ours
REFNET = {"+3V3": "+3V3", "+1V1": "+1V1", "GND": "GND", "/VREG_LX": "VREG_LX", "/VREG_AVDD": "VREG_AVDD",
          "/XIN": "XIN", "/XOUT": "XOUT", "Net-(C4-Pad1)": "XTAL_R", "/USB_D+": "USB_DP", "/USB_D-": "USB_DM",
          "Net-(U1-USB_DP)": "USB_DP_R", "Net-(U1-USB_DM)": "USB_DM_R"}
REF_RADIUS = 16.0                            # how far from U1 the reference is copied

# ---------------------------------------------------------------- netlist
def sexp(text):
    toks = re.findall(r'\(|\)|"(?:\\.|[^"\\])*"|[^\s()]+', text)
    def parse(i):
        out = []
        while i < len(toks):
            t = toks[i]
            if t == "(":
                sub, i = parse(i + 1); out.append(sub)
            elif t == ")":
                return out, i + 1
            else:
                out.append(t[1:-1].replace('\\"', '"') if t.startswith('"') else t); i += 1
        return out, i
    return parse(0)[0][0]
def kids(n, k): return [c for c in n if isinstance(c, list) and c and c[0] == k]

net = sexp(open(os.path.join(ROOT, "build", "newton-card.net")).read())
comps = {}
for c in kids(kids(net, "components")[0], "comp"):
    fp = kids(c, "footprint")
    if fp: comps[kids(c, "ref")[0][1]] = (kids(c, "value")[0][1], fp[0][1])
padnet = {}
for n in kids(kids(net, "nets")[0], "net"):
    name = kids(n, "name")[0][1].lstrip("/")
    for node in kids(n, "node"):
        padnet[(kids(node, "ref")[0][1], kids(node, "pin")[0][1])] = name
parts = json.load(open(os.path.join(ROOT, "build", "parts.json")))

# ---------------------------------------------------------------- board
board = pcbnew.BOARD()
board.SetCopperLayerCount(4)
board.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)      # a ground plane: the router may not use it
ds = board.GetDesignSettings()
ds.SetBoardThickness(FromMM(0.8))          # follows the connector: 0.8 for a CF-adapter donor, 1.6 for a 95622
nc = ds.m_NetSettings.GetDefaultNetclass()
nc.SetClearance(FromMM(0.1)); nc.SetTrackWidth(FromMM(0.15))
nc.SetViaDiameter(FromMM(0.45)); nc.SetViaDrill(FromMM(0.2))

def shape(kind):
    s = pcbnew.PCB_SHAPE(board, kind); s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(FromMM(0.1)); return s
for a, b in zip(OUTLINE, OUTLINE[1:] + OUTLINE[:1]):
    s = shape(pcbnew.SHAPE_T_SEGMENT); s.SetStart(P(*a)); s.SetEnd(P(*b)); board.Add(s)
for x, y in HOLES:
    s = shape(pcbnew.SHAPE_T_CIRCLE); s.SetCenter(P(x, y)); s.SetEnd(P(x + 0.6, y)); board.Add(s)

nets = {}
def netinfo(name):
    if name not in nets:
        nets[name] = pcbnew.NETINFO_ITEM(board, name); board.Add(nets[name])
    return nets[name]

fps = {}
for ref in sorted(comps):
    value, fpid = comps[ref]
    lib, name = fpid.split(":")
    path = os.path.join(ROOT, "lib", lib + ".pretty") if lib == "newton_card" else os.path.join(KFP, lib + ".pretty")
    fp = pcbnew.FootprintLoad(path, name)
    assert fp, f"{ref}: no footprint {fpid}"
    fp.SetFPID(pcbnew.LIB_ID(lib, name)); fp.SetReference(ref); fp.SetValue(value)
    fp.Reference().SetVisible(False)       # too dense for designators; see the assembly drawing
    for pad in fp.Pads():
        n = padnet.get((ref, pad.GetNumber()))
        if n and not n.startswith("unconnected-"): pad.SetNet(netinfo(n))
    if ref == "J6":
        fp.SetDNP(True); fp.SetExcludedFromBOM(True); fp.SetExcludedFromPosFiles(True)
        # 1.05 mm pads on 0.65 mm holes: the ring itself then keeps tracks 0.3 mm from the hole
        for pad in fp.Pads(): pad.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(FromMM(1.05), FromMM(1.05)))
    fps[ref] = fp
def place(ref, x, y, rot):
    fps[ref].SetPosition(P(x, y)); fps[ref].SetOrientationDegrees(rot); placed[ref] = (x, y)
placed = {}
for ref, (x, y, rot) in FIX.items(): place(ref, x, y, rot)

# ---- copy the processor's surroundings from the reference board
rb = pcbnew.LoadBoard(REF_PCB)
ru = rb.FindFootprintByReference("U1"); rc = ru.GetPosition()
th = math.radians(-U1_ROT)                 # KiCad angles turn anticlockwise with y down
def xf(pt):                                # reference board point -> our board point
    dx, dy = ToMM(pt.x - rc.x), ToMM(pt.y - rc.y)
    return P(U1_AT[0] + dx * math.cos(th) - dy * math.sin(th), U1_AT[1] + dx * math.sin(th) + dy * math.cos(th))
def near(pt): return math.hypot(ToMM(pt.x - rc.x), ToMM(pt.y - rc.y)) <= REF_RADIUS
def padsig(fp, m=lambda n: n): return tuple(sorted((m(p.GetNetname()) or "?") for p in fp.Pads() if p.GetNumber()))
group = {p["ref"]: p["group"] for p in parts}
free = [r for r in fps if r not in placed and group.get(r) in ("mcucap", "xtal", "io", "L1", "X1")]   # the processor's own parts
copied = 0
for rf in rb.GetFootprints():
    if rf.GetReference() == "U1" or not near(rf.GetPosition()): continue
    sig = padsig(rf, lambda n: REFNET.get(n))
    if None in sig or "?" in sig: continue                     # touches a net we do not have
    size = len(list(rf.Pads()))
    match = [r for r in free if padsig(fps[r]) == sig and len(list(fps[r].Pads())) == size]
    assert match, f"reference {rf.GetReference()} {sig}: nothing of ours matches"
    r = match[0]; free.remove(r)
    fps[r].SetPosition(xf(rf.GetPosition())); fps[r].SetOrientationDegrees(rf.GetOrientationDegrees() + U1_ROT)
    # same pad on the same net? otherwise the part is the other way round
    a = {p.GetNumber(): REFNET[p.GetNetname()] for p in rf.Pads() if p.GetNumber()}
    if any(padnet.get((r, k)) != v for k, v in a.items()):
        fps[r].SetOrientationDegrees(rf.GetOrientationDegrees() + U1_ROT + 180)
    placed[r] = (ToMM(fps[r].GetPosition().x) - OX, ToMM(fps[r].GetPosition().y) - OY); copied += 1
LOCK = []
for t in rb.GetTracks():
    if t.GetNetname() not in REFNET or not (near(t.GetStart()) and near(t.GetEnd())): continue
    n = t.Duplicate(); n.SetParent(board)
    n.SetStart(xf(t.GetStart())); n.SetEnd(xf(t.GetEnd()))
    if n.Type() == pcbnew.PCB_VIA_T:
        n.SetPosition(xf(t.GetPosition())); n.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    n.SetNet(netinfo(REFNET[t.GetNetname()])); n.SetLocked(True); board.Add(n); LOCK.append(n)
# A ground track the reference ended on something we did not copy (a via outside the radius)
# would leave its part off ground: give each such loose end its own via to the plane.
def _loose(pt, me):
    for f in board.GetFootprints():
        if any(pd.HitTest(pt) for pd in f.Pads()): return False
    for o in LOCK:
        if o is me: continue
        if o.Type() == pcbnew.PCB_VIA_T:
            if o.HitTest(pt): return False
        elif o.GetLayer() == me.GetLayer() and (o.GetStart() == pt or o.GetEnd() == pt): return False
    return True
for t in list(LOCK):
    if t.Type() == pcbnew.PCB_VIA_T or t.GetNetname() != "GND": continue
    for pt in (t.GetStart(), t.GetEnd()):
        if _loose(pt, t):
            v = pcbnew.PCB_VIA(board); v.SetPosition(pt); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            v.SetWidth(pcbnew.F_Cu, FromMM(0.45)); v.SetDrill(FromMM(0.2)); v.SetNet(netinfo("GND")); v.SetLocked(True)
            board.Add(v); LOCK.append(v); print("ground via at a loose reference track end:", ToMM(pt.x) - OX, ToMM(pt.y) - OY)
for z in rb.Zones():
    o = z.Outline()
    pts = [o.CVertex(i) for i in range(o.TotalVertices())]
    if not pts or not all(near(p) for p in pts) or (z.GetNetname() and z.GetNetname() not in REFNET): continue
    n = pcbnew.ZONE(board)
    if z.GetIsRuleArea():                   # the reference's no-pour windows are on its top layer only:
        n.SetIsRuleArea(True); n.SetLayer(pcbnew.F_Cu)        # on all four they cut the ground plane from the decoupling vias
        n.SetDoNotAllowTracks(False); n.SetDoNotAllowVias(False); n.SetDoNotAllowPads(False)
        n.SetDoNotAllowFootprints(False); n.SetDoNotAllowZoneFills(True)
    else:
        n.SetLayer(z.GetLayer()); n.SetNet(netinfo(REFNET[z.GetNetname()]))
        n.SetLocalClearance(FromMM(0.15)); n.SetMinThickness(FromMM(0.15))
        n.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL); n.SetAssignedPriority(5)
    no = n.Outline(); no.NewOutline()
    for p in pts: no.Append(xf(p))
    board.Add(n)
    if not z.GetIsRuleArea():
        # The autorouter does not see zones: it ran tracks and vias through the reference's pours and cut
        # them apart (+1V1 under the chip, LX).  A keep-out of the same shape stops it; tools/pour.py
        # removes these after routing.
        k = pcbnew.ZONE(board); k.SetIsRuleArea(True); k.SetLayer(z.GetLayer()); k.SetZoneName("ROUTER_ONLY")
        k.SetDoNotAllowTracks(True); k.SetDoNotAllowVias(True); k.SetDoNotAllowZoneFills(False)
        k.SetDoNotAllowPads(False); k.SetDoNotAllowFootprints(False)
        ko = k.Outline(); ko.NewOutline()
        for p in pts: ko.Append(xf(p))
        board.Add(k)
    if z.GetNetname() == "/VREG_LX":        # its neck at the chip is 0.3 mm: a locked track keeps the router's vias out of it
        a = [pd for pd in fps["U1"].Pads() if pd.GetNumber() == "63"][0].GetPosition()
        e = pcbnew.VECTOR2I(a.x + FromMM(2.7), a.y)
        assert no.Contains(e), "LX neck is not where gen_pcb.py expects it"
        t = pcbnew.PCB_TRACK(board); t.SetStart(a); t.SetEnd(e); t.SetLayer(pcbnew.F_Cu); t.SetWidth(FromMM(0.15))
        t.SetNet(netinfo("VREG_LX")); t.SetLocked(True); board.Add(t)
# The reference joins its four +1V1 vias under the chip through a top-layer pour the autorouter cuts up
# (it does not see pours, and ignored a keep-out there): join them with locked bottom-layer tracks instead.
for pl in ([(27.2, 44.8), (29.2, 44.8), (29.2, 48.7)], [(29.2, 48.7), (29.2, 49.9), (27.2, 49.9), (27.2, 49.3)],
           [(24.7, 47.8), (24.7, 49.9), (27.2, 49.9)]):
    for (x0, y0), (x1, y1) in zip(pl, pl[1:]):
        t = pcbnew.PCB_TRACK(board); t.SetStart(P(x0, y0)); t.SetEnd(P(x1, y1)); t.SetLayer(pcbnew.B_Cu)
        t.SetWidth(FromMM(0.3)); t.SetNet(netinfo("+1V1")); t.SetLocked(True); board.Add(t)
for dx, dy in ((-1.1, -1.1), (1.1, -1.1), (-1.1, 1.1), (1.1, 1.1), (0, 0)):    # ground the centre pad
    v = pcbnew.PCB_VIA(board); v.SetPosition(P(U1_AT[0] + dx, U1_AT[1] + dy)); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetWidth(pcbnew.F_Cu, FromMM(0.45)); v.SetDrill(FromMM(0.2)); v.SetNet(netinfo("GND")); board.Add(v)

# ---- the probe header: no vias within 0.3 mm of its holes (the router knows no hole rule); removed by pour.py
def j6_keepout():
    bb = fps["J6"].GetBoundingBox(False, False); bb.Inflate(FromMM(0.3))
    k = pcbnew.ZONE(board); k.SetIsRuleArea(True); k.SetLayerSet(pcbnew.LSET.AllCuMask(4)); k.SetZoneName("ROUTER_ONLY")
    k.SetDoNotAllowTracks(False); k.SetDoNotAllowVias(True); k.SetDoNotAllowZoneFills(False)
    k.SetDoNotAllowPads(False); k.SetDoNotAllowFootprints(False)
    o = k.Outline(); o.NewOutline()
    for x, y in ((bb.GetLeft(), bb.GetTop()), (bb.GetRight(), bb.GetTop()), (bb.GetRight(), bb.GetBottom()), (bb.GetLeft(), bb.GetBottom())):
        o.Append(pcbnew.VECTOR2I(x, y))
    board.Add(k)
j6_keepout()
# ---- everything else by group
def cls(ref):
    fp = comps[ref][1]
    return "N" if "Array" in fp else "S" if "0402" in fp else "M"
used = {g: {k: 0 for k in v} for g, v in SLOTS.items()}
for p in parts:
    r, g = p["ref"], p["group"]
    if r in placed or r not in fps: continue
    assert g in SLOTS, f"{r}: no position (group {g})"
    k = cls(r); i = used[g][k]
    assert i < len(SLOTS[g][k]), f"group {g}: out of {k} slots at {r}"
    used[g][k] += 1; place(r, *SLOTS[g][k][i])
missing = sorted(set(fps) - set(placed))
assert not missing, f"unplaced {missing}"
for fp in fps.values(): board.Add(fp)

# ---- checks a rules check cannot make
kx0, ky0, kx1, ky1 = ANTENNA_KEEPOUT
for ref, fp in fps.items():
    bb = fp.GetBoundingBox(False, False)
    x0, y0, x1, y1 = (ToMM(bb.GetLeft()) - OX, ToMM(bb.GetTop()) - OY, ToMM(bb.GetRight()) - OX, ToMM(bb.GetBottom()) - OY)
    if ref != "U3":
        assert not (x0 < kx1 and x1 > kx0 and y0 < ky1 and y1 > ky0), f"{ref} is in the antenna keep-out"
    if ref in TALL:
        ys = [ToMM(p.GetPosition().y) - OY for p in fp.Pads()]
        assert min(ys) - 0.8 >= TALL_FROM, f"{ref} ({TALL[ref]} mm tall) starts at y={min(ys) - 0.8:.1f}, before {TALL_FROM}"

def rect_zone(layer, netname, x0, y0, x1, y1):
    z = pcbnew.ZONE(board); z.SetLayer(board.GetLayerID(layer))
    if netname: z.SetNet(netinfo(netname))
    o = z.Outline(); o.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)): o.Append(P(x, y))
    z.SetLocalClearance(FromMM(0.2)); z.SetMinThickness(FromMM(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL); board.Add(z); return z
rect_zone("In1.Cu", "GND", -1, -1, 55, END + 1)
rect_zone("In2.Cu", "+3V3", -1, -1, 55, END + 1)
k = rect_zone("F.Cu", None, *ANTENNA_KEEPOUT)
k.SetIsRuleArea(True); k.SetLayerSet(pcbnew.LSET.AllCuMask(4))
k.SetDoNotAllowTracks(True); k.SetDoNotAllowVias(True); k.SetDoNotAllowZoneFills(True)
k.SetDoNotAllowPads(False); k.SetDoNotAllowFootprints(False)

out = os.environ.get("OUT") or os.path.join(ROOT, "newton-card.kicad_pcb")
pcbnew.SaveBoard(out, board)
print(f"wrote {out}: {len(fps)} footprints, {len(nets)} nets; from the reference: {copied} parts, {len(LOCK)} tracks/vias")
