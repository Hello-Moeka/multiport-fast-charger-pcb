from pathlib import Path
exec(Path('design/plan_a_bootstrap_vin.py').read_text(encoding='utf-8-sig').split('for r in rows:')[0])
from shapely import affinity
obs,state=load('copper_c4_vin_before.json','pcb_c3_controller_vin.json','pads_c3_controller_vin.json');j=read('c4_joint_astar_sources.json');assert j['plan'];rem=j['remove'];cap='C412';c=components[cap];old=[c['x']*.0254,c['y']*.0254];obs=[q for q in obs if q.get('id') not in rem];cp=[q for q in obs if q['des']==cap];obs=[q for q in obs if q['des']!=cap];newobs=[];trims=[]
for r in j['plan']:
 newobs.extend([{'net':r['net'],'des':'newvia','layers':[1,2,15,16,17,18],'shape':Point(r['via']).buffer(.25)},{'net':r['net'],'des':'newfill','layers':[1],'shape':LineString(r['path']).buffer(.08).buffer(.00254)}])
for q in obs:
 if q['des']!='fill' or q['net']!='C4_SW':continue
 oldsw=q['shape'];cuts=[]
 for r in j['plan']:
  via=Point(r['via']);circle=via.buffer(.512,quad_segs=64)
  if oldsw.intersects(circle):
   edge=nearest_points(via,oldsw.exterior)[1];cuts.append(circle.union(LineString([r['via'],[edge.x,edge.y]]).buffer(.08,quad_segs=32)))
  if 1 in q['layers']:cuts.append(LineString(r['path']).buffer(.342,quad_segs=64))
 if not cuts:continue
 shape=oldsw.difference(union_all(cuts));pieces=[shape] if shape.geom_type=='Polygon' else list(shape.geoms);pieces=[g for g in pieces if g.area>.02];assert pieces and all(g.geom_type=='Polygon' and not g.interiors and g.is_valid for g in pieces),(q['id'],'unsupported hole',shape.geom_type);shape=union_all(pieces)
 contacts=[t for t in obs if t is not q and t['net']==q['net'] and set(t['layers'])&set(q['layers']) and oldsw.intersects(t['shape'])];lost=[t.get('id',t.get('number')) for t in contacts if not shape.buffer(.00254).intersects(t['shape'])]
 q['shape']=shape.buffer(.00254);pieces.sort(key=lambda g:g.area,reverse=True);trims.append({'id':q['id'],'net':q['net'],'layer':q['layers'][0],'polygon_mm':list(pieces[0].exterior.coords),'extra_polygons_mm':[list(g.exterior.coords) for g in pieces[1:]],'area_retained':shape.area/oldsw.area,'contacts':len(contacts),'individual_contacts_removed_needing_full_topology_audit':lost})
for q in newobs:
 f=failures(q['shape'],q['layers'],q['net'],'line' if q['des']=='newfill' else 'via');
 # Local fine-pitch fixed signal fills follow the existing 0.152mm rule.
 f=[t for t in f if not(t[0]!='fill' and t[-1]>=.1524)];assert not f,('new source',q['net'],f)
obs+=newobs
backblocks={}
def local_bad(g,net):
 if net not in backblocks:backblocks[net]=union_all([q['shape'].buffer(.254 if q['des']=='fill' else .16) for q in obs if q['net']!=net and 2 in q['layers']])
 return g.intersects(backblocks[net])
bstvia=min([v for v in state['vias'] if v['net']=='C4_BST'],key=lambda v:math.dist([v['x']*.0254,v['y']*.0254],[42.05042,64.09936]));bstxy=[bstvia['x']*.0254,bstvia['y']*.0254];swvia=min([v for v in state['vias'] if v['net']=='C4_SW'],key=lambda v:math.dist([v['x']*.0254,v['y']*.0254],[41.25042,62.34936]));swxy=[swvia['x']*.0254,swvia['y']*.0254];caps=[]
for ang in [0,90,180,270]:
 for x,y in [(x*.1,y*.1) for x in range(75,111) for y in range(275,316)]:
  target=[x+31.30042,y+34.24936];qs=[];ls=[];bad=False
  for q in cp:
   g=affinity.translate(affinity.rotate(q['shape'],ang-c['rotation'],origin=old),target[0]-old[0],target[1]-old[1]);pt=affinity.translate(affinity.rotate(Point(q['center']),ang-c['rotation'],origin=old),target[0]-old[0],target[1]-old[1]);center=[pt.x,pt.y];via=bstxy if q['net']=='C4_BST' else swxy;line=LineString([center,via]).buffer(.09)
   if local_bad(g,q['net']) or local_bad(line,q['net']):bad=True;break
   qs.append(dict(q,shape=g,center=center));ls.append({'net':q['net'],'layer':2,'points':[center,via],'width_mm':.18})
  if bad:continue
  if LineString(ls[0]['points']).buffer(.09).distance(LineString(ls[1]['points']).buffer(.09))<.16:continue
  caps.append((math.dist(target,old)+sum(LineString(l['points']).length for l in ls)*.3,target,ang,qs,ls))
