import json
from pathlib import Path
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
plans=read('kelvin_first_routes_applied_plan.json')+read('kelvin_c12_negative_applied_plan.json')
for r in plans:
 dx=-1 if r['net'].startswith('C2_') else (-2 if r['net'].startswith(('A1_','A2_')) else 0)
 r['pickup_xy'][0]+=dx
 for s in r['segments']:
  s['a'][0]+=dx;s['b'][0]+=dx
 for v in r['vias']:v[0]+=dx
(p/'kelvin_plans_after_width_compaction.json').write_text(json.dumps(plans,indent=2),encoding='utf-8')
mapping={}
for name in read('width_recovery_create_track_batches.json'):
 for r in read(Path(name).stem+'_response.json')['result']['created']:mapping[r['oldId']]=r['newId']
for name in read('width_via_geometry_repair_batches.json'):
 for r in read(Path(name).stem+'_response.json')['result']['replaced']:mapping[r['oldId']]=r['newId']
ids=read('kelvin_first_routes_response.json')['result']['created']+read('kelvin_c12_negative_response.json')['result']['created']
ids=[mapping.get(i,i) for i in ids]
(p/'width_kelvin_route_ids.json').write_text(json.dumps(ids),encoding='utf-8')
for source,dest,output in [('audit_kelvin_four_pairs.py','audit_width_kelvin_four_pairs.py','width_kelvin_connectivity_audit.json'),('audit_kelvin_quiet_pickups.py','audit_width_kelvin_quiet_pickups.py','width_kelvin_quiet_pickup_audit.json')]:
 s=(p/source).read_text(encoding='utf-8').replace('copper_kelvin_four_pairs.json','copper_after_width_compaction.json').replace('pcb_six_output_gates_current.json','pcb_after_width_compaction.json').replace('pads_c_high_side_escape_shift.json','pads_after_width_compaction.json')
 s=s.replace("json.loads((p/'kelvin_first_routes_applied_plan.json').read_text(encoding='utf-8'))+json.loads((p/'kelvin_c12_negative_applied_plan.json').read_text(encoding='utf-8'))","json.loads((p/'kelvin_plans_after_width_compaction.json').read_text(encoding='utf-8'))")
 s=s.replace("read('kelvin_first_routes_applied_plan.json')+read('kelvin_c12_negative_applied_plan.json')","read('kelvin_plans_after_width_compaction.json')")
 s=s.replace("read('kelvin_first_routes_response.json')['result']['created']+read('kelvin_c12_negative_response.json')['result']['created']","read('width_kelvin_route_ids.json')")
 s=s.replace('kelvin_four_pairs_connectivity_audit.json',output).replace('kelvin_quiet_pickup_audit.json',output)
 (p/dest).write_text(s,encoding='utf-8')
print('Prepared audits for shifted pickup coordinates and newly created line IDs')
