import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy,affinity
from shapely.geometry import Point,LineString,Polygon
from shapely.ops import nearest_points
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
obs,state=load('copper_a_vbus_before.json','pcb_a_vbus_before.json','pads_a_input_caps_relocated.json')
components={x['des']:x for x in read('pcb_a_vbus_before.json')['result']['components']}
rows=read('a_vbus_driver_cap_joint_corrected_proposal.json');plans=[]
for r in rows:
 net=r['net'];cap=r['cap'];layer=18 if net=='A1_VBUS' else 15
 sw=next(x for x in obs if x.get('id')==r['sw_fill_id']);oldsw=sw['shape'];sw['shape']=Polygon(r['trim_polygon_mm']).buffer(.00254)
 contacts=[x for x in obs if x is not sw and x['net']==sw['net'] and 1 in x['layers'] and oldsw.intersects(x['shape'])]
 assert all(sw['shape'].intersects(x['shape']) for x in contacts),'Lost SW contacts'
 assert sw['shape'].geom_type=='Polygon' and sw['shape'].is_valid
 oldpads=[x for x in obs if x['des']==cap];moves=[]
 # Predict elastic endpoint movement. Actual native traces are read again after mutation.
 for x in obs:
  if x['des']!='track' or x['layers']!=[2]:continue
  src=next(t for t in state['lines'] if t['id']==x['id']);coords=[(src['x1']*.0254,src['y1']*.0254),(src['x2']*.0254,src['y2']*.0254)]
  for i,xy in enumerate(coords):
   if any(q['net']==x['net'] and q['shape'].covers(Point(xy)) for q in oldpads):coords[i]=(xy[0],xy[1]-.35)
  shape=LineString(coords).buffer(src['width']*.0254/2)
  if not shape.equals(x['shape']):x['shape']=shape;moves.append(x)
 for x in oldpads:x['shape']=affinity.translate(x['shape'],yoff=-.35);x['center'][1]-=.35
 failures=[]
 for x in oldpads+moves:
  for y in obs:
   if x['net']!=y['net'] and set(x['layers'])&set(y['layers']) and x['shape'].distance(y['shape'])<(.254 if 'fill' in [x['des'],y['des']] else .1524)-1e-5:
    failures.append(('capmove',x.get('number',x.get('id')),y['des'],y.get('id',y.get('number')),x['shape'].distance(y['shape'])))
 start=r['via_xy'];pts=r['top_stub_mm'];first=LineString(pts[:2]).buffer(.09);second=LineString(pts[1:]).buffer(.09)
 for g,layers,kind in [(first,[1],'firststub'),(second.buffer(.00254),[1],'secondfill'),(Point(start).buffer(.25),[1,2,15,16,17,18],'via')]:
  for o in obs:
   if o['net']!=net and set(layers)&set(o['layers']):
    margin=.254 if kind=='secondfill' or o['des']=='fill' else .18
    if g.distance(o['shape'])<margin-1e-5:failures.append((kind,o['net'],o['des'],o.get('id',o.get('number')),g.distance(o['shape'])))
 assert not failures,failures
 foreign=[o for o in obs if o['net']!=net and layer in o['layers']]
 own=union_all([o['shape'] for o in obs if o['net']==net and layer in o['layers'] and o['des']=='fill']);ep=nearest_points(Point(start),own.buffer(-.1))[1];end=[ep.x,ep.y]
 blocks=union_all([o['shape'].buffer(.254+.09+.008) for o in foreign])
 step=.05;xmin=math.floor((min(start[0],end[0])-5)/step)*step;ymin=math.floor((min(start[1],end[1])-5)/step)*step;nx=math.ceil((max(start[0],end[0])+5-xmin)/step)+1;ny=math.ceil((max(start[1],end[1])+5-ymin)/step)+1
 xx,yy=np.meshgrid(xmin+np.arange(nx)*step,ymin+np.arange(ny)*step);blocked=contains_xy(blocks,xx,yy)
 source=(round((start[1]-ymin)/step),round((start[0]-xmin)/step));dest=(round((end[1]-ymin)/step),round((end[0]-xmin)/step));assert not blocked[source] and not blocked[dest]
 heuristic=lambda k:math.hypot(k[0]-dest[0],k[1]-dest[1])*step
 heap=[(heuristic(source),0,source)];costs={source:0};parents={}
 while heap:
  _,cost,k=heapq.heappop(heap)
  if cost>costs[k]+1e-9:continue
  if k==dest:break
  for dy,dx in [(dy,dx) for dy in [-1,0,1] for dx in [-1,0,1] if dx or dy]:
   j,i=k[0]+dy,k[1]+dx
   if not(0<=j<ny and 0<=i<nx) or blocked[j,i] or (dx and dy and (blocked[k[0],i] or blocked[j,k[1]])):continue
   nxt=(j,i);c=cost+math.hypot(dx,dy)*step
   if c<costs.get(nxt,math.inf)-1e-9:costs[nxt]=c;parents[nxt]=k;heapq.heappush(heap,(c+heuristic(nxt),c,nxt))
 else:raise ValueError('No path '+net)
 nodes=[dest]
 while nodes[-1]!=source:nodes.append(parents[nodes[-1]])
 nodes.reverse();points=[start]+[[xmin+i*step,ymin+j*step] for j,i in nodes]+[end];points=[q for i,q in enumerate(points) if not i or math.dist(q,points[i-1])>.00001]
 reduced=[points[0]];i=0
 while i<len(points)-1:
  j=len(points)-1
  while j>i+1 and LineString([points[i],points[j]]).intersects(blocks):j-=1
  reduced.append(points[j]);i=j
 route=LineString(reduced).buffer(.09,quad_segs=16)
 assert all(route.buffer(.00254).distance(o['shape'])>=.254 for o in foreign)
 c=components[cap];r.update(cap_id=c['id'],old_xy=[c['x']*.0254,c['y']*.0254],new_xy=[c['x']*.0254,c['y']*.0254-.35],layer=layer,route_mm=reduced,route_polygon_mm=list(route.exterior.coords),top_polygon_mm=list(second.exterior.coords),contact_count=len(contacts),retained_sw_area=sw['shape'].area/oldsw.area)
 plans.append(r);print(net,'verified contacts',len(contacts),'SW retained',r['retained_sw_area'],'sense length',LineString(reduced).length)
(p/'a_vbus_controller_plan.json').write_text(json.dumps(plans,indent=2),encoding='utf-8')