assert caps,'No bootstrap placement';caps.sort(key=lambda t:t[0]);_,target,angle,qs,lines=caps[0];obs+=qs;print('Bootstrap',target,angle,[(l['net'],LineString(l['points']).length) for l in lines],flush=True)
for l in lines:obs.append({'des':'newtrack','net':l['net'],'layers':[2],'shape':LineString(l['points']).buffer(.09)})
backblocks.clear()
# Rejoin existing remote GATE back segment, HG MOS-end via, and the already connected C105 supply via.
gate=r=next(r for r in j['plan'] if r['net']=='C4_GATE');gateend=[42.95041956,61.87499944];line={'net':'C4_GATE','layer':2,'points':[gate['via'],gateend],'width_mm':.18};assert not local_bad(LineString(line['points']).buffer(.09),'C4_GATE');lines.append(line);obs.append({'des':'newtrack','net':'C4_GATE','layers':[2],'shape':LineString(line['points']).buffer(.09)})

hg=next(r for r in j['plan'] if r['net']=='C4_HG');vin=next(r for r in j['plan'] if r['net']=='C4_VIN');bc=components['C405'];bold=[bc['x']*.0254,bc['y']*.0254];pads=[q for q in obs if q['des']=='C405'];gnd=next(q for q in pads if q['net']=='GND');grounds=[]
for l in state['lines']:
 if l['net']=='GND' and l['layer']==2 and any(gnd['shape'].covers(Point(x*.0254,y*.0254)) for x,y in [(l['x1'],l['y1']),(l['x2'],l['y2'])]):grounds.append(l['id'])
rem+=grounds;obs=[q for q in obs if q['des']!='C405' and q.get('id') not in grounds];blocks={n:union_all([q['shape'].buffer(.254 if q['des']=='fill' else .16) for q in obs if q['net']!=n and 2 in q['layers']]) for n in ['C4_VIN','GND']}
env=read('electrical_geometry_audit.json')['footprint_envelopes'];cs=read('pcb_c3_controller_vin.json')['result']['components'];bodies=[]
from shapely.geometry import box
for q in cs:
 if q['layer']!=2 or q['des']=='C405':continue
 e=env.get(q['footprint']['uuid'])
 if not e:continue
 pos=target if q['des']=='C412' else [q['x']*.0254,q['y']*.0254];rot=angle if q['des']=='C412' else q['rotation'];body=affinity.translate(affinity.rotate(box(*e['bounds_mm']),rot,origin=(0,0)),*pos);bodies.append(body)
bodyblock=union_all([b.buffer(.2) for b in bodies]);eb=env[bc['footprint']['uuid']]['bounds_mm'];rank=[]
for rot in [0,90,180,270]:
 for x,y in [(x*.1,y*.1) for x in range(105,151) for y in range(600,641)]:
  center=[x+31.30042,y];body=affinity.translate(affinity.rotate(box(*eb),rot,origin=(0,0)),*center)
  if body.intersects(bodyblock):continue
  bpads=[];bad=False
  for q in pads:
   shape=affinity.translate(affinity.rotate(q['shape'],rot-bc['rotation'],origin=bold),center[0]-bold[0],center[1]-bold[1]);pt=affinity.translate(affinity.rotate(Point(q['center']),rot-bc['rotation'],origin=bold),center[0]-bold[0],center[1]-bold[1]);bpads.append(dict(q,shape=shape,center=[pt.x,pt.y]))
   if shape.intersects(blocks[q['net']]):bad=True;break
  if bad:continue
  bp=next(q for q in bpads if q['net']=='C4_VIN');line=LineString([vin['via'],bp['center']]).buffer(.125)
  if line.intersects(blocks['C4_VIN']) or line.distance(next(q for q in bpads if q['net']=='GND')['shape'])<.16:continue
  if Point(vin['via']).buffer(.25).distance(bp['shape'])<.1:continue
  rank.append((math.dist(center,bold)+LineString([vin['via'],bp['center']]).length*.3,center,rot,bpads))
