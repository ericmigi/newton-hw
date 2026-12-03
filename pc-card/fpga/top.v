// iCE40UP5K-SG48 top level.  Pins as in linkcard.pcf (generated from the schematic by
// tools/gen_sch.py).  Build: see fpga/Makefile.
//
// Clock: 12 MHz from the RP2354B's crystal (GPIO23, clk_gpout1 = XOSC) into pin 35, the PLL's
// own pad, to 36 MHz (icepll -i 12 -o 36; the design closes at 44).  No clock, no lock: the card lets go of the bus.
`default_nettype none
module top (
    input  wire clk12,
    input  wire [9:0] a,
    input  wire ce1_n, ce2_n, oe_n, we_n, iord_n, iowr_n, reg_n, reset, slot_ok,
    inout  wire [7:0] d,
    output wire rx_oe_n, tx_oe_n, stat_oe_n, rdy, inpack_n, iois16_n,
    input  wire sck, ss_n, mosi,
    output wire miso, mcu_irq
);
    wire clk, locked;
    SB_PLL40_PAD #(.FEEDBACK_PATH("SIMPLE"), .DIVR(4'd0), .DIVF(7'd47), .DIVQ(3'd4), .FILTER_RANGE(3'd1))
        pll (.PACKAGEPIN(clk12), .PLLOUTGLOBAL(clk), .LOCK(locked), .RESETB(1'b1), .BYPASS(1'b0));
    linkcard core (.clk(clk), .a(a), .ce1_n(ce1_n), .ce2_n(ce2_n), .oe_n(oe_n), .we_n(we_n),
        .iord_n(iord_n), .iowr_n(iowr_n), .reg_n(reg_n), .reset(reset), .slot_ok(slot_ok & locked),
        .d(d), .rx_oe_n(rx_oe_n), .tx_oe_n(tx_oe_n), .stat_oe_n(stat_oe_n), .rdy(rdy),
        .inpack_n(inpack_n), .iois16_n(iois16_n), .sck(sck), .ss_n(ss_n), .mosi(mosi),
        .miso(miso), .mcu_irq(mcu_irq));
endmodule
