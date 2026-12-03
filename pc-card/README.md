# Newton Link Card: a PC Card for the Apple eMate 300

A 5 V PC Card (PCMCIA) that puts a Raspberry Pi RP2354B, Wi-Fi and Bluetooth, 8 MB of RAM, a microSD
slot and USB-C into the eMate's card slot. The eMate talks to it through a small register window on the
card bus, hundreds of times faster than its serial port; the card does the heavy work (TLS, a web proxy,
a remote screen, storage).

**Status, 2026-12-02: revision D, designed and checked on paper, not ordered, nothing proven on hardware.**
No firmware exists yet. Read "Before ordering" before spending money.

![The board, from SolidCraft](docs/board-3d.png)

| Top | Bottom |
|---|---|
| ![top](docs/board-top.png) | ![bottom](docs/board-bottom.png) |

The schematic as a PDF: [docs/schematic.pdf](docs/schematic.pdf).

## How it works

```
 eMate slot (5 V, 68 pins)                         card, 3.3 V side
 ───────────────────────────                       ─────────────────────────────────────────────
 A0-A9, CE1#, CE2#, OE#, WE#,  ──► 3 x 74LVC245A ──►┐
 IORD#, IOWR#, REG#, RESET                          │
 D0-D7  ──► 74LVC245A (rx) ──────────────────────► iCE40UP5K ◄── SPI, IRQ, 12 MHz ──► RP2354B ── Wi-Fi/BT (RM2)
 D0-D7  ◄── 74LVC8T245 (tx) ◄────────────────────── FPGA                                  │ ── 8 MB PSRAM
 READY, WP, INPACK# ◄── 74LVC8T245 ◄────────────────┘                                     │ ── microSD
 5 V ──► diode OR with USB 5 V ──► 1.2 V (FPGA core) ──► then 3.3 V buck                  └── USB-C, SWD, Qwiic
```

- **The FPGA is the card as the eMate sees it.** It answers every bus cycle by itself with plain gates on
  the bus strobes, as a memory chip would. No firmware and no clock sit in that path. It holds the card's
  identity data (CIS), the configuration registers, sixteen registers and two 2 KB queues.
- **The RP2354B does everything else.** At power-up it loads the FPGA (104 KB over SPI), gives it a 12 MHz
  clock, loads the identity data, then "arms" the card. From then on it moves bytes in and out of the
  FPGA's queues over SPI and runs Wi-Fi, TLS and storage.
- **Until the card is armed, nothing answers** and READY reads "busy". When the slot loses power the
  drivers let go by themselves.
- **A request from the Newton:** write BEGIN, the request's bytes to DATA, its LENGTH, then a command.
  STATUS shows BUSY until the RP2354B has queued the answer, then READY. The Newton reads LENGTH bytes
  from DATA. The full register list and the SPI protocol are the header comment of
  [fpga/linkcard.v](fpga/linkcard.v).

### Decisions worth knowing

- **Eight data bits, everything at even addresses.** The FPGA package has 39 pins, all used. Registers
  sit at even card addresses, as a card's identity data always does, so the card answers the same whether
  the eMate reads a byte or a word. The price: the ROM's ATA driver, which reads words, cannot use this
  card as a disk. Untested on an eMate.
- **Why an FPGA at all.** Revision A answered the bus from the RP2354B's PIO, revision B from discrete
  gates. Neither could be shown to meet the PC Card timing on paper. yyzkevin's PicoPCMCIA does answer
  from PIO, stretching every cycle with WAIT#, and works on real machines; that is cheaper by about $13 a
  board and worth trying (see "The WAIT# transistor").
- **Rail order.** The FPGA wants its 1.2 V core up before its 3.3 V pins. The 1.2 V regulator runs
  straight from 5 V, and a detector (U17) holds the 3.3 V buck off until the core and PLL supply is above
  1.0 V.
- **The WAIT# transistor.** The FPGA never needs WAIT#. Q2 is there so that an external Pico on the probe
  header J6, with the FPGA held in reset, can try the no-logic-chip way of answering the bus. Its gate is
  J6 pin 1.
- **Memory mode has no interrupt.** Pin 16 is plain READY until the card is configured as an I/O card
  (configuration index 2, not advertised yet). A Newton driver must poll.
- **Speed limit today.** SPI between FPGA and RP2354B is capped at 3 MHz (about 0.37 MB/s) because the
  FPGA samples it with its 36 MHz clock. A faster SPI front end is a change to `linkcard.v` only.

### What is on the board

