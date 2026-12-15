import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import affinity,union_all,contains_xy
from shapely.geometry import Point,LineString,Polygon
from shapely.ops import nearest_points
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));obs,state=load('copper_vin_joint_before.json','pcb_a_vbus_controller.json','pads_a_vbus_controller.json');components={c['des']:c for c in read('pcb_a_vbus_controller.json')['result']['components']};rows=read('a_bootstrap_vin_joint_candidates.json');plans=[]
def failures(shape,layers,net,kind):
 out=[]
 for q in obs:
  if q['net']!=net and set(layers)&set(q['layers']):
   limit=.254 if kind=='fill' or q['des']=='fill' else .18
   if shape.distance(q['shape'])<limit-1e-5:out.append([q['des'],q.get('id',q.get('number')),q['net'],shape.distance(q['shape'])])
 return out
def route(net,layer,start,end,width):
 foreign=[o for o in obs if o['net']!=net and layer in o['layers']];blocks=union_all([o['shape'].buffer(.254+width/2+.008) for o in foreign]);step=.05
 xmin=math.floor((min(start[0],end[0])-5)/step)*step;ymin=math.floor((min(start[1],end[1])-5)/step)*step;nx=math.ceil((max(start[0],end[0])+5-xmin)/step)+1;ny=math.ceil((max(start[1],end[1])+5-ymin)/step)+1
 xx,yy=np.meshgrid(xmin+np.arange(nx)*step,ymin+np.arange(ny)*step);blocked=contains_xy(blocks,xx,yy);source=(round((start[1]-ymin)/step),round((start[0]-xmin)/step));dest=(round((end[1]-ymin)/step),round((end[0]-xmin)/step));assert not blocked[source] and not blocked[dest],(net,start,end,'blocked endpoint')
 h=lambda k:math.hypot(k[0]-dest[0],k[1]-dest[1])*step;heap=[(h(source),0,source)];costs={source:0};parents={}
 while heap:
  _,cost,k=heapq.heappop(heap)
  if cost>costs[k]+1e-9:continue
  if k==dest:break
  for dy,dx in [(dy,dx) for dy in [-1,0,1] for dx in [-1,0,1] if dx or dy]:
   j,i=k[0]+dy,k[1]+dx
   if not(0<=j<ny and 0<=i<nx) or blocked[j,i] or (dx and dy and (blocked[k[0],i] or blocked[j,k[1]])):continue
   nxt=(j,i);c=cost+math.hypot(dx,dy)*step
   if c<costs.get(nxt,math.inf)-1e-9:costs[nxt]=c;parents[nxt]=k;heapq.heappush(heap,(c+h(nxt),c,nxt))
 else:raise ValueError('No path '+net)
 nodes=[dest]
 while nodes[-1]!=source:nodes.append(parents[nodes[-1]])
 nodes.reverse();pts=[start]+[[xmin+i*step,ymin+j*step] for j,i in nodes]+[end];pts=[q for i,q in enumerate(pts) if not i or math.dist(q,pts[i-1])>.00001];reduced=[pts[0]];i=0
 while i<len(pts)-1:
  j=len(pts)-1
  while j>i+1 and LineString([pts[i],pts[j]]).intersects(blocks):j-=1
  reduced.append(pts[j]);i=j
 g=LineString(reduced).buffer(width/2,quad_segs=16);assert not failures(g.buffer(.00254),[layer],net,'fill')
 return {'net':net,'layer':layer,'points':reduced,'polygon_mm':list(g.exterior.coords),'length_mm':LineString(reduced).length}
