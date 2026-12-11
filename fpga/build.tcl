# Non-project Vivado build for the Arty A7-100T.
#   cd fpga
#   vivado -mode batch -source build.tcl
# Outputs land in fpga/build/: reports + fpga_top.bit

set part   xc7a100tcsg324-1
set outdir [file normalize [file join [file dirname [info script]] build]]
set root   [file normalize [file join [file dirname [info script]] ..]]
file mkdir $outdir

read_verilog -sv [list \
    $root/rtl/pe.sv \
    $root/rtl/systolic_array.sv \
    $root/fpga/rtl/uart_rx.sv \
    $root/fpga/rtl/uart_tx.sv \
    $root/fpga/rtl/fpga_top.sv ]
read_xdc $root/fpga/constraints/arty_a7_100t.xdc

synth_design -top fpga_top -part $part
report_utilization    -file $outdir/post_synth_util.rpt
report_utilization -hierarchical -file $outdir/post_synth_util_hier.rpt

opt_design
place_design
phys_opt_design
route_design

report_timing_summary -file $outdir/timing_summary.rpt
report_utilization    -file $outdir/post_route_util.rpt
report_drc            -file $outdir/drc.rpt

set wns [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -setup]]
puts "WNS = $wns ns"
if {$wns < 0} { puts "TIMING FAILED"; exit 1 }

write_bitstream -force $outdir/fpga_top.bit
puts "Bitstream: $outdir/fpga_top.bit"
