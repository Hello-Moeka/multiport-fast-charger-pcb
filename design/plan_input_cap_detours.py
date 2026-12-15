import json,math,heapq
import numpy as np
from pathlib import Path
from shapely import union_all,contains_xy
from shapely.geometry import Point,LineString
from copper_geometry import load
p=Path('design');o,state=load('copper_reconnected_vin_work.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json')
plans=[];failed=[];step=.05;width=.8;clear=.18
for b in [100,200,300,400,500,600]:
 port=('C'+str(b//100)) if b<500 else ('A'+str(b//100-4));net=port+'_VIN'
 q=next(x for x in o if x['des']==f'C{b+4}' and x.get('number')=='1')
 t=next(x for x in o if x['des']==f'C{b+3}' and x.get('number')=='1')
 a=q['center'];end=t['center'];xmin=math.floor((min(a[0],end[0])-4)/step)*step;ymin=math.floor((min(a[1],end[1])-4)/step)*step
 nx=math.ceil((max(a[0],end[0])+4-xmin)/step)+1;ny=math.ceil((max(a[1],end[1])+4-ymin)/step)+1
 xx,yy=np.meshgrid(xmin+np.arange(nx)*step,ymin+np.arange(ny)*step)
 foreign=[x for x in o if x['net']!=net and 1 in x['layers'] and not(x['des']=='fill' and x['net']=='GND')]
 envelope=union_all([x['shape'].buffer((.254 if x['des']=='fill' else clear)+width/2+.001) for x in foreign])
 blocked=contains_xy(envelope,xx,yy);start=(round((a[1]-ymin)/step),round((a[0]-xmin)/step));target=(round((end[1]-ymin)/step),round((end[0]-xmin)/step))
 if blocked[start] or blocked[target]:failed.append([port,'endpoint blocked']);continue
 h=lambda k:math.hypot(k[0]-target[0],k[1]-target[1])*step
 queue=[(h(start),0,start)];dist={start:0};prev={};found=False
 while queue:
  _,cost,k=heapq.heappop(queue)
  if cost>dist[k]+1e-9:continue
  if k==target:found=True;break
  for dy in [-1,0,1]:
   for dx in [-1,0,1]:
    if not dy and not dx:continue
    j,i=k[0]+dy,k[1]+dx
    if not(0<=j<ny and 0<=i<nx) or blocked[j,i]:continue
    if dy and dx and (blocked[k[0],i] or blocked[j,k[1]]):continue
    n=(j,i);nc=cost+math.hypot(dx,dy)*step
    if nc<dist.get(n,math.inf)-1e-9:dist[n]=nc;prev[n]=k;heapq.heappush(queue,(nc+h(n),nc,n))
 if not found:failed.append([port,'no clear detour']);continue
 nodes=[target]
 while nodes[-1]!=start:nodes.append(prev[nodes[-1]])
 nodes.reverse();pts=[a]+[[xmin+i*step,ymin+j*step] for j,i in nodes]+[end]
 sm=[pts[0]];i=0
 while i<len(pts)-1:
  j=len(pts)-1
  while j>i+1:
   if not LineString([pts[i],pts[j]]).intersects(envelope):break
   j-=1
  sm.append(pts[j]);i=j
 segments=[{'a':a,'b':b,'layer':1} for a,b in zip(sm,sm[1:]) if math.dist(a,b)>.0001]
 bad=[]
 for s in segments:
  if LineString([s['a'],s['b']]).intersects(envelope):bad.append('clearance envelope')
 if bad:failed.append([port,'final validation failed',bad]);continue
 r={'net':net,'source':q['des'],'target':t['des'],'width_mm':width,'segments':segments,'length_mm':sum(math.dist(s['a'],s['b']) for s in segments)};plans.append(r)
(p/'input_cap_detours_proposal.json').write_text(json.dumps({'plans':plans,'failed':failed},indent=2),encoding='utf-8')
print([(x['net'],round(x['length_mm'],2),len(x['segments'])) for x in plans]);print('failed',failed)
