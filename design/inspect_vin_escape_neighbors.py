from copper_geometry import load
from shapely.geometry import Point
import json
o,s=load('copper_reconnected_vin_work.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json')
for des,num in [('U101','22'),('U501','19')]:
 q=next(x for x in o if x['des']==des and x.get('number')==num)
 print(des,num,q['center'])
 for x in o:
  if x['shape'].distance(Point(q['center']))<1.3:
   print(x['des'],x.get('number',x.get('id')),x['net'],x['layers'],[round(a,3) for a in x['shape'].bounds])
print('C1 HG and GATE lines and vias:')
for k in ['lines','vias']:
 for x in s[k]:
  if x['net'] in ['C1_HG','C1_GATE']:print(k,x)
