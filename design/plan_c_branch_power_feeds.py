import json,math
from pathlib import Path
from shapely.geometry import LineString
from copper_geometry import load
p=Path('design');o,s=load('copper_branch_feed_start.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');plans=[]
for b,f in [(100,'F801'),(200,'F901'),(300,'F1001'),(400,'F1101')]:
 net=f'C{b//100}_VIN';source=next(x for x in o if x['des']==f and x['net']==net);target=next(x for x in o if x['des']==f'Q{b+1}' and x.get('number')=='8' and x['shape'].area>10)
 a=source['center'];z=target['center'];pts=[a,[a[0]-.43,a[1]+1.95],[z[0],a[1]+2.55],z];width=1.2;segments=[{'layer':1,'a':a,'b':b,'width_mm':1.2 if k<2 else 2.0} for k,(a,b) in enumerate(zip(pts,pts[1:]))];fail=[]
 foreign=[x for x in o if x['net']!=net and 1 in x['layers'] and not(x['des']=='fill' and x['net']=='GND')]
 for seg in segments:
  shape=LineString([seg['a'],seg['b']]).buffer(seg['width_mm']/2)
  for x in foreign:
   d=shape.distance(x['shape']);limit=.254 if x['des']=='fill' else .18
   if d<limit-1e-6:fail.append({'object':x['des'],'id':x.get('id',x.get('number')),'net':x['net'],'distance_mm':d})
 plans.append({'net':net,'source':f+'.2','target':f'Q{b+1}.8','width_mm':width,'segments':segments,'length_mm':sum(math.dist(q['a'],q['b']) for q in segments),'failures':fail})
(p/'c_branch_power_feeds_proposal.json').write_text(json.dumps({'plans':plans},indent=2),encoding='utf-8');print(json.dumps(plans,indent=2))
