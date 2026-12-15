from pathlib import Path
p=Path('design');s=(p/'plan_four_c_gate_wide.py').read_text(encoding='utf-8')
s=s.replace("foreign=[o for o in obstacles if o['net']!=net]","foreign=[o for o in obstacles if o['net']!=net and not(o['des']=='fill' and (o['net']==port+'_SW' or o['net']=='GND'))]")
s=s.replace('four_c_gate_wide_proposal.json','four_c_gate_sw_clearance_trial.json')
(p/'plan_four_c_gate_sw_trial.py').write_text(s,encoding='utf-8')