assert rank,'No C405 relocation';rank.sort(key=lambda t:t[0]);_,bnew,brot,bpads=rank[0];obs+=bpads;bp=next(q for q in bpads if q['net']=='C4_VIN');gp=next(q for q in bpads if q['net']=='GND');print('C405 proposed',bnew,brot,'move',math.dist(bnew,bold),flush=True)
line={'net':'C4_VIN','layer':2,'points':[vin['via'],bp['center']],'width_mm':.25};lines.append(line);obs.append({'des':'newtrack','net':'C4_VIN','layers':[2],'shape':LineString(line['points']).buffer(.125)})
# Dedicated ground via outside the capacitor pad, avoiding all same-net existing drills too.
foreign=[q for q in obs if q['net']!='GND'];vb=union_all([q['shape'].buffer(.25+(.254 if q['des']=='fill' else .16)+.006) for q in foreign]);lb=union_all([q['shape'].buffer(.125+(.254 if q['des']=='fill' else .16)+.006) for q in foreign if 2 in q['layers']]);groundvias=[]
existingvias=[q for q in obs if q['des'] in ['via','newvia']]
controller=next(q for q in cs if q['des']=='U401');ce=env[controller['footprint']['uuid']]['body_bounds_mm'];controller_body=affinity.translate(affinity.rotate(box(*ce),controller['rotation'],origin=(0,0)),controller['x']*.0254,controller['y']*.0254)
for dx,dy in [(x*.1,y*.1) for x in range(-30,31) for y in range(-30,31) if x*x+y*y>=100]:
 xy=[gp['center'][0]+dx,gp['center'][1]+dy]
 if Point(xy).buffer(.25).intersects(controller_body.buffer(.2)):continue
 if vb.covers(Point(xy)) or Point(xy).buffer(.25).distance(gp['shape'])<.1:continue
 if any(math.dist(xy,q.get('center') or [q['shape'].centroid.x,q['shape'].centroid.y])<.61 for q in existingvias):continue
 groundvias.append(xy)
assert groundvias,'No C405 ground via';groundvias.sort(key=lambda xy:math.dist(xy,gp['center']));gf=None
for gxy in groundvias[:30]:
 try:gf=route('GND',2,gxy,gp['center'],.25);break
 except (ValueError,AssertionError):continue
assert gf,'No C405 ground return route';extra_vias=[{'net':'GND','xy':gxy}];obs.append({'des':'newfill','net':'GND','layers':[2],'shape':Polygon(gf['polygon_mm']).buffer(.00254)});obs.append({'des':'newvia','net':'GND','center':gxy,'layers':[1,2,15,16,17,18],'shape':Point(gxy).buffer(.25)});print('C405 ground',gxy,'length',gf['length_mm'],flush=True)
own=union_all([q['shape'] for q in obs if q['net']=='C4_VIN' and q['des'] not in ['newvia','newtrack','newfill'] and 18 in q['layers']]);ep=nearest_points(Point(vin['via']),own.buffer(-.15))[1];fills=[gf]
for net,start,end,width,lys in [('C4_HG',hg['via'],[41.50041992,65.50000108],.18,[17,18,15]),('C4_VIN',vin['via'],[ep.x,ep.y],.25,[18,17,15])]:
 f=None
 for ly in lys:
  try:f=route(net,ly,start,end,width);break
  except (ValueError,AssertionError):continue
 assert f,(net,'No remote route');fills.append(f);obs.append({'des':'newfill','net':net,'layers':[f['layer']],'shape':Polygon(f['polygon_mm']).buffer(.00254)});print(net,'remote',f['layer'],f['length_mm'],flush=True)
plan={'status':'OFFLINE_NOT_APPLIED','remove':rem,'cap':{'des':cap,'id':c['id'],'old_xy':old,'new_xy':target,'rotation':angle},'bypass':{'des':'C405','id':bc['id'],'old_xy':bold,'new_xy':bnew,'rotation':brot},'extra_vias':extra_vias,'trims':trims,'sources':j['plan'],'lines':lines,'fills':fills};(p/'c4_complete_vin_joint_plan.json').write_text(json.dumps(plan,indent=2),encoding='utf-8');print('Qualified C3 VIN and bypass proposal')
