from pathlib import Path
p=Path('design');s=(p/'plan_output_gate_routes.py').read_text(encoding='utf-8')
s=s.replace('copper_a_separate_ground_exits.json','copper_a_output_gate_connected.json').replace("['C1','C2','C3','C4','A1','A2']","['C1','C2','C3','C4']")
s=s.replace('step=.025','step=.05').replace('min(sx,tx)-3','min(sx,tx)-6').replace('min(sy,ty)-3','min(sy,ty)-7').replace('max(sx,tx)+3','max(sx,tx)+6').replace('max(sy,ty)+3','max(sy,ty)+7')
s=s.replace('six_output_gate_routes_proposal.json','four_c_gate_wide_proposal.json')
(p/'plan_four_c_gate_wide.py').write_text(s,encoding='utf-8')
