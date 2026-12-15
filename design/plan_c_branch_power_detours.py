import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy
from shapely.geometry import LineString
from copper_geometry import load
p=Path('design');obs,state=load('copper_branch_feed_start.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json')
plans=[];repairs={};failures=[];step=.05;width=1.2
for b,fd in [(100,'F801'),(200,'F901'),(300,'F1001'),(400,'F1101')]:
 net=f'C{b//100}_VIN';sw=f'C{b//100}_SW'
 source=next(x for x in obs if x['des']==fd and x['net']==net);target=next(x for x in obs if x['des']==f'Q{b+1}' and x.get('number')=='8' and x['shape'].area>10)
 a=source['center'];z=target['center'];xmin=math.floor((min(a[0],z[0])-4)/step)*step;ymin=math.floor((min(a[1],z[1])-4)/step)*step
 nx=math.ceil((max(a[0],z[0])+4-xmin)/step)+1;ny=math.ceil((max(a[1],z[1])+4-ymin)/step)+1
 xx,yy=np.meshgrid(xmin+np.arange(nx)*step,ymin+np.arange(ny)*step)
 foreign=[x for x in obs if x['net']!=net and 1 in x['layers'] and not(x['des']=='fill' and x['net'] in ['GND',sw])]
 envelope=union_all([x['shape'].buffer((.254 if x['des']=='fill' else .29 if x['net']==sw and (x.get('number') or x['des']=='via') else .18)+width/2+.001) for x in foreign])
 blocked=contains_xy(envelope,xx,yy);start=(round((a[1]-ymin)/step),round((a[0]-xmin)/step));end=(round((z[1]-ymin)/step),round((z[0]-xmin)/step))
 if blocked[start] or blocked[end]:failures.append([net,'blocked endpoint']);continue
 h=lambda k:math.hypot(k[0]-end[0],k[1]-end[1])*step
 queue=[(h(start),0,start)];dist={start:0};prev={};found=False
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
 if not found:failures.append([net,'no surface path']);continue
 nodes=[end]
 while nodes[-1]!=start:nodes.append(prev[nodes[-1]])
 nodes.reverse();pts=[a]+[[xmin+i*step,ymin+j*step] for j,i in nodes]+[z];sm=[a];i=0
 while i<len(pts)-1:
  j=len(pts)-1
  while j>i+1 and LineString([pts[i],pts[j]]).intersects(envelope):j-=1
  sm.append(pts[j]);i=j
 segs=[{'layer':1,'a':a,'b':z,'width_mm':width} for a,z in zip(sm,sm[1:]) if math.dist(a,z)>.0001]
 corridor=union_all([LineString([q['a'],q['b']]).buffer(width/2+.275) for q in segs]);local={};bad=[]
 for x in obs:
  if x['des']!='fill' or x['net']!=sw or x['layers']!=[1] or not corridor.intersects(x['shape']):continue
  old=next(f for f in state['fills'] if f['id']==x['id']);region=x['shape'].difference(corridor)
  if region.geom_type!='Polygon' or region.interiors:bad.append('SW trim splits or holes');continue
  contacts=[]
  for t in obs:
   if t['net']==sw and 1 in t['layers'] and (t.get('number') or t['des']=='via'):
    before=t['shape'].intersection(x['shape']).area
    if before<.0001:continue
    after=t['shape'].intersection(region).area
    contacts.append({'des':t['des'],'pad_or_id':t.get('number',t.get('id')),'before_mm2':before,'after_mm2':after})
    if after<before*.98:bad.append('Lost meaningful SW pad/via contact')
  poly=region.buffer(-old['width']*.0254/2)
  if poly.geom_type!='Polygon' or poly.interiors:bad.append('Invalid polygon');continue
  local[x['id']]={'id':x['id'],'net':sw,'layer':1,'polygon_mm':list(poly.exterior.coords),'area_before_mm2':x['shape'].area,'area_after_mm2':region.area,'retained_contacts':contacts}
 if bad:failures.append([net,bad]);continue
 plans.append({'net':net,'source':fd+'.2','target':f'Q{b+1}.8','width_mm':width,'segments':segs,'length_mm':sum(math.dist(q['a'],q['b']) for q in segs),'estimated_DC_R_mOhm_at20C':.01724*sum(math.dist(q['a'],q['b']) for q in segs)/(width*.07)})
 repairs.update(local)
(p/'c_branch_power_detours_proposal.json').write_text(json.dumps({'plans':plans,'fills':list(repairs.values()),'failures':failures},indent=2),encoding='utf-8')
print('Plans',[(r['net'],round(r['length_mm'],2),len(r['segments'])) for r in plans],'trimmed SW fills',len(repairs),'failures',failures)
