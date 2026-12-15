import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy
from shapely.geometry import Point,LineString
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_pre_c_filter_joint.json','pcb_a_front_filter.json','pads_a_front_filter.json');src=(p/'plan_filter_cap_quiet_links.py').read_text(encoding='utf-8');function=src[src.index('def path('):src.index('for item in candidates:')].replace('def path(a,z,net,objects):','def path(a,z,net,objects,w=.18):').replace(' w=.18;foreign=',' foreign=');exec(function);rows=[];fails=[]
for net in ['C1_COMP_RC','C2_COMP_RC','C3_COMP_RC','C4_COMP_RC','A1_COMP_RC','A2_COMP_RC','MAIN_BLEED_MID']:
 pads=[q for q in o if q['net']==net and q.get('number')];assert len(pads)==2 and all(q['layers']==[2] for q in pads);r=path(pads[0]['center'],pads[1]['center'],net,o,.25 if net=='MAIN_BLEED_MID' else .18)
 if r is None:fails.append(net);continue
 r['pads']=[q['des']+'.'+q['number'] for q in pads];shape=LineString(r['points']).buffer(r['width_mm']/2,quad_segs=16);r['polygon_mm']=list(shape.exterior.coords);rows.append(r);o.append({'net':net,'layers':[2],'des':'fill','id':'proposed','shape':shape.buffer(.00254)})
(p/'passive_rc_links_proposal.json').write_text(json.dumps({'rows':rows,'failures':fails,'status':'OFFLINE_NOT_APPLIED'},indent=2),encoding='utf-8');print('Qualified',[(r['net'],round(r['length_mm'],2)) for r in rows],'failures',fails)