for r in rows:
 port=r['port'];net=port+'_VIN';b=500 if port=='A1' else 600;delta=40.69842 if b==600 else 0;cap=r['cap'];c=components[cap];old=r['old_xy'];new=[73.25,40.75+delta];rem=r['remove'];obs=[o for o in obs if o.get('id') not in rem];moved=[]
 for o in obs:
  if o['des']==cap:
   o['shape']=affinity.translate(affinity.rotate(o['shape'],180-c['rotation'],origin=old),new[0]-old[0],new[1]-old[1]);pt=affinity.translate(affinity.rotate(Point(o['center']),180-c['rotation'],origin=old),new[0]-old[0],new[1]-old[1]);o['center']=[pt.x,pt.y];moved.append(o)
 via=[73.55,39.6+delta];pin=next(o for o in obs if o['des']==f'U{b+1}' and o.get('number')=='19')['center'];stub=[pin,[74.05,40.275+delta],via];cut=Point(via).buffer(.512,quad_segs=64).union(LineString(stub).buffer(.342,quad_segs=64));trims=[]
 for o in obs:
  localcut=cut if o['layers']==[1] else Point(via).buffer(.512,quad_segs=64)
  if o['des']=='fill' and o['net']==port+'_SW' and o['shape'].intersects(localcut):
   oldsw=o['shape'];g=oldsw.difference(localcut);assert g.geom_type=='Polygon' and not g.interiors and g.is_valid,(port,o['id'],'split SW');g=g.buffer(.00254);contacts=[q for q in obs if q is not o and q['net']==o['net'] and set(o['layers'])&set(q['layers']) and oldsw.intersects(q['shape'])];lost=[q.get('id',q.get('number')) for q in contacts if not g.intersects(q['shape'])];assert not lost,(port,'lost SW',lost);raw=oldsw.difference(localcut);o['shape']=g;trims.append({'id':o['id'],'net':o['net'],'layer':o['layers'][0],'polygon_mm':list(raw.exterior.coords),'contacts':len(contacts),'retained_area':raw.area/oldsw.area})
 for o in moved:assert not failures(o['shape'],[2],o['net'],'pad'),(port,'cap',failures(o['shape'],[2],o['net'],'pad'))
 assert not failures(Point(via).buffer(.25),[1,2,15,16,17,18],net,'via'),(port,'via',failures(Point(via).buffer(.25),[1,2,15,16,17,18],net,'via'))
 assert not failures(LineString(stub).buffer(.07),[1],net,'line'),(port,'stub',failures(LineString(stub).buffer(.07),[1],net,'line'))
 swpad=next(o for o in moved if o['net']==port+'_SW')['center'];bstpad=next(o for o in moved if o['net']==port+'_BST')['center'];swv=min([v for v in state['vias'] if v['net']==port+'_SW' and v['id'] not in rem],key=lambda v:math.dist([v['x']*.0254,v['y']*.0254],[72.1,39.6+delta]));swvia=[swv['x']*.0254,swv['y']*.0254];assert math.dist(swvia,[72.1,39.6+delta])<.1;bstvia=min([v for v in state['vias'] if v['net']==port+'_BST'],key=lambda v:math.dist([v['x']*.0254,v['y']*.0254],[74.35,42.05+delta]));bstxy=[bstvia['x']*.0254,bstvia['y']*.0254]
 lines=[{'net':port+'_SW','layer':2,'points':[swpad,swvia],'width_mm':.18},{'net':port+'_BST','layer':2,'points':[bstxy,bstpad],'width_mm':.18}]
 vias=[{'net':net,'xy':via}]
 # Controller bypass capacitor and its dedicated ground return.
 def escape(pad):
  center=pad['center'];n=pad['net'];near=[q for q in obs if q['net']!=n and q['shape'].distance(Point(center))<4];candidates=[]
  for dx,dy in [(x*.1,y*.1) for x in range(-20,21) for y in range(-20,21) if x*x+y*y>=100]:
   xy=[center[0]+dx,center[1]+dy];g=Point(xy).buffer(.25);line=LineString([center,xy]).buffer(.125)
   if any(g.distance(q['shape'])<(.254 if q['des']=='fill' else .18) or (2 in q['layers'] and line.distance(q['shape'])<(.254 if q['des']=='fill' else .18)) for q in near):continue
   candidates.append(xy)
  assert candidates,(port,'No bypass escape',n)
  return min(candidates,key=lambda xy:math.dist(center,xy))
 bypass=next(o for o in obs if o['des']==f'C{b+5}' and o.get('number')=='1');bp=bypass['center'];ground=next(o for o in obs if o['des']==f'C{b+5}' and o.get('number')=='2');gp=ground['center'];bc=components[f'C{b+5}'];bold=[bc['x']*.0254,bc['y']*.0254];br=[]
 # Evaluate a short direct bypass-to-new-VIN-via placement as a joint relocation.
 near=[q for q in obs if q['des']!=f'C{b+5}' and q['shape'].distance(Point(via))<6]
 for ang in [0,90,180,270]:
  for dx,dy in [(x*.2,y*.2) for x in range(-12,13) for y in range(-12,13)]:
   center=[via[0]+dx,via[1]+dy];ps=[];bad=False
   for q in [bypass,ground]:
    shape=affinity.translate(affinity.rotate(q['shape'],ang-bc['rotation'],origin=bold),center[0]-bold[0],center[1]-bold[1]);pt=affinity.translate(affinity.rotate(Point(q['center']),ang-bc['rotation'],origin=bold),center[0]-bold[0],center[1]-bold[1]);ps.append(dict(q,shape=shape,center=[pt.x,pt.y]))
    if any(q['net']!=t['net'] and 2 in t['layers'] and shape.distance(t['shape'])<(.254 if t['des']=='fill' else .1524) for t in near):bad=True;break
   if bad:continue
   pos=next(q for q in ps if q['net']==net);line=LineString([pos['center'],via]).buffer(.125)
   if any(t['net']!=net and 2 in t['layers'] and line.distance(t['shape'])<(.254 if t['des']=='fill' else .18) for t in near+ps):continue
   br.append((math.dist(pos['center'],via),center,ang,ps))
 assert br,(port,'No relocated bypass')
 br.sort(key=lambda x:x[0]);_,bnew,bang,bpads=br[0];print(port,'bypass proposed',bnew,bang,br[0][0],flush=True)
 # Preserve native ground connection where it remains; add a dedicated checked ground via.
 (p/f'{port.lower()}_vin_bypass_candidate.json').write_text(json.dumps({'center':bnew,'rotation':bang,'pad_centers':[(q['net'],q['center']) for q in bpads],'cap_id':bc['id']},indent=2))
 for q in [bypass,ground]:
  replacement=next(t for t in bpads if t['number']==q['number']);q.update(shape=replacement['shape'],center=replacement['center'])
 bp=bypass['center'];gp=ground['center'];bpvia=via;gvia=escape(ground);vias.append({'net':'GND','xy':gvia});lines.extend([{'net':net,'layer':2,'points':[bpvia,bp],'width_mm':.25},{'net':'GND','layer':2,'points':[gvia,gp],'width_mm':.25}])
 for v in vias:
  f=failures(Point(v['xy']).buffer(.25),[1,2,15,16,17,18],v['net'],'via');assert not f,(port,'new via',v,f)
  obs.append({'des':'newvia','net':v['net'],'layers':[1,2,15,16,17,18],'shape':Point(v['xy']).buffer(.25)})
 for l in lines:
  f=failures(LineString(l['points']).buffer(l['width_mm']/2),[l['layer']],l['net'],'line');assert not f,(port,'new line',l,f)
  obs.append({'des':'newtrack','net':l['net'],'layers':[l['layer']],'shape':LineString(l['points']).buffer(l['width_mm']/2)})
 fills=[]
 for ly in [18,15,17,16]:
  own=union_all([o['shape'] for o in obs if o['net']==net and o['des'] not in ['newvia','newtrack','newfill'] and ly in o['layers']]);ep=nearest_points(Point(via),own.buffer(-.15))[1]
  try:fills=[route(net,ly,via,[ep.x,ep.y],.25)];break
  except (ValueError,AssertionError) as e:print(port,'layer rejected',ly,str(e),flush=True)
 assert fills,(port,'No VIN route')
 for f in fills:obs.append({'des':'newfill','net':net,'layers':[f['layer']],'shape':Polygon(f['polygon_mm']).buffer(.00254)})
 plans.append(dict(port=port,cap=cap,cap_id=c['id'],old_xy=old,new_xy=new,rotation=180,bypass={'des':f'C{b+5}','id':bc['id'],'old_xy':bold,'new_xy':bnew,'rotation':bang},remove=rem,trims=trims,vin_stub=stub,lines=lines,vias=vias,fills=fills));print(port,'all joint geometry passed',len(trims),'SW trims','cap moved',math.dist(new,old),'BST length',LineString([bstxy,bstpad]).length)
(p/'a_bootstrap_vin_plan.json').write_text(json.dumps(plans,indent=2),encoding='utf-8')

