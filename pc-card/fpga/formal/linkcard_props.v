// Formal properties for linkcard.v.  Run: make -C fpga formal   (report: fpga/formal/REPORT.md)
//
// This file is not a module: the Makefile makes a copy of linkcard.v with this file `included just
// before its endmodule (yosys' Verilog front end has no hierarchical references and no bind), so the
// properties see the internal state and linkcard.v itself is not touched.
// Each property is under its own `ifdef, so that linkcard.sby can give each group its own verdict.
// Names starting f_ are the checker's own.  Nothing here drives a signal of the design.
//
// The environment is free: every input may take any value at every clock (single-clock tasks) or
// at every time step, the clock included (multiclock tasks).  d as read by the design is cut free
// in linkcard.sby (cutpoint), so the design may read any value on its data pins at any time.
// Assumptions exist only under A_ macros and are listed, with their reasons, in REPORT.md.

    localparam F_CAP = 1 << FIFO_BITS;
    reg f_pv = 0;                                                // $past is valid
    always @(posedge clk) f_pv <= 1;

    // ---- the specification's side of the buffer enables, from the header comment and Tables 4-6..4-9,
    // 4-19, 4-20: written from the raw pins, not from r_read/r_write
    wire f_io_win    = !reg_n && cor_index == 6'd2 && a[9:5] == 5'd0;        // an I/O strobe that is ours
    wire f_rd_strobe = (!oe_n && iord_n) || (!iord_n && oe_n && f_io_win);   // exactly one read strobe
    wire f_wr_strobe = (!we_n && iowr_n) || (!iowr_n && we_n && f_io_win);   // exactly one write strobe
    wire f_on        = slot_ok && armed && !reset && !ce1_n;
    wire f_tx_spec   = f_on && f_rd_strobe && we_n && iowr_n;
    wire f_rx_spec   = f_on && f_wr_strobe && oe_n && iord_n;
    wire d_en_tx     = d_en & ~tx_oe_n;

    // =====================================================================================
    // Combinational properties: true of the gates in any state whatever
    // =====================================================================================
    always @* begin
`ifdef P_A      // (a) the two bus buffers are never enabled together
        assert(!(rx_oe_n == 0 && tx_oe_n == 0));
`endif
`ifdef P_B      // (b) the FPGA never drives its data pins while the rx buffer does
        assert(!(d_en && rx_oe_n == 0));
`endif
`ifdef P_C      // (c) tx is on exactly during a read strobe that is ours, rx exactly during a write strobe
        assert((tx_oe_n == 0) == f_tx_spec);
        assert((rx_oe_n == 0) == f_rx_spec);
        if (tx_oe_n == 0) assert(slot_ok && armed && !reset && !ce1_n && we_n && iowr_n && (!oe_n || !iord_n) && !(!oe_n && !iord_n));
        if (tx_oe_n == 0 && oe_n) assert(!reg_n && cor_index == 6'd2 && a[9:5] == 0);
`endif
`ifdef P_D_PINS // (d) unarmed, or no slot supply: every buffer off (and RESET silences the data buffers)
        if (!armed || !slot_ok) assert(tx_oe_n && rx_oe_n && stat_oe_n && !d_en_tx);
        if (reset) assert(tx_oe_n && rx_oe_n);
`endif
`ifdef P_G_PINS // (g) READY low while the function is in reset (memory mode); status buffer only when armed
        if (dead && !io_mode) assert(!rdy);
        assert((stat_oe_n == 0) == (slot_ok && armed));
`endif
`ifdef P_X_PINS // extra: the tx buffer always has the FPGA driving behind it; INPACK# only with an I/O read
        if (tx_oe_n == 0) assert(d_en);
        if (inpack_n == 0) assert(tx_oe_n == 0 && !iord_n && cor_index == 6'd2);
        if (!slot_ok) assert(!d_en);
`endif
    end

    // =====================================================================================
    // Sequential properties
    // =====================================================================================
    // how long armed has been low, in clocks (saturating), for the bounded form of (d)
    reg [2:0] f_unarmed = 0;
    always @(posedge clk) f_unarmed <= armed ? 3'd0 : f_unarmed == 3'd7 ? 3'd7 : f_unarmed + 3'd1;
    // raw read strobes away for how long (for the tail's length)
    reg [3:0] f_noread = 0;
    always @(posedge clk) f_noread <= (!oe_n || !iord_n) ? 4'd0 : f_noread == 4'd15 ? 4'd15 : f_noread + 4'd1;
    // clocks since a write ended / a flush was asked for (assumption A_GAP and the flush properties)
    reg [3:0] f_since_wr = 15;
    always @(posedge clk) f_since_wr <= writing | writing_q ? 4'd0 : f_since_wr == 4'd15 ? 4'd15 : f_since_wr + 4'd1;
    reg [3:0] f_since_cmd = 15;                                  // the same, for a write to COMMAND (register 4) only
    always @(posedge clk) f_since_cmd <= writing_q && !t_wattr && t_wa == 9'h004 ? 4'd0 : f_since_cmd == 4'd15 ? 4'd15 : f_since_cmd + 4'd1;

