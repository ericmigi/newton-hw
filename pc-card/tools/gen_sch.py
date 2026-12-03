#!/usr/bin/env python3
"""Generate newton-card.kicad_sch from the netlist below.

Run:  KICAD_SYMBOL_DIR=<KiCad>/SharedSupport/symbols .venv/bin/python tools/gen_sch.py
Every pin gets a net label at its end (no drawn wires); a pin with no net gets
a no-connect flag.  Edit the PARTS table, re-run, then re-run ERC (tools/check.sh).
"""
import os, sys
import kicad_sch_api as ksa

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ksa.get_symbol_cache().add_library_path(os.path.join(ROOT, "lib", "newton_card.kicad_sym"))
sch = ksa.create_schematic("newton-card")
sch.set_paper_size("A0")

NC = None
PARTS = []          # (ref, lib_id, value, footprint, lcsc, (x, y), {pin name or number: net})

GROUP = {}          # ref -> placement group (the row it was listed in), for tools/gen_pcb.py
def part(ref, lib, value, fp, lcsc, pos, nets, group=None):
    PARTS.append((ref, lib, value, fp, lcsc, pos, nets))
    GROUP[ref] = group or ref

FP = "newton_card:"
R0402, C0402 = "Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric"
C0603, C0805 = "Capacitor_SMD:C_0603_1608Metric", "Capacitor_SMD:C_0805_2012Metric"
RPACK = "Resistor_SMD:R_Array_Convex_4x0402"
# value -> LCSC part (JLC stock checked 2026-11-30, see docs/bom-notes.md)
RL = {"0R": "C17168", "27R": "C2909343", "33R": "C25105", "470R": "C25117", "1k": "C11702",
      "4.7k": "C25900", "5.1k": "C25905", "10k": "C25744", "22k": "C25768", "33k": "C25779",
      "100k": "C25741", "100R": "C22775", "2.2k": "C25879"}
RL["4.7k"] = "C25900"
CL = {"100n": ("C307331", C0402), "15p": ("C1548", C0402), "4.7u": ("C23733", C0402),
      "10u": ("C19702", C0603), "22u": ("C98190", C0805)}

_rows = {}
def row(name, x, y, pitch=12.7):
    _rows[name] = [x, y, pitch]
_cur = [None]
def _next(rowname):
    r = _rows[rowname]; pos = (r[0], r[1]); r[0] += r[2]; _cur[0] = rowname; return pos

_n = {"R": 0, "C": 0, "RN": 0}
def R(value, a, b, rowname):
    _n["R"] += 1
    part(f"R{_n['R']}", "Device:R", value, R0402, RL[value], _next(rowname), {"1": a, "2": b}, rowname)
def C(value, a, rowname, b="GND"):
    _n["C"] += 1
    lcsc, fp = CL[value]
    part(f"C{_n['C']}", "Device:C", value, fp, lcsc, _next(rowname), {"1": a, "2": b}, rowname)
def RN(value, lcsc, pairs, rowname):
    """4-resistor array: pairs = [(a, b)] * 4, element n is pins n and 9-n."""
    _n["RN"] += 1
    nets = {}
    for i, (a, b) in enumerate(pairs, 1):
        nets[str(i)] = a; nets[str(9 - i)] = b
    part(f"RN{_n['RN']}", "Device:R_Pack04", value, RPACK, lcsc, _next(rowname), nets, rowname)

