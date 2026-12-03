// Formal top level: linkcard with its data pins on an internal net, so that linkcard.sby can cut
// that net loose (cutpoint: the design then reads any value on d at any time) and the solver's
// traces still replay.  Nothing else: the properties are in linkcard_props.v.
`default_nettype none
module linkcard_top (
    input  wire clk, input wire [9:0] a,
    input  wire ce1_n, ce2_n, oe_n, we_n, iord_n, iowr_n, reg_n, reset, slot_ok, sck, ss_n, mosi,
    output wire rx_oe_n, tx_oe_n, stat_oe_n, rdy, inpack_n, iois16_n, miso, mcu_irq
);
    wire [7:0] d;
    linkcard #(.FIFO_BITS(2)) dut (.clk(clk), .a(a), .ce1_n(ce1_n), .ce2_n(ce2_n), .oe_n(oe_n), .we_n(we_n),
        .iord_n(iord_n), .iowr_n(iowr_n), .reg_n(reg_n), .reset(reset), .slot_ok(slot_ok), .d(d),
        .rx_oe_n(rx_oe_n), .tx_oe_n(tx_oe_n), .stat_oe_n(stat_oe_n), .rdy(rdy), .inpack_n(inpack_n),
        .iois16_n(iois16_n), .sck(sck), .ss_n(ss_n), .mosi(mosi), .miso(miso), .mcu_irq(mcu_irq));
endmodule
