import json,math
from pathlib import Path
from shapely import affinity
from shapely.geometry import Point,LineString
from copper_geometry import load
p=Path('design');o,s=load('copper_c_vin_before.json','pcb_a_controller_vin.json','pads_a_controller_vin.json');rows=[]
for b in [100,200,300,400]:
 port=f'C{b//100}';pin=next(q for q in o if q['des']==f'U{b+1}' and q.get('number')=='22');v=[pin['center'][0]-.80004,pin['center'][1]+.2996];cap=f'C{b+12}';cp=[q for q in o if q['des']==cap];base=[q for q in o if q['des']!=cap]+[dict(q,shape=affinity.translate(q['shape'],xoff=-.35)) for q in cp];bad=[]
 for g,layers,kind in [(Point(v).buffer(.25),[1,2,15,16,17,18],'via'),(LineString([pin['center'],[pin['center'][0]-.6,pin['center'][1]],v]).buffer(.08),[1],'stub')]:
  for q in base:
   if q['net']==port+'_VIN' or not set(q['layers'])&set(layers):continue
   margin=.254 if q['des']=='fill' else .1524
   if g.distance(q['shape'])<margin:bad.append([kind,q['des'],q.get('id',q.get('number')),q['net'],g.distance(q['shape'])])
 for q in base:
  if q['des']!=cap:continue
  for t in base:
   if t['net']!=q['net'] and set(q['layers'])&set(t['layers']) and q['shape'].distance(t['shape'])<(.254 if t['des']=='fill' else .1524):bad.append(['capmove',t['des'],t.get('id',t.get('number')),t['net'],q['shape'].distance(t['shape'])])
 row={'port':port,'via':v,'pin':pin['center'],'cap':cap,'shift':[-.35,0],'conflicts':bad};rows.append(row);print(json.dumps(row))
(p/'c_vin_bootstrap_probe.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