# ---------------------------------------------------------------- PC Card connector
# 16-bit PC Card pinout, PC Card Standard 8.0 Electrical Specification Tables 4-1/4-2.
HOSTPINS = {
    1: "GND", 2: "H_D3", 3: "H_D4", 4: "H_D5", 5: "H_D6", 6: "H_D7", 7: "H_CE1#", 8: "H_A10",
    9: "H_OE#", 10: "H_A11", 11: "H_A9", 12: "H_A8", 13: "H_A13", 14: "H_A14", 15: "H_WE#",
    16: "H_RDY", 17: "VCC_J", 18: NC, 19: NC, 20: "H_A15", 21: "H_A12",
    22: "H_A7", 23: "H_A6", 24: "H_A5", 25: "H_A4", 26: "H_A3", 27: "H_A2", 28: "H_A1",
    29: "H_A0", 30: "H_D0", 31: "H_D1", 32: "H_D2", 33: "H_WP", 34: "GND",
    35: "GND", 36: "GND", 37: "H_D11", 38: "H_D12", 39: "H_D13", 40: "H_D14", 41: "H_D15",
    42: "H_CE2#", 43: NC, 44: "H_IORD#", 45: "H_IOWR#", 46: NC, 47: NC, 48: NC, 49: NC,
    50: NC, 51: "VCC_J", 52: NC, 53: NC, 54: NC, 55: NC, 56: NC, 57: NC,
    58: "H_RESET", 59: "H_WAIT#", 60: "H_INPACK#", 61: "H_REG#", 62: "H_BVD2", 63: "H_BVD1",
    64: "H_D8", 65: "H_D9", 66: "H_D10", 67: "GND", 68: "GND",
}   # 18/52 VPP, 19 A16, 43/57 VS1#/VS2# open (5 V card), 46-50 53-56 A17-A25
part("J1", "Connector_Generic:Conn_02x34_Top_Bottom", "PC Card 68P (salvaged)",
     FP + "PCMCIA_68_Straddle", "", (60, 150), {str(k): v for k, v in HOSTPINS.items()})

row("hostpull", 110, 50)
CTL = ["CE1#", "CE2#", "OE#", "WE#", "IORD#", "IOWR#", "REG#", "RESET"]
for i in (0, 4):    # spec Table 4-16: card pulls its control inputs up, >= 10k
    RN("100k", "C326786", [("H_" + s, "VCC_SLOT") for s in CTL[i:i + 4]], "hostpull")
for i in (0, 4, 8, 12):   # and address down, >= 100k
    RN("100k", "C326786", [(f"H_A{n}", "GND") for n in range(i, i + 4)], "hostpull")
R("10k", "H_BVD1", "VCC_SLOT", "hostpull")
R("10k", "H_BVD2", "VCC_SLOT", "hostpull")
for i in (0, 4, 8, 12):   # data down, >= 100k.  D8-D15 go nowhere else: this is an 8-bit card
    RN("100k", "C326786", [(f"H_D{n}", "GND") for n in range(i, i + 4)], "hostpull")
C("100n", "VCC_SLOT", "hostpull"); C("10u", "VCC_SLOT", "hostpull")

# ---------------------------------------------------------------- level shifting (Rev C)
# Data: two fixed-direction buffers, so nothing ever changes direction while enabled.
#   U5 74LVC245A at 3.3 V: slot -> FPGA (5 V-tolerant inputs, TTL thresholds), enabled by RX_OE#
#   U6 SN74LVC8T245, A side 3.3 V, B side slot 5 V: FPGA -> slot, enabled by TX_OE#
# The 8T245 (as in yyzkevin's PicoPCMCIA and the NHCI card) is high-impedance on both sides when
# EITHER supply is at ground, and its ports have no clamp to a dead rail: a card on USB cannot
# push current into an unpowered slot, nor the slot into an unpowered card.  It is specified from
# 1.65 to 5.5 V on the slot side, so no supervisor threshold has to protect it.
B245 = FP + "TSSOP-20_L6.5-W4.4-P0.65-LS6.4-BL"
B24 = FP + "TSSOP-24_L7.8-W4.4-P0.65-LS6.4-BL"
SOT5 = FP + "SOT-23-5_L3.0-W1.7-P0.95-LS2.8-BR"
def lvc8t(ref, pos, a, b, oe):
    """SN74LVC8T245PWR, A (3.3 V) to B (slot).  The SN74LVC4245A symbol has the same 24 pins by number."""
    nets = {"1": "+3V3", "2": "+3V3", "11": "GND", "12": "GND", "13": "GND", "22": oe, "23": "VCC_SLOT", "24": "VCC_SLOT"}
    for i in range(8):
        nets[str(3 + i)] = a[i] if i < len(a) else "GND"         # spare inputs tied off
        if i < len(b): nets[str(21 - i)] = b[i]
    part(ref, "newton_card:SN74LVC4245APWR", "SN74LVC8T245", B24, "C27643", pos, nets)
    C("100n", "+3V3", "xcvrR"); C("100n", "VCC_SLOT", "xcvrR")
