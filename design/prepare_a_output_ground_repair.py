from pathlib import Path
p=Path('design');s=(p/'plan_ground_after_vout_stitches.py').read_text(encoding='utf-8')
for a,b in [('copper_six_vout_filters.json','copper_six_output_mos.json'),('drc_six_vout_filters.json','drc_six_output_mos.json'),('pcb_a_output_corrected_verified.json','pcb_c_output_mos_current.json'),('pads_a_output_corrected_verified.json','pads_after_sampling_cap_placement.json'),('ground_after_vout_stitch_proposal.json','a_output_ground_repair_proposal.json'),('apply_ground_after_vout_stitches.js','apply_a_output_ground_repair.js')]:s=s.replace(a,b)
(p/'plan_a_output_ground_repair.py').write_text(s,encoding='utf-8')
