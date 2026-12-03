// Test bench for linkcard.v with the board's buffers around it.  make -C fpga test
// The host side is driven with the PC Card Standard's own timing (02el80 Tables 4-11..4-13,
// 4-21, 4-22) plus a random phase against the card's clock, and checked AT THE CONNECTOR, through
// models of the input buffers (U7-U9), the rx buffer (U5), and the tx buffer (U6).
// Run for three corners (+corner=0 slow, 1 fast, 2 slow to let go and fast to take: the one that
// could make two drivers meet).  Any X in a check is a failure; a failure is a non-zero exit.
`timescale 1ns/1ps
`default_nettype none
module tb;
    integer corner = 0;
    real t_in, t_rx_en, t_rx_dis, t_tx_en, t_tx_dis;            // ns
    initial begin
        if (!$value$plusargs("corner=%d", corner)) corner = 0;
        // datasheet maxima at 3.0 V / 4.5 V, 50 pF, plus 26 ns through the FPGA, pad to pad (nextpnr's worst)
        t_in     = corner == 1 ? 1.0 : 6.3;                     // 74LVC245A A to B
`ifdef GL   // The netlist has the FPGA's cell delays.  Icarus cannot read nextpnr's SDF (escaped names), so
            // routing delay is not in it: the slow corners add 20 ns for it here (nextpnr's worst pad-to-pad
            // path is 28 ns, about a third of it cells).  Clocked paths are covered by nextpnr's own check.
        t_rx_en = corner == 0 ? 8.5 + 20 : 1.5; t_rx_dis = corner == 1 ? 1.5 : 7.0 + 20;
        t_tx_en = corner == 0 ? 10 + 20 : 2.0;  t_tx_dis = corner == 1 ? 2.0 : 10 + 20;
`else
        t_rx_en  = corner == 0 ? 8.5 + 26 : 4.0;  t_rx_dis = corner == 1 ? 4.0 : 7.0 + 26;
        t_tx_en  = corner == 0 ? 10 + 26 : 5.0;  t_tx_dis = corner == 1 ? 5.0 : 10 + 26;          // 74LVC8T245 OE# to B