row("xcvrR", 110, 420)
rx = {"DIR": "+3V3", "~{OE}": "RX_OE#", "GND": "GND", "VCC": "+3V3"}
for i in range(8):
    rx[f"A{i}"] = f"H_D{i}"; rx[f"B{i}"] = f"X_D{i}"
part("U5", "newton_card:74LVC245APW,118", "74LVC245A", B245, "C6082", (130, 120), rx)
C("100n", "+3V3", "xcvrR")
lvc8t("U6", (170, 120), [f"X_D{n}" for n in range(8)], [f"H_D{n}" for n in range(8)], "TX_OE#")
for i in (0, 4):
    RN("100R", "C48442", [(f"X_D{n}", f"F_D{n}") for n in range(i, i + 4)], "xcvrR")
R("10k", "RX_OE#", "+3V3", "xcvrR"); R("10k", "TX_OE#", "+3V3", "xcvrR")

INBUF = [("U7", [f"A{n}" for n in range(8)]),
         ("U8", ["A8", "A9", "CE1#", "CE2#", "OE#", "WE#", "IORD#", "IOWR#"]),
         ("U9", ["REG#", "RESET", "SLOT_OK", None, None, None, None, None])]
for k, (u, sigs) in enumerate(INBUF):
    # 74LVC245A at 3.3 V: 5 V-tolerant inputs with TTL thresholds, A (host) to B (FPGA).
    nets = {"DIR": "+3V3", "~{OE}": "GND", "GND": "GND", "VCC": "+3V3"}
    for i, s in enumerate(sigs):
        if s is None:
            nets[f"A{i}"] = "GND"; continue           # spare channel: input tied off, output open
        nets[f"A{i}"] = "H_" + s; nets[f"B{i}"] = s
    part(u, "newton_card:74LVC245APW,118", "74LVC245A", B245, "C6082", (130 + 40 * k, 190), nets)
    C("100n", "+3V3", "xcvrR")
# Slot supply supervisor (ST, 4.38 V typical, push-pull, output valid down to 1 V): tells the FPGA
# and the MCU that the slot is up.  It no longer protects anything: the slot drivers look after
# themselves.  The pull-down holds the line when the slot is dead.
part("U13", "newton_card:MAX809M_C19631721", "STM809M 4.38V", FP + "SOT-23-3_L2.9-W1.3-P1.90-LS2.4-BL-1",
     "C155645", (250, 190), {"GND": "GND", "RESET": "H_SLOT_OK", "VCC": "VCC_SLOT"})
R("100k", "H_SLOT_OK", "GND", "xcvrR")

# Status outputs: READY/IREQ#, INPACK#, WP/IOIS16# through a second 8T245, enabled by the FPGA
# only once the MCU has armed the card (STAT_OE#, pulled off).  Until then, and whenever a supply
# is missing, the slot-side resistors say READY low (busy; 1k against the host's 10k pull-up),
# WP low, INPACK# high.  WAIT# is not connected: the card never needs it.
lvc8t("U10", (130, 245), ["RDY", "INPACK_N", "IOIS16_N"], ["H_RDY", "H_INPACK#", "H_WP"], "STAT_OE#")
R("10k", "STAT_OE#", "+3V3", "xcvrR")
R("1k", "H_RDY", "GND", "xcvrR"); R("10k", "H_WP", "GND", "xcvrR"); R("10k", "H_INPACK#", "VCC_SLOT", "xcvrR")
# WAIT#: the FPGA never needs it, so it has no FPGA pin.  An open-drain FET whose gate is only on the probe
# header (J6 pin 1, held low by 2.2k) lets an external Pico on J6, with the FPGA held in reset, try the
# no-logic-chip way of answering the bus (yyzkevin's), which stretches every cycle.  The host pulls WAIT# up.
# AO3400A: Vgs(th) 1.45 V at most, so a 3.3 V gate turns it fully on.
part("Q2", "newton_card:2N7002", "AO3400A", FP + "SOT-23-3_L2.9-W1.3-P1.90-LS2.4-BR", "C20917", (170, 245),
     {"G": "WAIT_G", "S": "GND", "D": "H_WAIT#"})
R("2.2k", "WAIT_G", "GND", "xcvrR")

