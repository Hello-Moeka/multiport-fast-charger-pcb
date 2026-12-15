import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy
from shapely.geometry import Point,LineString,box
from copper_geometry import load
p=Path('design');o,state=load('copper_main_bus_root.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');net='BUS_32V_FUSED';step=.1;width=2.5;clear=.28;plans=[];failed=[]
source=[38,83.5]
for fd in ['F801','F901','F1001','F1101','F1201','F1301']:
 target=next(x for x in o if x['des']==fd and x.get('number')=='1');pad_xy=target['center'];z=[pad_xy[0],pad_xy[1]-3];via_xy=[[z[0]+i*.85,z[1]+j*.85] for i in [-1,0,1] for j in [-1,0,1]];hits=[]
 for xy in via_xy:
  shape=Point(xy).buffer(.3,quad_segs=64)
  for x in o:
   if x['net']==net or x['des']=='fill' and x['net']=='GND':continue
   if shape.distance(x['shape'])<clear-.000001:hits.append((x['des'],x.get('number',x.get('id')),x['net']))
 top_shape=union_all([box(z[0]-1.2,z[1]-1.2,z[0]+1.2,z[1]+1.2),LineString([z,pad_xy]).buffer(.6,quad_segs=16)])
 for x in o:
  if x['net']==net or 1 not in x['layers'] or x['des']=='fill' and x['net']=='GND':continue
  if top_shape.distance(x['shape'])<clear-.000001:hits.append((x['des'],x.get('number',x.get('id')),x['net']))
 for xy in via_xy:assert target['shape'].distance(Point(xy).buffer(.3))>.35,'No via-in-pad allowed for fuse hand soldering'
 if hits:failed.append({'fuse':fd,'via_array_or_top_strap_hits':hits});continue
 row={'source':source,'fuse':fd,'target':z,'fuse_pad_xy':pad_xy,'via_xy':via_xy,'top_polygon_mm':list(top_shape.exterior.coords),'routes':[],'width_mm':width}
 for layer in [16,17]:
  xmin=math.floor((min(source[0],z[0])-8)/step)*step;ymin=math.floor((min(source[1],z[1])-6)/step)*step
  xmax=min(94.0,max(source[0],z[0])+8);ymax=min(94,max(source[1],z[1])+6);xmin=max(2,xmin);ymin=max(2,ymin)
  nx=math.ceil((xmax-xmin)/step)+1;ny=math.ceil((ymax-ymin)/step)+1;xx,yy=np.meshgrid(xmin+np.arange(nx)*step,ymin+np.arange(ny)*step)
  foreign=[x for x in o if x['net']!=net and layer in x['layers'] and not(x['des']=='fill' and x['net']=='GND')]
  envelope=union_all([x['shape'].buffer(clear+width/2+.005) for x in foreign]);blocked=contains_xy(envelope,xx,yy)
  start=(round((source[1]-ymin)/step),round((source[0]-xmin)/step));end=(round((z[1]-ymin)/step),round((z[0]-xmin)/step))
  if blocked[start] or blocked[end]:failed.append({'fuse':fd,'layer':layer,'reason':'blocked source or target'});continue
  h=lambda k:math.hypot(k[0]-end[0],k[1]-end[1])*step;queue=[(h(start),0,start)];dist={start:0};prev={};found=False
  while queue:
   _,cost,k=heapq.heappop(queue)
   if cost>dist[k]+1e-9:continue
   if k==end:found=True;break
   for dy in [-1,0,1]:
    for dx in [-1,0,1]:
     if not dy and not dx:continue
     j,i=k[0]+dy,k[1]+dx
     if not(0<=j<ny and 0<=i<nx) or blocked[j,i]:continue
     if dy and dx and (blocked[k[0],i] or blocked[j,k[1]]):continue
     n=(j,i);nc=cost+math.hypot(dx,dy)*step
     if nc<dist.get(n,math.inf)-1e-9:dist[n]=nc;prev[n]=k;heapq.heappush(queue,(nc+h(n),nc,n))
  if not found:failed.append({'fuse':fd,'layer':layer,'reason':'no clear power route'});continue
  nodes=[end]
  while nodes[-1]!=start:nodes.append(prev[nodes[-1]])
  nodes.reverse();pts=[source]+[[xmin+i*step,ymin+j*step] for j,i in nodes]+[z];sm=[source];i=0
  while i<len(pts)-1:
   j=len(pts)-1
   while j>i+1 and LineString([pts[i],pts[j]]).intersects(envelope):j-=1
   sm.append(pts[j]);i=j
  segments=[{'a':a,'b':b} for a,b in zip(sm,sm[1:]) if math.dist(a,b)>.0001]
  route=union_all([LineString([s['a'],s['b']]).buffer(width/2,quad_segs=16) for s in segments]+[box(z[0]-1.5,z[1]-1.5,z[0]+1.5,z[1]+1.5)])
  bad=[(x['des'],x.get('number',x.get('id')),round(route.distance(x['shape']),3)) for x in foreign if route.distance(x['shape'])<clear-.000001]
  if bad:failed.append({'fuse':fd,'layer':layer,'reason':'polygon validation','hits':bad});continue
  assert route.geom_type=='Polygon' and not route.interiors
  row['routes'].append({'layer':layer,'polygon_mm':list(route.exterior.coords),'segments':segments,'length_mm':sum(math.dist(s['a'],s['b']) for s in segments)})
 if len(row['routes'])==2:plans.append(row)
 print(fd,[(r['layer'],round(r['length_mm'],1)) for r in row['routes']],flush=True)
(p/'six_branch_bus_feeds_proposal.json').write_text(json.dumps({'status':'offline_not_applied','net':net,'plans':plans,'failures':failed,'minimum_nominal_clearance_mm':clear,'note':'Shared bus path current/heat audit needed before applying; grid router is local explicit design and not native autorouter'},indent=2),encoding='utf-8');print('Qualified dual-layer branches',len(plans),'failures',failed)
