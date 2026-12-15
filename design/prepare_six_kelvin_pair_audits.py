import json
from pathlib import Path
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
plans=read('kelvin_plans_after_width_compaction.json')+read('c34_kelvin_applied_plan.json');ids=read('width_kelvin_route_ids.json')+read('c34_kelvin_response.json')['result']['created']
(p/'six_kelvin_pair_plans.json').write_text(json.dumps(plans,indent=2),encoding='utf-8');(p/'six_kelvin_pair_route_ids.json').write_text(json.dumps(ids),encoding='utf-8')
for source,dest in [('audit_width_kelvin_four_pairs.py','audit_six_kelvin_pair_connectivity.py'),('audit_width_kelvin_quiet_pickups.py','audit_six_kelvin_pair_pickups.py')]:
 s=(p/source).read_text(encoding='utf-8').replace('copper_after_width_compaction.json','copper_six_kelvin_pairs.json').replace('pcb_after_width_compaction.json','pcb_after_c34_cap_escape.json').replace('pads_after_width_compaction.json','pads_after_c34_cap_escape.json').replace('kelvin_plans_after_width_compaction.json','six_kelvin_pair_plans.json').replace('width_kelvin_route_ids.json','six_kelvin_pair_route_ids.json').replace('width_kelvin_connectivity_audit.json','six_kelvin_pair_connectivity_audit.json').replace('width_kelvin_quiet_pickup_audit.json','six_kelvin_pair_pickup_audit.json').replace('Eight quiet pickups','Twelve quiet pickups')
 (p/dest).write_text(s,encoding='utf-8')
print('Prepared six pair audits')
