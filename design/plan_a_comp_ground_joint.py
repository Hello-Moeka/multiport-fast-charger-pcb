import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy
from shapely.geometry import Point,LineString
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));obs,state=load('copper_passive_rc_links.json','pcb_passive_rc_links.json','pads_passive_rc_links.json');src=(p/'plan_filter_cap_quiet_links.py').read_text(encoding='utf-8');function=src[src.index('def path('):src.index('for item in candidates:')].replace('def path(a,z,net,objects):','def path(a,z,net,objects,w=.18):').replace(' w=.18;foreign=',' foreign=');exec(function);plans=[];failures=[]
for b in [500,600]:
 net=f'A{b//100-4}_COMP_RC';pads=[q for q in obs if q['net']==net and q.get('number')];gp=next(q for q in obs if q['des']==f'C{b+16}' and q.get('number')=='2');remove=[q['id'] for q in obs if q['des']=='track' and q['net']=='GND' and 2 in q['layers'] and q['shape'].intersects(gp['shape'])];assert len(remove)==1;objects=[q for q in obs if q.get('id') not in remove];rc=path(pads[0]['center'],pads[1]['center'],net,objects)
 if rc is None:failures.append([b,'RC blocked after ground branch removal']);continue
 shape=LineString(rc['points']).buffer(.09,quad_segs=16);rc['polygon_mm']=list(shape.exterior.coords);objects.append({'net':net,'layers':[2],'des':'fill','id':'proposed','shape':shape.buffer(.00254)});targets=[q for q in objects if q['net']=='GND' and q['des']=='via' and Point(gp['center']).distance(q['shape'])<4];targets.sort(key=lambda q:Point(gp['center']).distance(q['shape']));ground=None
 for target in targets:
  xy=[target['shape'].centroid.x,target['shape'].centroid.y];ground=path(gp['center'],xy,'GND',objects,.25)
  if ground is not None:ground['target_via']=target['id'];break
 if ground is None:failures.append([b,'Ground return blocked']);continue
 ground['polygon_mm']=list(LineString(ground['points']).buffer(.125,quad_segs=16).exterior.coords);plans.append({'port':b//100-4,'remove_ground_lines':remove,'RC':rc,'ground':ground,'ground_pad':f'C{b+16}.2','RC_pads':[q['des']+'.'+q['number'] for q in pads]});print(net,'RC',round(rc['length_mm'],2),'ground',round(ground['length_mm'],2),'existing via',ground['target_via'],flush=True)
(p/'a_comp_ground_joint_proposal.json').write_text(json.dumps({'plans':plans,'failures':failures,'status':'OFFLINE_NOT_APPLIED'},indent=2),encoding='utf-8');print('failures',failures)
