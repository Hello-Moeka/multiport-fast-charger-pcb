import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy
from shapely.geometry import Point,LineString
from shapely.ops import nearest_points
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_pre_c_filter_joint.json','pcb_a_front_filter.json','pads_a_front_filter.json');quiet=set(read('six_kelvin_pair_route_ids.json'));filterids={q['id'] for q in read('a_front_filter_apply.json')['result']['filters']};src=(p/'plan_filter_cap_quiet_links.py').read_text(encoding='utf-8');function=src[src.index('def path('):src.index('for item in candidates:')].replace("if 2 in q['layers']","if 1 in q['layers']").replace("'layer':2","'layer':1");exec(function);rows=[];fails=[]
for des,num,net in [('C109','1','C1_VOUT'),('C209','1','C2_VOUT'),('U501','6','A1_VOUT'),('U601','6','A2_VOUT')]:
 source=next(q for q in o if q['des']==des and q.get('number')==num);taps=union_all([LineString([(z['x1']*.0254,z['y1']*.0254),(z['x2']*.0254,z['y2']*.0254)]) for z in state['lines'] if z['net']==net and z['layer']==1 and z['id'] in quiet]);target=nearest_points(Point(source['center']),taps)[1];r=path(source['center'],[target.x,target.y],net,o)
 if r is None:fails.append(des+'.'+num);print(des,'no top route',flush=True);continue
 r['source_pad']=des+'.'+num;r['polygon_mm']=list(LineString(r['points']).buffer(.09,quad_segs=16).exterior.coords);rows.append(r);o.append({'net':net,'layers':[1],'des':'fill','id':'proposed_signal','shape':LineString(r['points']).buffer(.09254)});print(des,'qualified',round(r['length_mm'],2),'mm',flush=True)
(p/'remaining_vout_local_links_proposal.json').write_text(json.dumps({'rows':rows,'failures':fails,'status':'OFFLINE_NOT_APPLIED'},indent=2),encoding='utf-8')
