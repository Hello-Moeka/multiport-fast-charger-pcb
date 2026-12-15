import json,math
from pathlib import Path
from shapely.geometry import Point,LineString
from copper_geometry import load
o,s=load('copper_a_vbus_controller.json','pcb_a_vbus_controller.json','pads_a_vbus_controller.json');p=Path('design');out=[]
for b in [500,600]:
 net=f'A{b//100-4}_VIN';pin=next(x for x in o if x['des']==f'U{b+1}' and x.get('number')=='19');c=pin['center'];rank=[]
 nearby=[q for q in o if q['shape'].distance(Point(c))<3]
 for ix in range(1,43):
  for iy in range(-24,25):
   xy=[c[0]-.05*ix,c[1]+.05*iy];line=LineString([c,xy]).buffer(.08);via=Point(xy).buffer(.25);bad=[];sw=[]
   for q in nearby:
    if q['net']==net:continue
    dist=via.distance(q['shape']);limit=.254 if q['des']=='fill' else .18
    hit=dist<limit or (1 in q['layers'] and line.distance(q['shape'])<limit)
    if hit:
     item=[q['des'],q.get('id',q.get('number')),q['net'],dist]
     (sw if q['des']=='fill' and q['net']==net.replace('VIN','SW') else bad).append(item)
   if not bad:rank.append({'xy':xy,'sw_conflicts':sw,'length':math.dist(c,xy)})
 rank.sort(key=lambda r:(len(r['sw_conflicts']),r['length']));out.append({'net':net,'pin':c,'candidates':rank[:12]});print(net,json.dumps(rank[:3]))
(p/'a_vin_fanout_candidates.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
