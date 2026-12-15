from pathlib import Path
p=Path('design');s=(p/'plan_ground_after_vout_stitches.py').read_text(encoding='utf-8')
for a,b in [('copper_six_vout_filters.json','copper_four_c_output_mos.json'),('drc_six_vout_filters.json','drc_four_c_output_mos.json'),('pads_a_output_corrected_verified.json','pads_after_sampling_cap_placement.json'),('ground_after_vout_stitch_proposal.json','c_output_ground_repair_proposal.json'),('apply_ground_after_vout_stitches.js','apply_c_output_ground_repair.js')]:s=s.replace(a,b)
(p/'plan_c_output_ground_repair.py').write_text(s,encoding='utf-8')
