# synth/scripts/physical_completion.tcl
# OpenROAD Macro-Aware Physical Completion (PDN, CTS, Routing, Final Timing)

if {[info exists ::env(SRAM_BACKEND)]} {
    set sram_backend $::env(SRAM_BACKEND)
} else {
    set sram_backend 1
}

if {$sram_backend == 1} {
    puts "=== Physical Completion: SRAM22 Backend Selected ==="
    set out_dir "/work/synth/out_physical_sram22"
    set sram_lef "/work/synth/sram22/sram22_256x64m4w8/sram22_256x64m4w8.lef"
    set sram_lib "/work/synth/sram22/sram22_256x64m4w8/sram22_256x64m4w8_tt_025C_1v80.lib"
} else {
    puts "=== Physical Completion: OpenRAM Backend Selected ==="
    set out_dir "/work/synth/out_physical"
    set sram_lef "/OpenROAD-flow-scripts/flow/platforms/sky130ram/sky130_sram_1rw1r_64x256_8/sky130_sram_1rw1r_64x256_8.lef"
    set sram_lib "/OpenROAD-flow-scripts/flow/platforms/sky130ram/sky130_sram_1rw1r_64x256_8/sky130_sram_1rw1r_64x256_8_TT_1p8V_25C.lib"
}

set tech_lef "/OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd.tlef"
set cell_lef "/OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd_merged.lef"
set std_lib  "/OpenROAD-flow-scripts/flow/platforms/sky130hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib"
set sdc      "/work/synth/aft_top.sdc"
set top_module "aft_synth_top"

puts "============================================================"
puts " Stage 1: Load Placed Database"
puts "============================================================"
read_liberty $std_lib
read_liberty $sram_lib

read_lef $tech_lef
read_lef $cell_lef
read_lef $sram_lef

# Read the placed DB from the first stage
read_db "$out_dir/aft_synth_top_placed.odb"

# Ensure we have our timing constraints
read_sdc $sdc
set_wire_rc -layer met3

puts "\n============================================================"
puts " Stage 2: Power Distribution Network (PDN)"
puts "============================================================"
# Standard pdngen configuration for sky130hd
# Define power/ground nets
add_global_connection -net VDD -inst_pattern .* -pin_pattern ^VDD$ -power
add_global_connection -net VSS -inst_pattern .* -pin_pattern ^VSS$ -ground
add_global_connection -net VDD -inst_pattern .* -pin_pattern ^VPWR$ -power
add_global_connection -net VSS -inst_pattern .* -pin_pattern ^VGND$ -ground

set_voltage_domain -name CORE -power VDD -ground VSS

# Standard cell grid
define_pdn_grid -name stdcell_grid -starts_with POWER -voltage_domain CORE -pins {met1 met4 met5}
add_pdn_stripe -grid stdcell_grid -layer met1 -width 0.48 -pitch 5.44 -offset 0 -starts_with POWER
add_pdn_stripe -grid stdcell_grid -layer met4 -width 1.6 -pitch 27.14 -offset 13.57 -starts_with POWER
add_pdn_stripe -grid stdcell_grid -layer met5 -width 1.6 -pitch 27.14 -offset 13.57 -starts_with POWER

add_pdn_connect -grid stdcell_grid -layers {met1 met4}
add_pdn_connect -grid stdcell_grid -layers {met4 met5}

# Generate PDN
pdngen -verbose

puts "\n============================================================"
puts " Stage 3: Clock Tree Synthesis (CTS)"
puts "============================================================"
# Synthesize clock tree and repair timing
repair_clock_inverters
clock_tree_synthesis -root_buf sky130_fd_sc_hd__clkbuf_16 \
                     -buf_list sky130_fd_sc_hd__clkbuf_16 \
                     -sink_clustering_enable \
                     -sink_clustering_size 25 \
                     -sink_clustering_max_diameter 50

# Propagate clock and repair timing on the CTS
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_timing -setup -hold
repair_design

puts "\n============================================================"
puts " Stage 4: Signal Routing (Global & Detailed)"
puts "============================================================"
# Global routing
global_route -guide_file "$out_dir/route.guide" -congestion_iterations 50

# Detailed routing
detailed_route -output_drc "$out_dir/drc_violations.rpt" -output_maze "$out_dir/maze.log" -verbose 1

puts "\n============================================================"
puts " Stage 5: Final Parasitic Extraction & Timing Reports"
puts "============================================================"
extract_parasitics

report_worst_slack -max
report_worst_slack -min
report_tns

report_checks -path_delay max -fields {capacitance slew input_pins nets} -format full_clock_expanded -endpoint_path_count 1 > "$out_dir/05_final_routed_worst_path.rpt"
report_checks -path_delay max -endpoint_path_count 10 > "$out_dir/05_final_routed_top10.rpt"
report_check_types -max_slew -max_capacitance -max_fanout -violators > "$out_dir/05_final_routed_drc_violators.rpt"

puts "\n============================================================"
puts " Stage 6: DRC & LVS Verification (Connectivity & Geometry)"
puts "============================================================"
# Run OpenROAD physical verification checks
check_placement -verbose -report_file_name "$out_dir/final_check_placement.rpt"
check_setup
check_antennas -report_file "$out_dir/final_antennas.rpt"

# Save fully routed DEF and database
write_def "$out_dir/aft_synth_top_routed.def"
write_db "$out_dir/aft_synth_top_routed.odb"

# Write out GDS if required for external full DRC/LVS qualification
# write_gds "$out_dir/aft_synth_top_routed.gds"

puts "\n============================================================"
puts " Physical Completion Flow Complete!"
puts "============================================================"
exit
