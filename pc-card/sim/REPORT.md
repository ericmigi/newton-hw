# SPICE checks of the card's power-up, inrush and clock line (Rev C)

Re-run everything: `sim/run.sh` (ngspice in batch mode + python3 standard library, about 20 s).
One question alone: `sim/run.sh q2`. One deck with its defaults: `cd sim && ngspice -b q1_coldstart.cir`.
Results are the CSV files in `sim/out/`; the deck and log of every case are in `sim/out/decks/`.

| File | What it is |
|---|---|
| `models.inc` | Behavioural models: B5819W, ME6211, TPS3808, TLV62569 (averaged) |
| `board.inc` | The power tree as in `tools/gen_sch.py` / `build/parts.json`, plus two rail-order flags |
| `q1_coldstart.cir`, `q2_brownout.cir`, `q3_dc.cir`, `q45_inrush.cir`, `q6_clock.cir` | One deck per question |
| `run.py` | The case matrix; rewrites `.param` lines, runs ngspice, collects `.meas` into CSV |

**These are behavioural models, not vendor models.** They answer "what follows from the datasheet
numbers and the netlist"; they cannot show anything the datasheet numbers do not contain. No
datasheet for U2, U15, U17, D1/D2 or the iCE40 is in `reference/`, so most device numbers are
recalled from memory. Source of each number: **[sch]** schematic/parts.json, **[task]** given in the
task, **[local]** a file in `reference/`, **[mem]** from memory of the datasheet, NOT verified.

## Summary

| # | Question | Verdict |
|---|---|---|
| 1 | Rail order on cold start, 100 us to 100 ms ramps | **PASS**, 12.6 ms margin worst corner (20.7 ms nominal) |
| 2 | Brown-out / re-insert | **PASS** for "the buck never runs with the core down" (0 of 113 runs with the supervisor behaving as its datasheet is remembered, worst-case corner included; not so for a hypothetical supervisor that is Hi-Z for 100 us or more after V5 arrives). **MARGINAL** on left-over charge: +3V3 still holds 0.45 to 1.6 V when the core comes back after an outage of about 3 ms to 1 s |
| 3 | VCCPLL DC level and trip point | Trip point **PASS**. VCCPLL >= 1.14 V is **MARGINAL**: holds only while the PLL draws less than about 0.34 mA (LDO at -2 %) |
| 4 | USB attach inrush | **PASS** with derated capacitance (27 uC), **MARGINAL** with nominal (52 uC vs 50 uC). The buck's soft start 21 ms later draws 135 to 206 mA for 0.26 to 0.47 ms: over 100 mA, **MARGINAL** by a strict reading |
| 5 | Slot hot-insert | **PASS** against the 100 mA average rule (0.05 to 0.11 mC of inrush in a 100 mC budget). Peak 0.8 to 1.2 A with the fastest ramp the standard allows, 4 to 10 A into an ideal stiff source |
| 6 | 12 MHz clock | **PASS**. 33R is sensible; monotonic, overshoot <= 0.09 V on a 70 ohm trace, <= 0.25 V on 90 ohm at 12 mA drive |

### Recommended schematic changes, by importance