# ---------------------------------------------------------------- FPGA: the bus slave (fpga/linkcard.v)
FPGA_PINS = {2: "F_D0", 3: "F_D1", 4: "F_D2", 6: "F_D3", 9: "F_D4", 10: "F_D5", 11: "F_D6", 12: "F_D7",
             13: "RX_OE#", 18: "TX_OE#",
             19: "A0", 20: "A1", 21: "A2", 23: "A3", 25: "A4", 26: "A5", 27: "A6", 28: "A7", 31: "A8", 32: "A9",
             34: "CE1#", 35: "FPGA_CLK", 48: "OE#", 36: "WE#", 37: "IORD#", 38: "IOWR#", 42: "REG#",
             39: "CE2#", 40: "RESET", 41: "SLOT_OK",           # the three open-drain pins, used as inputs
             43: "STAT_OE#", 44: "RDY", 45: "INPACK_N", 46: "IOIS16_N", 47: "FPGA_IRQ",
             14: "FPGA_MISO", 15: "FPGA_SCK", 16: "FPGA_SS", 17: "FPGA_MOSI"}
fpga = {str(k): v for k, v in FPGA_PINS.items()}
fpga.update({"1": "+3V3", "22": "+3V3", "33": "+3V3", "24": "+3V3",       # VCCIO_2, SPI_VCCIO1, VCCIO_0, VPP_2V5
             "5": "+1V2", "30": "+1V2", "29": "VCCPLL", "7": "FPGA_CDONE", "8": "FPGA_CRESET", "49": "GND"})
part("U14", "newton_card:ICE40UP5K-SG48I", "iCE40UP5K", FP + "QFN-48_L7.0-W7.0-P0.50-TL-EP5.4-1", "C2678152",
     (250, 300), fpga)
for _ in range(4): C("100n", "+3V3", "xcvrR")
C("100n", "+1V2", "xcvrR"); C("100n", "+1V2", "xcvrR"); C("4.7u", "+1V2", "xcvrR")
R("100R", "+1V2", "VCCPLL", "xcvrR"); C("100n", "VCCPLL", "xcvrR"); C("4.7u", "VCCPLL", "xcvrR")
# CRESET is held low until the MCU drives it; SS has no pull-up, so the FPGA can only ever start
# as an SPI slave (the MCU holds SS low while it lets CRESET go).
R("10k", "FPGA_CDONE", "+3V3", "xcvrR"); R("10k", "FPGA_CRESET", "GND", "xcvrR")
R("33R", "FPGA_CLK_R", "FPGA_CLK", "xcvrR")       # 12 MHz from the MCU's crystal (GPIO23, clk_gpout1)
# Rail order.  The core's 1.2 V comes straight from the 5 V rail; the 3.3 V buck is held off by
# U17 (TPS3808G01, 0.405 V sense) until the FILTERED PLL supply, the last of the core rails, is
# above 1.01 V, plus 20 ms.  So core and PLL are up before any 3.3 V exists, on every start, and
# if 1.2 V ever sags the whole 3.3 V domain, MCU included, goes down with it and starts again.
part("U15", "newton_card:ME6211C12M5G-N", "ME6211 1.2V", FP + "SOT-23-5_L3.0-W1.7-P0.95-LS2.8-BL", "C236672",
     (330, 300), {"VIN": "V5", "VSS": "GND", "CE": "V5", "VOUT": "+1V2"})
C("4.7u", "V5", "xcvrR")
# TPS3808G01DBVR: 1 RESET# (open drain), 2 GND, 3 MR# (own pull-up), 4 CT (open: 20 ms), 5 SENSE, 6 VDD.
# Wired by pin number onto the six-pin USBLC6 symbol.
# LCSC C42394092 is TECH PUBLIC's TPS3808G01DBVR (TI's own, C19653, was out of stock at JLC on 2026-12-01):
# a second source whose power-up behaviour has not been checked against TI's datasheet.  Measure rail order.
part("U17", "newton_card:USBLC6-2SC6", "TPS3808G01", FP + "SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BL", "C42394092", (330, 340),
     {"1": "BUCK_EN", "2": "GND", "5": "PLL_SENSE", "6": "V5"})
