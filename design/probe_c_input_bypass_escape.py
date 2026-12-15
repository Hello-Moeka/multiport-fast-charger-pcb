import json,math
from pathlib import Path
from shapely.geometry import Point,LineString
from shapely import union_all
from copper_geometry import load
p=Path('design');o,s=load('copper_c_vin_before.json','pcb_a_controller_vin.json','pads_a_controller_vin.json');rows=[]
for b in [100,200,300,400]:
 net=f'C{b//100}_VIN';q=next(x for x in o if x['des']==f'C{b+5}' and x.get('number')=='1');src=q['center'];foreign=[x for x in o if x['net']!=net and x['shape'].distance(Point(src))<4];vb=union_all([x['shape'].buffer(.25+(.254 if x['des']=='fill' else .1524)+.006) for x in foreign]);lb=union_all([x['shape'].buffer(.125+(.254 if x['des']=='fill' else .1524)+.006) for x in foreign if 2 in x['layers']]);good=[]
 for ix,iy in [(x,y) for x in range(-40,41) for y in range(-40,41) if x*x+y*y>=100]:
  xy=[src[0]+ix*.05,src[1]+iy*.05]
  if vb.covers(Point(xy)) or Point(xy).buffer(.25).distance(q['shape'])<.10 or LineString([src,xy]).intersects(lb):continue
  good.append({'xy':xy,'length':math.dist(src,xy)})
 good.sort(key=lambda x:x['length']);rows.append({'net':net,'cap':f'C{b+5}','pad':src,'candidates':good[:30]});print(net,'qualified',len(good),'best',good[:3],flush=True)
(p/'c_input_bypass_escape_candidates.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
