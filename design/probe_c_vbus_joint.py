import json
from pathlib import Path
from shapely import affinity
from shapely.geometry import Point,LineString
from copper_geometry import load
o,s=load('copper_a_vbus_controller.json','pcb_a_vbus_controller.json','pads_a_vbus_controller.json');rows=[]
for b in [100,200,300,400]:
 net=f'C{b//100}_VBUS_SENSE';pin=next(x for x in o if x['des']==f'U{b+1}' and x.get('number')=='24');xy=[pin['center'][0]+.02996,pin['center'][1]-.5803];v=Point(xy).buffer(.25);g=LineString([pin['center'],xy]).buffer(.08);bad=[];sw=[];caps=[x for x in o if x['des']==f'C{b+5}'];shifted=[dict(x,shape=affinity.translate(x['shape'],xoff=.35)) for x in caps];base=[x for x in o if x not in caps]+shifted
 for x in shifted:
  for q in base:
   if x['net']!=q['net'] and set(x['layers'])&set(q['layers']) and x['shape'].distance(q['shape'])<(.254 if q['des']=='fill' else .1524):bad.append(['capmove',q['des'],q.get('id',q.get('number'))])
 for q in base:
  if q['net']==net:continue
  if v.distance(q['shape'])<(.254 if q['des']=='fill' else .18) or (1 in q['layers'] and g.distance(q['shape'])<(.254 if q['des']=='fill' else .18)):
   item=[q['des'],q.get('id',q.get('number')),q['net'],v.distance(q['shape']),g.distance(q['shape'])]
   (sw if q['des']=='fill' and q['net']==net.replace('VBUS_SENSE','SW') else bad).append(item)
 row={'net':net,'xy':xy,'pin':pin['center'],'cap':f'C{b+5}','bad':bad,'trim_sw':sw};rows.append(row);print(json.dumps(row))
Path('design/c_vbus_joint_probe.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
