#!/usr/bin/env python3
"""Run every SPICE case of sim/*.cir and write one CSV per question to sim/out/.

Each deck runs by itself with its default parameters (ngspice -b q1_coldstart.cir).  For a case
this script copies the deck with board.inc inlined, rewrites the `.param name = value` lines the
case overrides, runs `ngspice -b` and collects the `.meas` results.  A measurement whose
condition never occurs (e.g. "VCCPLL crossed 0.5 V a second time") is recorded as "never".
Python 3.9+, standard library only.  Usage: python3 run.py [q1 q2 q3 q4 q5 q6]
"""
import csv, itertools, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
DECKS = os.path.join(OUT, "decks")

def run(deck, name, **over):
    text = open(os.path.join(HERE, deck)).read()
    text = text.replace(".include board.inc", open(os.path.join(HERE, "board.inc")).read())
    text = text.replace(".include models.inc", ".include " + os.path.join(HERE, "models.inc"))
    for k, v in over.items():
        text, n = re.subn(r"(?m)^\.param %s *=[^$\n]*" % re.escape(k), ".param %s = %s " % (k, v), text)
        assert n == 1, "%s: no .param %s" % (deck, k)
    path = os.path.join(DECKS, name + ".cir")
    open(path, "w").write(text)
    p = subprocess.run(["ngspice", "-b", path], capture_output=True, text=True, timeout=900)
    log = p.stdout + p.stderr
    open(os.path.join(DECKS, name + ".log"), "w").write(log)
    res = {m.group(1): float(m.group(2)) for m in re.finditer(r"(?m)^([a-z_0-9()]+)\s+=\s+(-?[\d.]+e[-+]\d+)", log)}
    assert res, "%s produced no measurements, see %s.log" % (name, path[:-4])
    assert "simulation(s) aborted" not in log and "Timestep too small" not in log, name + " aborted"
    return res

