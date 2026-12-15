import json
from pathlib import Path
from shapely import union_all
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));obs,state=load('copper_kelvin_four_pairs.json','pcb_six_output_gates_current.json','pads_c_high_side_escape_shift.json');plans=read('kelvin_first_routes_applied_plan.json')+read('kelvin_c12_negative_applied_plan.json');ids=set(read('kelvin_first_routes_response.json')['result']['created']+read('kelvin_c12_negative_response.json')['result']['created']);report=[]
for r in plans:
 pad=next(o for o in obs if o['des']==r['target'] and o['net']==r['net']);intersection=0
 for layer in (1,15,16,17,18,2):
  # Carving intentionally preserves pad + 0.010 mm. Native fill outlines add
  # 0.00254 mm half-width, so include that stroke in the pickup contact zone.
  layerthin=union_all([o['shape'] for o in obs if o.get('id') in ids and o['net']==r['net'] and o['des'] in ('track','via') and layer in o['layers']]).difference(pad['shape'].buffer(.014))
  fills=union_all([o['shape'] for o in obs if o['des']=='fill' and o['net']==r['net'] and layer in o['layers']]);intersection+=layerthin.intersection(fills).area
 assert intersection<.000001,(r['net'],'early power copper merge',intersection)
 report.append({'net':r['net'],'pickup_pad':r['target']+'.'+pad['number'],'pickup_xy':r['pickup_xy'],'power_fill_overlap_outside_pickup_mm2':intersection})
(p/'kelvin_quiet_pickup_audit.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print('Eight quiet pickups checked, no early intersection with same-net power fills')
