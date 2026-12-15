import json,math,heapq,itertools
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy
from shapely.geometry import Point,LineString
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,s=load('copper_c4_vin_before.json','pcb_c3_controller_vin.json','pads_c3_controller_vin.json');r=read('c_joint_fanout_proposal.json')[3];base=[q for q in o if q.get('id') not in r['remove'] and q['des']!='C412'];base=[q for q in base if q['des']!='fill' or q['net']!='C4_SW'];sources={n:next(q for q in o if q['des']=='U401' and q.get('number')==str(num))['center'] for n,num in [('HG',21),('GATE',23),('VIN',22)]};step=.025;xmin=38.30042;ymin=58.74936;nx=281;ny=341;xx,yy=np.meshgrid(xmin+np.arange(nx)*step,ymin+np.arange(ny)*step)
def paths(n,other):
 net='C4_'+n;src=sources[n];foreign=[q for q in base+other if q['net']!=net and q['shape'].distance(Point(src))<8];vb=union_all([q['shape'].buffer(.25+(.254 if q['des']=='fill' else .1524)+.01) for q in foreign]);lb=union_all([q['shape'].buffer(.08+.00254+(.254 if q['des']=='fill' else .1524)+.008) for q in foreign if 1 in q['layers']]);blocked=contains_xy(lb,xx,yy);goal=~contains_xy(vb,xx,yy);goal&=(xx<42.80042)&(xx>39.80042)&(yy>60.24936)&(yy<65.24936)
 source=(round((src[1]-ymin)/step),round((src[0]-xmin)/step));assert not blocked[source],n
 heap=[(0,source)];costs={source:0};parents={};solutions=[];seen=[]
 while heap:
  cost,k=heapq.heappop(heap)
  if cost>costs[k]+1e-9:continue
  if goal[k] and all(math.dist(k,z)>16 for z in seen):
   nodes=[k]
   while nodes[-1]!=source:nodes.append(parents[nodes[-1]])
   nodes.reverse();pts=[src]+[[xmin+i*step,ymin+j*step] for j,i in nodes];pts=[q for i,q in enumerate(pts) if not i or math.dist(q,pts[i-1])>.00001];reduced=[pts[0]];i=0
   while i<len(pts)-1:
    j=len(pts)-1
    while j>i+1 and LineString([pts[i],pts[j]]).intersects(lb):j-=1
    reduced.append(pts[j]);i=j
   solutions.append({'net':net,'via':pts[-1],'path':reduced,'length':LineString(reduced).length});seen.append(k)
   if len(solutions)>=10:break
  for dy,dx in [(dy,dx) for dy in [-1,0,1] for dx in [-1,0,1] if dx or dy]:
   j,i=k[0]+dy,k[1]+dx
   if not(0<=j<ny and 0<=i<nx) or blocked[j,i] or (dx and dy and (blocked[k[0],i] or blocked[j,k[1]])):continue
   nxt=(j,i);c=cost+math.hypot(dx,dy)*step
   if c<costs.get(nxt,math.inf)-1e-9:costs[nxt]=c;parents[nxt]=k;heapq.heappush(heap,(c,nxt))
 return solutions
def shapes(r):return [{'des':'newvia','net':r['net'],'layers':[1,2,15,16,17,18],'shape':Point(r['via']).buffer(.25)},{'des':'newfill','net':r['net'],'layers':[1],'shape':LineString(r['path']).buffer(.08).buffer(.00254)}]
answer=None
for order in itertools.permutations(sources):
 first=paths(order[0],[]);print('Order',order,'first',len(first),flush=True)
 for a in first[:5]:
  aa=shapes(a);second=paths(order[1],aa)
  for b in second[:5]:
   third=paths(order[2],aa+shapes(b))
   if third:answer=[a,b,third[0]];break
  if answer:break
 if answer:break
print('Qualified joint fanout',json.dumps(answer),flush=True);(p/'c4_joint_astar_sources.json').write_text(json.dumps({'status':'offline_not_applied','remove':r['remove'],'plan':answer},indent=2),encoding='utf-8')
