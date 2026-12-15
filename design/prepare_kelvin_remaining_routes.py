from pathlib import Path
p=Path('design');s=(p/'plan_six_kelvin_routes.py').read_text(encoding='utf-8')
s=s.replace('copper_six_output_gates_connected.json','copper_kelvin_first_cleaned.json').replace('[1,17,2]','[1,18,2]')
s=s.replace(' for kind in order:'," for kind in order:\n  if port.startswith('A') or (port in ('C1','C2') and kind=='POS'):continue")
s=s.replace("and not(o['des']=='fill' and o['net']==net)]", "and not(o['des']=='fill' and o['net'] in (net,'GND',port+'_SW'))]")
s=s.replace('six_kelvin_routes_proposal.json','kelvin_remaining_routes_proposal.json')
(p/'plan_kelvin_remaining_routes.py').write_text(s,encoding='utf-8')
