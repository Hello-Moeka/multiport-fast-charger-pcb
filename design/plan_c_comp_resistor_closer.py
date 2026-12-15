import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import affinity,union_all,contains_xy
from shapely.geometry import Point,LineString,box
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_passive_rc_links.json','pcb_passive_rc_links.json','pads_passive_rc_links.json');positions={q['des']:q for q in read('pads_passive_rc_links.json')['result']};comp={q['des']:q for q in read('pcb_passive_rc_links.json')['result']['components']};env=read('electrical_geometry_audit.json')['footprint_envelopes'];rcids={q['net']:q['id'] for q in read('passive_rc_links_apply.json')['result']['created']};src=(p/'plan_filter_cap_quiet_links.py').read_text(encoding='utf-8');fn=src[src.index('def path('):src.index('for item in candidates:')].replace('def path(a,z,net,objects):','def path(a,z,net,objects,w=.25):').replace(' w=.18;foreign=',' foreign=');exec(fn)
def body(c,x=None,y=None,rot=None):
 e=env[comp[c['des']]['footprint']['uuid']];g=box(*(e.get('body_bounds_mm') or e['bounds_mm']));g=affinity.scale(g,xfact=1,yfact=-1,origin=(0,0)) if c['layer']==2 else g;return affinity.translate(affinity.rotate(g,c['rotation'] if rot is None else rot,origin=(0,0)),c['x']*.0254 if x is None else x,c['y']*.0254 if y is None else y)
plans=[];failed=[]
for b in [100,200,300,400]:
 des=f'R{b+3}';old=positions[des];net=f'C{b//100}_COMP_RC';target=next(q for q in o if q['des']==f'C{b+15}' and q.get('number')=='2');a=target['center'];oldpads=[q for q in o if q['des']==des];remove=[q['id'] for q in o if q['des']=='track' and q['net']=='GND' and 2 in q['layers'] and any(q['shape'].intersects(z['shape']) for z in oldpads if z['net']=='GND')];base=[q for q in o if q['des']!=des and q.get('id') not in remove+[rcids[net]]];bodies=union_all([body(c) for c in positions.values() if c['layer']==2 and c['des']!=des]);sites=[]
 for x in [a[0]-z for z in [2.4,2.5,2.6,2.75,3.0,3.25]]:
  for y in [a[1]+z for z in [0,-.2,.2,-.4,.4]]:
   rot=180
   if body(old,x,y,rot).distance(bodies)<.15:continue
   pads=[]
   for q in oldpads:
    g=affinity.translate(affinity.rotate(affinity.translate(q['shape'],-old['x']*.0254,-old['y']*.0254),rot-old['rotation'],origin=(0,0)),x,y);pads.append(dict(q,shape=g,center=[g.centroid.x,g.centroid.y]))
   if any(q['net']!=t['net'] and 2 in q['layers'] and t['shape'].distance(q['shape'])<(.264 if q['des']=='fill' else .185) for t in pads for q in base):continue
   rp=next(q for q in pads if q['net']==net);gp=next(q for q in pads if q['net']=='GND');objects=base+pads;rc=path(rp['center'],a,net,objects,.18)
   if rc is None:continue
   rc['polygon_mm']=list(LineString(rc['points']).buffer(.09,quad_segs=16).exterior.coords);objects.append({'net':net,'layers':[2],'des':'fill','id':'proposed','shape':LineString(rc['points']).buffer(.09254)});ground=None;vias=[q for q in objects if q['net']=='GND' and q['des']=='via' and Point(gp['center']).distance(q['shape'])<5];vias.sort(key=lambda q:Point(gp['center']).distance(q['shape']))
   for v in vias[:10]:
    z=[v['shape'].centroid.x,v['shape'].centroid.y];ground=path(gp['center'],z,'GND',objects,.25)
    if ground is not None:ground['target_via']=v['id'];break
   if ground is None:continue
   ground['polygon_mm']=list(LineString(ground['points']).buffer(.125,quad_segs=16).exterior.coords);sites.append({'des':des,'id':comp[des]['id'],'x_mm':x,'y_mm':y,'rotation':rot,'RC':rc,'ground':ground,'remove_ground_lines':remove,'remove_RC_fill':rcids[net],'score':rc['length_mm']+ground['length_mm']})
 if sites:
  r=min(sites,key=lambda q:q['score']);plans.append(r);print(des,'qualified',r['x_mm'],r['y_mm'],'RC',round(r['RC']['length_mm'],2),'GND',round(r['ground']['length_mm'],2),flush=True)
 else:failed.append(des);print(des,'no closer resistor plan',flush=True)
(p/'c_comp_resistor_closer_proposal.json').write_text(json.dumps({'plans':plans,'failures':failed,'status':'OFFLINE_NOT_APPLIED'},indent=2),encoding='utf-8')
