import json,math
from pathlib import Path
from shapely.geometry import LineString
from copper_geometry import load
p=Path('design');o,state=load('copper_after_c_branch_feeds.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');plans=[];failures=[]
def pad(des,num,net):return next(x for x in o if x['des']==des and x.get('number')==num and x['net']==net)
def propose(net,source,target,pts,width=1.2):
 segs=[{'a':a,'b':b,'layer':1,'width_mm':width} for a,b in zip(pts,pts[1:])];bad=[]
 for s in segs:
  shape=LineString([s['a'],s['b']]).buffer(width/2)
  for x in o:
   if x['net']==net or 1 not in x['layers'] or x['des']=='fill' and x['net']=='GND':continue
   gap=shape.distance(x['shape']);limit=.254 if x['des']=='fill' else .18
   if gap<limit-1e-6:bad.append({'des':x['des'],'pad_id':x.get('number',x.get('id')),'net':x['net'],'gap_mm':gap})
 if bad:failures.append({'source':source,'target':target,'hits':bad});return
 r={'net':net,'source':source,'target':target,'segments':segs,'length_mm':sum(math.dist(q['a'],q['b']) for q in segs)};plans.append(r)
 for s in segs:o.append({'net':net,'layers':[1],'des':'planned trace','shape':LineString([s['a'],s['b']]).buffer(width/2)})
for b,fd in [(100,'F801'),(200,'F901'),(300,'F1001'),(400,'F1101')]:
 net=f'C{b//100}_VIN';a=pad(f'C{b+2}','1',net)['center'];z=next(x for x in o if x['des']==fd and x['net']==net)['center']
 propose(net,f'C{b+2}.1',fd+'.2',[a,z])
 a=pad(f'C{b+1}','1',net)['center'];z=pad(f'C{b+2}','1',net)['center'];propose(net,f'C{b+1}.1',f'C{b+2}.1',[a,[a[0]+4,a[1]+2.7],z])
for b in [500,600]:
 net=f'A{b//100-4}_VIN';a=pad(f'C{b+1}','1',net)['center'];z=next(x for x in o if x['des']==f'Q{b+1}' and x.get('number')=='8' and x['shape'].area>10)['center']
 z=[z[0]-.4,z[1]]
 propose(net,f'C{b+1}.1',f'Q{b+1}.8',[a,[a[0],a[1]+2.4],[z[0],a[1]+4.4],z])
(p/'bulk_input_links_proposal.json').write_text(json.dumps({'plans':plans,'failures':failures},indent=2),encoding='utf-8');print('Plans',[(r['source'],r['target'],round(r['length_mm'],2)) for r in plans]);print('Failures',json.dumps(failures,indent=2))
