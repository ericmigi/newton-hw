* board.inc - the card's power tree, from tools/gen_sch.py / build/parts.json (Rev C).
* Nodes: vslot vbus v5 p1v2 vccpll sense buck_en p3v3.  Sources are in the decks.
* Parameters (defaults = nominal corner); run.py overrides them per case.
.param k5 = 1        $ capacitance left at 5 V bias   (derated run: 0.45)
.param k3 = 1        $ capacitance left at 3.3 V bias (derated run: 0.6)
.param k1 = 1        $ capacitance left at 1.2 V bias (derated run: 0.9)
.param icore = 0.1m  $ FPGA core current
.param ipll = 0.1m   $ PLL supply current
.param i3 = 30m      $ +3V3 load while +3V3 > 1.8 V (MCU idle)
.param r3res = 10k   $ what is left of the +3V3 load below 1.8 V (a guess)
.param cen = 5p      $ capacitance on BUCK_EN (5 pF = pins only; proposed fix: 100n)
.param ldo_von = 1.6
.param ldo_vset = 1.2
.param tps_td = 20m
.param tps_vvalid = 0.8
.param tps_vtim = 1.5
.param tps_tstart = 1u
.param tps_vit = 0.405
.param buck_ven = 0.8
.param buck_uvr = 2.4
.param buck_uvf = 2.2
.param buck_tdly = 200u
.param buck_tss = 1m
.include models.inc

* --- slot side: C2 10u + C1,C5,C10 100n, pull-ups ignored
C2 vslot c2e {10u*k5}
Rc2 c2e 0 5m
C1 vslot c1e 300n
Rc1 c1e 0 10m
D1 vslot v5 DSCH
* --- USB side: C53 100n
C53 vbus c53e 100n
Rc53 c53e 0 30m
D2 vbus v5 DSCH
* --- V5: C20 + C49 4.7u, C50 100n
C20 v5 c20e {9.4u*k5}
Rc20 c20e 0 5m
C50 v5 c50e 100n
Rc50 c50e 0 30m
* --- 1.2 V: U15, C17 4.7u + C15,C16 100n; R10 100R; C19 4.7u + C18 100n
XU15 v5 p1v2 0 ME6211 vset={ldo_vset} von={ldo_von}
C17 p1v2 0 {4.7u*k1+200n}
Bcore p1v2 0 I = {icore}*tanh(max(v(p1v2),0)/0.3)
R10 p1v2 vccpll 100
C19 vccpll 0 {4.7u*k1+100n}
Bpll vccpll 0 I = {ipll}*tanh(max(v(vccpll),0)/0.3)
R14 vccpll sense 33k
R15 sense 0 22k
Csense sense 0 5p
* --- U17 supervisor -> BUCK_EN
XU17 sense v5 buck_en 0 tpsdone TPS3808 td={tps_td} vvalid={tps_vvalid} vtim={tps_vtim} tstart={tps_tstart} vit={tps_vit}
R16 v5 buck_en 100k
Cen buck_en 0 {cen}
* --- U2 buck -> +3V3: C51 22u, C52,C32,C33,C43 10u, C34 4.7u, 23 x 100n  (69 uF nominal)
XU2 v5 buck_en p3v3 0 buckrun TLV62569 ven={buck_ven} uvr={buck_uvr} uvf={buck_uvf} tdly={buck_tdly} tss={buck_tss}
C51 p3v3 c51e {66.7u*k3}
Rc51 c51e 0 3m
C3 p3v3 0 2.3u
B3 p3v3 0 I = {i3}*0.5*(1+tanh((v(p3v3)-1.8)/0.1))
R3res p3v3 0 {r3res}
* --- rail-order flags (Lattice: core and PLL above 0.5 V before the I/O supplies)
* res  : +3V3 present (>0.5 V) while VCCPLL or +1V2 is below 0.5 V
* runv : the buck is RUNNING while VCCPLL or +1V2 is below 0.5 V  (the real sequencing fault)
Bcorelow corelow 0 V = 1 - sg(v(vccpll)-0.5, 0.002)*sg(v(p1v2)-0.5, 0.002)
Bres res 0 V = sg(v(p3v3)-0.5, 0.002)*v(corelow)
Brunv runv 0 V = v(buckrun)*v(corelow)
.options method=gear reltol=1e-3 abstol=1n vntol=10u
