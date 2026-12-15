import json,math
from pathlib import Path
import numpy as np
from shapely.geometry import box,LineString
from shapely import affinity
from copper_geometry import load
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
parts=read('pcb_after_c34_cap_escape.json')['result']['components'];positions=read('pads_after_c34_cap_escape.json')['result'];env=read('electrical_geometry_audit.json')['footprint_envelopes'];obs,state=load('copper_after_short_local_connections.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');bodies={}
for c in parts:
 g=box(*env[c['footprint']['uuid']]['bounds_mm'])
 if c['layer']==2:g=affinity.scale(g,1,-1,origin=(0,0))
 bodies[c['des']]=affinity.translate(affinity.rotate(g,c['rotation'],origin=(0,0)),c['x']*.0254,c['y']*.0254)
plans=[]
for i in [1,2]:
 des=f'C{i}09';c=next(c for c in parts if c['des']==des);old=[c['x']*.0254,c['y']*.0254];net=f'C{i}_VOUT';ic=next(q for q in positions if q['des']==f'U{i}01');pin=next(q for q in ic['pads'] if str(q['number'])=='28');target=[pin['x']*.0254,pin['y']*.0254];pads=[o for o in obs if o['des']==des];best=None
 for x in np.arange(target[0]-.5,target[0]+4,.1):
  for y in np.arange(target[1]-4,target[1]+1,.1):
   dx,dy=x-old[0],y-old[1];body=affinity.translate(bodies[des],dx,dy)
   if any(body.distance(bodies[q['des']])<.25-1e-6 for q in parts if q['des']!=des and q['layer']==1):continue
   shifted=[dict(q,shape=affinity.translate(q['shape'],dx,dy),center=[q['center'][0]+dx,q['center'][1]+dy]) for q in pads]
   failed=False
   for q in shifted:
    if any(q['shape'].distance(o['shape'])<(.254 if o['des']=='fill' else .18)-1e-6 for o in obs if o['des']!=des and o['net']!=q['net'] and 1 in o['layers']):failed=True;break
   if failed:continue
   pos=next(q for q in shifted if q['net']==net);line=LineString([pos['center'],target]).buffer(.09)
   if any(line.distance(o['shape'])<(.254 if o['des']=='fill' else .18)-1e-6 for o in obs if o['des']!=des and o['net']!=net and 1 in o['layers']):continue
   length=math.dist(pos['center'],target)
   if best is None or length<best['length_mm']:best={'des':des,'id':c['id'],'net':net,'old_x':c['x'],'old_y':c['y'],'x_mm':float(x),'y_mm':float(y),'rotation':c['rotation'],'length_mm':length,'segment':{'layer':1,'a':pos['center'],'b':target}}
 plans.append(best)
(p/'c12_bypass_closer_proposal.json').write_text(json.dumps({'status':'offline_not_applied','plans':plans},indent=2),encoding='utf-8');print(plans)
