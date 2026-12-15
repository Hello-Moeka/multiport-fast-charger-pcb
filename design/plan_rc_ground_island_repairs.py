import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy
from shapely.geometry import Point,LineString
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_passive_rc_links.json','pcb_passive_rc_links.json','pads_passive_rc_links.json');d=read('drc_passive_rc_rechecked.json')['result']['errors'];badids={ident for group in d for net in group['list'] if net['name']=='GND' for e in net['list'] for ident in e['objs']};src=(p/'plan_filter_cap_quiet_links.py').read_text(encoding='utf-8');fn=src[src.index('def path('):src.index('for item in candidates:')].replace('def path(a,z,net,objects):','def path(a,z,net,objects,w=.25):').replace(' w=.18;foreign=',' foreign=');exec(fn);rows=[];failures=[]
tasks=[next(q for q in o if q['des']==f'C{b+20}' and q.get('number')=='2') for b in [100,200,300,400]]
tasks+=[q for q in o if q['des']=='via' and q.get('id') in badids]
tasks.append(next(q for q in o if q['des']=='C407' and q.get('number')=='2'))
for source in tasks:
 a=source.get('center') or [source['shape'].centroid.x,source['shape'].centroid.y];targets=[q for q in o if q['net']=='GND' and q['des']=='via' and q.get('id') not in badids and math.dist(a,[q['shape'].centroid.x,q['shape'].centroid.y])<9];targets.sort(key=lambda q:Point(a).distance(q['shape']));r=None
 for target in targets[:20]:
  z=[target['shape'].centroid.x,target['shape'].centroid.y];r=path(a,z,'GND',o)
  if r is not None:r['target_via']=target['id'];break
 label=source['des']+'.'+source.get('number',source.get('id',''))
 if r is None:failures.append(label);print(label,'no back return',flush=True);continue
 r['source']=label;r['polygon_mm']=list(LineString(r['points']).buffer(.125,quad_segs=16).exterior.coords);rows.append(r);o.append({'net':'GND','layers':[2],'des':'fill','id':'proposed','shape':LineString(r['points']).buffer(.12754)});print(label,'qualified',round(r['length_mm'],2),'mm',flush=True)
(p/'rc_ground_island_repair_proposal.json').write_text(json.dumps({'rows':rows,'failures':failures,'status':'OFFLINE_NOT_APPLIED'},indent=2),encoding='utf-8')