1. **None is required** by these simulations.
2. **Optional, one part: 100 nF from BUCK_EN to GND.** U17's output is open drain with a 100k
   pull-up to V5, so whenever U17 is not actively pulling, BUCK_EN is at V5. The design then relies
   on U17 pulling low before the buck's UVLO releases (U17 valid from 1.7 V worst case; buck UVLO
   about 2.2 to 2.4 V: roughly 0.3 to 0.5 V, or 10 us on a 100 us ramp). If U17 were Hi-Z for 100 to
   300 us after a fast V5 edge (hypothetical, no datasheet figure), the buck starts with VCCPLL at
   0.15 V (`q1_coldstart.csv`, last six rows). With 100 nF (tau 10 ms) the cold-start runs pass and
   start-up is only 1 to 3 ms later. **It covers a cold start only**: after an outage that leaves
   V5 at 1.3 to 1.9 V the capacitor is already charged through R16, and the same hypothetical
   supervisor lets the buck run 20 to 220 us with the core down, capacitor or not (`q2_fix.csv`).
   It also holds EN above VIN through 100k after V5 collapses (tens of uA; not checked against
   the buck's absolute maximum). So: **read the TPS3808 datasheet's power-up behaviour first.** If
   RESET# is guaranteed low from 0.8 V with no start-up gap, nothing is needed; if not, the honest
   fix is a supervisor with a push-pull output, not this capacitor.
3. **Optional: lower R10 (100R) to 47R** only if a measurement shows VCCPLL under 1.14 V with the
   PLL running (`fpga/top.v` does use SB_PLL40). Decide after reading the iCE40UP PLL supply current
   in the Lattice datasheet, which I could not check.
4. **Left-over +3V3 charge on a quick re-insert: no small change removes it.** A 1k bleed (3.3 mA
   always) gets +3V3 under 0.5 V only for outages of 100 ms or longer (0.40 V at 100 ms, 1.49 V at
   10 ms). An active discharge (a FET on +3V3 while BUCK_EN is low) was not evaluated: during the
   outage its gate drive (V5, back-fed from +3V3) fades below about 1.2 to 1.7 V, and after
   re-power it races the core's 0.3 ms rise. Recommendation: measure
   the decay on the first board (the README already plans a rail-order measurement) and check the
   Lattice note before adding parts.

### What limits confidence most

1. **TPS3808 behaviour below its minimum VDD and just after VDD arrives.** Whether RESET# is held
   low from 0.8 V, whether it can be Hi-Z for a while after a fast edge, and whether a VDD dip
   clears the delay timer are all assumptions. The worst-case corner covers the first and third;
   the second is only a sensitivity run.
2. **The buck is an averaged model.** UVLO thresholds, enable delay and soft-start time are from
   memory; no switching, no inductor, no loop: soft-start overshoot, burst-mode input current and
   behaviour near UVLO or in dropout are not shown.
3. **The +3V3 load below 1.8 V is a guess** (30 mA above 1.8 V, 10k below). It alone decides how
   long left-over charge survives (Q2); the real MCU, radio, PSRAM and SD card are unknown there.
4. **ME6211 start-up voltage (1.6 or 2.0 V assumed), body diode and accuracy** are from memory.
5. **Capacitor derating** is a single factor per rail (0.45 at 5 V, 0.6 at 3.3 V), not the parts' curves.
6. **The clock driver is a linear resistor with a ramp.** No IBIS model, package, clamp diodes or
   real pad slew; the trace is not routed yet, so length and impedance are estimates.
7. **The Lattice sequencing rules themselves** (0.5 V rule given in the task; the note that a
   re-power must follow the same order is from memory) were not read from a datasheet.

---

## Models and their numbers

| Part | Model | Numbers |
|---|---|---|
| D1, D2 B5819W | Diode `IS=3u N=1.05 RS=0.12 CJO=110p` | Gives 0.30 V at 0.1 A, 0.47 V at 1 A [mem]. Leakage at 25 C only |
| U15 ME6211C12 | Current source `min(limit 0.4 A, loop, (Vin-Vout)/2 ohm)`, sourcing only, on above `ldo_von`, body diode out to in | 1.2 V +/-2 % [mem], 2.0 V minimum input [mem], no UVLO figure known: starts at 1.6 V (nominal) or 2.0 V (worst) [assumed]; body diode [assumed]; Iq 50 uA [mem] |
| U17 TPS3808G01 | Comparator on SENSE with hysteresis, resettable 20 ms timer, open-drain switch 200 ohm | 0.405 V, 20 ms, 1.7 V minimum VDD [task]; +/-2 % threshold, hysteresis 1 % typ 2.5 % max, delay 12 to 28 ms, output valid from 0.8 V [mem]; timer cleared below VDD 1.5 V [assumed] |
| U2 TLV62569 | Averaged: UVLO with hysteresis, EN threshold, enable delay, 1 ms reference ramp, current source limited to 2.5 A and to `(Vin-Vout)/0.25 ohm`, input current from power balance at 90 %, reverse conduction while enabled, body diode when off | 2.5 to 5.5 V, 2 A, Iq 35 uA [local: `reference/jlc/api/TLV62569.json`]; EN 0.4/1.2 V, soft start 1 ms [task]; UVLO 2.4/2.2 V, enable delay 0.2 ms, Rds [mem] |
| Capacitors | Lumped per net with a few mohm ESR | From `build/parts.json` [sch] |
| Loads | Core 0.1 mA / 15 mA and PLL 0.1 mA, fading out below 0.3 V; +3V3: 30 mA above 1.8 V, 10k below | [task] except the 10k [assumed] |

Capacitance per net [sch]: VCC_SLOT 10u + 3x100n; VBUS 100n; V5 4.7u + 4.7u + 100n; +1V2 4.7u +
2x100n; VCCPLL 4.7u + 100n; **+3V3 69 uF** (22u + 4x10u + 4.7u + 23x100n). The task text gave
about 35 uF for +3V3; the parts list has twice that, and it doubles the soft-start input current in Q4.
"Derated" runs: x0.45 at 5 V (4.7u becomes 2.1u), x0.6 at 3.3 V, x0.9 at 1.2 V [assumed].

Corners. **nom**: typical values. **wc** stacks every assumption towards "+3V3 early": supervisor
Hi-Z below 1.7 V, timer not cleared by a V5 dip, 12 ms delay, EN threshold 0.4 V, UVLO 2.1/1.9 V,
enable delay 50 us, LDO needs 2.0 V.

Two flags are integrated in every run: `t_runv` = time the buck is **running** while VCCPLL or
+1V2 is under 0.5 V (the real sequencing fault), and `t_res` = time +3V3 is above 0.5 V while the
core is under 0.5 V (includes harmless decay after power is lost).

## 1. Rail order on cold start - PASS

Setup: slot supply ramps 0 to 5 V through 0.1 ohm and D1; USB open. `out/q1_coldstart.csv`, 22 runs.
Times in ms from the start of the ramp; "start" = +3V3 crosses 0.05 V.

| Ramp | Core load | Corner | +1V2 0.5 V | +1V2 1.14 V | VCCPLL 0.5 V | VCCPLL 1.14 V | +3V3 start | +3V3 0.5 V | Margin (VCCPLL 0.5 V to +3V3 start) |
|---|---|---|---|---|---|---|---|---|---|
| 100 us | 0.1 mA | nom | 0.048 | 0.056 | 0.310 | 1.587 | 21.01 | 21.14 | 20.7 |
| 100 us | 15 mA | nom | 0.048 | 0.057 | 0.311 | 1.595 | 21.01 | 21.14 | 20.7 |
| 100 us | 0.1 mA | wc | 0.056 | 0.064 | 0.315 | 1.592 | 12.94 | 13.08 | 12.6 |
| 100 us | 15 mA | wc | 0.056 | 0.065 | 0.319 | 1.602 | 12.95 | 13.08 | 12.6 |
| 1 ms | 0.1 mA | nom | 0.392 | 0.405 | 0.653 | 1.930 | 21.35 | 21.49 | 20.7 |
| 1 ms | 15 mA | nom | 0.393 | 0.406 | 0.654 | 1.938 | 21.35 | 21.49 | 20.7 |
| 1 ms | 0.1 mA | wc | 0.472 | 0.484 | 0.733 | 2.010 | 13.36 | 13.50 | 12.6 |
| 1 ms | 15 mA | wc | 0.473 | 0.485 | 0.734 | 2.018 | 13.36 | 13.50 | 12.6 |
| 10 ms | 0.1 mA | nom | 3.69 | 3.76 | 3.95 | 5.22 | 24.64 | 24.78 | 20.7 |
| 10 ms | 15 mA | nom | 3.71 | 3.78 | 3.98 | 5.26 | 24.67 | 24.81 | 20.7 |
| 10 ms | 0.1 mA | wc | 4.49 | 4.55 | 4.75 | 6.02 | 17.38 | 17.51 | 12.6 |
| 10 ms | 15 mA | wc | 4.51 | 4.58 | 4.77 | 6.06 | 17.40 | 17.54 | 12.6 |
| 100 ms | 0.1 mA | nom | 35.3 | 35.9 | 35.7 | 37.0 | 56.47 | 56.60 | 20.8 |
| 100 ms | 15 mA | nom | 36.3 | 36.8 | 36.7 | 38.0 | 57.39 | 57.52 | 20.7 |
| 100 ms | 0.1 mA | wc | 43.3 | 43.9 | 43.7 | 45.0 | 56.39 | 56.52 | 12.7 |
| 100 ms | 15 mA | wc | 44.3 | 44.7 | 44.7 | 46.0 | 57.31 | 57.44 | 12.6 |

- VCCPLL is at 1.187 V in every run when +3V3 starts. `t_runv` and `t_res` are zero in all 16.
- The margin is U17's delay and nothing else; the core load does not matter (the LDO charges
  +1V2 in tens of us, VCCPLL follows with R10 x C19 = 0.48 ms).
