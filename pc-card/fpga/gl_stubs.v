// Stand-ins for gate-level simulation (make -C fpga gl): the PLL is not modelled, the bench forces its clock.
`timescale 1ns/1ps
module ICESTORM_PLL #(parameter DELAY_ADJMODE_FB = 0, DELAY_ADJMODE_REL = 0, DIVF = 0, DIVQ = 0, DIVR = 0,
    ENABLE_ICEGATE_PORTA = 0, ENABLE_ICEGATE_PORTB = 0, FDA_FEEDBACK = 0, FDA_RELATIVE = 0, FEEDBACK_PATH = 0,
    FILTER_RANGE = 0, PLLOUT_SELECT_A = 0, PLLOUT_SELECT_B = 0, PLLTYPE = 0, SHIFTREG_DIVMODE = 0, TEST_MODE = 0)
    (input BYPASS, RESETB, output reg LOCK);
    initial begin LOCK = 0; #100 LOCK = 1; end                // lock time is not what this bench tests
endmodule
