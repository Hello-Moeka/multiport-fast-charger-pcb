import json,math,heapq,sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString,Point
from shapely import union_all,contains_xy
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
positions=read('pads_after_c34_cap_escape.json')['result']
obstacles,state=load('copper_after_short_local_connections.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json')
repair_mode=False;rotated=True
standard_vias=True
step=.025;width=.18;clearance=.18;via_d=.5 if standard_vias else .4;drill=.3 if standard_vias else .2
plans=[];failures=[]
order=(sys.argv[1].split(',') if len(sys.argv)>1 else ['POS','NEG'])
tasks=[]
for port,b in [('C1',100),('C2',200),('C3',300),('C4',400),('A1',500),('A2',600)]:
 tasks += [(port,'VIN_IC',port+'_VIN',f'U{b+1}',22 if b<500 else 19,f'C{b+5}',1),
           (port,'VOUT_BYPASS',port+'_VOUT',f'U{b+1}',28 if b<500 else 9,f'C{b+9}',1)]
 if b<500:
  tasks.append((port,'VOUT_REDUNDANT',port+'_VOUT',f'U{b+1}',27,f'U{b+1}',28))
 else:
  tasks += [(port,'SHUNT_FILTER_POS',port+'_VOUT',f'U{b+1}',9,f'C{b+13}',1),
            (port,'SHUNT_FILTER_NEG',port+'_CSNA',f'U{b+1}',8,f'C{b+13}',2)]
for port,kind,net,source_des,source_number,target_des,target_number in tasks:
 if kind!='VIN_IC':continue
 def terminal(des,number):
  c=next(c for c in positions if c['des']==des)
  q=next(q for q in c['pads'] if str(q['number'])==str(number));assert q['net']==net,(des,number,net,q['net'])
  return c,q
 for _ in [0]:
  (ic,start),(cap,end)=terminal(source_des,source_number),terminal(target_des,target_number)
  sx,sy=start['x']*.0254,start['y']*.0254
  tx,ty=end['x']*.0254,end['y']*.0254
  xmin=math.floor((min(sx,tx)-4)/step)*step;ymin=math.floor((min(sy,ty)-4)/step)*step
  nx=math.ceil((max(sx,tx)+4-xmin)/step)+1;ny=math.ceil((max(sy,ty)+4-ymin)/step)+1
  xx,yy=np.meshgrid(xmin+np.arange(nx)*step,ymin+np.arange(ny)*step)
  foreign=[o for o in obstacles if o['net']!=net and not(o['des']=='fill' and o['net'] in ('GND',port+'_SW'))]
  blocked=[]
  for layer in [1,18,2]:
   geom=union_all([o['shape'].buffer((.254 if o['des']=='fill' else clearance)+width/2+.001) for o in foreign if layer in o['layers']])
   blocked.append(contains_xy(geom,xx,yy))
  # A through via needs clearance on both faces, including back-side passives.
  via_geom=union_all([o['shape'].buffer((.254 if o['des']=='fill' else clearance)+via_d/2+.001) for o in foreign])
  passive_keepout=union_all([o['shape'].buffer(via_d/2+.101) for o in obstacles if o.get('number') and o['net']==net and o['des'].startswith(('C','R')) and len(o['layers'])==1])
  via_blocked=contains_xy(union_all([via_geom,passive_keepout]),xx,yy)
  target_layer=0 if cap['layer']==1 else 2
  source=(0 if ic['layer']==1 else 2,round((sy-ymin)/step),round((sx-xmin)/step));target=(target_layer,round((ty-ymin)/step),round((tx-xmin)/step))
  if blocked[source[0]][source[1],source[2]] or blocked[target[0]][target[1],target[2]]:
   failures.append({'net':net,'kind':kind,'reason':'terminal obstructed by conservative clearance envelope'});continue
  def heuristic(k):return math.hypot(k[1]-target[1],k[2]-target[2])*step+(0 if k[0]==target[0] else .8)
  queue=[(heuristic(source),0,source)];dist={source:0};parent={};found=False
  moves=[(dy,dx,math.hypot(dy,dx)*step) for dy in [-1,0,1] for dx in [-1,0,1] if dy or dx]
  while queue:
   _,cost,k=heapq.heappop(queue)
   if cost>dist[k]+1e-9:continue
   if k==target:found=True;break
   layer,j,i=k
   neighbors=[]
   for dy,dx,dc in moves:
    jj,ii=j+dy,i+dx
    if 0<=jj<ny and 0<=ii<nx and not blocked[layer][jj,ii]:
     if dy and dx and (blocked[layer][j,ii] or blocked[layer][jj,i]):continue
     neighbors.append(((layer,jj,ii),dc))
   if not via_blocked[j,i]:neighbors.extend(((other,j,i),.8) for other in [0,1,2] if other!=layer)
   for nxt,dc in neighbors:
    nc=cost+dc
    if nc<dist.get(nxt,math.inf)-1e-9:dist[nxt]=nc;parent[nxt]=k;heapq.heappush(queue,(nc+heuristic(nxt),nc,nxt))
  if not found:failures.append({'net':net,'kind':kind,'reason':'no local top/bottom path'});continue
  nodes=[target]
  while nodes[-1]!=source:nodes.append(parent[nodes[-1]])
  nodes.reverse();segments=[];vias=[]
  for a,b in zip(nodes,nodes[1:]):
   ax=xmin+a[2]*step;ay=ymin+a[1]*step;bx=xmin+b[2]*step;by=ymin+b[1]*step
   if a[0]!=b[0]:vias.append([ax,ay]);continue
   layer=[1,18,2][a[0]];direction=(b[2]-a[2],b[1]-a[1])
   if segments and segments[-1]['layer']==layer and segments[-1]['direction']==direction and math.hypot(segments[-1]['b'][0]-ax,segments[-1]['b'][1]-ay)<.001:segments[-1]['b']=[bx,by]
   else:segments.append({'layer':layer,'a':[ax,ay],'b':[bx,by],'direction':direction})
  # Preserve actual terminal center rather than silently snapping the pads.
  for layer,a,b in [(ic['layer'],[sx,sy],[xmin+source[2]*step,ymin+source[1]*step]),(cap['layer'],[xmin+target[2]*step,ymin+target[1]*step],[tx,ty])]:
   if math.dist(a,b)>.0001:segments.append({'layer':layer,'a':a,'b':b,'direction':None})
  # Remove grid stair steps where a direct segment retains the same clearance.
  smoothed=[]
  foreign_by_layer={layer:union_all([o['shape'] for o in foreign if layer in o['layers']]) for layer in [1,18,2]}
  for s in segments:
   if smoothed and smoothed[-1]['layer']==s['layer'] and math.dist(smoothed[-1]['b'],s['a'])<.001:
    candidate=LineString([smoothed[-1]['a'],s['b']]).buffer(width/2)
    if candidate.distance(foreign_by_layer[s['layer']])>=clearance:
     smoothed[-1]['b']=s['b'];continue
   smoothed.append(s.copy())
  segments=smoothed
  for s in segments:obstacles.append({'net':net,'layers':[s['layer']],'shape':LineString([s['a'],s['b']]).buffer(width/2),'des':'planned trace'})
  for x,y in vias:obstacles.append({'net':net,'layers':[1,18,2],'shape':Point(x,y).buffer(via_d/2,quad_segs=64),'des':'planned circular via'})
  plans.append({'net':net,'kind':kind,'source':ic['des'],'source_pad':str(source_number),'target':cap['des'],'target_pad':str(target_number),'width_mm':width,'via_diameter_mm':via_d,'via_drill_mm':drill,'segments':segments,'vias':vias,'length_mm':sum(math.dist(s['a'],s['b']) for s in segments)})
