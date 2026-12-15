import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy
from shapely.geometry import Point,LineString
from copper_geometry import load
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
obs,state=load('copper_usb_after_footprint_reload.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');pads=read('pads_after_c34_cap_escape.json')['result'];reports=[]
for port in ['C1','C2']:
 b=int(port[1])*100;net=port+'_GATE';ic=next(c for c in pads if c['des']==f'U{b+1}');gate=next(q for q in ic['pads'] if q['net']==net)
 mos=next(c for c in pads if c['des']==f'Q{b+3}');endpad=next(q for q in mos['pads'] if q['net']==net)
 target=[endpad['x']*.0254,endpad['y']*.0254];end=[target[0]+(.3 if port=='C1' else .1),target[1]-(1.3 if port=='C1' else .8)]
 vv=[v for v in state['vias'] if v['net']==net];assert len(vv)==2
 via=min(vv,key=lambda v:v['y']);start=[via['x']*.0254,via['y']*.0254]
 remove=[l['id'] for l in state['lines'] if l['net']==net and l['layer']==1 and max(l['y1'],l['y2'])*.0254<gate['y']*.0254-.5];assert remove
 foreign=[o for o in obs if o['net']!=net]
 reserved=[[next(q for q in ic['pads'] if str(q['number'])=='25')['x']*.0254,ic['y']*.0254-2.95],[next(q for q in ic['pads'] if str(q['number'])=='26')['x']*.0254+.3,ic['y']*.0254-2.95]]
 failures=[]
 for kind,shape,layers in [('new_via',Point(end).buffer(.25,quad_segs=64),[1,15,16,17,18,2]),('top_stub',LineString([end,target]).buffer(.09),[1])]:
  for o in foreign:
   if set(layers)&set(o['layers']) and shape.distance(o['shape'])<(.254 if o['des']=='fill' else .18)-1e-6:failures.append({'kind':kind,'object':o['des'],'net':o['net'],'gap_mm':shape.distance(o['shape'])})
 if failures:reports.append({'net':net,'failures':failures});continue
 blocks=union_all([o['shape'].buffer((.254 if o['des']=='fill' else .18)+.09+.003) for o in foreign if 18 in o['layers']]+[Point(q).buffer(.25+.18+.09+.003) for q in reserved])
 step=.05;xmin=math.floor((min(start[0],end[0])-2)/step)*step;ymin=math.floor((min(start[1],end[1])-3)/step)*step;nx=math.ceil((max(start[0],end[0])+2-xmin)/step)+1;ny=math.ceil((max(start[1],end[1])+3-ymin)/step)+1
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
 segments=[{'layer':18,'a':a,'b':b} for a,b in zip(reduced,reduced[1:])]+[{'layer':1,'a':end,'b':target}]
 reports.append({'net':net,'remove_lines':remove,'existing_start_via':via['id'],'new_via':end,'reserved_ADC_vias':reserved,'segments':segments,'width_mm':.18,'via_diameter_mm':.5,'via_drill_mm':.3,'failures':[]})
out={'status':'offline_not_applied','plans':reports};(p/'c12_gate_for_output_escape_proposal.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
print([(r['net'],r.get('new_via'),len(r.get('segments',[])),r['failures']) for r in reports])
