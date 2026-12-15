import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy,affinity
from shapely.geometry import Point,LineString
from shapely.ops import nearest_points
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_pre_filter_relayout.json','pcb_c34_output_cap_links.json','pads_c34_output_cap_links.json');quiet=set(read('six_kelvin_pair_route_ids.json'));positions={q['des']:q for q in read('pads_c34_output_cap_links.json')['result']}
src=(p/'plan_filter_cap_quiet_links.py').read_text(encoding='utf-8');function=src[src.index('def path('):src.index('for item in candidates:')].replace("if 2 in q['layers']","if 1 in q['layers']").replace("'layer':2","'layer':1");exec(function)
plans=[];failures=[]
for item in read('filter_caps_front_candidates.json'):
 des=item['des'];old=positions[des];oldpads=[q for q in o if q['des']==des];solutions=[]
 for candidate in item['candidates']:
  moved=[]
  for q in oldpads:
   shape=affinity.translate(affinity.rotate(affinity.scale(affinity.rotate(affinity.translate(q['shape'],-old['x']*.0254,-old['y']*.0254),-old['rotation'],origin=(0,0)),xfact=1,yfact=-1,origin=(0,0)),candidate['rotation'],origin=(0,0)),candidate['x_mm'],candidate['y_mm']);moved.append(dict(q,shape=shape,center=[shape.centroid.x,shape.centroid.y],layers=[1]))
  remove=[q['id'] for q in o if q['des']=='track' and q.get('id') not in quiet and any(q['net']==t['net'] and q['shape'].intersects(t['shape']) for t in oldpads)]
  objects=[q for q in o if q['des']!=des and q.get('id') not in remove]+moved;routes=[]
  for q in moved:
   taps=union_all([LineString([(z['x1']*.0254,z['y1']*.0254),(z['x2']*.0254,z['y2']*.0254)]) for z in state['lines'] if z['net']==q['net'] and z['layer']==1 and z['id'] in quiet]);assert not taps.is_empty
   t=nearest_points(Point(q['center']),taps)[1];r=path(q['center'],[t.x,t.y],q['net'],objects)
   if r is None:break
   r['polygon_mm']=list(LineString(r['points']).buffer(.09,quad_segs=16).exterior.coords);routes.append(r);objects.append({'net':r['net'],'layers':[1],'des':'fill','id':'proposed_filter','shape':LineString(r['points']).buffer(.09254)})
  if len(routes)==2:solutions.append(dict(candidate,routes=routes,remove_lines=remove,layer=1,score=candidate['pin_distance_mm']+sum(r['length_mm'] for r in routes)))
 if solutions:
  r=min(solutions,key=lambda q:q['score']);plans.append(r);print(des,'qualified front filter; pin distance',round(r['pin_distance_mm'],2),'branches',[round(z['length_mm'],2) for z in r['routes']],flush=True)
 else:failures.append(des);print(des,'no front plan',flush=True)
(p/'front_filter_quiet_links_proposal.json').write_text(json.dumps({'plans':plans,'failed_caps':failures,'status':'OFFLINE_NOT_APPLIED'},indent=2),encoding='utf-8')