- On the 100 ms ramp the buck starts with V5 at only 2.65 V, so +3V3 then climbs with V5 for about
  20 ms (in dropout) instead of in 1 ms. The order holds; the MCU sees a slow supply ramp.
- Below U17's valid VDD, BUCK_EN follows V5 (up to 0.8 V nominal, 1.7 V worst case). Harmless only
  because the buck's UVLO is higher. That gap is the design's one thin spot:

| Hypothetical: U17 still Hi-Z for ... after V5 > 1.7 V (100 us ramp, wc, 15 mA) | BUCK_EN cap | +3V3 start | VCCPLL then | Verdict |
|---|---|---|---|---|
| 100 us | none | 0.12 ms | 0.15 V | buck runs 40 us with the core down; +3V3 stays under 0.5 V |
| 300 us | none | 0.12 ms | 0.15 V | **violation**: +3V3 at 0.5 V at 0.26 ms |
| 1 ms | none | 0.12 ms | 0.15 V | **violation** |
| 100 us, 300 us | 100 nF | 13.8 ms | 1.19 V | pass |
| 1 ms | 100 nF | 1.01 ms | 1.02 V | pass (VCCPLL already above 0.5 V) |

No datasheet figure says U17 does this; it is the reason for optional change 2.

## 2. Brown-out and quick re-insert - PASS (active order), MARGINAL (left-over charge)

