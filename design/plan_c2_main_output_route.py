import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy
from shapely.geometry import Point,LineString
from copper_geometry import load
p=Path('design');obs,state=load('copper_c2_output_escape_final.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');tap=json.loads((p/'c_output_source_single_row_proposal.json').read_text(encoding='utf-8'))[1];assert not tap['failures'];net='C2_VBUS';start=[tap['via_xy'][3][0],tap['via_xy'][3][1]-1.6];end=[16.5,5.19938];foreign=[o for o in obs if o['net']!=net];blocks=union_all([o['shape'].buffer(.254+1.25+.015) for o in foreign if 18 in o['layers']])
step=.1;xmin=math.floor((min(start[0],end[0])-2)/step)*step;ymin=math.floor((min(start[1],end[1])-3)/step)*step;nx=math.ceil((max(start[0],end[0])+2-xmin)/step)+1;ny=math.ceil((max(start[1],end[1])+3-ymin)/step)+1
xx,yy=np.meshgrid(xmin+np.arange(nx)*step,ymin+np.arange(ny)*step);blocked=contains_xy(blocks,xx,yy)
source=(round((start[1]-ymin)/step),round((start[0]-xmin)/step));destination=(round((end[1]-ymin)/step),round((end[0]-xmin)/step))
assert not blocked[source] and not blocked[destination],net
distance=lambda k:math.hypot(k[0]-destination[0],k[1]-destination[1])*step
heap=[(distance(source),0,source)];costs={source:0};parents={}
while heap:
 _,cost,k=heapq.heappop(heap)
 if cost>costs[k]+1e-9:continue
 if k==destination:break
 for dy,dx in [(dy,dx) for dy in [-1,0,1] for dx in [-1,0,1] if dx or dy]:
  j,i=k[0]+dy,k[1]+dx
  if not(0<=j<ny and 0<=i<nx) or blocked[j,i] or (dx and dy and (blocked[k[0],i] or blocked[j,k[1]])):continue
  nxt=(j,i);c=cost+math.hypot(dx,dy)*step
  if c<costs.get(nxt,math.inf)-1e-9:costs[nxt]=c;parents[nxt]=k;heapq.heappush(heap,(c+distance(nxt),c,nxt))
else:raise ValueError('No gate L5 path '+net)
nodes=[destination]
while nodes[-1]!=source:nodes.append(parents[nodes[-1]])
nodes.reverse();points=[start]+[[xmin+i*step,ymin+j*step] for j,i in nodes]+[end]
points=[q for i,q in enumerate(points) if not i or math.dist(q,points[i-1])>.00001]
# String-pulling under exactly the same obstacle buffer removes raster stair steps.
reduced=[points[0]];i=0
while i<len(points)-1:
 j=len(points)-1
 while j>i+1 and LineString([points[i],points[j]]).intersects(blocks):j-=1
 reduced.append(points[j]);i=j
g=LineString(reduced).buffer(1.25,quad_segs=16);bad=[]
for o in foreign:
 if 18 in o['layers'] and g.distance(o['shape'])<.254:bad.append({'net':o['net'],'id':o.get('id',o.get('number')),'gap':g.distance(o['shape'])})
result={'net':net,'layer':18,'width_mm':2.5,'path_mm':reduced,'polygon_mm':list(g.exterior.coords),'failures':bad,'tap':tap};(p/'c2_main_output_route_proposal.json').write_text(json.dumps(result,indent=2));print('path',reduced,'length mm',LineString(reduced).length,'failures',bad)
