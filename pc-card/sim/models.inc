* models.inc - behavioural models for the Newton card power tree.
* NOT vendor models.  Every number marked (mem) is a typical/limit value recalled from the
* manufacturer's datasheet and NOT checked against a copy in this repo; see REPORT.md.
* All models are averaged/static: no switching ripple, no control-loop dynamics, no thermal effects.

* B5819W-like Schottky: Vf ~0.30 V @ 0.1 A, ~0.47 V @ 1 A, Cj 110 pF (mem).  Leakage is the 25 C value.
.model DSCH D(IS=3u N=1.05 RS=0.12 CJO=110p BV=40)
* MOSFET body diode (LDO pass device, buck high-side switch)
.model DBODY D(IS=1e-13 N=1 RS=0.3)
.model SWOD SW(VT=0.5 VH=0 RON=200 ROFF=100MEG)
.model SWF  SW(VT=0.5 VH=0 RON=0.05 ROFF=100MEG)

.func sg(x,w) {0.5*(1+tanh((x)/(w)))}
* resettable timer current: ramps a 1 uF node 0 -> 1 V in t while go=1 (settles at 1.02), clears in ~50 us
.func tmr(go,v,t) {(go)*(1u/(t))*min(1,max(0,(1.02-(v))/0.02)) - (1-(go))*(v)*0.05}

* ---- ME6211C12: 1.2 V PMOS LDO ------------------------------------------------------------
* vout = min(vset, vin - I*rdrop), sourcing only, current limit, on above "von".
* von: the datasheet gives a 2.0 V minimum operating input, no UVLO figure (mem): 1.6 V typ assumed.
* Body diode vout->vin assumed (no reverse blocking claimed in the datasheet, mem).
* Limits: no start-up delay, no overshoot, no PSRR, no load transient.
.subckt ME6211 vin vout gnd params: vset=1.2 von=1.6 ilim=0.4 rdrop=2 iq=50u
Bon on 0 V = sg(v(vin,gnd)-{von}, 0.02)
Bi vin vout I = v(on)*max(0, min({ilim}, min(20*({vset}-v(vout,gnd)), (v(vin,gnd)-v(vout,gnd))/{rdrop})))
Biq vin gnd I = {iq}*v(on)
Dbody vout vin DBODY
.ends

* ---- TPS3808G01: supervisor, open-drain RESET#, delay td -------------------------------------
* RESET# is released td after SENSE > vit (+hyst) and is pulled low again at once when SENSE < vit.
* vvalid : VDD above which the output stage is able to pull low.  Datasheet: output valid from
*          VDD = 0.8 V, operating from 1.7 V (mem).  Worst case used here: 1.7 V (Hi-Z below).
* vtim   : VDD below which the delay timer is cleared (nominal 1.5 V, an assumption);
*          0 = a VDD dip never clears the timer (worst case).
* tstart : extra time after VDD > vvalid during which the output is still Hi-Z (1 us nominal;
*          a hypothetical used only in the sensitivity runs - no datasheet figure).
.subckt TPS3808 sense vdd rst gnd done params: vit=0.405 hyst=0.004 td=20m vvalid=0.8 vtim=1.5 tstart=1u
Bok ok 0 V = sg(v(sense,gnd)-{vit}-{hyst}*(1-v(done)), 0.5m)*sg(v(vdd,gnd)-{vtim}, 0.01)
Btm 0 tm I = tmr(v(ok), v(tm), {td})
Ctm tm 0 1u
Rtm tm 0 1G
Bdone done 0 V = sg(v(tm)-0.99, 0.003)
Bvv 0 vvt I = tmr(sg(v(vdd,gnd)-{vvalid}, 0.01), v(vvt), {tstart})
Cvv vvt 0 1u
Rvv vvt 0 1G
Bg g 0 V = (1-v(done))*sg(v(vvt)-0.99, 0.003)
S1 rst gnd g 0 SWOD
.ends

* ---- TLV62569: 2 A synchronous buck, AVERAGED ---------------------------------------------------
* run = UVLO ok (hysteresis uvr/uvf) and EN > ven, after tdly; then the reference ramps in tss.
* Output: current source min(loop, current limit, (vin-vout)/ron), no sinking in regulation;
* with the device enabled and vin < vout the high-side switch (100% duty) conducts backwards;
* disabled, only the high-side body diode (vout -> vin through L) remains.
* Input current from power balance (eta).  The inductor is left out (no ripple, no LC ringing).
* uvr/uvf 2.4/2.2 V, tss ~1 ms, tdly ~0.2 ms: (mem); ven 0.4..1.2 V is the task statement.
.subckt TLV62569 vin en out gnd run params: vset=3.327 uvr=2.4 uvf=2.2 ven=0.8 tdly=200u tss=1m ilim=2.5 ron=0.25 eta=0.9 iq=35u
Buv uvc 0 V = sg(v(vin,gnd)-{uvr}+({uvr}-{uvf})*v(uvs), 0.005)
Ruv uvc uvs 1k
Cuv uvs 0 1n
Bon on 0 V = v(uvs)*sg(v(en,gnd)-{ven}, 0.01)
Bd 0 d I = tmr(v(on), v(d), {tdly})
Cd d 0 1u
Rd d 0 1G
Brun run 0 V = sg(v(d)-0.99, 0.003)
Bs 0 ss I = tmr(v(run), v(ss), {tss})
Css ss 0 1u
Rss ss 0 1G
Bfw fw 0 V = min(min(50*({vset}*min(v(ss),1)-v(out,gnd)), {ilim}), (v(vin,gnd)-v(out,gnd))/{ron})
Bio io 0 V = v(run)*max(v(fw), min(0, (v(vin,gnd)-v(out,gnd))/{ron}))
Bout gnd out I = v(io)
Bin vin gnd I = (v(io)>0 ? v(io)*max(v(out,gnd),0)/({eta}*max(v(vin,gnd),1)) : v(io)) + {iq}*v(uvs)
Dbody out vin DBODY
.ends