| Block | Part | Notes |
|---|---|---|
| Bus slave | iCE40UP5K-SG48 (U14) | 514 logic cells and 10 block RAMs used. Closes timing at 43-45 MHz against 36 MHz. |
| Processor | RP2354B (U1), 2 MB flash inside | Its layout (decoupling, crystal, core regulator) is copied from Raspberry Pi's RP2350B minimal design. |
| Radio | Raspberry Pi RM2 (U3), 2.4 GHz Wi-Fi + Bluetooth | In the head, outside the slot, antenna at the far edge. |
| RAM | APS6404L 8 MB PSRAM (U4) | |
| Storage | microSD (J5), hinged, behind a load switch (U16) | |
| Data in / out | 74LVC245A (U5) / SN74LVC8T245 (U6) | Fixed directions. The 8T245 is high-impedance when either supply is missing. |
| Address and control in | 3 x 74LVC245A (U7-U9) | 5 V-tolerant inputs. |
| Status out | SN74LVC8T245 (U10) | READY, WP, INPACK#. Off until armed; resistors then say "busy". |
| Supervisors | STM809M (U13), TPS3808G01 (U17) | Slot supply good; FPGA core up before 3.3 V. |
| Power | 2 x B5819W, TLV62569 buck, ME6211 1.2 V | Slot 5 V or USB 5 V. JP1 is a link for measuring slot current. |
| USB-C (J2) | Device only | Programming by drag-and-drop (hold BOOT), serial console. |
| Debug | SWD (J3), BOOT and RESET buttons, Qwiic (J4), probe header J6 | J6 is unfitted: the FPGA side of the bus, the SPI link, the clock, a UART. |

Board: 54 x 110 mm, four layers, 0.8 mm thick, parts on top only. 51 mm wide and 82 mm long inside the
slot; a 54 x 28 mm head stays outside with the antenna, USB-C, the buttons and the debug sockets.

**The 68-pin connector (J1) is not a JLC part.** The plan is to move the connector, frame and covers over
from a PCMCIA-to-CompactFlash adapter. The footprint is the Amphenol 95622 straddle pattern from the
Sakura Amiga card (CC BY-SA 4.0) and has not been checked against a real adapter.

## What has been checked, and how

| Check | Command | Result |
|---|---|---|
| Schematic rules, netlist against the parts table | `tools/build.sh` | 0 violations; 733 pins, 0 wrong |
| Board rules | `tools/drc.sh` | 0 errors, 0 unconnected; 7 warnings (stubs from the reference layout) |
| FPGA bench, three delay corners | `make -C fpga test` | 222 checks x 3 pass |
| The same bench on the placed-and-routed netlist | `make -C fpga gl` | 212 checks x 3 pass |
| Formal proofs (SymbiYosys) | `make -C fpga formal` | 47 properties proven |
| FPGA place and route, three seeds | `make -C fpga bit` | 43-45 MHz against 36 MHz |
| Power-up, brown-out, USB inrush, the clock line (ngspice) | `sim/run.sh` | No change needed; three items marginal, see [sim/REPORT.md](sim/REPORT.md) |
| The Newton side, in an emulator | [emulator/](emulator/) | A Newton driver fetches a web page through a model of this card |

The gate-level run and the proofs each found a real bug that the ordinary bench passed: the FPGA drove
its data pins during host writes (a synthesis problem), and a read of DATA straight after a command
emptied an already empty queue. Both are fixed. Run them again after any change to `linkcard.v`.

What these do not show: anything electrical on a real eMate. The emulator has no bus timing, no CE1#/CE2#
lanes and no voltages, and it models a MessagePad 2x00 ROM, not the eMate's.

## Cost and time (JLCPCB, live figures of 2026-12-02)

| | 5 boards | 10 boards |
|---|---|---|
| Bare boards (4 layers, 0.8 mm, HASL) | $33.90 | $37.70 |
| Parts | $151.00 ($30.20 each) | $276.80 ($27.68 each) |
| Assembly fees (estimate, see below) | about $107 | about $112 |
| Shipping, standard | $7.55 | $8.38 |
| **Total, roughly** | **$300 ($60 each)** | **$435 ($44 each)** |

- The assembly figure is an estimate from JLC's fee schedule: setup, stencil, $3 for each of 23 non-basic
  part types, and a charge per joint (668). JLC has no assembly-quote API; the real number appears when
  the BOM is uploaded.
- The FPGA is $12.68 of each board's parts. The fixed fees are why 5 boards cost $60 each and 10 cost $44.
- Time: boards 3-4 days, assembly about 2-4 more (estimate), shipping 8-10 business days standard or 2-4
  by express ($28 plus about $16 duty).
- Stock: all 42 part types were in stock. Thinnest: the FPGA (33) and the RM2 radio (133). TI's own
  TPS3808G01 was out of stock, so the BOM names TECH PUBLIC's second source (C42394092).
- Not included: the 68-pin connector, which is salvaged and soldered by hand.

The order files are in [release/](release/): Gerbers, BOM and placement file for JLC, the board as a STEP
model, the FPGA bitstream, the two quotes and the stock answer as JLC returned them.

## Before ordering

