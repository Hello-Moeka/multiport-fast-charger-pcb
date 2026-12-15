import json
from pathlib import Path
from shapely.geometry import Point,LineString
from shapely import union_all
from shapely.ops import nearest_points
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_pre_c_filter_joint.json','pcb_a_front_filter.json','pads_a_front_filter.json');quiet=set(read('six_kelvin_pair_route_ids.json'))
for des,num,net in [('C109','1','C1_VOUT'),('C209','1','C2_VOUT'),('U501','6','A1_VOUT')]:
 source=next(q for q in o if q['des']==des and q.get('number')==num);taps=union_all([LineString([(z['x1']*.0254,z['y1']*.0254),(z['x2']*.0254,z['y2']*.0254)]) for z in state['lines'] if z['net']==net and z['layer']==1 and z['id'] in quiet]);target=nearest_points(Point(source['center']),taps)[1];print(des,source['center'],'target',[target.x,target.y]);
 for label,point in [('source',Point(source['center'])),('target',target)]:print(label,[(q['net'],q['des'],q.get('id',q.get('number')),point.distance(q['shape'])) for q in o if q['net']!=net and 1 in q['layers'] and point.distance(q['shape'])<(.354 if q['des']=='fill' else .275)])