Setup: normal start, then at 40 ms a dip with 100 us edges, 60 ms of recovery.
`out/q2_brownout.csv`: 96 runs = two ways of dipping x 4 levels x 3 durations x 2 core loads x 2 corners.

- **Slot supply dips**: the source dips; V5 floats behind D1 and decays through its loads. This is
  what a supply dip, a pulled card or a pulled USB cable does.
- **V5 forced**: V5 itself is held at the level through 50 mohm (the literal question). Nothing on
  the card can do that short of a fault on V5; it also drains +3V3 backwards through the buck's
  body diode, so read it as a bound.

Worst of both loads and both corners per row:

| What dips | Level | Duration | Core lost (< 0.5 V)? 0.1 mA / 15 mA | Min VCCPLL (V) | Min +3V3 (V) | +3V3 when the core returns through 0.5 V | Buck restart after that |
|---|---|---|---|---|---|---|---|
| slot supply | 3 V | 1 / 10 / 100 ms | no / no | 1.19 | 2.72 | - | - |
| slot supply | 2, 1, 0 V | 1 ms | no / no | 1.19 | 2.71 | - | - |
| slot supply | 2 V | 10 ms | no / yes (wc only) | 1.08 / 0.00 | 1.52 | 1.58 V | 12.5 ms |
| slot supply | 2 V | 100 ms | yes (wc only) / yes (wc only) | 0.09 / 0.00 | 1.31 | 1.34 V | 12.5 ms |
| slot supply | 1 V, 0 V | 10 ms | no / yes | 1.04 / 0.00 | 1.49 | 1.59 V | 12.5 ms |
| slot supply | 1 V, 0 V | 100 ms | yes / yes | 0.00 | 1.29 | 1.34 V | 12.5 ms |
| V5 forced | 3 V | any | no / no | 1.19 | 2.98 | - | - |
| V5 forced | 2 V | any | no / no | 1.19 | 1.33 | - | - |
| V5 forced | 1 V | 1 ms | no / yes | 1.17 / 0.24 | 1.50 | 1.61 V | 12.5 ms |
| V5 forced | 1 V | 10 ms | no / yes | 0.94 / 0.00 | 1.46 | 1.52 V | 12.5 ms |
| V5 forced | 1 V | 100 ms | yes / yes | 0.00 | 1.27 | 1.31 V | 12.5 ms |
| V5 forced | 0 V | 1 ms | no / yes | 0.65 / 0.20 | 0.60 | 0.62 V | 12.5 ms |
| V5 forced | 0 V | 10 ms | yes / yes | 0.36 / 0.00 | 0.53 | 0.55 V | 12.5 ms |
| V5 forced | 0 V | 100 ms | yes / yes | 0.00 | 0.44 | 0.45 V | 12.5 ms |

