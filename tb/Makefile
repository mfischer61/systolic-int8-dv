# cocotb + Verilator runner.
#   make                   full regression on the 4x4 array
#   make DUT=pe            PE unit tests
#   make DUT=top           board wrapper over simulated UART
#   make WAVES=1           dump waves (tb/dump.fst)
#   make LINE_COV=1        Verilator line coverage (coverage.dat)
#   make RANDOM_SEED=42    reproduce a seed

SIM            ?= verilator
TOPLEVEL_LANG  ?= verilog
DUT            ?= systolic_array

RTL_DIR        := $(abspath ../rtl)
FPGA_DIR       := $(abspath ../fpga/rtl)
VERILOG_SOURCES = $(RTL_DIR)/pe.sv $(RTL_DIR)/systolic_array.sv

ifeq ($(DUT),pe)
  COCOTB_TOPLEVEL     = pe
  COCOTB_TEST_MODULES = test_pe
else ifeq ($(DUT),top)
  VERILOG_SOURCES    += $(FPGA_DIR)/uart_rx.sv $(FPGA_DIR)/uart_tx.sv $(FPGA_DIR)/fpga_top.sv
  COCOTB_TOPLEVEL     = fpga_top
  COCOTB_TEST_MODULES = test_fpga_top
  EXTRA_ARGS         += -GCLK_HZ=16 -GBAUD=1
else
  COCOTB_TOPLEVEL     = systolic_array
  COCOTB_TEST_MODULES = test_systolic
endif

export PYTHONPATH := $(abspath ..):$(abspath .):$(PYTHONPATH)

EXTRA_ARGS += --assert -Wno-fatal
ifeq ($(WAVES),1)
  EXTRA_ARGS += --trace-fst --trace-structs
  SIM_ARGS   += --trace
endif
ifeq ($(LINE_COV),1)
  EXTRA_ARGS += --coverage-line
endif

SIM_BUILD ?= sim_build_$(DUT)

include $(shell cocotb-config --makefiles)/Makefile.sim
