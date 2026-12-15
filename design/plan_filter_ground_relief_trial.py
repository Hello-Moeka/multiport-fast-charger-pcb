import json,math
from pathlib import Path
from shapely.geometry import Point,LineString
from shapely import affinity,union_all
from shapely.ops import nearest_points
from shapely.prepared import prep
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_pre_filter_relayout.json','pcb_c34_output_cap_links.json','pads_c34_output_cap_links.json');quiet=set(read('six_kelvin_pair_route_ids.json'));positions={q['des']:q for q in read('pads_c34_output_cap_links.json')['result']};plans=[];failures=[]
for item in [r for r in read('filter_caps_near_ic_candidates.json') if r['des'] in ['C313','C413']]:
 des=item['des'];old=positions[des];oldpads=[q for q in o if q['des']==des];solutions=[]
 for candidate in item['candidates']:
  moved=[]
  for q in oldpads:
   shape=affinity.translate(affinity.rotate(affinity.translate(q['shape'],-old['x']*.0254,-old['y']*.0254),candidate['rotation']-old['rotation'],origin=(0,0)),candidate['x_mm'],candidate['y_mm']);moved.append(dict(q,shape=shape,center=[shape.centroid.x,shape.centroid.y]))
  remove=[q['id'] for q in o if q['des']=='track' and q.get('id') not in quiet and any(q['net']==t['net'] and q['shape'].intersects(t['shape']) for t in oldpads)]
  base=[q for q in o if q['des']!=des and q.get('id') not in remove]+moved;routes=[];added=[]
  for pad in moved:
   net=pad['net'];a=pad['center'];objects=base+added;foreign=[q for q in objects if q['net']!=net and not(q['net']=='GND' and q['des']=='fill')];via_forbid=prep(union_all([q['shape'].buffer(.25+(.264 if q['des']=='fill' else .185)) for q in foreign]+[q['shape'].buffer(.25) for q in objects if q.get('number') and len(q['layers'])==1]+[Point(v['x']*.0254,v['y']*.0254).buffer(.61) for v in state['vias']]))
   blocks={l:prep(union_all([q['shape'].buffer(.09+(.264 if q['des']=='fill' else .185)) for q in foreign if l in q['layers']])) for l in [1,2]}
   tapcopper=union_all([q['shape'] for q in o if q['net']==net and q['des']=='track' and 1 in q['layers'] and q.get('id') in quiet]);assert not tapcopper.is_empty
   possible=[]
   for ix in range(-20,21):
    for iy in range(-20,21):
     xy=[round(a[0]+ix*.15,5),round(a[1]+iy*.15,5)];pt=Point(xy)
     if via_forbid.intersects(pt):continue
     if any(math.dist(xy,z['xy'])<.61 for z in routes):continue
     tap=nearest_points(pt,tapcopper)[1];z=[tap.x,tap.y]
     if math.dist(xy,z)>2.5:continue
     if blocks[2].intersects(LineString([a,xy])) or blocks[1].intersects(LineString([xy,z])):continue
     possible.append({'net':net,'xy':xy,'top_points':[xy,z],'back_points':[a,xy],'length_mm':math.dist(a,xy)+math.dist(xy,z)})
   if not possible:break
   r=min(possible,key=lambda q:q['length_mm']);routes.append(r);added+=[{'net':net,'layers':[1,2,15,16,17,18],'des':'via','id':'proposed','shape':Point(r['xy']).buffer(.25)},{'net':net,'layers':[1],'des':'track','id':'proposed','shape':LineString(r['top_points']).buffer(.09)},{'net':net,'layers':[2],'des':'track','id':'proposed','shape':LineString(r['back_points']).buffer(.09)}]
  if len(routes)==2:solutions.append(dict(candidate,routes=routes,remove_lines=remove,score=candidate['pin_distance_mm']+sum(r['length_mm'] for r in routes)))
 if solutions:
  r=min(solutions,key=lambda q:q['score']);plans.append(r);print(des,'qualified new taps; distance',round(r['pin_distance_mm'],2),'lengths',[round(q['length_mm'],2) for q in r['routes']],flush=True)
 else:failures.append(des);print(des,'no new tap plan',flush=True)
(p/'filter_caps_ground_relief_trial.json').write_text(json.dumps({'plans':plans,'failed_caps':failures,'status':'OFFLINE_NOT_APPLIED'},indent=2),encoding='utf-8')