R("33k", "VCCPLL", "PLL_SENSE", "xcvrR"); R("22k", "PLL_SENSE", "GND", "xcvrR")    # 0.405 V * (1 + 33/22) = 1.01 V
R("100k", "BUCK_EN", "V5", "xcvrR")

# ---------------------------------------------------------------- MCU
# The MCU no longer touches the bus: it loads the FPGA at start and talks to it over SPI0.
GPIO = {0: "FPGA_MISO", 1: "FPGA_SS", 2: "FPGA_SCK", 3: "FPGA_MOSI", 4: "FPGA_CRESET", 5: "FPGA_CDONE",
        6: "FPGA_IRQ", 7: "SLOT_OK", 8: "UART_TX", 9: "UART_RX", 10: "GP10", 11: "GP11", 23: "FPGA_CLK_R",
        19: "PSRAM_CS", 20: "SD_PWR_EN", 21: "LED_A",
        34: "WL_ON", 35: "WL_D", 36: "WL_CS", 37: "WL_CLK",
        40: "SLOT_V", 41: "VBUS_V",                            # ADC0, ADC1: the two 5 V supplies, divided
        42: "QW_SDA", 43: "QW_SCL", 44: "SD_MISO", 45: "SD_CS", 46: "SD_SCK", 47: "SD_MOSI"}
mcu = {"XIN": "XIN", "XOUT": "XOUT", "SWCLK": "SWCLK", "SWDIO": "SWDIO", "RUN": "RUN",
       "ADC_AVDD": "+3V3", "VREG_AVDD": "VREG_AVDD", "VREG_PGND": "GND", "VREG_LX": "VREG_LX",
       "VREG_VIN": "+3V3", "VREG_FB": "+1V1", "USB_DM": "USB_DM_R", "USB_DP": "USB_DP_R",
       "USB_OTP_VDD": "+3V3", "QSPI_IOVDD": "+3V3", "QSPI_SD3": "QSPI_SD3",
       "QSPI_SCLK": "QSPI_SCLK", "QSPI_SD0": "QSPI_SD0", "QSPI_SD2": "QSPI_SD2",
       "QSPI_SD1": "QSPI_SD1", "QSPI_SS": "QSPI_SS", "GND": "GND"}
for p in (5, 15, 24, 29, 41, 50, 60, 76): mcu[str(p)] = "+3V3"
for p in (10, 32, 51): mcu[str(p)] = "+1V1"
for n, s in GPIO.items():
    mcu[f"GPIO{n}" if n < 40 else f"GPIO{n}_ADC{n - 40}"] = s
for n in range(48):                                            # unused pins: explicitly open
    if n not in GPIO: mcu[f"GPIO{n}" if n < 40 else f"GPIO{n}_ADC{n - 40}"] = NC
part("U1", "newton_card:RP2354B_C39843328", "RP2354B", FP + "QFN-80_L10.0-W10.0-P0.40-TL-EP3.4",
     "C39843328", (330, 150), mcu)

# Decoupling and core regulator exactly as Raspberry Pi's RP2350B minimal design.
row("mcucap", 280, 270)
for _ in range(11): C("100n", "+3V3", "mcucap")
C("10u", "+3V3", "mcucap"); C("10u", "+3V3", "mcucap")
C("4.7u", "+3V3", "mcucap")                      # VREG_VIN
for _ in range(3): C("100n", "+1V1", "mcucap")
C("4.7u", "+1V1", "mcucap")
R("33R", "+3V3", "VREG_AVDD", "mcucap"); C("4.7u", "VREG_AVDD", "mcucap")
part("L1", "newton_card:AOTA-B201610S3R3-101-T", "3.3uH",
     FP + "IND-SMD_L2.0-W1.6_AOTA-B201610S3R3-101-T", "C42411119", _next("mcucap"),
     {"1": "+1V1", "2": "VREG_LX"})
row("xtal", 400, 60)
part("X1", "newton_card:ABM8-272-T3_C20625731", "12MHz", FP + "CRYSTAL-SMD_4P-L3.2-W2.5-BL",
     "C20625731", (420, 100), {"1": "XIN", "3": "XTAL_R", "2": "GND", "4": "GND"})
