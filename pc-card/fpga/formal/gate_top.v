// Gate-level check (make -C fpga formal, task gate): the post-synth_ice40 netlist of top.v with a
// second driver on the data pins standing for the rx buffer (on while rx_oe_n is low).  `tribuf -formal`
// in linkcard.sby then asserts that no two drivers of a d bit are ever enabled together: the FPGA's
// pad output enable is never on while rx is, in the netlist that is placed and routed.
// (An RTL proof cannot see a tristate that synthesis infers wrongly; this did happen once.)
`default_nettype none
module gate_top (
    input  wire clk12, input wire [9:0] a,
    input  wire ce1_n, ce2_n, oe_n, we_n, iord_n, iowr_n, reg_n, reset, slot_ok, sck, ss_n, mosi,
    input  wire [7:0] host_d,
    output wire tx_oe_n, stat_oe_n, rdy, inpack_n, iois16_n, miso, mcu_irq
);
    wire [7:0] d; wire rx_oe_n;
    // one driver per bit: tribuf only pairs drivers of exactly the same net (an 8-bit one is not checked
    // against the netlist's eight 1-bit buffers, and the proof then passes without checking anything)
    genvar i;
    generate for (i = 0; i < 8; i = i + 1) begin : rx
`ifdef GATE_NEGATIVE    // self-test of the method: a driver that IS on together with the FPGA's must be caught
        assign d[i] = !tx_oe_n ? host_d[i] : 1'bz;
`else
        assign d[i] = !rx_oe_n ? host_d[i] : 1'bz;
`endif
    end endgenerate
    top dut (.clk12(clk12), .a(a), .ce1_n(ce1_n), .ce2_n(ce2_n), .oe_n(oe_n), .we_n(we_n),
        .iord_n(iord_n), .iowr_n(iowr_n), .reg_n(reg_n), .reset(reset), .slot_ok(slot_ok), .d(d),
        .rx_oe_n(rx_oe_n), .tx_oe_n(tx_oe_n), .stat_oe_n(stat_oe_n), .rdy(rdy), .inpack_n(inpack_n),
        .iois16_n(iois16_n), .sck(sck), .ss_n(ss_n), .mosi(mosi), .miso(miso), .mcu_irq(mcu_irq));
endmodule
// The PLL: its output is the clock, its lock any value at any time.
module SB_PLL40_PAD #(parameter FEEDBACK_PATH = "SIMPLE", DIVR = 0, DIVF = 0, DIVQ = 0, FILTER_RANGE = 0)
    (input wire PACKAGEPIN, RESETB, BYPASS, output wire PLLOUTGLOBAL, LOCK);
    (* anyseq *) wire f_lock;
    assign PLLOUTGLOBAL = PACKAGEPIN, LOCK = f_lock;
endmodule
