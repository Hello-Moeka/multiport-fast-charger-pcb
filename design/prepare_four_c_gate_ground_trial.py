from pathlib import Path
p=Path('design');s=(p/'plan_output_gate_routes.py').read_text(encoding='utf-8')
s=s.replace('copper_a_separate_ground_exits.json','copper_a_output_gate_connected.json').replace("['C1','C2','C3','C4','A1','A2']","['C1','C2','C3','C4']")
s=s.replace("foreign=[o for o in obstacles if o['net']!=net]","foreign=[o for o in obstacles if o['net']!=net and not(o['net']=='GND' and o['des']=='fill')]")
s=s.replace('six_output_gate_routes_proposal.json','four_c_gate_ground_clearance_trial.json')
(p/'plan_four_c_gate_ground_trial.py').write_text(s,encoding='utf-8')