C("15p", "XIN", "xtal"); C("15p", "XTAL_R", "xtal"); R("1k", "XOUT", "XTAL_R", "xtal")
BTN = FP + "SW-SMD_L3.9-W3.0-P4.45"
part("SW1", "newton_card:TS-1088-AR02016", "BOOT", BTN, "C720477", (450, 100), {"1": "BOOT_SW", "2": "GND"})
part("SW2", "newton_card:TS-1088-AR02016", "RESET", BTN, "C720477", (480, 100), {"1": "RUN_SW", "2": "GND"})
R("1k", "QSPI_SS", "BOOT_SW", "xtal"); R("1k", "RUN", "RUN_SW", "xtal")

part("U4", "newton_card:APS6404L-3SQR-ZR", "APS6404L 8MB PSRAM", FP + "USON-8_L3.0-W2.0-P0.50-BL-EP",
     "C3040877", (420, 150), {"1": "PSRAM_CS", "2": "QSPI_SD1", "3": "QSPI_SD2", "4": "GND",
                              "5": "QSPI_SD0", "6": "QSPI_SCLK", "7": "QSPI_SD3", "8": "+3V3",
                              "9": "GND"})
R("10k", "PSRAM_CS", "+3V3", "xtal"); C("100n", "+3V3", "xtal")

# ---------------------------------------------------------------- radio, SD, USB, headers
row("radio", 400, 480)
part("U3", "newton_card:RMC20452T_C49451547", "Raspberry Pi RM2", FP + "WIRELM-SMD_RMC20452T",
     "C49451547", (470, 190),
     {"1": "GND", "4": "GND", "7": "GND", "11": "GND", "15": "GND", "21": "GND",
      "3": "WL_CLK", "5": "WL_D", "6": "WL_DOUT", "10": "WL_IRQ", "9": "WL_CS",
      "12": "WL_ON", "13": "WL_ON", "14": "+3V3", "16": "+3V3"})
R("470R", "WL_DOUT", "WL_D", "radio"); R("10k", "WL_IRQ", "WL_D", "radio")
R("10k", "WL_ON", "GND", "radio")
C("10u", "+3V3", "radio"); C("100n", "+3V3", "radio")

R("470R", "LED_A", "LED_K", "radio")
part("D3", "Device:LED", "red", "LED_SMD:LED_0603_1608Metric", "C2286", _next("radio"),
     {"1": "GND", "2": "LED_K"})
# Half of each 5 V supply to the ADC.  100k keeps what a live supply can push into an unpowered
# pad to 50 uA; the capacitor gives the ADC a low-impedance source.
R("100k", "VCC_SLOT", "SLOT_V", "radio"); R("100k", "SLOT_V", "GND", "radio"); C("100n", "SLOT_V", "radio")
R("100k", "VBUS", "VBUS_V", "radio"); R("100k", "VBUS_V", "GND", "radio"); C("100n", "VBUS_V", "radio")

row("io", 540, 250)
# Hinged, top-loading socket: needs no board edge, so it sits inside the slot part of the card
# and the head stays short.  The card is changed with the PC Card out of the eMate.
part("J5", "newton_card:TF-102-15", "microSD (hinged)", FP + "TF-SMD_TF-102-15", "C266609", (560, 100),
     {"1": "SD_DAT2", "2": "SD_CS", "3": "SD_MOSI", "4": "SD_VDD", "5": "SD_SCK", "6": "GND",
      "7": "SD_MISO", "8": "SD_DAT1", "9": "GND", "10": "GND", "11": "GND", "12": "GND"})
# Load switch with a controlled rise and an output discharge: the SD card is off until firmware asks.
part("U16", "newton_card:TPS22919DCKR", "TPS22919", FP + "SC-70-6_L2.2-W1.3-P0.65-LS2.1-BR", "C2149796", (620, 100),
     {"IN": "+3V3", "GND": "GND", "ON": "SD_PWR_EN", "QOD": "SD_VDD", "VOUT": "SD_VDD"})
R("10k", "SD_PWR_EN", "GND", "io")
for n in ("SD_CS", "SD_MISO", "SD_MOSI", "SD_DAT1", "SD_DAT2"):
    R("10k", n, "SD_VDD", "io")
C("100n", "SD_VDD", "io"); C("4.7u", "SD_VDD", "io")

