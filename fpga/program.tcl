# Program the Arty over USB (volatile; lost on power-off).
#   vivado -mode batch -source program.tcl
set bit [file normalize [file join [file dirname [info script]] build fpga_top.bit]]
open_hw_manager
connect_hw_server
open_hw_target
set dev [lindex [get_hw_devices xc7a100t*] 0]
current_hw_device $dev
set_property PROGRAM.FILE $bit $dev
program_hw_devices $dev
puts "Programmed $dev with $bit"
close_hw_manager
