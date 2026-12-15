hg=next(r for r in j['plan'] if r['net']=='C3_HG');vin=next(r for r in j['plan'] if r['net']=='C3_VIN');bc=components['C305'];bold=[bc['x']*.0254,bc['y']*.0254];pads=[q for q in obs if q['des']=='C305'];gnd=next(q for q in pads if q['net']=='GND');grounds=[]
for l in state['lines']:
 if l['net']=='GND' and l['layer']==2 and any(gnd['shape'].covers(Point(x*.0254,y*.0254)) for x,y in [(l['x1'],l['y1']),(l['x2'],l['y2'])]):grounds.append(l['id'])
rem+=grounds;obs=[q for q in obs if q['des']!='C305' and q.get('id') not in grounds];blocks={n:union_all([q['shape'].buffer(.254 if q['des']=='fill' else .16) for q in obs if q['net']!=n and 2 in q['layers']]) for n in ['C3_VIN','GND']}
env=read('electrical_geometry_audit.json')['footprint_envelopes'];cs=read('pcb_c2_controller_vin.json')['result']['components'];bodies=[]
from shapely.geometry import box
for q in cs:
 if q['layer']!=2 or q['des']=='C305':continue
 e=env.get(q['footprint']['uuid'])
 if not e:continue
 pos=target if q['des']=='C312' else [q['x']*.0254,q['y']*.0254];rot=angle if q['des']=='C312' else q['rotation'];body=affinity.translate(affinity.rotate(box(*e['bounds_mm']),rot,origin=(0,0)),*pos);bodies.append(body)
bodyblock=union_all([b.buffer(.2) for b in bodies]);eb=env[bc['footprint']['uuid']]['bounds_mm'];rank=[]
for rot in [0,90,180,270]:
 for x,y in [(x*.1,y*.1) for x in range(105,151) for y in range(600,641)]:
  center=[x,y];body=affinity.translate(affinity.rotate(box(*eb),rot,origin=(0,0)),*center)
  if body.intersects(bodyblock):continue
  bpads=[];bad=False
  for q in pads:
   shape=affinity.translate(affinity.rotate(q['shape'],rot-bc['rotation'],origin=bold),center[0]-bold[0],center[1]-bold[1]);pt=affinity.translate(affinity.rotate(Point(q['center']),rot-bc['rotation'],origin=bold),center[0]-bold[0],center[1]-bold[1]);bpads.append(dict(q,shape=shape,center=[pt.x,pt.y]))
   if shape.intersects(blocks[q['net']]):bad=True;break
  if bad:continue
  bp=next(q for q in bpads if q['net']=='C3_VIN');line=LineString([vin['via'],bp['center']]).buffer(.125)
  if line.intersects(blocks['C3_VIN']) or line.distance(next(q for q in bpads if q['net']=='GND')['shape'])<.16:continue
  if Point(vin['via']).buffer(.25).distance(bp['shape'])<.1:continue
  rank.append((math.dist(center,bold)+LineString([vin['via'],bp['center']]).length*.3,center,rot,bpads))
assert rank,'No C305 relocation';rank.sort(key=lambda t:t[0]);_,bnew,brot,bpads=rank[0];obs+=bpads;bp=next(q for q in bpads if q['net']=='C3_VIN');gp=next(q for q in bpads if q['net']=='GND');print('C305 proposed',bnew,brot,'move',math.dist(bnew,bold),flush=True)
line={'net':'C3_VIN','layer':2,'points':[vin['via'],bp['center']],'width_mm':.25};lines.append(line);obs.append({'des':'newtrack','net':'C3_VIN','layers':[2],'shape':LineString(line['points']).buffer(.125)})
# Dedicated ground via outside the capacitor pad, avoiding all same-net existing drills too.
foreign=[q for q in obs if q['net']!='GND'];vb=union_all([q['shape'].buffer(.25+(.254 if q['des']=='fill' else .16)+.006) for q in foreign]);lb=union_all([q['shape'].buffer(.125+(.254 if q['des']=='fill' else .16)+.006) for q in foreign if 2 in q['layers']]);groundvias=[]
existingvias=[q for q in obs if q['des'] in ['via','newvia']]
controller=next(q for q in cs if q['des']=='U301');ce=env[controller['footprint']['uuid']]['body_bounds_mm'];controller_body=affinity.translate(affinity.rotate(box(*ce),controller['rotation'],origin=(0,0)),controller['x']*.0254,controller['y']*.0254)
for dx,dy in [(x*.1,y*.1) for x in range(-30,31) for y in range(-30,31) if x*x+y*y>=100]:
 xy=[gp['center'][0]+dx,gp['center'][1]+dy]
 if Point(xy).buffer(.25).intersects(controller_body.buffer(.2)):continue
 if vb.covers(Point(xy)) or Point(xy).buffer(.25).distance(gp['shape'])<.1:continue
 if any(math.dist(xy,q.get('center') or [q['shape'].centroid.x,q['shape'].centroid.y])<.61 for q in existingvias):continue
 groundvias.append(xy)
assert groundvias,'No C305 ground via';groundvias.sort(key=lambda xy:math.dist(xy,gp['center']));gf=None
for gxy in groundvias[:30]:
 try:gf=route('GND',2,gxy,gp['center'],.25);break
 except (ValueError,AssertionError):continue
assert gf,'No C305 ground return route';extra_vias=[{'net':'GND','xy':gxy}];obs.append({'des':'newfill','net':'GND','layers':[2],'shape':Polygon(gf['polygon_mm']).buffer(.00254)});obs.append({'des':'newvia','net':'GND','center':gxy,'layers':[1,2,15,16,17,18],'shape':Point(gxy).buffer(.25)});print('C305 ground',gxy,'length',gf['length_mm'],flush=True)
own=union_all([q['shape'] for q in obs if q['net']=='C3_VIN' and q['des'] not in ['newvia','newtrack','newfill'] and 18 in q['layers']]);ep=nearest_points(Point(vin['via']),own.buffer(-.15))[1];fills=[gf]
for net,start,end,width,lys in [('C3_HG',hg['via'],[10.19999992,65.50000108],.18,[17,18,15]),('C3_VIN',vin['via'],[ep.x,ep.y],.25,[18,17,15])]:
 f=None
 for ly in lys:
  try:f=route(net,ly,start,end,width);break
  except (ValueError,AssertionError):continue
 assert f,(net,'No remote route');fills.append(f);obs.append({'des':'newfill','net':net,'layers':[f['layer']],'shape':Polygon(f['polygon_mm']).buffer(.00254)});print(net,'remote',f['layer'],f['length_mm'],flush=True)
plan={'status':'OFFLINE_NOT_APPLIED','remove':rem,'cap':{'des':cap,'id':c['id'],'old_xy':old,'new_xy':target,'rotation':angle},'bypass':{'des':'C305','id':bc['id'],'old_xy':bold,'new_xy':bnew,'rotation':brot},'extra_vias':extra_vias,'trims':trims,'sources':j['plan'],'lines':lines,'fills':fills};(p/'c3_complete_vin_joint_plan.json').write_text(json.dumps(plan,indent=2),encoding='utf-8');print('Qualified C3 VIN and bypass proposal')