**Does the buck ever run while VCCPLL < 0.5 V? No**: `t_runv` = 0 in all 96 runs and in 17
more (`q2_residual.csv`, first 8 rows of `q2_fix.csv`), with the supervisor as modelled. Whenever VCCPLL has been under the trip point, the buck comes back 12.5 ms (wc) or
20.7 ms (nom) after the core is through 0.5 V.

**Does +3V3 exist while VCCPLL < 0.5 V? Yes, as left-over charge.** Three things to know:

1. **On every power-down +3V3 outlasts the core.** The 69 uF on +3V3 feeds V5 backwards (through
   the buck's high-side switch, then its body diode), so V5 sits about 0.5 V under +3V3 and the
   LDO keeps the core alive until V5 falls under its start voltage; then the core (15 mA) is gone
   in under a millisecond while +3V3 still holds 1.3 to 1.9 V. The supervisor cannot change this.
   Lattice asks for no power-down order [mem].
2. **Re-power with charge left on +3V3.** If the outage is long enough to drop the core (about
   3 ms at 15 mA, about 60 ms at 0.1 mA) but shorter than +3V3's decay, the core comes up
   with 0.45 to 1.6 V still on the I/O rail. By the letter of "the same order when re-powered"
   [mem] that is a violation, although no regulator is driving +3V3. How long the charge lasts
   depends on the load below 1.8 V, which is a guess (`out/q2_residual.csv`, slot off, 15 mA core;
   +3V3 at the moment the core returns):

   | Outage | Left-over load 1k | 10k | 100k |
   |---|---|---|---|
   | 100 ms | 0.40 V | 1.33 V | 1.45 V |
   | 1 s | 0.00 V | 0.36 V | 1.18 V |
   | 5 s | 0.00 V | 0.00 V | 0.57 V |

   So a re-insert within about a second probably finds more than 0.5 V on +3V3. Whether the iCE40
   minds is not something a simulation can say; the MCU reloads the FPGA through CRESET after every
   start, which should clear any bad state. This needs the Lattice datasheet and a scope.
3. **A dip that the core survives does not restart the 20 ms.** For example the slot at 0 V for
   10 ms at 0.1 mA core load: VCCPLL stays up, +3V3 sags to 1.6 V (1.3 V for 100 ms at 2 V) and the
   buck restarts at once. No rail-order problem, but the MCU gets a sag without a guaranteed
   reset; it relies on the RP2350's own brown-out detector (on DVDD, 0.946 V nominal
   [local: `reference/pccard/mcu/rp2350-datasheet.txt`]).

**TPS3808 below 1.7 V.** Assumption [mem]: output valid (low) from VDD = 0.8 V; worst case used in
the wc corner: Hi-Z below 1.7 V, so the 100k pulls BUCK_EN up with V5. That is harmless in every
run because the buck's UVLO (2.3 to 2.5 V [task], 1.9 V falling in the wc corner [assumed]) is
above 1.7 V. The margin is 0.2 to 0.7 V and rests on two unverified datasheet numbers.

**V5 forced to 0 V for 1 ms at light load** keeps VCCPLL at 0.65 V only because of the assumed
body-diode drop of the LDO: do not trust the 0.15 V of margin.

**Smallest change.** With the supervisor as modelled there is no window where the regulators
violate the order, so none is required. The two optional changes (100 nF on BUCK_EN, 1k bleed on
+3V3) were run together (`out/q2_fix.csv`, first 8 rows): `t_runv` stays 0; the bleed brings the
left-over charge to 0.40 V after a 100 ms outage, but it is still 1.49 V after 10 ms.

The hypothetical supervisor of Q1 (Hi-Z for 100 or 300 us after V5 passes 1.7 V) after an outage,
wc corner, 15 mA core (`q2_fix.csv`, last 16 rows). Time the buck runs with the core under 0.5 V:

| What dips to 0 V | Duration | No capacitor, Hi-Z 100 us / 300 us | 100 nF on BUCK_EN, 100 us / 300 us |
|---|---|---|---|
| slot supply | 10 ms | 0 / 0 (core just back in time) | 0 / 0 |
| slot supply | 100 ms | 21 us / 199 us | 60 us / 215 us |
| V5 forced | 10 ms | 40 us / 221 us | 66 us / 220 us |
| V5 forced | 100 ms | 39 us / 225 us | 0 / 0 |