`ifdef A_GAP    // ASSUMPTION (only in the tasks that say so): no read begins within A_GAP clocks of a write's end
    always @(posedge clk) if (f_since_wr < `A_GAP) assume(!reading);
`endif
`ifdef A_HOST   // ASSUMPTION (only in the *_host tasks): a host that keeps the Standard's 250 ns bus timing (02el80
                // Tables 4-11, 4-12; the I/O figures of 4-21, 4-22 are longer), as far as 27.8 ns samples can say it,
                // each figure rounded DOWN to whole samples:
                //   one strobe at a time
                //   a strobe low for 4 samples or more          (tw(WE) 150 ns = 5.4; IORD#/IOWR# 165 ns)
                //   address, CE#, REG# steady from the sample before a strobe to the sample after it
                //                                               (tsu(A) 30 ns, th(A) 20 ns, trec(WE) 30 ns: 1 sample each)
                //   a sample with no strobe between two strobes (STRONGER than the Standard for two cycles at one
                //                                               address: th(OE-WE) is 10 ns.  With an address
                //                                               change it is trec(WE) + tsu(A) = 60 ns, 2 samples.)
    wire [3:0] f_strobes = {~oe_n, ~we_n, ~iord_n, ~iowr_n};
    wire f_any = f_strobes != 0;
    reg [2:0] f_low = 0;                                         // samples the strobe has been low
    always @(posedge clk) f_low <= !f_any ? 3'd0 : f_low == 3'd7 ? 3'd7 : f_low + 3'd1;
    always @(posedge clk) begin
        assume((f_strobes & (f_strobes - 4'd1)) == 0);
        if (f_pv) begin
            if ($past(f_any) && f_any) assume(f_strobes == $past(f_strobes));
            if ($past(f_any) && !f_any) assume(f_low >= 4);
            if (f_any || $past(f_any)) assume($stable(a) && $stable(ce1_n) && $stable(ce2_n) && $stable(reg_n));
        end
    end
`endif
`ifdef A_GAP_CMD    // ASSUMPTION: the same, after a write to COMMAND only (a write of two samples or more)
    always @(posedge clk) if (f_since_cmd < `A_GAP_CMD) assume(!reading);
`endif
`ifdef A_ARMED_STABLE   // ASSUMPTION: the MCU does not disarm, and the slot supply does not fail, during a host write
    always @(posedge clk) if (f_pv && $past(armed) && !armed) assume(!writing_q && !wr_go && !reading_q);
`endif

    always @(posedge clk) if (f_pv) begin
`ifdef P_D_STRICT   // (d) strict: an unarmed card commits no host write and takes no byte, at any clock
        if (!armed) assert(!wr_go && !rd_pop);
`endif
`ifdef P_D_K        // (d) bounded: unarmed for P_D_K clocks or more
        if (!armed && f_unarmed >= `P_D_K - 1) assert(!wr_go && !rd_pop);
`endif
`ifdef P_D_FRAME    // (d),(i) frame: without wr_go / rd_pop the host-visible state moves only as RESET or the MCU moves it
        if (!$past(wr_go)) begin
            assert(cor_index == ($past(dead) ? 6'd0 : $past(cor_index)));
            assert(sreset    == ($past(off) ? 1'b0 : $past(sreset)));
            assert(cor_level == ($past(off) ? 1'b0 : $past(cor_level)));
            assert(irq_en    == ($past(dead) ? 1'b0 : $past(irq_en)));
            assert(h2m_w     == $past(h2m_w));
            assert(!cmd_new || $past(cmd_new));                  // only a command sets it
            assert(cmd_r == $past(cmd_r) && req_len == $past(req_len));
            assert({len_hi, len_lo} == ($past(dead) ? 16'd0 : $past({len_hi, len_lo})));
            assert(!busy || $past(busy));
            assert(h2m_r == $past(h2m_r) || h2m_r == $past(h2m_r) + 1'b1 && $past(mcu_pop) || h2m_r == $past(h2m_w) && $past(dead));
            assert(!m2h_clr);                                    // a flush is asked for only by a write
        end
        if (!$past(rd_pop)) assert(m2h_r == $past(m2h_r) || m2h_r == $past(m2h_w) && ($past(m2h_clr) || $past(dead)));
        if (!$past(wr_go) && !$past(dead)) assert(!$past(irq_pend) || irq_pend);    // only the host or a reset clears it
`endif
`ifdef P_D_TIE      // (d),(i) what wr_go and rd_pop are: the end of a write / of a DATA read that the card saw whole
        if (wr_go) assert($past(wr_end) && !$past(t_wodd) && $past(writing_q) && !$past(writing) && !$past(off));
        if (rd_pop) assert(reading_q && !reading && t_data && pres_had && !off);
        // a cycle in hand was a selected, single-strobe cycle on the pins two clocks before
        if (f_pv && $past(f_pv) && writing) assert(!$past(ce1_n, 2) && $past(oe_n, 2) && $past(iord_n, 2) && ($past(we_n, 2) != $past(iowr_n, 2)));
        if (f_pv && $past(f_pv) && reading) assert(!$past(ce1_n, 2) && $past(we_n, 2) && $past(iowr_n, 2) && ($past(oe_n, 2) != $past(iord_n, 2)));
        assert(!(reading && writing));
        if (writing || reading) assert(armed && !off);
`endif
`ifdef P_I          // (i) the COR's index: a completed attribute write to 0x3F0 with SRESET clear, or 0 in reset
        if (cor_index != $past(cor_index)) assert(
               $past(dead) && cor_index == 0
            || !$past(dead) && $past(wr_go) && $past(t_wattr) && $past(t_wa) == 9'h1F8
               && !$past(sreset) && !$past(wr_d[7]) && cor_index == $past(wr_d[5:0]));
        if ($past(dead)) assert(cor_index == 0);
`endif
`ifdef P_I_LATCH    // (i) the address and space of the write in hand are those on the pins when its strobe was first seen
        if (f_pv && $past(f_pv) && $past(wr_start)) begin
            assert(t_wa == $past(a2[9:1]) && t_wattr == $past(is_attr) && t_wodd == $past(odd));
        end
        if ($past(f_pv)) assert(a2 == $past(a, 2) && s_reg[1] == $past(reg_n, 2));
        if (!$past(wr_start)) assert($stable(t_wa) && $stable(t_wattr) && $stable(t_wodd) && $stable(t_wlive));
`endif
`ifdef P_E_M2H      // (e) answer queue: 0 <= count <= capacity
        assert(m2h_count <= F_CAP);
`endif
`ifdef P_E_H2M      // (e) request queue: 0 <= count <= capacity; the MCU cannot take more than there is
        assert(h2m_count <= F_CAP);
        assert(left + mcu_pop <= h2m_count);
`endif
`ifdef P_F_POP      // (f) a byte is taken only from a queue that holds one
        if (rd_pop) assert(!m2h_empty);
`endif
`ifdef P_F_HAD      // (f) pres_had during a read: the queue was not empty when the read began, and is not now
        if (rd_start && pres_had) assert(!m2h_empty);
        if (reading && pres_had) assert(!m2h_empty);
`endif
`ifdef P_F_HAD_DATA // (f) the same where it matters: during a read that counts as one of DATA
        if (reading && t_data && pres_had) assert(!m2h_empty);
`endif
`ifdef P_G_SEQ      // (g) a clock of reset leaves a memory-mode, unconfigured card: READY low from then on
        if ($past(dead)) assert(cor_index == 0 && !io_mode && !irq_pend && !irq_en && !busy && !cmd_new
                                && status == 0 && !mcu_ready && m2h_count == 0 && was_off);
        if ($past(dead) && dead) assert(!rdy);
        if ($past(dead) && !$past(wr_go)) assert(h2m_count == 0);
        if ($past(dead)) assert(h2m_count <= 1);
`endif
`ifdef P_G_SEQ1     // (g) strict: the request queue too is empty after ONE clock of reset
        if ($past(dead)) assert(h2m_count == 0);
`endif
`ifdef P_H          // (h) BUSY: STATUS reads 80 exactly; a command written meanwhile changes nothing
        if (busy) assert(status == 0);
        if ($past(!odd3 && a3[9:5] == 0 && a3[4:3] != 0 && live3 && a3[4:1] == 4)) begin   // rdata_r holds STATUS
            assert(rdata_r == {$past(busy), $past(busy) ? 7'd0 : $past(status)});
            if ($past(busy)) assert(rdata_r == 8'h80);
            if (rdata_r[7]) assert(rdata_r == 8'h80);
        end
        if ($past(busy)) assert(cmd_r == $past(cmd_r) && req_len == $past(req_len) && !(cmd_new && !$past(cmd_new)));
`endif
`ifdef P_X_FLUSH    // extra: a flush (BEGIN, a command) is never lost
        if ($past(m2h_clr)) assert(m2h_r == $past(m2h_w));
`endif
`ifdef P_X_HOLD     // extra: until the MCU has read the flags (03), its 04, 06 and interrupts do nothing
        if ($past(hold)) assert(m2h_w == $past(m2h_w) && !arm_wr && (!irq_pend || $past(irq_pend)) && mcu_ready <= $past(mcu_ready));
        if ($past(hold) && $past(busy) && !$past(wr_go)) assert(busy || $past(dead));
`endif
`ifdef P_X_ARMED    // extra: armed rises only by the MCU's 06 with the supply seen good
        if (armed && !$past(armed)) assert($past(arm_wr) && $past(arm_val) && $past(s_ok[1]) && slot_ok);
        if (!$past(s_ok[1])) assert(!armed);
`endif
`ifdef P_X_TAIL     // extra: the FPGA's own pins let go P_X_TAIL clocks after the last read strobe was sampled low
        if (f_noread >= `P_X_TAIL && oe_n && iord_n) assert(!d_en);
`endif
`ifdef P_X_WRDATA   // extra: a write is committed with the data sampled while rx was still on (3 samples before wr_go's clock... see REPORT)
        if (wr_go && $past(f_pv)) assert(wr_d == $past(d3));
`endif
    end

    // =====================================================================================
    // Reachability (tasks reach_*): each is a property that must FAIL; its counterexample shows the state
    // can be reached from power-on, so the proofs above are not true for want of ever getting there.
    // =====================================================================================
`ifdef REACH
    wire [16:0] f_reach = {
        d_en && d != d_out,                                      // 16 the design reads other than what it drives
        mcu_pop,                                                 // 15 the MCU takes a request byte
        ovf,                                                     // 14 an overflow is flagged
        aborted,                                                 // 13 BEGIN aborts a command
        irq_pend & irq_en & io_mode,                             // 12 IREQ# asserted
        sreset,                                                  // 11 SRESET held
        d_en & ~r_read,                                          // 10 the tail drives the pins
        ~rx_oe_n,                                                //  9 rx on
        ~tx_oe_n & ~iord_n,                                      //  8 tx on for an I/O read
        h2m_full,                                                //  7
        m2h_full,                                                //  6
        rd_pop,                                                  //  5 a DATA byte taken
        busy,                                                    //  4
        armed & io_mode,                                         //  3
        armed & cfg_mem,                                         //  2
        armed,                                                   //  1
        d1 == 8'hA5 && d2 == 8'h5A && wr_go && wr_d == 8'h3C     //  0 the data pins really are free
    };
    always @(posedge clk) assert(!f_reach[`REACH]);
`endif
