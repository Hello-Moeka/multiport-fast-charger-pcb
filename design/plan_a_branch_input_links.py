import json,math
from pathlib import Path
from shapely.geometry import LineString
from copper_geometry import load
p=Path('design');o,state=load('copper_after_bulk_input_links.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');plans=[];fail=[]
for b,fd in [(500,'F1201'),(600,'F1301')]:
 net=f'A{b//100-4}_VIN';a=next(x for x in o if x['des']==fd and x['net']==net)['center'];z=next(x for x in o if x['des']==f'C{b+1}' and x.get('number')=='1')['center'];length=math.dist(a,z);mid=[a[k]+(z[k]-a[k])*4.5/length for k in [0,1]];segments=[{'a':a,'b':mid,'layer':1,'width_mm':1.2},{'a':mid,'b':z,'layer':1,'width_mm':2.0}]
 hits=[]
 for seg in segments:
  shape=LineString([seg['a'],seg['b']]).buffer(seg['width_mm']/2)
  for x in o:
   if x['net']==net or 1 not in x['layers'] or x['des']=='fill' and x['net']=='GND':continue
   gap=shape.distance(x['shape']);limit=.254 if x['des']=='fill' else .18
   if gap<limit-1e-6:hits.append({'des':x['des'],'pad_id':x.get('number',x.get('id')),'net':x['net'],'gap_mm':gap})
 r={'net':net,'source':fd+'.2','target':f'C{b+1}.1','segments':segments,'length_mm':length}
 if hits:fail.append(dict(r,hits=hits))
 else:plans.append(r)
(p/'a_branch_input_links_proposal.json').write_text(json.dumps({'plans':plans,'failures':fail},indent=2),encoding='utf-8');print(json.dumps({'plans':plans,'failures':fail},indent=2))