The capacitor helps only when V5 has been at 0 V long enough to empty it. In the realistic case
(slot off for 100 ms, V5 lingering at 1.7 V) it is charged and does nothing. Sensing +1V2 as well as VCCPLL adds nothing:
VCCPLL is behind +1V2 on the way up, and on the way down the LDO's own drop-out takes both.

## 3. DC level of VCCPLL and the trip point - trip PASS, level MARGINAL

`out/q3_dc.csv` (LDO model + R10 + divider + PLL current, `.op`), `out/q3_trip.csv` (corner arithmetic).

VCCPLL = V(+1V2) - 100 ohm x (I_PLL + 21.8 uA divider). The divider costs 2.2 mV; the PLL current
costs 10 mV per 0.1 mA.

| LDO output | I_PLL 0 | 0.1 mA | 0.2 mA | 0.34 mA | 0.5 mA | 1 mA |
|---|---|---|---|---|---|---|
| 1.200 V (typ) | 1.198 | 1.188 | 1.178 | 1.164 | 1.148 | 1.098 |
| 1.176 V (-2 %) | 1.174 | 1.164 | 1.154 | **1.140** | 1.124 | 1.074 |
| 1.164 V (-3 %) | 1.162 | 1.152 | 1.142 | 1.128 | 1.112 | 1.062 |

- VCCPLL stays >= 1.14 V only for I_PLL <= 0.58 mA (typical LDO), 0.34 mA (-2 %), 0.22 mA (-3 %).
  "Well under 1 mA" [task] is not tight enough to call this a pass: **MARGINAL** until the PLL
  supply current is read from the iCE40UP datasheet. LDO accuracy is [mem]; load regulation and
  temperature are not modelled. `fpga/top.v` instantiates SB_PLL40, so the current is real.
- Trip point (VCCPLL at which SENSE = 0.405 V; +/-2 % threshold [mem], 1 % resistors):

| | Falling trip | Rising trip (with 2.5 % hysteresis [mem]) |
|---|---|---|
| min | 0.981 V | 1.005 V |
| typ | 1.013 V | 1.038 V |
| max | 1.045 V | 1.071 V |

- Against the 0.5 V requirement: the lowest trip is 0.98 V. **PASS**, 0.48 V of margin.
- Against the LDO's minimum, so the buck is never held off: at start the PLL is off, VCCPLL =
  1.16 V (LDO -3 %) against a 1.071 V worst rising trip: **PASS**, 90 mV. In operation the buck
  would be shut off if VCCPLL fell under 1.045 V, i.e. I_PLL above 1.2 mA (-3 % LDO) to 1.5 mA (typ).
- SENSE input current (25 nA [mem]) into 13.2k is 0.3 mV: ignored.

## 4. USB attach inrush - PASS derated, MARGINAL nominal

Setup: VBUS steps 0 to 5 V (and 5.25 V) in 10 us through 0.1 ohm + 50 nH ("short") or 0.5 ohm +
1 uH ("long"), C53 100n on VBUS, D2, V5 capacitance, LDO and its capacitors, buck starting when U17
releases it. Slot open. Limit: 50 uC (10 uF at 5 V) [task]. `out/q4_usb_inrush.csv`, 8 runs.

| Cable | Caps | VBUS | Peak | Charge in 100 us | in 1 ms | Charge while > 100 mA | Verdict vs 50 uC |
|---|---|---|---|---|---|---|---|
| short | nominal | 5.0 V | 5.1 A | 52.5 uC | 57.2 uC | 50.9 uC | MARGINAL |
| short | nominal | 5.25 V | 5.3 A | 54.8 uC | 59.6 uC | 53.3 uC | MARGINAL |
| short | derated | 5.0 V | 2.6 A | 27.5 uC | 31.7 uC | 26.3 uC | PASS |
| short | derated | 5.25 V | 2.7 A | 28.6 uC | 32.8 uC | 27.4 uC | PASS |
| long | nominal | 5.0 V | 4.0 A | 52.5 uC | 57.3 uC | 50.8 uC | MARGINAL |
| long | nominal | 5.25 V | 4.2 A | 54.9 uC | 59.7 uC | 53.2 uC | MARGINAL |
| long | derated | 5.0 V | 2.6 A | 27.3 uC | 31.6 uC | 26.2 uC | PASS |
| long | derated | 5.25 V | 2.7 A | 28.4 uC | 32.7 uC | 27.4 uC | PASS |

