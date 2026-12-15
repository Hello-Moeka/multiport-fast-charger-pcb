from copper_geometry import load
from shapely.geometry import LineString
from shapely.ops import nearest_points
o,s=load('copper_reconnected_vin_work.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json')
for des in ['C104','C304','C504']:
 q=next(x for x in o if x['des']==des and x.get('number')=='1')
 print(des,q['center'],q['shape'].bounds)
 own=sorted([x for x in o if x['net']==q['net'] and 1 in x['layers'] and x['des']!=des],key=lambda x:q['shape'].distance(x['shape']))
 for t in own[:4]:
  a,b=nearest_points(q['shape'],t['shape']);r=LineString([q['center'],[b.x,b.y]]).buffer(.4)
  hits=sorted([x for x in o if x['net']!=q['net'] and 1 in x['layers'] and r.distance(x['shape'])<.254],key=lambda x:r.distance(x['shape']))
  print('target',t['des'],t.get('id',t.get('number')),round(q['shape'].distance(t['shape']),3),'hits',[(x['des'],x.get('number',x.get('id')),x['net'],round(r.distance(x['shape']),3)) for x in hits])
