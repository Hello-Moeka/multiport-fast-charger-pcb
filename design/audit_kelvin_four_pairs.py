import json
from pathlib import Path
from shapely import union_all
from shapely.geometry import Point
from copper_geometry import load
p=Path('design');obs,state=load('copper_kelvin_four_pairs.json','pcb_six_output_gates_current.json','pads_c_high_side_escape_shift.json');routes=json.loads((p/'kelvin_first_routes_applied_plan.json').read_text(encoding='utf-8'))+json.loads((p/'kelvin_c12_negative_applied_plan.json').read_text(encoding='utf-8'));reports=[]
for r in routes:
 net=r['net'];objects=[o for o in obs if o['net']==net];regions={};parent={}
 for layer in (1,15,16,17,18,2):
  merged=union_all([o['shape'].buffer(.00001) for o in objects if layer in o['layers']]);parts=[merged] if merged.geom_type=='Polygon' else list(merged.geoms);regions[layer]=parts
  for j,q in enumerate(parts):parent[(layer,j)]=(layer,j)
 def find(k):
  while parent[k]!=k:parent[k]=parent[parent[k]];k=parent[k]
  return k
 def node(layer,xy):
  matches=[(layer,j) for j,q in enumerate(regions[layer]) if q.covers(Point(xy))];assert len(matches)==1,(net,layer,xy,matches);return matches[0]
 for o in objects:
  if len(o['layers'])<2:continue
  xy=o.get('center') or [o['shape'].centroid.x,o['shape'].centroid.y];keys=[node(layer,xy) for layer in o['layers']]
  for k in keys[1:]:parent[find(k)]=find(keys[0])
 pads=[o for o in objects if o.get('number')];components={}
 for o in pads:
  k=find(node(o['layers'][0],o['center']));components.setdefault(str(k),[]).append(o['des']+'.'+o['number'])
 source=next(o for o in pads if o['des']==r['source'] and o['number']==('26' if r['kind']=='POS' and r['source'] not in ('U501','U601') else '25' if r['kind']=='NEG' and r['source'] not in ('U501','U601') else '9' if r['kind']=='POS' else '8'))
 target=next(o for o in pads if o['des']==r['target']);same=find(node(source['layers'][0],source['center']))==find(node(target['layers'][0],target['center']))
 floating=[]
 for o in objects:
  if o['des']!='fill':continue
  k=find(node(o['layers'][0],[o['shape'].representative_point().x,o['shape'].representative_point().y]));haspads=str(k) in components
  if not haspads:floating.append(o['id'])
 reports.append({'net':net,'controller_to_pickup_connected':same,'pad_groups':components,'fills_without_any_pad_in_all_layer_group':floating})
(p/'kelvin_four_pairs_connectivity_audit.json').write_text(json.dumps(reports,indent=2),encoding='utf-8');print(json.dumps(reports,indent=2))