- The nominal charge is V5's 9.5 uF to 4.87 V (46 uC) **plus the 1.2 V rail's 4.9 uF charged by
  the LDO in the same 100 us (6 uC)**, plus 0.5 uC for C53; VCCPLL adds 5 uC over the next 2 ms.
  The comment in `gen_sch.py` ("under USB's 10 uF attach limit") counts only V5. Real 0402 4.7 uF
  parts at 5 V bias are near the derated case, so in practice this passes with a factor of two.
- No overshoot: VBUS peaks at the step voltage, V5 at 4.87 V (5.12 V from 5.25 V), in both cables.
- **Buck start, 21 ms after attach** (soft start charging 69 uF to 3.3 V in 1 ms):

| Caps | Peak input current | Time above 100 mA | Charge in that time | Steady current after |
|---|---|---|---|---|
| nominal | 206 mA | 0.47 ms | 73 uC | 24 mA |
| derated | 135 mA | 0.26 ms | 30 uC | 24 mA |

  This is over the 100 mA an unconfigured USB 2.0 device may draw, for a fraction of a
  millisecond. If a compliance test adds it to the attach charge (I believe the USB-IF inrush test
  integrates everything above 100 mA [mem]) the total is 57 to 124 uC: **MARGINAL/FAIL by a strict
  reading**, of no practical consequence on a real host, and half of it comes from +3V3 carrying
  69 uF. The model is averaged: the true input current has the buck's switching bursts on top,
  smoothed by V5's capacitors.

## 5. Slot hot-insert - PASS (average-current rule), peak depends on the host

Setup: as Q4 but into VCC_SLOT (C2 10u + 3x100n directly on it), through D1. `out/q5_slot_inrush.csv`,
16 runs. PC Card 8.0 [local: `reference/pccard/standard/pccard80/02el80.txt` 4.10, `01ov80.txt`
glossary]: 100 mA **average over any 1 second** at 5 V before configuration; host VCC rise time
0.1 to 100 ms (10 to 90 %); hosts shall assume up to 150 uF of card capacitance; the standard says
the peak "is determined by ramp time and card capacitance" and sets no limit on it.

| Source | Edge | Caps | Peak | Charge in 100 us | in 1 ms | Time above 100 mA |
|---|---|---|---|---|---|---|
| 0.1 ohm + 50 nH | 10 us step | nominal | 9.9 A | 103 uC | 108 uC | 28 us |
| 0.1 ohm + 50 nH | 10 us step | derated | 5.0 A | 51 uC | 55 uC | 22 us |
| 0.5 ohm + 1 uH | 10 us step | nominal | 5.9 A | 103 uC | 108 uC | 52 us |
| 0.5 ohm + 1 uH | 10 us step | derated | 4.2 A | 51 uC | 55 uC | 29 us |
| 0.1 ohm + 50 nH | 100 us (10-90 %), the fastest a host may ramp | nominal | 1.19 A | 80 uC | 108 uC | 132 us |
| 0.1 ohm + 50 nH | 100 us (10-90 %) | derated | 0.77 A | 41 uC | 55 uC | 126 us |

(5.25 V rows are in the CSV: about 5 % more.) The buck start 21 ms later is the same as in Q4.

- Against the rule as written: 0.05 to 0.11 mC of inrush plus 24 mA steady is about 24 mC in the
  first second, against 100 mC. **PASS.** Card capacitance: 20 uF on the 5 V side (+69 uF behind
  the soft-started buck) against the 150 uF hosts must allow for.
- The 4 to 10 A peaks belong to an ideal source with a 10 us edge, which no PC Card socket is: the
  host switches VCC on after card detect with a ramp of at least 0.1 ms, and then the peak is
  C x dV/dt, about 1 A. Inrush into bulk capacitance is a grey area of the standard; the real
  limit is the Newton's slot switch, which is not modelled (resistance, current limit, ramp unknown).
- Firmware: Wi-Fi (150 to 350 mA at 3.3 V, about 110 to 270 mA at 5 V) must stay off until the
  card is configured to respect the 100 mA average.

## 6. The 12 MHz clock - PASS, 33R is sensible