part("J2", "newton_card:TYPE-C-31-M-12", "USB-C", FP + "USB-C_SMD-TYPE-C-31-M-12_1", "C165948",
     (560, 150), {"1": "GND", "2": "GND", "3": "GND", "4": "GND", "A5": "CC1", "B5": "CC2",
                  "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DM", "B7": "USB_DM",
                  "A4B9": "VBUS", "B4A9": "VBUS", "A1B12": "GND", "B1A12": "GND"})
R("5.1k", "CC1", "GND", "io"); R("5.1k", "CC2", "GND", "io")
R("27R", "USB_DP", "USB_DP_R", "io"); R("27R", "USB_DM", "USB_DM_R", "io")
part("U12", "newton_card:USBLC6-2SC6", "USBLC6-2SC6", FP + "SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BL",
     "C7519", (610, 150), {"1": "USB_DM", "2": "GND", "3": "USB_DP", "4": "USB_DP",
                           "5": "VBUS", "6": "USB_DM"})
part("J3", "newton_card:SM03B-SRSS-TB", "SWD", FP + "CONN-SMD_SM03B-SRSS-TB-LF-SN-P", "C160403",
     (560, 200), {"1": "SWCLK", "2": "GND", "3": "SWDIO", "4": "GND", "5": "GND"})
part("J4", "newton_card:SM04B-SRSS-TB", "Qwiic I2C/UART/ADC", FP + "CONN-SMD_4P-P1.00_SM04B-SRSS-TB-LF-SN",
     "C160404", (610, 200), {"1": "GND", "2": "+3V3", "3": "QW_SDA", "4": "QW_SCL",
                             "5": "GND", "6": "GND"})
R("4.7k", "QW_SDA", "+3V3", "io"); R("4.7k", "QW_SCL", "+3V3", "io")

# Unpopulated 2x25 1.27 mm header, probes only: the FPGA side of the bus, the MCU link, a UART.
hdr = (["WAIT_G", "+1V2", "GND", "RUN"] + [f"X_D{n}" for n in range(8)] + ["GND"]
       + [f"A{n}" for n in range(10)] + CTL
       + ["RX_OE#", "TX_OE#", "STAT_OE#", "RDY", "INPACK_N", "IOIS16_N", "SLOT_OK", "GND"]
       + ["FPGA_SCK", "FPGA_MOSI", "FPGA_MISO", "FPGA_SS", "FPGA_IRQ", "FPGA_CLK"]
       + ["UART_TX", "UART_RX", "GP10", "GP11", "GND"])
assert len(hdr) == 50, len(hdr)
part("J6", "Connector_Generic:Conn_02x25_Odd_Even", "BUS (not fitted)",
     "Connector_PinHeader_1.27mm:PinHeader_2x25_P1.27mm_Vertical", "", (680, 150),
     {str(i + 1): s for i, s in enumerate(hdr)})

# ---------------------------------------------------------------- power
row("pwr", 540, 330)
D = "Diode_SMD:D_SOD-123"
part("D1", "Device:D_Schottky", "B5819W", D, "C8598", (560, 300), {"1": "V5", "2": "VCC_SLOT"})
part("D2", "Device:D_Schottky", "B5819W", D, "C8598", (590, 300), {"1": "V5", "2": "VBUS"})
# Current-measurement link: all of the card's slot current passes through it (cut to insert a meter).
part("JP1", "Jumper:SolderJumper_2_Bridged", "slot current", "Jumper:SolderJumper-2_P1.3mm_Bridged_RoundedPad1.0x1.5mm",
     "", (620, 300), {"1": "VCC_J", "2": "VCC_SLOT"})
part("U2", "newton_card:TLV62569DBVR", "TLV62569", SOT5, "C141836", (660, 300),
     {"EN": "BUCK_EN", "GND": "GND", "SW": "BUCK_SW", "VIN": "V5", "FB": "BUCK_FB"})
part("L2", "Device:L", "2.2uH", "Inductor_SMD:L_1008_2520Metric", "C964122", (700, 300),
     {"1": "BUCK_SW", "2": "+3V3"})
