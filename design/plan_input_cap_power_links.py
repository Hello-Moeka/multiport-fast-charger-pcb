import json,math
from pathlib import Path
from shapely.geometry import LineString,Point
from shapely.ops import nearest_points
from copper_geometry import load
p=Path('design')
o,state=load('copper_reconnected_vin_work.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json')
plans=[];report=[]
for b in [100,200,300,400,500,600]:
 port=('C'+str(b//100)) if b<500 else ('A'+str(b//100-4))
 net=port+'_VIN'
 for des in [f'C{b+3}',f'C{b+4}']:
  source=next(x for x in o if x['des']==des and x.get('number')=='1')
  assert source['net']==net and source['layers']==[1]
  own=[x for x in o if x['net']==net and 1 in x['layers'] and x['des']!=des and (x['des']=='fill' or x['des'].startswith(('Q','F')))]
  foreign=[x for x in o if x['net']!=net and 1 in x['layers'] and not (x['des']=='fill' and x['net']=='GND')]
  if any(source['shape'].intersects(x['shape']) for x in own):
   report.append({'des':des,'status':'already touches power copper'});continue
  candidates=[]
  for target in own:
   if source['shape'].distance(target['shape'])>6:continue
   a=source['center'];bp=nearest_points(Point(a),target['shape'])[1];end=[bp.x,bp.y]
   for w in [1.2,1.0,.8]:
    shape=LineString([a,end]).buffer(w/2)
    hits=[x for x in foreign if shape.distance(x['shape'])<(.254 if x['des']=='fill' else .18)-1e-6]
    if not hits:
     candidates.append({'net':net,'des':des,'layer':1,'a':a,'b':end,'width_mm':w,'length_mm':math.dist(a,end),'target':target.get('id',target['des'])});break
  if candidates:
   r=min(candidates,key=lambda r:r['length_mm']);plans.append(r)
   report.append({'des':des,'status':'planned','length_mm':r['length_mm'],'width_mm':r['width_mm']})
   o.append({'net':net,'layers':[1],'shape':LineString([r['a'],r['b']]).buffer(r['width_mm']/2),'des':'planned trace'})
  else:report.append({'des':des,'status':'no safe direct power connection'})
(p/'input_cap_power_links_proposal.json').write_text(json.dumps({'plans':plans,'report':report},indent=2),encoding='utf-8')
print(json.dumps(report,indent=2))
