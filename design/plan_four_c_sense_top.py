import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy
from shapely.geometry import Point,LineString,Polygon
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));obs,state=load('copper_c_sense_before.json','pcb_c4_controller_vin.json','pads_c4_controller_vin.json');rows=[]
def margin(q):return .16 if q['des']!='fill' or q['net'].endswith(('_HG','_GATE','_VBUS_SENSE','_NTC')) else .254
for b in [100,200,300,400]:
 port=f'C{b//100}';net=port+'_VBUS_SENSE';start=next(q for q in obs if q['des']==f'U{b+1}' and q.get('number')=='24')['center'];rp=next(q for q in obs if q['des']==f'R{b+4}' and q.get('number')=='2');end=rp['center'];foreign=[q for q in obs if q['net']!=net];near=[q for q in foreign if q['shape'].distance(Point(end))<5];vb=union_all([q['shape'].buffer(.25+margin(q)+.008) for q in near]);bb=union_all([q['shape'].buffer(.09+margin(q)+.008) for q in near if 2 in q['layers']]);goals=[]
 for x,y in [(x*.05,y*.05) for x in range(-45,46) for y in range(-45,46)]:
  xy=[end[0]+x,end[1]+y];pt=Point(xy)
  if vb.covers(pt) or pt.buffer(.25).distance(rp['shape'])<.1 or LineString([xy,end]).intersects(bb):continue
  if any(math.dist(xy,[v['x']*.0254,v['y']*.0254])<.61 for v in state['vias']):continue
  goals.append(xy)
 assert goals,(port,'No resistor-side via')
 layer=1;step=.025;xmin=math.floor((min(start[0],end[0])-5)/step)*step;ymin=math.floor((min(start[1],end[1])-5)/step)*step;nx=math.ceil((max(start[0],end[0])+5-xmin)/step)+1;ny=math.ceil((max(start[1],end[1])+5-ymin)/step)+1
 physical=[q for q in foreign if 1 in q['layers'] and not(q['des']=='fill' and q['net']==port+'_SW')];blocks=union_all([q['shape'].buffer(.08+.00254+margin(q)+.006) for q in physical]);xx,yy=np.meshgrid(xmin+np.arange(nx)*step,ymin+np.arange(ny)*step);blocked=contains_xy(blocks,xx,yy);source=(round((start[1]-ymin)/step),round((start[0]-xmin)/step));assert not blocked[source],(net,'source blocked');dest={}
 for xy in goals:
  k=(round((xy[1]-ymin)/step),round((xy[0]-xmin)/step))
  if not blocked[k]:dest[k]=xy
 assert dest,(net,'No top goal');heap=[(0,source)];costs={source:0};parents={};found=None
 while heap:
  cost,k=heapq.heappop(heap)
  if cost>costs[k]+1e-9:continue
  if k in dest:found=k;break
  for dy,dx in [(dy,dx) for dy in [-1,0,1] for dx in [-1,0,1] if dx or dy]:
   j,i=k[0]+dy,k[1]+dx
   if not(0<=j<ny and 0<=i<nx) or blocked[j,i] or (dx and dy and (blocked[k[0],i] or blocked[j,k[1]])):continue
   nxt=(j,i);c=cost+math.hypot(dx,dy)*step
   if c<costs.get(nxt,math.inf)-1e-9:costs[nxt]=c;parents[nxt]=k;heapq.heappush(heap,(c,nxt))
 if found is None:rows.append({'net':net,'status':'NO_TOP_ROUTE','resistor_via_candidates':len(goals)});print(net,'NO_TOP_ROUTE',flush=True);continue
 nodes=[found]
 while nodes[-1]!=source:nodes.append(parents[nodes[-1]])
 nodes.reverse();pts=[start]+[[xmin+i*step,ymin+j*step] for j,i in nodes]+[dest[found]];pts=[q for i,q in enumerate(pts) if not i or math.dist(q,pts[i-1])>.00001];reduced=[pts[0]];i=0
 while i<len(pts)-1:
  j=len(pts)-1
  while j>i+1 and LineString([pts[i],pts[j]]).intersects(blocks):j-=1
  reduced.append(pts[j]);i=j
 g=LineString(reduced).buffer(.08).buffer(.00254);sw=[q for q in foreign if q['des']=='fill' and q['net']==port+'_SW' and 1 in q['layers'] and g.distance(q['shape'])<.254];r={'net':net,'status':'OFFLINE_NOT_APPLIED','via':dest[found],'resistor_stub':[dest[found],end],'top_path':reduced,'top_polygon_mm':list(LineString(reduced).buffer(.08).exterior.coords),'length_mm':LineString(reduced).length,'SW_fills_needing_trim':[q['id'] for q in sw]};rows.append(r);print(net,'top',r['length_mm'],'via',r['via'],'SW cuts',r['SW_fills_needing_trim'],flush=True)
 obs.extend([{'des':'newvia','net':net,'layers':[1,2,15,16,17,18],'shape':Point(r['via']).buffer(.25)},{'des':'newfill','net':net,'layers':[1],'shape':g},{'des':'newtrack','net':net,'layers':[2],'shape':LineString(r['resistor_stub']).buffer(.09)}])
(p/'four_c_sense_top_proposal.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