R("100k", "+3V3", "BUCK_FB", "pwr"); R("22k", "BUCK_FB", "GND", "pwr")   # 0.6 V * (1 + 100/22) = 3.33 V
C("4.7u", "V5", "pwr"); C("100n", "V5", "pwr"); C("22u", "+3V3", "pwr"); C("10u", "+3V3", "pwr")
C("100n", "VBUS", "pwr")       # 4.7u + 4.7u + 0.2u behind D2: under USB's 10 uF attach limit
for i, net in enumerate(("GND", "VCC_SLOT", "VBUS", "V5", "+3V3", "+1V1", "+1V2")):
    part(f"#FLG{i + 1}", "power:PWR_FLAG", "PWR_FLAG", "", "", (560 + 15 * i, 380), {"1": net})

# ---------------------------------------------------------------- emit
LABEL_ROT = {0: 180, 180: 0, 90: 270, 270: 90}   # label points away from the symbol body
used = {}
PINNAMES = {}       # ref -> pin name -> [numbers], for tools/check_netlist.py
for ref, lib, value, fp, lcsc, pos, nets in PARTS:
    props = {"LCSC": lcsc} if lcsc else {}
    comp = sch.components.add(lib, ref, value, position=pos, footprint=fp or None, **props)
    info = ksa.get_symbol_cache().get_symbol(lib)
    byname = {}
    for p in info.pins:
        byname.setdefault(p.name, []).append(p)
    PINNAMES[ref] = {k: [p.number for p in v] for k, v in byname.items()}
    seen = set()
    for key, net in nets.items():
        pins = [p for p in info.pins if p.number == key] or byname.get(key, [])
        assert len(pins) == 1, f"{ref}: pin {key!r} matches {len(pins)} pins"
        assert pins[0].number not in seen, f"{ref}: pin {key} given twice"
        seen.add(pins[0].number)
    for p in info.pins:
        net = nets.get(p.number, nets.get(p.name) if len(byname[p.name]) == 1 else None)
        at = sch.get_component_pin_position(ref, p.number)
        if net is None:
            sch.no_connects.add(position=(at.x, at.y))
        else:
            sch.add_label(net, position=(at.x, at.y), rotation=LABEL_ROT[int(p.rotation) % 360])
            used.setdefault(net, []).append(f"{ref}.{p.number}")

single = {n: p for n, p in used.items() if len(p) < 2}
assert not single, f"nets with one pin: {single}"
sch.set_title_block(title="Newton PC Card (RP2354B + RM2)", rev="D", company="newton-hw")
out = os.path.join(ROOT, "newton-card.kicad_sch")
sch.save(out)
import json
SIG = {"F_D": "d[%s]", "A": "a[%s]"}
names = {"CE1#": "ce1_n", "CE2#": "ce2_n", "OE#": "oe_n", "WE#": "we_n", "IORD#": "iord_n", "IOWR#": "iowr_n",
         "REG#": "reg_n", "RESET": "reset", "SLOT_OK": "slot_ok", "RX_OE#": "rx_oe_n", "TX_OE#": "tx_oe_n", "FPGA_CLK": "clk12", "STAT_OE#": "stat_oe_n",
         "RDY": "rdy", "INPACK_N": "inpack_n", "IOIS16_N": "iois16_n", "FPGA_IRQ": "mcu_irq",
         "FPGA_MISO": "miso", "FPGA_SCK": "sck", "FPGA_SS": "ss_n", "FPGA_MOSI": "mosi"}
with open(os.path.join(ROOT, "fpga", "linkcard.pcf"), "w") as f:
    f.write("# generated by tools/gen_sch.py from FPGA_PINS: do not edit\n")
    for pin, n in sorted(FPGA_PINS.items()):
        import re as _re
        m = _re.fullmatch(r"(F_D|A)(\d+)", n)
        # the data pins keep a pull-up: nothing else holds X_D between cycles
        f.write("set_io %s%s %d\n" % ("-pullup yes " if n.startswith("F_D") else "", SIG[m.group(1)] % m.group(2) if m else names[n], pin))
json.dump(PINNAMES, open(os.path.join(ROOT, "build", "pinnames.json"), "w"))
json.dump([{"ref": r, "value": v, "fp": f, "lcsc": l, "group": GROUP[r], "nets": n}
           for r, _, v, f, l, _, n in PARTS if f],
          open(os.path.join(ROOT, "build", "parts.json"), "w"), indent=1)
print(f"wrote {out}: {len(PARTS)} parts, {len(used)} nets")
