import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy,affinity
from shapely.geometry import LineString,Point
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_pre_filter_relayout.json','pcb_c34_output_cap_links.json','pads_c34_output_cap_links.json');candidates=read('filter_caps_near_ic_candidates.json');quiet=set(read('six_kelvin_pair_route_ids.json'));positions={q['des']:q for q in read('pads_c34_output_cap_links.json')['result']};rows=[];fails=[]
def path(a,z,net,objects):
 w=.18;foreign=[q for q in objects if 2 in q['layers'] and q['net']!=net];normal=union_all([q['shape'] for q in foreign if q['des']!='fill']);fills=union_all([q['shape'] for q in foreign if q['des']=='fill']);blocks=union_all([normal.buffer(.185+w/2),fills.buffer(.264+w/2)]);step=.1
 xmin=math.floor((min(a[0],z[0])-3)/step)*step;ymin=math.floor((min(a[1],z[1])-3)/step)*step;nx=math.ceil((max(a[0],z[0])+3-xmin)/step)+1;ny=math.ceil((max(a[1],z[1])+3-ymin)/step)+1;xx,yy=np.meshgrid(xmin+np.arange(nx)*step,ymin+np.arange(ny)*step);blocked=contains_xy(blocks,xx,yy);start=(round((a[1]-ymin)/step),round((a[0]-xmin)/step));end=(round((z[1]-ymin)/step),round((z[0]-xmin)/step));h=lambda k:math.hypot(k[0]-end[0],k[1]-end[1])*step
 if blocked[start] or blocked[end]:return None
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
 if not found:return None
 nodes=[end]
 while nodes[-1]!=start:nodes.append(parents[nodes[-1]])
 nodes.reverse();points=[a]+[[xmin+i*step,ymin+j*step] for j,i in nodes]+[z];points=[q for i,q in enumerate(points) if not i or math.dist(q,points[i-1])>1e-6];smooth=[a];i=0
 while i<len(points)-1:
  j=len(points)-1
  while j>i+1 and LineString([points[i],points[j]]).intersects(blocks):j-=1
  smooth.append(points[j]);i=j
 shape=LineString(smooth).buffer(w/2,quad_segs=16)
 if shape.distance(normal)<.18 or shape.distance(fills)<.259:return None
 return {'net':net,'layer':2,'width_mm':w,'points':smooth,'length_mm':LineString(smooth).length}
for item in candidates:
 des=item['des'];old=positions[des];oldpads=[q for q in o if q['des']==des];solved=[]
 for candidate in item['candidates']:
  moved=[]
  for q in oldpads:
   shape=affinity.translate(affinity.rotate(affinity.translate(q['shape'],-old['x']*.0254,-old['y']*.0254),candidate['rotation']-old['rotation'],origin=(0,0)),candidate['x_mm'],candidate['y_mm']);moved.append(dict(q,shape=shape,center=[shape.centroid.x,shape.centroid.y]))
  remove=[q['id'] for q in o if q['des']=='track' and q.get('id') not in quiet and any(q['net']==t['net'] and q['shape'].intersects(t['shape']) for t in oldpads)]
  objects=[q for q in o if q['des']!=des and q.get('id') not in remove]+moved;routes=[]
  for q in moved:
   targets=[z for z in objects if z['net']==q['net'] and z['des']=='via' and z.get('id') in quiet];assert targets
   target=min(targets,key=lambda z:Point(q['center']).distance(z['shape']));z=[target['shape'].centroid.x,target['shape'].centroid.y];r=path(q['center'],z,q['net'],objects)
   if r is None:break
   r['quiet_via_id']=target['id'];routes.append(r);objects.append({'net':r['net'],'layers':[2],'des':'track','id':'proposed','shape':LineString(r['points']).buffer(.09)})
  if len(routes)==2:solved.append(dict(candidate,routes=routes,remove_lines=remove,score=candidate['pin_distance_mm']+sum(r['length_mm'] for r in routes)))
 if solved:
  r=min(solved,key=lambda q:q['score']);rows.append(r);print(des,'qualified',r['pin_distance_mm'],'route lengths',[round(z['length_mm'],2) for z in r['routes']],flush=True)
 else:fails.append(des);print(des,'no complete quiet route',flush=True)
(p/'filter_caps_quiet_link_proposal.json').write_text(json.dumps({'rows':rows,'failed_caps':fails,'status':'OFFLINE_NOT_APPLIED'},indent=2),encoding='utf-8')