Setup: 3.3 V ramp source (1 ns, and 0.3 ns as a check) -> driver resistance 35 ohm (4 mA) or
12 ohm (12 mA) [task]. The RP2350 datasheet [local: `reference/pccard/mcu/rp2350-datasheet.txt`
14.9.4] only guarantees VOH >= 2.62 V and VOL <= 0.5 V at the rated current, i.e. at worst 170 ohm
(4 mA) or 57 ohm (12 mA): the task's values are a strong driver, the right case for overshoot -> R13 -> lossless line 30 mm, 6 ps/mm (180 ps) -> 6 pF, with a
10 mm stub (60 ps) ending in 2 pF at the receiver end. `out/q6_clock.csv`, 36 runs.

Impedance: FPGA_CLK is not routed yet in `newton-card.kicad_pcb`, so length and layer are the
task's estimates. JLC's 7628 prepreg is 0.2104 mm, er 4.4 [local: `reference/jlc/pages/impedance.txt`;
the 0.8 mm table itself did not extract cleanly]. IPC-2141's microstrip formula [mem] gives **about
86 ohm** for a 0.1 mm trace over it, above the task's 50 to 70 ohm; over a 0.1 mm prepreg it would
be about 60 ohm. Runs cover 55, 70 and 90 ohm.

1 ns edge, at the FPGA pin:

| Drive | R13 | Overshoot = undershoot, Z0 55 / 70 / 90 ohm | Rise 10-90 %, 55 / 70 / 90 | Monotonic |
|---|---|---|---|---|
| 35 ohm | 0R | 0.13 / 0.30 / 0.48 V | 0.92 / 0.88 / 0.87 ns | yes |
| 35 ohm | 22R | 0.00 / 0.00 / 0.05 V | 1.44 / 1.26 / 1.12 ns | yes |
| 35 ohm | **33R** | 0.00 / 0.00 / 0.01 V | 1.77 / 1.54 / 1.38 ns | yes |
| 35 ohm | 47R | 0.00 / 0.00 / 0.01 V | 2.15 / 1.93 / 1.68 ns | yes |
| 12 ohm | 0R | **1.11 / 1.32 / 1.55 V** | 0.65 / 0.66 / 0.68 ns | **no**, rings back to 2.3 to 2.75 V |
| 12 ohm | 22R | 0.15 / 0.33 / 0.51 V | 0.90 / 0.87 / 0.86 ns | yes |
| 12 ohm | **33R** | 0.01 / 0.09 / 0.25 V | 1.10 / 1.01 / 0.97 ns | yes |
| 12 ohm | 47R | 0.00 / 0.00 / 0.04 V | 1.49 / 1.31 / 1.16 ns | yes |

Weakest driver the datasheet allows, with 33R: no overshoot, rise 4.7 to 5.4 ns (170 ohm) or 2.0 to
2.4 ns (57 ohm), monotonic. Slower, still far inside an 83 ns period.

0.3 ns edge with 33R: overshoot 0.01 to 0.05 V (35 ohm drive), 0.05 to 0.39 V (12 ohm drive, 55 to
90 ohm line), still monotonic. Falling edges mirror the rising ones (the model is symmetric).

- The line is 180 ps long against a 1 ns edge: it behaves as a lumped LC (about 13 to 22 nH,
  11 to 12 pF), not as a transmission line. What matters is total series resistance against
  sqrt(L/C), about 33 to 45 ohm; reflections as such play no part.
- **33R is a sensible value**: with either drive strength the edge is monotonic, overshoot is
  within 0.3 V of the rail (0.25 V worst: 12 mA drive on a 90 ohm trace), and the 1.0 to 1.8 ns
  edge is far faster than a 12 MHz clock (83 ns period) needs. 47R would be equally good and
  quieter. 0R with 12 mA drive is the one combination to avoid.
- Use the 4 mA drive setting; route the trace over an unbroken plane and keep the J6 stub short.
- Not shown: the pad's real I/V curve and slew, package inductance, the iCE40's clamp, crosstalk
  from neighbouring bus lines, a probe's ground lead (which will ring more than the trace does).

## Not done

- The Wi-Fi load step on +3V3 (30 mA to 150-350 mA): an averaged buck model has no loop, so its
  answer would be an artefact.
- U13 (STM809M) is left out: it only reports.
- Temperature, tolerance stacks beyond the two corners, Schottky leakage when hot (back-feed
  into a dead slot or a dead USB port).
