# Top-level shortcuts.
#   make test        golden model + PE + array regression + UART wrapper
#   make cov         regression with Verilator line coverage + reports
#   make waves       array regression with an FST dump for GTKWave/Surfer
#   make clean

SEED ?= 1

.PHONY: test model pe array top cov waves clean

test: model pe array top

model:
	python3 -m pytest -q model

pe:
	$(MAKE) -C tb DUT=pe RANDOM_SEED=$(SEED)
	@python3 scripts/check_results.py tb/results.xml

array:
	$(MAKE) -C tb DUT=systolic_array RANDOM_SEED=$(SEED)
	@python3 scripts/check_results.py tb/results.xml

top:
	$(MAKE) -C tb DUT=top RANDOM_SEED=$(SEED)
	@python3 scripts/check_results.py tb/results.xml

cov:
	rm -rf tb/sim_build_systolic_array tb/coverage.dat
	$(MAKE) -C tb DUT=systolic_array LINE_COV=1 RANDOM_SEED=$(SEED)
	@python3 scripts/check_results.py tb/results.xml
	python3 scripts/line_coverage.py tb/coverage.dat --min 90

waves:
	rm -rf tb/sim_build_systolic_array
	$(MAKE) -C tb DUT=systolic_array WAVES=1 TESTCASE=DirectedTest RANDOM_SEED=$(SEED)

clean:
	rm -rf tb/sim_build_* tb/results.xml tb/coverage.dat tb/*.yml tb/*.fst \
	       tb/__pycache__ model/__pycache__ coverage_annotated fpga/build \
	       fpga/.Xil fpga/*.jou fpga/*.log
