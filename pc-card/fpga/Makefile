# make test   : simulate against the PC Card Standard's timing (Icarus Verilog)
# make synth  : synthesise for the iCE40UP5K and report size (Yosys)
# make bit    : place, route and pack (brew install nextpnr-ice40 icestorm); timing in $(B)/pnr.log
B = ../build
test:
	iverilog -g2012 -o $(B)/tb_link tb_linkcard.v linkcard.v
	for c in 0 1 2; do vvp -N $(B)/tb_link +corner=$$c || exit 1; done
synth:
	yosys -q -l $(B)/synth.log -p "read_verilog top.v linkcard.v; synth_ice40 -top top -json $(B)/linkcard.json; stat"
	@grep -E "SB_LUT4|SB_RAM40|SB_PLL|SB_HFOSC" $(B)/synth.log | tail -5
# gate level: the bench again, on the placed-and-routed netlist with its cell delays (routing delay: see tb)
gl:
	mkdir -p $(B)/gl
	yosys -q -p "read_verilog top.v linkcard.v; synth_ice40 -top top -json $(B)/gl/syn.json"
	nextpnr-ice40 --up5k --package sg48 --json $(B)/gl/syn.json --pcf linkcard.pcf --freq 36 --seed 1 --write $(B)/gl/pnr.json --sdf $(B)/gl/pnr.sdf -q -l $(B)/gl/pnr.log
	yosys -q -p "read_json $(B)/gl/pnr.json; write_verilog -noattr $(B)/gl/pnr.v"
	iverilog -g2012 -gspecify -DGL -DICE40_U -o $(B)/gl/tb tb_linkcard.v gl_stubs.v $(B)/gl/pnr.v $$(yosys-config --datdir)/ice40/cells_sim.v
	for c in 0 1 2; do vvp -N $(B)/gl/tb +corner=$$c || exit 1; done
bit: synth
	for s in 1 2 3; do nextpnr-ice40 --up5k --package sg48 --json $(B)/linkcard.json --pcf linkcard.pcf --asc $(B)/linkcard.asc --freq 36 --seed $$s -l $(B)/pnr.log -q || exit 1; grep -E 'Max (frequency|delay)' $(B)/pnr.log | tail -4; done
	icepack $(B)/linkcard.asc $(B)/linkcard.bin
# formal: SymbiYosys proofs of the bus-slave logic (brew install sby yosys z3).  Properties, findings and
# assumptions: formal/REPORT.md.  linkcard_f.v is linkcard.v with the properties included before its
# endmodule.  Green = every task ended as expected (the tasks marked xfail in linkcard.sby are the findings).
.PHONY: formal
formal:
	mkdir -p $(B)/formal
	test "$$(tail -1 linkcard.v)" = endmodule
	(sed '$$d' linkcard.v; echo '`include "linkcard_props.v"'; echo endmodule) > $(B)/formal/linkcard_f.v
	sby -f --prefix $(B)/formal/lc formal/linkcard.sby > $(B)/formal/sby.log 2>&1; r=$$?; \
	  grep -E "DONE|failed assertion" $(B)/formal/sby.log | sed -E 's/^SBY [0-9:]+ \[[^]]*lc_/[/; s/linkcard_top._witness_.[^ ]* //' | sort; exit $$r
