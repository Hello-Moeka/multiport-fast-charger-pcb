import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy
from shapely.geometry import LineString,Point
from copper_geometry import load
p=Path('design');obs,state=load('copper_four_c_vout_transition.json','pcb_four_c_vout_transition.json','pads_four_c_vout_transition.json');quiet=set(json.loads((p/'six_kelvin_pair_route_ids.json').read_text()));rows=[];failures=[]
for b in [100,200,300,400]:
 net=f'C{b//100}_VOUT';source=next(q for q in obs if q['des']==f'C{b+14}' and q.get('number')=='1');target=next(q for q in obs if q['des']==f'R{b+1}' and q.get('number')=='1');a=source['center'];z=target['center'];w=.25
 foreign=[q for q in obs if 2 in q['layers'] and q['net']!=net];quiet_objects=[q for q in obs if 2 in q['layers'] and q['net']==net and q.get('id') in quiet]
 normal=union_all([q['shape'] for q in foreign if q['des']!='fill']);copper=union_all([q['shape'] for q in foreign if q['des']=='fill']);sensor=union_all([q['shape'].difference(target['shape'].buffer(.014)) for q in quiet_objects]);blocks=union_all([normal.buffer(.185+w/2),copper.buffer(.264+w/2),sensor.buffer(.185+w/2)]);step=.1
 xmin=math.floor((min(a[0],z[0])-5)/step)*step;ymin=math.floor((min(a[1],z[1])-3)/step)*step;nx=math.ceil((max(a[0],z[0])+5-xmin)/step)+1;ny=math.ceil((max(a[1],z[1])+3-ymin)/step)+1;xx,yy=np.meshgrid(xmin+np.arange(nx)*step,ymin+np.arange(ny)*step);blocked=contains_xy(blocks,xx,yy)
 start=(round((a[1]-ymin)/step),round((a[0]-xmin)/step));end=(round((z[1]-ymin)/step),round((z[0]-xmin)/step));h=lambda k:math.hypot(k[0]-end[0],k[1]-end[1])*step
 if blocked[start] or blocked[end]:failures.append([net,'endpoint blocked']);continue
 costs={start:0};parents={};heap=[(h(start),0,start)];found=False
 while heap:
  _,cost,k=heapq.heappop(heap)
  if cost>costs[k]+1e-9:continue
  if k==end:found=True;break
  for dy in [-1,0,1]:
   for dx in [-1,0,1]:
    if not dx and not dy:continue
    j,i=k[0]+dy,k[1]+dx
    if not(0<=j<ny and 0<=i<nx) or blocked[j,i] or (dx and dy and (blocked[k[0],i] or blocked[j,k[1]])):continue
    q=(j,i);nc=cost+math.hypot(dx,dy)*step
    if nc<costs.get(q,math.inf)-1e-9:costs[q]=nc;parents[q]=k;heapq.heappush(heap,(nc+h(q),nc,q))
 if not found:failures.append([net,'no back path']);continue
 nodes=[end]
 while nodes[-1]!=start:nodes.append(parents[nodes[-1]])
 nodes.reverse();points=[a]+[[xmin+i*step,ymin+j*step] for j,i in nodes]+[z];points=[q for i,q in enumerate(points) if not i or math.dist(q,points[i-1])>1e-6];smooth=[a];i=0
 while i<len(points)-1:
  j=len(points)-1
  while j>i+1 and LineString([points[i],points[j]]).intersects(blocks):j-=1
  smooth.append(points[j]);i=j
 shape=LineString(smooth).buffer(w/2,quad_segs=16);bad=[q['des'] for q in foreign if shape.distance(q['shape'])<(.259 if q['des']=='fill' else .18)]
 if shape.distance(sensor)<.18:bad.append('quiet sensor')
 if bad:failures.append([net,'clearance',bad]);continue
 rows.append({'net':net,'layer':2,'points':smooth,'width_mm':w,'polygon_mm':list(shape.exterior.coords),'length_mm':LineString(smooth).length});obs.append({'net':net,'des':'fill','id':'proposed','layers':[2],'shape':shape.buffer(.00254)})
(p/'c_vout_bypass_proposal.json').write_text(json.dumps({'rows':rows,'failures':failures},indent=2),encoding='utf-8');print('Qualified',[(q['net'],round(q['length_mm'],2)) for q in rows],'failures',failures)
