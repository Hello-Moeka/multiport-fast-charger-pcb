import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import affinity,union_all,contains_xy
from shapely.geometry import Point,Polygon,LineString,box
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));obs,state=load('copper_pre_c_filter_joint.json','pcb_a_front_filter.json','pads_a_front_filter.json');pos={q['des']:q for q in read('pads_a_front_filter.json')['result']};components={q['des']:q for q in read('pcb_a_front_filter.json')['result']['components']};env=read('electrical_geometry_audit.json')['footprint_envelopes'];quiet=set(read('six_kelvin_pair_route_ids.json'))
src=(p/'plan_filter_cap_quiet_links.py').read_text(encoding='utf-8');function=src[src.index('def path('):src.index('for item in candidates:')].replace('def path(a,z,net,objects):','def path(a,z,net,objects,w=.18):').replace(' w=.18;foreign=',' foreign=');exec(function)
def body(c,x=None,y=None,rotation=None):
 e=env[components[c['des']]['footprint']['uuid']];g=box(*(e.get('body_bounds_mm') or e['bounds_mm']))
 if c['layer']==2:g=affinity.scale(g,xfact=1,yfact=-1,origin=(0,0))
 return affinity.translate(affinity.rotate(g,c['rotation'] if rotation is None else rotation,origin=(0,0)),c['x']*.0254 if x is None else x,c['y']*.0254 if y is None else y)
def movedpads(des,x,y,rot):
 c=pos[des];out=[]
 for q in obs:
  if q['des']!=des:continue
  g=affinity.translate(affinity.rotate(affinity.translate(q['shape'],-c['x']*.0254,-c['y']*.0254),rot-c['rotation'],origin=(0,0)),x,y);out.append(dict(q,shape=g,center=[g.centroid.x,g.centroid.y]))
 return out
def clear(pads,objects):
 return not any(q['net']!=t['net'] and 2 in q['layers'] and t['shape'].distance(q['shape'])<(.264 if q['des']=='fill' else .185) for t in pads for q in objects)
def route_object(r):return {'net':r['net'],'layers':[2],'des':'fill','id':'proposed','shape':LineString(r['points']).buffer(r['width_mm']/2+.00254)}
plans=[];failures=[]
for b in [100,200]:
 ic=f'U{b+1}';inputdes=f'C{b+5}';filterdes=f'C{b+13}';pin=next(q for q in obs if q['des']==ic and q.get('number')=='22');px,py=pin['center'];oldcap=pos[inputdes];oldpads=[q for q in obs if q['des']==inputdes];remove=[q['id'] for q in obs if q['des']=='track' and q.get('id') not in quiet and any(q['net']==z['net'] and q['shape'].intersects(z['shape']) for z in oldpads)];filteroldpads=[q for q in obs if q['des']==filterdes];remove+=[q['id'] for q in obs if q['des']=='track' and q.get('id') not in quiet and any(q['net']==z['net'] and q['shape'].intersects(z['shape']) for z in filteroldpads)];base=[q for q in obs if q['des'] not in [inputdes,filterdes] and q.get('id') not in remove];bodies=union_all([body(q) for q in pos.values() if q['layer']==2 and q['des'] not in [inputdes,filterdes]])
 inputsites=[]
 for rot in [0,90,180,270]:
  for ix in range(-24,25):
   for iy in range(-24,25):
    x=px+ix*.25;y=py+iy*.25
    if math.dist([x,y],[oldcap['x']*.0254,oldcap['y']*.0254])<1.8 or body(oldcap,x,y,rot).distance(bodies)<.15:continue
    pads=movedpads(inputdes,x,y,rot)
    if clear(pads,base):inputsites.append((math.dist([x,y],[px,py]),x,y,rot,pads))
 inputsites.sort(key=lambda q:q[0]);print(inputdes,'geometric sites',len(inputsites),flush=True);solved=[]
 for _,x,y,rot,pads in inputsites[:35]:
  objects=base+pads;inputroutes=[]
  for pad in sorted(pads,key=lambda q:q['number']):
   targets=[q for q in objects if q['net']==pad['net'] and q['des']=='via'];targets.sort(key=lambda q:Point(pad['center']).distance(q['shape']));r=None
   for t in targets[:4]:
    z=[t['shape'].centroid.x,t['shape'].centroid.y];r=path(pad['center'],z,pad['net'],objects,.25)
    if r is not None:r['target_via']=t['id'];break
   if r is None:break
   inputroutes.append(r);objects.append(route_object(r))
  if len(inputroutes)!=2:continue
  for frot in [0,90,180,270]:
   for fx,fy in [(oldcap['x']*.0254+dx,oldcap['y']*.0254+dy) for dx in [0,-.4,.4] for dy in [0,-.4,.4]]:
    fbody=body(pos[filterdes],fx,fy,frot)
    if fbody.distance(bodies)<.15 or fbody.distance(body(oldcap,x,y,rot))<.15:continue
    fpads=movedpads(filterdes,fx,fy,frot)
    if not clear(fpads,objects):continue
    candidateobjects=objects+fpads;froutes=[]
    for pad in fpads:
     targets=[q for q in candidateobjects if q['net']==pad['net'] and q['des']=='via' and q.get('id') in quiet];targets.sort(key=lambda q:Point(pad['center']).distance(q['shape']));r=None
     for t in targets[:1]:
      z=[t['shape'].centroid.x,t['shape'].centroid.y];r=path(pad['center'],z,pad['net'],candidateobjects)
      if r is not None:r['target_via']=t['id'];break
     if r is None:break
     froutes.append(r);candidateobjects.append(route_object(r))
    if len(froutes)==2:
     solved.append({'port':b//100,'input':{'des':inputdes,'id':components[inputdes]['id'],'x_mm':x,'y_mm':y,'rotation':rot,'routes':inputroutes},'filter':{'des':filterdes,'id':components[filterdes]['id'],'x_mm':fx,'y_mm':fy,'rotation':frot,'routes':froutes},'remove_lines':remove,'score':sum(r['length_mm'] for r in inputroutes+froutes)});break
   if solved:break
  if solved:break
 if solved:
  r=min(solved,key=lambda q:q['score']);plans.append(r);print('C'+str(b//100),'joint qualified',r['input']['x_mm'],r['input']['y_mm'],r['filter']['x_mm'],r['filter']['y_mm'],flush=True)
 else:failures.append(b//100);print('C'+str(b//100),'no full joint plan',flush=True)
(p/'c12_joint_input_filter_proposal.json').write_text(json.dumps({'plans':plans,'failures':failures,'status':'OFFLINE_NOT_APPLIED'},indent=2),encoding='utf-8')
