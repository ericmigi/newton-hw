// Newton Link Card, Rev C: the PC Card bus slave.  iCE40UP5K-SG48.
//
// The FPGA answers every bus cycle on its own, in tens of nanoseconds; the RP2354B only moves
// bytes in and out of it over SPI.  WAIT# is never used.
//
// 8-bit card: D0-D7 only.  So that it does not matter how the host drives CE1#/CE2# (a byte cycle
// with CE1# alone, or a word cycle with both), EVERYTHING lives at even card addresses, as the
// CIS does: with both CE# low A0 is ignored, with CE1# alone an odd address reads FF and ignores
// writes, with CE2# alone nothing answers.  The register map is the one the Newton driver is
// proven against in the emulator: newton-re src/hal/host/HostLinkCard.h, docs/pcmcia/link-card.md.
//
// Data bus: two fixed-direction buffers, rx (74LVC245A, slot -> FPGA, rx_oe_n) and tx (74LVC8T245,
// FPGA -> slot, tx_oe_n; high-impedance by itself when either of its supplies is missing).  Both enables are plain gates on the raw bus signals, as a memory chip's
// OE# is: tx is on exactly while a read strobe that is ours is low, rx exactly while a write
// strobe is.  The host never has both low, and leaves the bus alone for the card's disable time
// after a read, so they cannot meet; nothing here waits for a clock, and none is needed to let
// go.  (The UP5K closes timing near 44 MHz: clocked enables would be too late.)  The FPGA drives
// its own data pins during a read and for three to four clocks after it (so the tx buffer has
// data behind it until it is really off), never during a write; its pins have pull-ups for the
// rest of the time.  Nothing at all is enabled until the MCU has armed the card (06, b2).
// The clock (36 MHz) only prepares read data, a pipeline that follows the address, and commits
// writes after the strobe has risen.  A read strobe must be high 35 ns between two reads of DATA.
// A read counts as one of DATA only if the address was DATA's for the whole of the strobe.
//
// Host view, A0-A9 decoded:
//   attribute  0x000-0x3EE even  CIS byte A[9:1], loaded by the MCU
//              0x3F0  COR  b5-0 index (1: registers in common memory; 2: the same in I/O space,
//                          with IREQ#; anything else: unconfigured), b6 LevIREQ (stored; the
//                          interrupt is always level), b7 SRESET, held until written 0
//              0x3F2  CSR  b1 interrupt pending          0x3F4-0x3FE read 0
//   registers  common memory (index 1) or I/O (index 2), register r at address 2r, 0x00-0x1F:
//     0-3   R  ID, loaded by the MCU (4E 4C 43 01).  Answers before configuration too: the
//              Newton's CIS check reads common 0-3 first.  Unconfigured, the rest read 0.
//     4     R  STATUS: b7 BUSY (set here, at once, by a command), else what the MCU wrote
//           W  COMMAND: 01 BEGIN is done here (both queues emptied, STATUS 0); any other is
//              ignored while BUSY, else handed to the MCU with LENGTH
//     5     R  b0 interrupt pending, b7 enabled          W  b0 = 1 acknowledges, b7 enables
//     6-7   R  bytes of the answer still queued          W  LENGTH of the request
//     8     RW DATA: a read takes the next queued byte (0 if none), a write queues one
//     12-15 R  RESULT and spare, loaded by the MCU
//   common memory above 0x1F and odd addresses read FF.
//
// MCU view, SPI mode 0, MSB first, SCK <= 3 MHz (shortcut: sampled by clk; an SCK-clocked
// shifter would allow 20 MHz if throughput ever needs it), first byte is the command:
//   01 hh ll dd..  load CIS bytes from index hh:ll
//   02 rr dd..     load registers rr.. (0-3 ID, 12-15 RESULT; 4 = STATUS: ends BUSY, and with
//                  READY 40 or ERROR 01 sets the host's interrupt.  Load DATA and RESULT first.)
//   03             read flags, COMMAND, LENGTH lo, hi.  Reading acknowledges b0, b1, b3, b4.
//   04 dd..        queue DATA for the host (2048 at most; the queue is empty after each command)
//   05             read a count (<= 255), then that many DATA bytes the host wrote
//   06 cc          b0 card ready (READY pin), b1 raise the host's interrupt, b2 armed: the card
//                  answers the bus and drives its status pins (set once the CIS and ID are loaded)
//   flags: b0 command waiting  b1 reset since the last 03 (RESET, slot power or SRESET)
//          b2 I/O mode  b3 BEGIN aborted the command in hand  b4 a queue overflowed
//          b5 configured  b7 in reset now
//   After b1 or b3 the FPGA ignores 02 (but for the ID), 04 and 06 until the 03 that reports it, so an
//   answer to a request that no longer exists cannot reach the host.  mcu_irq = b0|b1|b3|b4.
`default_nettype none
module linkcard #(parameter FIFO_BITS = 11) (
    input  wire        clk,            // 36 MHz
    // slot side, after the level shifters
    input  wire [9:0]  a,
    input  wire        ce1_n, ce2_n, oe_n, we_n, iord_n, iowr_n, reg_n,
    input  wire        reset,          // host RESET, active high
    input  wire        slot_ok,        // slot supply good (and, from top.v, the clock locked)
    inout  wire [7:0]  d,
    output wire        rx_oe_n,        // low: slot data reaches the FPGA
    output wire        tx_oe_n,        // low: FPGA data reaches the slot
    output wire        stat_oe_n,      // low: the status buffer drives READY, WP, INPACK#
    output wire        rdy,            // READY; in I/O mode IREQ#, low while an enabled interrupt is pending
    output wire        inpack_n,
    output wire        iois16_n,       // also WP in memory mode: low = writable
    // MCU side
    input  wire        sck, ss_n, mosi,
    output wire        miso,
    output wire        mcu_irq
);
    // ---- synchronise the slot's signals (2 flops) and keep three samples of the data bus
    reg [1:0] s_oe = 3, s_we = 3, s_ior = 3, s_iow = 3, s_rst = 3, s_ok = 0, s_ce1 = 3, s_ce2 = 3, s_reg = 3;
    reg [9:0] a1, a2; reg [7:0] d1, d2, d3;
    always @(posedge clk) begin
        s_oe <= {s_oe[0], oe_n}; s_we <= {s_we[0], we_n}; s_ior <= {s_ior[0], iord_n}; s_iow <= {s_iow[0], iowr_n};
        s_rst <= {s_rst[0], reset}; s_ok <= {s_ok[0], slot_ok};
        s_ce1 <= {s_ce1[0], ce1_n}; s_ce2 <= {s_ce2[0], ce2_n}; s_reg <= {s_reg[0], reg_n};
        a1 <= a; a2 <= a1; d1 <= d; d2 <= d1; d3 <= d2;
    end
    wire off = s_rst[1] | ~s_ok[1];                             // the card must be silent

    // ---- configuration and state
    reg [5:0] cor_index = 0; reg cor_level = 0, sreset = 0;
    reg mcu_ready = 0, irq_pend = 0, irq_en = 0, busy = 0, irq_set = 0;
    reg [6:0] status = 0;
    wire dead    = off | sreset;                                // the function is in reset
    // armed: set by the MCU (06), lost the instant the slot supply or the clock's lock goes
    reg armed = 0, arm_wr = 0, arm_val = 0;
    always @(posedge clk or negedge slot_ok)
        if (!slot_ok) armed <= 0;
        else if (!s_ok[1]) armed <= 0;                          // stays off until the supply has been seen good
        else if (arm_wr) armed <= arm_val;
    wire cfg_mem = cor_index == 1, io_mode = cor_index == 2;

    // ---- which cycle is this?  (PC Card Standard 8.0, 02el80 Tables 4-6..4-9, 4-19, 4-20)
    // CE1# must be low.  Exactly one strobe must be low; an I/O strobe counts only with REG# low,
    // in I/O mode, inside the sixteen registers.
    wire [3:0] low = {~s_oe[1], ~s_we[1], ~s_ior[1], ~s_iow[1]};
    wire mem_rd = low == 4'b1000, mem_wr = low == 4'b0100, io_rd = low == 4'b0010, io_wr = low == 4'b0001;
    wire conflict = (low & (low - 4'd1)) != 0;                  // two strobes at once
    wire sel     = ~s_ce1[1] & ~off & armed;                    // unarmed: no cycle is ours, nothing is written
    wire odd     = a2[0] & s_ce2[1];                            // a byte cycle at an odd address
    wire in_win  = a2[9:5] == 0;
    wire attr_c  = sel & ~s_reg[1] & (mem_rd | mem_wr);
    wire comm_c  = sel &  s_reg[1] & (mem_rd | mem_wr);
    wire io_c    = sel & ~s_reg[1] & io_mode & in_win & (io_rd | io_wr);
    wire reading = (attr_c | comm_c) & mem_rd | io_c & io_rd;
    wire writing = (attr_c | comm_c) & mem_wr | io_c & io_wr;
    wire is_attr = ~s_reg[1] & (low[3] | low[2]);
    wire is_live = (s_reg[1] ? cfg_mem : io_mode) & ~dead;      // the registers answer in this space
    reg  reading_q = 0, writing_q = 0;
    wire rd_start = reading & ~reading_q, wr_start = writing & ~writing_q;
    // a cycle that ends by its strobe or CE# going away is done; reset or a second strobe is not
    wire rd_end = reading_q & ~reading & ~off & ~conflict & armed;
    wire wr_end = writing_q & ~writing & ~off & ~conflict & armed;

    // ---- memories
    reg [7:0] cis [0:511];
    reg [7:0] hreg [0:15];                                      // ID and RESULT, loaded by the MCU
    reg [7:0] cmd_r = 0, len_lo = 0, len_hi = 0; reg [15:0] req_len = 0;
    reg [7:0] m2h [0:(1<<FIFO_BITS)-1]; reg [FIFO_BITS:0] m2h_w = 0, m2h_r = 0;
    reg [7:0] h2m [0:(1<<FIFO_BITS)-1]; reg [FIFO_BITS:0] h2m_w = 0, h2m_r = 0;
    wire [FIFO_BITS:0] m2h_count = m2h_w - m2h_r, h2m_count = h2m_w - h2m_r;
    wire m2h_empty = m2h_count == 0, m2h_full = m2h_count[FIFO_BITS], h2m_full = h2m_count[FIFO_BITS];
    wire [15:0] m2h_count16 = m2h_count, h2m_count16 = h2m_count;

    // ---- read data.  Address (one flop: a wrong first guess corrects itself a clock later),
    // space and RAM output move down one pipeline together, so the answer follows the address;
    // an attribute and a register candidate are both kept ready and the raw REG#/IORD# pick one.
    // DATA shows the queue's head as it was when the read began, and only that byte is taken.
    reg [7:0] cis_q, m2h_q, hreg_q, h2m_q, rdata_a, rdata_r;
    reg [9:0] a3; reg odd3, reg3, ce2_1;
    reg t_data = 0, pres_had = 0;                               // this read is of DATA; a byte was shown
    reg [8:0] t_wa; reg t_wattr, t_wlive, t_wodd;               // the write in hand
    reg wr_go = 0, selq = 0, m2h_clr = 0; reg [7:0] wr_d;
    wire now_data = ~odd & ~is_attr & is_live & a2[9:1] == 9'h008;
    wire rd_pop = rd_end & t_data & pres_had & ~m2h_clr;
    wire m2h_push;                                              // the MCU queues a byte this clock (below)
    wire live3 = (reg3 ? cfg_mem : io_mode) & ~dead;
    always @(posedge clk) begin
        reading_q <= reading; writing_q <= writing;
        ce2_1 <= ce2_n;
        cis_q <= cis[a1[9:1]]; hreg_q <= hreg[a1[4:1]];
        m2h_q <= m2h[m2h_r[FIFO_BITS-1:0]]; h2m_q <= h2m[h2m_r[FIFO_BITS-1:0]];
        a3 <= a1; odd3 <= a1[0] & ce2_1; reg3 <= s_reg[0];
        if (m2h_clr | dead) pres_had <= 0;                       // a flush: nothing is being shown any more
        else if (rd_pop) pres_had <= m2h_count != 1 | m2h_push;       // what the next read will find
        else if (!reading) pres_had <= ~m2h_empty;
        if (reading) selq <= s_reg[1] | ~s_ior[1];              // which candidate this read shows
        if (rd_start) t_data <= now_data;
        else if (!reading | ~now_data) t_data <= 0;             // DATA from the strobe's fall to its rise
        if (wr_start) begin t_wa <= a2[9:1]; t_wattr <= is_attr; t_wlive <= is_live; t_wodd <= odd; end
        wr_go <= wr_end & ~t_wodd; wr_d <= d3;                  // the sample before the strobe rose
        rdata_a <= odd3 ? 8'hFF
                 : a3[9:4] != 6'h3F ? cis_q
                 : a3[3:1] == 0 ? {sreset, cor_level, cor_index}
                 : a3[3:1] == 1 ? {6'b0, irq_pend, 1'b0} : 8'h00;
        rdata_r <= odd3 | a3[9:5] != 0 ? 8'hFF
                 : a3[4:3] == 0 ? hreg_q                        // ID
                 : !live3 ? 8'h00
                 : a3[4:1] == 4 ? {busy, busy ? 7'b0 : status}
                 : a3[4:1] == 5 ? {irq_en, 6'b0, irq_pend}
                 : a3[4:1] == 6 ? m2h_count16[7:0]
                 : a3[4:1] == 7 ? m2h_count16[15:8]
                 : a3[4:1] == 8 ? (pres_had ? m2h_q : 8'h00)
                 : a3[4:3] == 3 ? hreg_q                        // RESULT
                 : 8'h00;
    end

    // ---- data buffers and the FPGA's own pins: gates on the raw signals, no clock
    wire r_on    = slot_ok & armed & ~reset & ~ce1_n;
    wire r_io    = ~reg_n & io_mode & a[9:5] == 0;
    wire r_read  = r_on & we_n & iowr_n & (~oe_n & iord_n | ~iord_n & oe_n & r_io);
    wire r_write = r_on & oe_n & iord_n & (~we_n & iowr_n | ~iowr_n & we_n & r_io);
    assign tx_oe_n = ~r_read;
    assign rx_oe_n = ~r_write;
    reg reading_q2 = 0; always @(posedge clk) reading_q2 <= reading_q;
    wire tail = reading | reading_q | reading_q2;               // true 3-4 clocks past the raw strobe
    // One enable and one value: yosys turned a nested "a ? x : b ? y : 8'bz" into a pin that also drove
    // during writes (seen only in the gate-level run, make gl).
    wire       d_en  = r_read | tail & slot_ok & ~r_write;
    wire [7:0] d_out = (r_read ? reg_n | ~iord_n : selq) ? rdata_r : rdata_a;   // the tail keeps showing the same candidate
    assign d = d_en ? d_out : 8'bz;

    // ---- SPI slave, sampled by clk
    reg [2:0] k_s = 0, s_s = 7; reg [1:0] m_s;
    always @(posedge clk) begin k_s <= {k_s[1:0], sck}; s_s <= {s_s[1:0], ss_n}; m_s <= {m_s[0], mosi}; end
    wire k_rise = k_s[2:1] == 2'b01, k_fall = k_s[2:1] == 2'b10, active = ~s_s[1];
    reg [2:0] bitn = 0; reg [7:0] sh_in, sh_out = 0, cmd = 0, rx_byte, snap = 0, snap_cmd = 0, left = 0; reg [15:0] snap_len = 0;
    reg [8:0] addr; reg [1:0] nbyte = 0;                        // nbyte stops at 3
    reg got = 0, mcu_pop = 0;
    reg cmd_new = 0, was_off = 1, aborted = 0, ovf = 0;
    wire hold = was_off | aborted | dead;                       // the MCU's answers are stale
    assign miso = active ? sh_out[7] : 1'bz;
    assign m2h_push = got & cmd == 8'h04 & ~hold & ~m2h_full;
    wire [7:0] flags = {dead, 1'b0, cfg_mem | io_mode, ovf, aborted, io_mode, was_off, cmd_new};
    wire [7:0] next_out = cmd == 8'h03 ? (nbyte == 0 ? snap : nbyte == 1 ? snap_cmd : nbyte == 2 ? snap_len[7:0] : snap_len[15:8])
                        : cmd == 8'h05 ? (nbyte == 0 ? left : h2m_q)
                        : 8'h00;
    always @(posedge clk) begin
        got <= 0; mcu_pop <= 0; irq_set <= 0; arm_wr <= 0;
        if (!active) begin bitn <= 0; nbyte <= 0; cmd <= 0; end
        else begin
            if (k_rise) begin
                sh_in <= {sh_in[6:0], m_s[1]}; bitn <= bitn + 1'b1;
                if (bitn == 7) begin rx_byte <= {sh_in[6:0], m_s[1]}; got <= 1; end
            end
            if (k_fall) sh_out <= bitn == 0 ? next_out : {sh_out[6:0], 1'b0};
        end
        if (got) begin
            if (cmd == 0) begin
                cmd <= rx_byte;
                // what is reported is exactly what is acknowledged; later events are set below
                if (rx_byte == 8'h03) begin snap <= flags; snap_cmd <= cmd_r; snap_len <= req_len; cmd_new <= 0; was_off <= 0; aborted <= 0; ovf <= 0; end
                if (rx_byte == 8'h05) left <= h2m_count16 > 16'd255 ? 8'd255 : h2m_count16[7:0];
            end else begin
                if (nbyte != 3) nbyte <= nbyte + 1'b1;
                case (cmd)
                    8'h01: if (nbyte == 0) addr[8] <= rx_byte[0]; else if (nbyte == 1) addr[7:0] <= rx_byte;
                           else begin cis[addr] <= rx_byte; addr <= addr + 1'b1; end
                    8'h02: if (nbyte == 0) addr[3:0] <= rx_byte[3:0];
                           else begin
                               addr[3:0] <= addr[3:0] + 1'b1;
                               if (addr[3:0] != 4) begin if (!hold || addr[3:2] == 0) hreg[addr[3:0]] <= rx_byte; end
                               else if (!hold) begin
                                   status <= rx_byte[6:0]; busy <= 0;
                                   if (rx_byte[6] | rx_byte[0]) irq_set <= 1;
                               end
                           end
                    8'h04: if (!hold) begin
                               if (m2h_full) ovf <= 1;
                               else begin m2h[m2h_w[FIFO_BITS-1:0]] <= rx_byte; m2h_w <= m2h_w + 1'b1; end
                           end
                    8'h05: if (nbyte != 0 && left != 0) begin mcu_pop <= 1; left <= left - 1'b1; end
                    8'h06: if (!hold) begin mcu_ready <= rx_byte[0]; arm_wr <= 1; arm_val <= rx_byte[2]; if (rx_byte[1]) irq_set <= 1; end
                    default: ;
                endcase
            end
        end
        if (mcu_pop) h2m_r <= h2m_r + 1'b1;
        if (m2h_clr) begin m2h_r <= m2h_w; m2h_clr <= 0; end   // a clock late: a push in flight is caught

        // ---- host writes, taken from the sample before the strobe rose
        if (wr_go) begin
            if (t_wattr) begin
                if (t_wa == 9'h1F8) begin                        // COR, 0x3F0
                    cor_level <= wr_d[6];
                    if (sreset | wr_d[7]) sreset <= wr_d[7];     // releasing it leaves the card unconfigured
                    else cor_index <= wr_d[5:0];
                end
            end else if (t_wlive && t_wa[8:4] == 0) case (t_wa[3:0])
                4'h4: if (wr_d == 8'h01) begin                     // BEGIN
                          h2m_r <= h2m_w; left <= 0; mcu_pop <= 0; m2h_clr <= 1; status <= 0; busy <= 0; cmd_new <= 0;
                          if (busy) aborted <= 1;
                      end else if (!busy) begin
                          cmd_r <= wr_d; req_len <= {len_hi, len_lo}; cmd_new <= 1; busy <= 1; status <= 0; m2h_clr <= 1;
                      end
                4'h5: begin if (wr_d[0]) irq_pend <= 0; irq_en <= wr_d[7]; end
                4'h6: len_lo <= wr_d;
                4'h7: len_hi <= wr_d;
                4'h8: if (dead) ; else if (h2m_full) ovf <= 1; else begin h2m[h2m_w[FIFO_BITS-1:0]] <= wr_d; h2m_w <= h2m_w + 1'b1; end
                default: ;
            endcase
        end
        // a read of DATA takes the byte it showed, when the read ends
        if (rd_pop) m2h_r <= m2h_r + 1'b1;
        if (irq_set & ~hold) irq_pend <= 1;                      // after the host's acknowledge: a new one wins
        // RESET, a dead slot or SRESET: an unconfigured card again, nothing queued, the MCU told
        if (dead) begin
            cor_index <= 0; irq_pend <= 0; irq_en <= 0; busy <= 0; cmd_new <= 0; status <= 0;
            mcu_ready <= 0; len_lo <= 0; len_hi <= 0; m2h_r <= m2h_w; h2m_r <= h2m_w; left <= 0; mcu_pop <= 0; was_off <= 1;
            if (off) begin sreset <= 0; cor_level <= 0; end
        end
    end
    assign mcu_irq = cmd_new | was_off | aborted | ovf;

    // ---- status pins.  Pin 16 is READY to a memory-mode socket and IREQ# only in I/O mode.
    assign stat_oe_n = ~(slot_ok & armed);                       // raw: no clock needed to let go
    assign rdy      = io_mode ? ~(irq_pend & irq_en) : ~dead & mcu_ready;
    assign inpack_n = ~(r_read & ~iord_n);
    assign iois16_n = io_mode;                                   // 8-bit ports; WP low in memory mode
endmodule