minimum=math.inf;clearance_failures=[]
for r in plans:
 for shape,layers in [(LineString([s['a'],s['b']]).buffer(width/2),[s['layer']]) for s in r['segments']]+[(Point(x,y).buffer(via_d/2),[1,18,2]) for x,y in r['vias']]:
  others=[o for o in obstacles if o['net']!=r['net'] and any(l in o['layers'] for l in layers)]
  d=shape.distance(union_all([o['shape'] for o in others]));minimum=min(minimum,d)
  if d<.152:
   closest=min(others,key=lambda o:shape.distance(o['shape']))
   clearance_failures.append({'net':r['net'],'minimum_mm':d,'closest_net':closest['net'],'closest_object':closest['des'],'own_bounds':list(shape.bounds),'other_bounds':list(closest['shape'].bounds)})
out={'status':'offline proposal; not applied; native clearance/connection DRC mandatory','clearance_mm':clearance,'exact_geometry_minimum_clearance_mm':minimum,'exact_geometry_clearance_failures':clearance_failures,'replaces_existing_C_HG':repair_mode,'plans':plans,'failures':failures,'limitations':['Conservative rectangular pad envelopes','Local two-face routing only; no power planes or return vias included','Fine QFN escape manufacture requires final factory rule confirmation']}
out['joint_order']=order
out['layout']='compact_96x96' if rotated else 'electrical_core_98x100'
name='local_vin_escape_proposal.json'
(p/name).write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print('Offline local nets planned',len(plans),'vias',sum(len(r['vias']) for r in plans),'failures',failures,'exact clearance failures',clearance_failures,'min',minimum)