`endif
    end
    reg clk = 0; always #13.889 clk = ~clk;                      // 36 MHz
    // the host's pins
    reg [9:0] h_a = 0; reg h_ce1 = 1, h_ce2 = 1, h_oe = 1, h_we = 1, h_iord = 1, h_iowr = 1, h_reg = 1;
    reg h_reset = 1, h_ok = 0; reg [7:0] host_d = 8'hzz;
    // the same, after the input buffers
    reg [9:0] a = 0; reg ce1_n = 1, ce2_n = 1, oe_n = 1, we_n = 1, iord_n = 1, iowr_n = 1, reg_n = 1, reset = 1, slot_ok = 0;
    always @(h_a) a <= #(t_in) h_a;          always @(h_ce1) ce1_n <= #(t_in) h_ce1;
    always @(h_ce2) ce2_n <= #(t_in) h_ce2;  always @(h_oe) oe_n <= #(t_in) h_oe;
    always @(h_we) we_n <= #(t_in) h_we;     always @(h_iord) iord_n <= #(t_in) h_iord;
    always @(h_iowr) iowr_n <= #(t_in) h_iowr; always @(h_reg) reg_n <= #(t_in) h_reg;
    always @(h_reset) reset <= #(t_in) h_reset; always @(h_ok) slot_ok <= #(t_in) h_ok;

    wire [7:0] d; wire rx_n, tx_n, stat_n, rdy_pin, inpack_n, iois16_n, miso, mcu_irq;
    reg sck = 0, ss_n = 1, mosi = 0;
`ifdef GL
    // placed-and-routed netlist with nextpnr's delays (make -C fpga gl); the PLL is a stub, its clock forced
    top dut (.clk12(1'b0), .a(a), .ce1_n(ce1_n), .ce2_n(ce2_n), .oe_n(oe_n), .we_n(we_n),
        .iord_n(iord_n), .iowr_n(iowr_n), .reg_n(reg_n), .reset(reset), .slot_ok(slot_ok), .d(d),
        .rx_oe_n(rx_n), .tx_oe_n(tx_n), .stat_oe_n(stat_n), .rdy(rdy_pin), .inpack_n(inpack_n), .iois16_n(iois16_n),
        .sck(sck), .ss_n(ss_n), .mosi(mosi), .miso(miso), .mcu_irq(mcu_irq));
    always @(clk) force dut.clk = clk;
`else
    linkcard #(.FIFO_BITS(4)) dut (.clk(clk), .a(a), .ce1_n(ce1_n), .ce2_n(ce2_n), .oe_n(oe_n), .we_n(we_n),
        .iord_n(iord_n), .iowr_n(iowr_n), .reg_n(reg_n), .reset(reset), .slot_ok(slot_ok), .d(d),
        .rx_oe_n(rx_n), .tx_oe_n(tx_n), .stat_oe_n(stat_n), .rdy(rdy_pin), .inpack_n(inpack_n), .iois16_n(iois16_n),
        .sck(sck), .ss_n(ss_n), .mosi(mosi), .miso(miso), .mcu_irq(mcu_irq));
`endif
    // the parts' delays after the FPGA's pins: what the two buffers really do
    wire rx_pad = ~rx_n, tx_pad = ~tx_n;
    wire rx_on, tx_on;                                           // inertial: a gate swallows a glitch
    assign #(t_rx_en, t_rx_dis) rx_on = rx_pad;
    assign #(t_tx_en, t_tx_dis) tx_on = tx_pad;
    wire rdy = stat_n === 0 ? rdy_pin : 1'b0;                    // the slot-side resistor, when the buffer is off
    pullup pu[7:0] (d);                                          // the FPGA pins' own pull-ups
    wire [7:0] host_bus;
    assign host_bus = host_d;
    assign host_bus = tx_on ? d : 8'hzz;                         // U6 towards the slot
    assign d = rx_on ? host_bus : 8'hzz;                         // U5 towards the FPGA

    integer errors = 0, checks = 0;
    task check(input cond, input [319:0] what);
        begin checks = checks + 1; if (cond !== 1'b1) begin errors = errors + 1; $display("FAIL %0t: %0s", $time, what); end end
    endtask
    // the two buffers never drive each other; the slot is driven only with data behind it, only
    // during a selected read, and never by a card with no supply
    always @(rx_on or tx_on) if (rx_on === 1 && tx_on === 1) begin errors = errors + 1; $display("FAIL %0t: both buffers on", $time); end
    always @(posedge tx_on) begin
        if (!(h_ce1 === 0 && (h_oe === 0 || h_iord === 0) && h_ok === 1)) begin errors = errors + 1; $display("FAIL %0t: drives the slot with no selected read", $time); end
    end
`ifndef GL
    always @(d) if (tx_on === 1 && h_ok === 1 && dut.tail === 0 && dut.r_read === 0) begin errors = errors + 1; $display("FAIL %0t: tx on with nothing behind it", $time); end
    always @(posedge rx_on) #0.1 if (dut.tail === 1 || dut.r_read === 1) begin errors = errors + 1; $display("FAIL %0t: rx on while the FPGA drives", $time); end
`else   // gate level: the same two facts, seen from outside
    always @(d) if (tx_on === 1 && h_ok === 1 && (^d === 1'bx)) begin errors = errors + 1; $display("FAIL %0t: tx on with unknown data behind it", $time); end
`endif

    // ---- host cycles.  both = 1: a word cycle (CE1# and CE2# low)
    task phase; begin #($urandom_range(0, 104) / 10.0); end endtask
    task released; begin #75 check(tx_on === 0, "bus released 75 ns after the strobe"); end endtask
    task mem_rd(input attr, input both, input [9:0] adr, output [7:0] q);
        begin
            phase; h_a = adr; h_reg = ~attr; h_ce1 = 0; h_ce2 = ~both; #30 h_oe = 0;
            #125 q = host_bus; check(!$isunknown(q), "memory read: data valid 125 ns after OE#");
            #125 h_oe = 1; #20 h_ce1 = 1; h_ce2 = 1; h_reg = 1; released; #30;
        end
    endtask
    task mem_wr(input attr, input both, input [9:0] adr, input [7:0] v);
        begin
            phase; h_a = adr; h_reg = ~attr; h_ce1 = 0; h_ce2 = ~both; #30 h_we = 0; #70 host_d = v;   // 80 ns before WE# rises
            #80 h_we = 1; #30 host_d = 8'hzz; h_ce1 = 1; h_ce2 = 1; h_reg = 1; #100;
        end
    endtask
    task io_rd(input [9:0] adr, output [7:0] q);
        begin
            phase; h_a = adr; h_reg = 0; h_ce1 = 0; #70 h_iord = 0;
            #100 q = host_bus; check(!$isunknown(q), "I/O read: data valid 100 ns after IORD#");
            #65 h_iord = 1; #20 h_ce1 = 1; h_reg = 1; released; #30;
        end
    endtask
    task io_wr(input [9:0] adr, input [7:0] v);
        begin
            phase; h_a = adr; h_reg = 0; h_ce1 = 0; host_d = v; #70 h_iowr = 0;
            #165 h_iowr = 1; #30 host_d = 8'hzz; h_ce1 = 1; h_reg = 1; #100;
        end
    endtask
    // a strobe that must be ignored: nothing driven, then everything back
    task ignored(input [319:0] what);
        begin #150 check(tx_on === 0 && tx_pad === 0 && inpack_n === 1, what);
              h_oe = 1; h_we = 1; h_iord = 1; h_iowr = 1; h_ce1 = 1; h_ce2 = 1; h_reg = 1; #100; end
    endtask
    `define A(x) mem_rd(1, 0, x, q)
    `define R(r) mem_rd(0, 0, (r) * 2, q)
    `define W(r, v) mem_wr(0, 0, (r) * 2, v)

    // ---- MCU SPI master, 3 MHz
    reg [7:0] spi_q;
    task spi_byte(input [7:0] v);
        integer i;
        begin for (i = 7; i >= 0; i = i - 1) begin mosi = v[i]; #167 sck = 1; spi_q[i] = miso; #167 sck = 0; end end
    endtask
    task spi_on; begin ss_n = 0; #100; end endtask
    task spi_off; begin #100 ss_n = 1; #200; end endtask
    task spi2(input [7:0] c, input [7:0] v); begin spi_on; spi_byte(c); spi_byte(v); spi_off; end endtask
    task spi3(input [7:0] c, input [7:0] v, input [7:0] w); begin spi_on; spi_byte(c); spi_byte(v); spi_byte(w); spi_off; end endtask
    reg [7:0] flags, m_cmd, m_len;
    task spi_flags; begin spi_on; spi_byte(8'h03); spi_byte(0); flags = spi_q; spi_byte(0); m_cmd = spi_q; spi_byte(0); m_len = spi_q; spi_off; end endtask
    task mcu_boot;
        integer i;
        begin
            spi_on; spi_byte(8'h01); spi_byte(0); spi_byte(0); for (i = 0; i < 12; i = i + 1) spi_byte(8'hA0 + i); spi_off;
            spi_on; spi_byte(8'h02); spi_byte(0); spi_byte(8'h4E); spi_byte(8'h4C); spi_byte(8'h43); spi_byte(8'h01); spi_off;
            spi_flags; spi2(8'h06, 8'h05);
        end
    endtask

    reg [7:0] q, q2; integer i;
    initial begin
        // ---- no slot supply, then RESET: silent, READY low, and the MCU cannot say otherwise
        // the pad model has no value until it has seen an edge: wiggle every input once while the slot is dead
        #20 {h_ce1, h_ce2, h_oe, h_we, h_iord, h_iowr, h_reg} = 0; h_a = 10'h3FF; sck = 1; mosi = 1;
        #20 {h_ce1, h_ce2, h_oe, h_we, h_iord, h_iowr, h_reg} = 7'h7F; h_a = 0; sck = 0; mosi = 0;
        #200 check(rdy === 0 && tx_on === 0 && rx_on === 0 && stat_n === 1, "dead slot: silent, status buffer off");
        spi2(8'h06, 8'h01); check(rdy === 0, "a dead slot's card cannot be made ready");
        h_ok = 1; #200 check(rdy === 0 && tx_on === 0, "RESET: silent, READY low");
        h_reset = 0; #200 check(rdy === 0 && mcu_irq === 1, "out of reset: not ready, the MCU told");
        spi2(8'h06, 8'h01); check(rdy === 0, "ready is ignored until the reset is acknowledged");
        `define TRY h_a = 0; h_reg = 0; h_ce1 = 0; #30 h_oe = 0; #150 check(tx_on === 0 && stat_n === 1, "not armed: nothing answers"); h_oe = 1; h_ce1 = 1; h_reg = 1; #100
        `TRY;
        mem_wr(1, 0, 10'h3F0, 8'hFF);                            // an unarmed card takes no write (it would read FF: SRESET)
        mcu_boot; check(rdy === 1 && stat_n === 0, "armed and READY once the MCU has acknowledged and said so");
        check(flags[1] === 1 && mcu_irq === 0, "the reset was reported once");
        check(iois16_n === 0, "memory mode: WP low (writable)");

        // ---- what the Newton does on insertion: common 0-3, then the CIS
        `R(0); check(q === 8'h4E, "ID 0"); `R(1); check(q === 8'h4C, "ID 1");
        `R(2); check(q === 8'h43, "ID 2"); `R(3); check(q === 8'h01, "ID 3, binary 1");
        mem_rd(0, 0, 1, q); check(q === 8'hFF, "common, byte cycle at an odd address: FF");
        mem_rd(0, 1, 3, q); check(q === 8'h4C, "common, word cycle with A0 high: the even byte");
        for (i = 0; i < 12; i = i + 1) begin `A(i * 2); check(q === 8'hA0 + i, "CIS byte"); end
        mem_rd(1, 0, 1, q); check(q === 8'hFF, "attribute, byte cycle at an odd address: FF");
        mem_rd(1, 1, 5, q); check(q === 8'hA2, "attribute, word cycle with A0 high: the even byte");
        `A(10'h3F0); check(q === 0, "COR starts at 0");
        // the address changes with OE# held low: the data follows it
        phase; h_a = 0; h_reg = 0; h_ce1 = 0; #30 h_oe = 0; #150 check(host_bus === 8'hA0, "attribute 0");
        h_a = 6; #150 check(host_bus === 8'hA3, "attribute 6, OE# still low"); h_oe = 1; h_ce1 = 1; h_reg = 1; #150;

        // ---- unconfigured: only the ID answers
        `R(4); check(q === 0, "unconfigured: STATUS reads 0");
        `W(8, 8'h55); `W(4, 8'h10); check(mcu_irq === 0, "unconfigured: writes ignored");
        mem_rd(0, 0, 10'h40, q); check(q === 8'hFF, "common memory past the registers: FF");

        // ---- cycles that are not ours: nothing may be driven (Tables 4-19, 4-20)
        h_a = 8; h_reg = 0; h_ce1 = 0; #70 h_iord = 0; ignored("I/O read before configuration");
        h_a = 0; h_ce2 = 0; #30 h_oe = 0; ignored("CE2# alone");
        h_a = 0; #30 h_oe = 0; ignored("no CE#");
        h_a = 0; h_ce1 = 0; #30 h_oe = 0; h_we = 0; ignored("OE# and WE# together");

        // ---- configuration: a word-cycle write with A0 high still reaches the COR, and only there
        mem_wr(1, 1, 10'h3F1, 8'h41); `A(10'h3F0); check(q === 8'h41, "COR written and read back");
        `A(10'h3F8); check(q === 0, "no COR alias at 3F8"); `A(10'h3F2); check(q === 0, "CSR: nothing pending");
        mem_wr(1, 0, 10'h3F8, 8'h02); `A(10'h3F0); check(q === 8'h41, "a write to 3F8 is not a COR write");
        check(iois16_n === 0 && rdy === 1, "index 1: still a memory card");

        // ---- a request as the Newton makes it, back to back: BEGIN, data, LENGTH, command
        `W(4, 8'h01); `W(8, 8'h11); `W(8, 8'h22); `W(8, 8'h33); `W(6, 3); `W(7, 0); `W(4, 8'h10);
        check(mcu_irq === 1, "the MCU is told about the command");
        `R(4); check(q === 8'h80, "STATUS is BUSY and nothing else");
        `W(4, 8'h20); spi_flags;
        check(flags === 8'h21 && m_cmd === 8'h10 && m_len === 3, "MCU: one command (the first), LENGTH 3");
        check(mcu_irq === 0, "acknowledged by reading it");
        spi_on; spi_byte(8'h05); spi_byte(0); check(spi_q === 3, "three bytes waiting for the MCU");
        spi_byte(0); check(spi_q === 8'h11, "first"); spi_byte(0); check(spi_q === 8'h22, "second");
        spi_byte(0); check(spi_q === 8'h33, "third"); spi_byte(0); spi_off;
        spi2(8'h05, 0); check(spi_q === 0, "and no more");
        // the answer: DATA, RESULT, then STATUS, which is what the host sees change
        spi3(8'h04, 8'hC1, 8'hC2); spi3(8'h02, 12, 8'hC8);
        `R(4); check(q === 8'h80, "still BUSY until the MCU says");
        spi3(8'h02, 4, 8'h40);
        `R(4); check(q === 8'h40, "READY"); `R(6); check(q === 2, "LENGTH: two bytes queued");
        `R(12); check(q === 8'hC8, "RESULT"); `R(5); check(q === 8'h01, "interrupt pending, not enabled");
        check(rdy === 1, "pin quiet until enabled"); `A(10'h3F2); check(q === 8'h02, "CSR shows it");
        `W(5, 8'h80); check(rdy === 1, "memory mode: pin 16 stays READY"); `R(5); check(q === 8'h81, "pending and enabled"); `W(5, 8'h81); `R(5); check(q === 8'h80, "acknowledged");
        `R(8); check(q === 8'hC1, "DATA first byte"); `R(6); check(q === 1, "LENGTH counts down");
        mem_rd(0, 1, 17, q); check(q === 8'hC2, "DATA second byte, by a word cycle");
        `R(8); check(q === 0, "DATA empty reads 0"); `R(6); check(q === 0, "LENGTH 0");
        // one byte, then two reads with the shortest gap: the second must find nothing, and take nothing
        spi2(8'h04, 8'hB1);
        h_a = 16; h_ce1 = 0; #30 h_oe = 0; #125 check(host_bus === 8'hB1, "the one byte"); h_oe = 1;
        #35 h_oe = 0; #125 check(host_bus === 8'h00, "35 ns later: empty, not the same byte again"); h_oe = 1; #20 h_ce1 = 1; #100;
        spi2(8'h04, 8'hB2); `R(8); check(q === 8'hB2, "and the queue did not go below empty");

        // ---- a byte that arrives during a read of an empty DATA is not lost
        fork
            begin `R(8); check(q === 0, "empty when the read began"); end
            begin #40 spi2(8'h04, 8'hD7); end
        join
        `R(8); check(q === 8'hD7, "the byte queued meanwhile is still there");

        // ---- a write spoilt by a second strobe changes nothing
        phase; h_a = 16; h_ce1 = 0; #30 h_we = 0; host_d = 8'h99; #100 h_oe = 0; #50 h_we = 1; h_oe = 1; #30 host_d = 8'hzz; h_ce1 = 1; #100;
        spi2(8'h05, 0); check(spi_q === 0, "nothing was queued by the spoilt write");

        // ---- BEGIN while the MCU is working: its late answer goes nowhere
        `W(4, 8'h01); `W(4, 8'h10); `W(4, 8'h01);
        `R(4); check(q === 0, "BEGIN: STATUS 0 at once");
        spi2(8'h04, 8'hEE); spi3(8'h02, 4, 8'h40);
        `R(4); check(q === 0, "a stale READY is not shown"); `R(6); check(q === 0, "nor stale data");
        spi_flags; check(flags === 8'h28, "MCU: aborted, no command waiting");
`ifndef GL   // the real queues hold 2048
        // ---- queue limits (16 in this bench)
        `W(4, 8'h10); spi_flags;
        spi_on; spi_byte(8'h04); for (i = 0; i < 17; i = i + 1) spi_byte(i); spi_off;
        `R(6); check(q === 16, "sixteen fit"); spi_flags; check(flags[4] === 1, "the seventeenth is reported");
        spi3(8'h02, 4, 8'h01); `R(4); check(q === 8'h01, "ERROR"); `R(5); check(q === 8'h81, "and its interrupt");
`endif

        // ---- SRESET is held until it is written 0, and leaves an unconfigured card
        mem_wr(1, 0, 10'h3F0, 8'h80); `A(10'h3F0); check(q === 8'h80, "SRESET reads back");
        check(rdy === 0 && mcu_irq === 1, "in reset: not ready, the MCU told");
        mem_wr(1, 0, 10'h3F0, 8'h41); `A(10'h3F0); check(q === 8'h40, "released: unconfigured, that index not taken");
        `R(4); check(q === 0, "nothing left of the old state"); `R(0); check(q === 8'h4E, "the ID survives");
        spi_flags; check(flags[1] === 1 && flags[7] === 0, "MCU: there was a reset, it is over");
        spi2(8'h06, 8'h05); check(rdy === 1, "ready again");

        // ---- index 2: the same registers in I/O space
        mem_wr(1, 0, 10'h3F0, 8'h42); check(iois16_n === 1, "I/O mode: IOIS16# high (8-bit ports)");
        `R(4); check(q === 0, "the common-memory window is closed in I/O mode");
        io_wr(8, 8'h01); io_wr(16, 8'h77); io_wr(12, 1); io_wr(8, 8'h10);
        fork io_rd(8, q); begin #130 check(inpack_n === 0, "INPACK# during an I/O read"); end join
        check(q === 8'h80, "I/O read of STATUS: BUSY");
        spi_flags; check(flags === 8'h25 && m_cmd === 8'h10 && m_len === 1, "MCU: command, I/O mode");
        spi2(8'h05, 0); spi2(8'h04, 8'h5A); spi3(8'h02, 4, 8'h40);
        io_wr(10, 8'h80); check(rdy === 0, "IREQ# low"); io_wr(10, 8'h81); check(rdy === 1, "acknowledged");
        io_rd(16, q); check(q === 8'h5A, "I/O read of DATA");
        h_a = 8; h_reg = 1; h_ce1 = 0; #70 h_iord = 0; ignored("I/O with REG# high");
        h_a = 10'h100; h_reg = 0; h_ce1 = 0; #70 h_iord = 0; ignored("I/O outside the registers");

        // ---- RESET with USB keeping the MCU alive
        h_reset = 1; #100 check(tx_on === 0, "RESET silences the card"); h_reset = 0; #100; check(rdy === 0, "back to memory mode, not ready");
        `A(10'h3F0); check(q === 0, "RESET clears the COR"); check(mcu_irq === 1 && rdy === 0, "the MCU is told, and must report ready again");
        // ---- the slot dies during a read: let go without waiting for a clock edge
        phase; h_a = 0; h_reg = 1; h_ce1 = 0; #30 h_oe = 0; #100 check(tx_on === 1, "driving");
        h_ok = 0; #60 check(tx_on === 0 && stat_n === 1, "slot loss stops the drive within 60 ns, no clock involved"); h_oe = 1; h_ce1 = 1; #100;
        h_ok = 1; #200; `TRY;                                    // and when the slot comes back the card is not armed

        if (errors) begin $display("linkcard corner %0d: %0d of %0d checks FAILED", corner, errors, checks); $fatal(1); end
        $display("linkcard corner %0d: all %0d checks passed", corner, checks);
        $finish;
    end
endmodule
