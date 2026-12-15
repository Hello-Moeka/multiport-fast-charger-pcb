import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy
from shapely.geometry import LineString
from copper_geometry import load
p=Path('design');obs,state=load('copper_c_ground_corridors.json','pcb_c_output_mos_current.json','pads_after_sampling_cap_placement.json');rows=[]
step=.05;width=.18
for i in range(1,5):
 net=f'C{i}_VOUT';a=next(o['center'] for o in obs if o['des']==f'C{i}13' and o.get('number')=='1');b=next(o['center'] for o in obs if o['des']==f'R{i}01' and o.get('number')=='1')
 foreign=[o for o in obs if o['net']!=net and 2 in o['layers']];normal=union_all([o['shape'] for o in foreign if o['des']!='fill']);fills=union_all([o['shape'] for o in foreign if o['des']=='fill']);blocked_geom=union_all([normal.buffer(.185+width/2),fills.buffer(.259+width/2)])
 xmin=min(a[0],b[0])-3;ymin=min(a[1],b[1])-2;nx=math.ceil((max(a[0],b[0])+4-xmin)/step)+1;ny=math.ceil((max(a[1],b[1])+3-ymin)/step)+1
 xx,yy=np.meshgrid(xmin+np.arange(nx)*step,ymin+np.arange(ny)*step);blocked=contains_xy(blocked_geom,xx,yy)
 source=(round((a[1]-ymin)/step),round((a[0]-xmin)/step));target=(round((b[1]-ymin)/step),round((b[0]-xmin)/step));assert not blocked[source] and not blocked[target]
 h=lambda k:math.hypot(k[0]-target[0],k[1]-target[1])*step
 queue=[(h(source),0,source)];dist={source:0};parent={};found=False
 while queue:
  _,cost,k=heapq.heappop(queue)
  if cost>dist[k]+1e-9:continue
  if k==target:found=True;break
  y,x=k
  for dy in (-1,0,1):
   for dx in (-1,0,1):
    if not dx and not dy:continue
    yy,xx=y+dy,x+dx
    if not(0<=yy<ny and 0<=xx<nx) or blocked[yy,xx]:continue
    if dy and dx and (blocked[y,xx] or blocked[yy,x]):continue
    q=(yy,xx);nc=cost+math.hypot(dy,dx)*step
    if nc<dist.get(q,math.inf)-1e-9:dist[q]=nc;parent[q]=k;heapq.heappush(queue,(nc+h(q),nc,q))
 assert found,(net,'no back path')
 nodes=[target]
 while nodes[-1]!=source:nodes.append(parent[nodes[-1]])
 nodes.reverse();points=[a]+[[xmin+x*step,ymin+y*step] for y,x in nodes[1:-1]]+[b]
 # Retain only endpoints of straight grid runs; validate the real endpoints too.
 reduced=[points[0]]
 for j in range(1,len(points)-1):
  u,v,w=points[j-1:j+2]
  if abs((v[0]-u[0])*(w[1]-v[1])-(v[1]-u[1])*(w[0]-v[0]))>1e-8:reduced.append(v)
 reduced.append(points[-1])
 smooth=[reduced[0]];j=0
 while j<len(reduced)-1:
  for k in range(len(reduced)-1,j,-1):
   segment=LineString([reduced[j],reduced[k]]).buffer(width/2)
   if segment.distance(normal)>=.185 and segment.distance(fills)>=.259:break
  else:raise AssertionError((net,'smoothing'))
  smooth.append(reduced[k]);j=k
 reduced=smooth;shape=LineString(reduced).buffer(width/2)
 assert shape.distance(normal)>=.18 and shape.distance(fills)>=.254,(net,'actual endpoints clearance')
 rows.append({'net':net,'path':reduced,'width':width,'length_mm':LineString(reduced).length})
(p/'c_sampling_positive_grid_proposal.json').write_text(json.dumps(rows,indent=2),encoding='utf-8');print([(r['net'],len(r['path']),r['length_mm']) for r in rows])
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const rows="+json.dumps(rows)+";const created=[];for(const r of rows)for(let i=1;i<r.path.length;i++){const a=r.path[i-1],b=r.path[i];const l=await eda.pcb_PrimitiveLine.create(r.net,2,a[0]/.0254,a[1]/.0254,b[0]/.0254,b[1]/.0254,r.width/.0254,false);if(!l)throw Error('line');created.push(l.getState_PrimitiveId());}for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {created};"
(p/'apply_c_sampling_positive_grid.js').write_text(code,encoding='utf-8')
