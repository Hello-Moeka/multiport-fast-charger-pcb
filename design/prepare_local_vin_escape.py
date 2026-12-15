from pathlib import Path
p=Path(__file__).resolve().parent
s=(p/'plan_local_completion_routes.py').read_text(encoding='utf-8').replace('copper_before_local_completion.json','copper_after_short_local_connections.json')
s=s.replace('for port,kind,net,source_des,source_number,target_des,target_number in tasks:',"for port,kind,net,source_des,source_number,target_des,target_number in tasks:\n if kind!='VIN_IC':continue")
s=s.replace("foreign=[o for o in obstacles if o['net']!=net]","foreign=[o for o in obstacles if o['net']!=net and not(o['des']=='fill' and o['net'] in ('GND',port+'_SW'))]")
s=s.replace('local_completion_routes_proposal.json','local_vin_escape_proposal.json')
(p/'plan_local_vin_escape.py').write_text(s,encoding='utf-8');print('Prepared six VIN control escape proposals')
