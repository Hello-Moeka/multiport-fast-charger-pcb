from pathlib import Path
p=Path('design');s=(p/'plan_four_c_gate_sw_trial.py').read_text(encoding='utf-8')
s=s.replace('copper_a_output_gate_connected.json','copper_c_hg_escape_detour.json').replace('pads_after_sampling_cap_placement.json','pads_c_high_side_escape_shift.json').replace('step=.05','step=.025')
s=s.replace('four_c_gate_sw_clearance_trial.json','four_c_gate_after_escape_proposal.json')
(p/'plan_c_gate_after_escape.py').write_text(s,encoding='utf-8')