1. **Check the connector footprint against a real adapter.** Print the board 1:1 and lay the opened
   adapter's connector on it: pad pitch, row spacing, the two holes 48.0 mm apart, which row is pin 1. If
   it is wrong, every board is scrap.
2. **Measure what the eMate does on the bus** with the ribbon-cable rig: CE1#/CE2#/A0 for byte and word
   accesses, cycle timing, slot current. The even-address scheme assumes it.
3. **Check JLC's placement preview.** The rotations in the placement file are KiCad's angles and have
   not been checked against JLC's convention.
4. **Choose the via option** 0.2 mm hole / 0.45 mm pad on the order form (the quote used the default).
5. **Second-source supervisor.** U17's power-up behaviour is assumed to match TI's datasheet. Measure
   rail order on the first board: 1.2 V before 3.3 V.
6. **Power distribution is autorouter-grade.** The inner 3.3 V layer also carries signals and is cut into
   islands, so 3.3 V is really distributed by tracks. Connected, not reviewed by a person.
7. **Firmware does not exist**: the bitstream loader, the SPI protocol, Wi-Fi. A board that arrives
   cannot be tested until the loader is written.

## Ideas not done

- **A CompactFlash version.** CF is the same bus on 50 pins; it would fit the eMate through a passive
  adapter and also a Psion 5mx, and its connector is a stocked part. It needs a new outline with parts on
  both sides and a supply that works from 3.3 V as well as 5 V.
- **Looking like a serial card.** If the card presented a standard 16550 modem, Newton OS (and EPOC)
  would need no driver, at the price of serial-card speed.
- **Dropping the FPGA**, if the rig shows PIO with WAIT# is fast enough on a real eMate.

## Licence

Apache License 2.0 ([LICENSE](LICENSE)) for everything written for this project: the generator scripts, the
FPGA logic and its checks, the simulations, the documents and the board design they produce.

Not ours, and under their own terms:

- `lib/newton_card.pretty/PCMCIA_68_Straddle.kicad_mod`: from the Sakura Amiga card, CC BY-SA 4.0.
- The rest of `lib/`: symbols, footprints and 3D models of JLCPCB parts as EasyEDA/LCSC publish them.
- The processor's placement and tracks on the board: copied from Raspberry Pi's RP2350B minimal design.
- `emulator/`: a patch against the newton-re reconstruction; it follows that project's terms.

## Layout of this folder

| Path | What |
|---|---|
| `newton-card.kicad_pro/.kicad_sch/.kicad_pcb` | The KiCad 10 project. The schematic and the unrouted board are generated: edit the scripts. The routed board is the autorouter's output and is not reproducible run to run. |
| `tools/gen_sch.py` | The design itself: every part, its JLC number and every pin's net. Also writes `fpga/linkcard.pcf`. |
| `tools/gen_pcb.py` | Outline, placement, planes; copies the RP2350B reference layout around the processor. |
| `tools/build.sh`, `tools/drc.sh`, `tools/check_netlist.py` | Schematic, checks and unrouted board in one go; DRC summary; netlist against the parts table. |
| `tools/route.py`, `tools/pour.py`, `tools/jlc_files.py` | Autoroute (Freerouting 2.6.0, about 50 minutes); ground pours and clean-up; the JLC order files. |
| `tools/jlc.py`, `tools/make_models.py` | Calls JLCPCB's API through a local MCP server (quotes and stock; ordering is switched off); makes the 3D models KiCad's library lacks. |
| `fpga/` | `linkcard.v` (the bus slave; its header is the register map), `top.v`, the bench, `formal/`, `Makefile`. |
| `sim/` | ngspice decks and report for power-up, inrush and the clock line. |
| `emulator/` | The Newton side: a patch for the newton-re reconstruction with the card's model and a driver. |
| `lib/` | Symbols, footprints and 3D models of the JLC parts (from EasyEDA), and the connector footprint. |
| `docs/`, `release/` | Renders and the schematic PDF; the order files, STEP model, bitstream and quotes. |

Not in git: `build/` (outputs), `reference/` (datasheets, the PC Card Standard, prior designs; about
700 MB), `.venv/`, `tools/bin/` (the Freerouting jar), and the earlier revisions.

```sh
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python kicad-sch-api easyeda2kicad
brew install icarus-verilog yosys nextpnr-ice40 icestorm sby z3 ngspice     # FPGA and simulation tools
tools/build.sh                                   # schematic + checks + unrouted board
KPY=<KiCad>/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3
$KPY tools/route.py && $KPY tools/pour.py && tools/drc.sh                    # route, pour, check
python3 tools/jlc_files.py newton-card-revD      # order files into build/jlc/
make -C fpga test gl formal bit                  # every FPGA check, then the bitstream
```

`tools/gen_pcb.py` expects Raspberry Pi's RP2350B minimal KiCad design under `reference/rp2350/`.