def table(fname, cases, deck, cols, derive=None):
    """cases: list of dicts of parameters (keys starting with '_' are labels, not parameters)."""
    def one(i_c):
        i, c = i_c
        r = run(deck, "%s_%03d" % (fname, i), **{k: v for k, v in c.items() if not k.startswith("_")})
        if derive: derive(c, r)
        return c, r
    with ThreadPoolExecutor(os.cpu_count() or 4) as ex:
        rows = list(ex.map(one, enumerate(cases)))
    keys = list(dict.fromkeys(k for c, _ in rows for k in c))
    with open(os.path.join(OUT, fname + ".csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow([k.lstrip("_") for k in keys] + cols)
        for c, r in rows:
            w.writerow([c.get(k, "") for k in keys] + [("%.6g" % r[k]) if k in r else "never" for k in cols])
    print("wrote out/%s.csv (%d runs)" % (fname, len(rows)))
    return rows

def grid(**axes):
    return [dict(zip(axes, vals)) for vals in itertools.product(*axes.values())]

# Corners.  "wc" stacks every assumption in the direction that lets +3V3 come early:
# supervisor Hi-Z below 1.7 V, its timer not cleared by a V5 dip, the shortest delay (12 ms),
# the lowest EN threshold, a low UVLO, a short enable delay, an LDO that needs 2.0 V to start.
NOM = dict(_corner="nom")
WC = dict(_corner="wc", tps_vvalid=1.7, tps_vtim=0, tps_td="12m", buck_ven=0.4, buck_uvr=2.1, buck_uvf=1.9,
          buck_tdly="50u", ldo_von=2.0)
DERATE = dict(k5=0.45, k3=0.6, k1=0.9)

def q1():
    cases = [dict(tr=tr, tend="{tr+60m}", icore=ic, **corner)
             for tr in ("100u", "1m", "10m", "100m") for ic in ("0.1m", "15m") for corner in (NOM, WC)]
    # sensitivity: a supervisor whose output is still Hi-Z for tstart after V5 is valid (hypothetical)
    cases += [dict(tr="100u", tend="{tr+60m}", icore="15m", tps_tstart=ts, cen=cen, **WC)
              for ts in ("100u", "300u", "1m") for cen in ("5p", "100n")]
    def derive(c, r):
        if "t_3v3_start" in r and "t_pll_0v5" in r:
            r["margin_pll0v5_to_3v3_start"] = r["t_3v3_start"] - r["t_pll_0v5"]
            r["margin_pll1v14_to_3v3_0v5"] = r["t_3v3_0v5"] - r["t_pll_1v14"]
    table("q1_coldstart", cases, "q1_coldstart.cir",
          ["t_1v2_0v5", "t_1v2_1v14", "t_pll_0v5", "t_pll_1v14", "t_3v3_start", "t_3v3_0v5",
           "margin_pll0v5_to_3v3_start", "margin_pll1v14_to_3v3_0v5", "pll_at_3v3_start", "v5_at_3v3_start",
           "t_runv", "t_res", "en_max_early", "v3_end"], derive)

Q2COLS = ["min_v5", "min_1v2", "min_pll", "min_3v3", "t_runv", "t_res", "v3_max_res", "t_core_up",
          "v3_at_core_up", "t_buck_restart", "v3_end", "pll_end"]

def q2():
    cases = [dict(mode=m, vdip=v, dur=d, icore=ic, **corner)
             for m in (0, 1) for v in (3, 2, 1, 0) for d in ("1m", "10m", "100m")
             for ic in ("0.1m", "15m") for corner in (NOM, {**WC, **DERATE, "k3": 1})]
    table("q2_brownout", cases, "q2_brownout.cir", Q2COLS)
    # what is left on +3V3 when the core comes back, against outage length and the residual load
    cases = [dict(mode=0, vdip=0, dur=d, icore="15m", r3res=r) for d in ("100m", "1", "5")
             for r in ("1k", "10k", "100k")]
    table("q2_residual", cases, "q2_brownout.cir", Q2COLS)
    # the two proposed changes together: 100n on BUCK_EN, 1k bleed on +3V3
    cases = [dict(mode=m, vdip=0, dur=d, icore="15m", cen="100n", r3res="1k", **WC)
             for m in (0, 1) for d in ("1m", "10m", "100m", "1")]
    # and with the hypothetical supervisor that is Hi-Z for tstart after V5 is valid: does the cap
    # (which is not empty after an outage) still keep the buck off?
    cases += [dict(mode=m, vdip=0, dur=d, icore="15m", cen=c, tps_tstart=ts, **WC)
              for m in (0, 1) for d in ("10m", "100m") for ts in ("100u", "300u") for c in ("5p", "100n")]
    table("q2_fix", cases, "q2_brownout.cir", Q2COLS + ["en_max_dip"])

def q3():
    cases = grid(ldo_vset=(1.164, 1.176, 1.2), ipll=("0", "0.1m", "0.2m", "0.34m", "0.5m", "1m"))
    def derive(c, r):
        r["vccpll"], r["sense"] = r["v(vccpll)"], r["v(sense)"]
    table("q3_dc", cases, "q3_dc.cir", ["vccpll", "sense"], derive)
    # Trip point of the divider: VCCPLL at which SENSE = VIT.  Corners by hand, no simulation.
    # VIT 0.405 V +/-2 % and hysteresis 1 % typ / 2.5 % max are from memory (TPS3808G01 datasheet).
    with open(os.path.join(OUT, "q3_trip.csv"), "w") as f:
        f.write("case,vit,r14,r15,trip_falling,trip_rising_hyst_2.5pct\n")
        for name, vit, r14, r15 in (("min", 0.405 * 0.98, 33e3 * 0.99, 22e3 * 1.01), ("typ", 0.405, 33e3, 22e3),
                                    ("max", 0.405 * 1.02, 33e3 * 1.01, 22e3 * 0.99)):
            trip = vit * (1 + r14 / r15)
            f.write("%s,%.4f,%.0f,%.0f,%.4f,%.4f\n" % (name, vit, r14, r15, trip, trip * 1.025))
    print("wrote out/q3_trip.csv")

INCOLS = ["i_peak", "q_100us", "q_1ms", "q_10ms", "q_gt100ma", "t_gt100ma", "vport_max", "v5_max", "t_buck",
          "i_peak_buck", "q_gt100ma_buck", "t_gt100ma_buck", "i_end", "t_runv"]

def inrush(fname, usb, rises=("10u",)):
    cases = [dict(usb=usb, _cable=cb, rsrc=r, lsrc=l, vstep=v, trise=tr, _caps=cp, **k)
             for cb, r, l in (("short", 0.1, "50n"), ("long", 0.5, "1u")) for tr in rises
             for cp, k in (("nominal", {}), ("derated", DERATE)) for v in (5, 5.25)]
    table(fname, cases, "q45_inrush.cir", INCOLS)

def q4(): inrush("q4_usb_inrush", 1)
# 125u = the fastest supply ramp the PC Card standard allows a host (0.1 ms from 10 % to 90 %)
def q5(): inrush("q5_slot_inrush", 0, ("10u", "125u"))

def q6():
    cases = grid(tr=("1n",), rdrv=(35, 12), rs=(0, 22, 33, 47), z0=(55, 70, 90))
    cases += grid(tr=("0.3n",), rdrv=(35, 12), rs=(0, 33), z0=(55, 90))
    # weakest driver the RP2350 datasheet allows: (3.3-2.62 V)/4 mA = 170 ohm, /12 mA = 57 ohm
    cases += grid(tr=("1n",), rdrv=(170, 57), rs=(33,), z0=(55, 90))
    def derive(c, r):
        r["overshoot"], r["undershoot"] = r["vmax"] - 3.3, -r["vmin"]
        r["rise_10_90"], r["fall_90_10"] = r["t90"] - r["t10"], r["t10f"] - r["t90f"]
        r["monotonic"] = float(r["dv_min_rise"] > 0 and r["dv_max_fall"] < 0 and r["ringback_hi"] > 2.9)
        if not r["monotonic"]: del r["fall_90_10"]        # the edge is crossed more than once
    table("q6_clock", cases, "q6_clock.cir",
          ["overshoot", "undershoot", "rise_10_90", "fall_90_10", "monotonic", "dv_min_rise", "dv_max_fall",
           "ringback_hi", "ringback_lo"], derive)

if __name__ == "__main__":
    os.makedirs(DECKS, exist_ok=True)
    for q in sys.argv[1:] or ["q1", "q2", "q3", "q4", "q5", "q6"]:
        globals()[q]()
