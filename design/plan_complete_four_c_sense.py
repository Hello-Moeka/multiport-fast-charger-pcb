from pathlib import Path
exec(Path('design/plan_a_bootstrap_vin.py').read_text(encoding='utf-8-sig').split('for r in rows:')[0])
from shapely.ops import nearest_points
obs,state=load('copper_c_sense_before.json','pcb_c4_controller_vin.json','pads_c4_controller_vin.json');rows=[];remove=[];gate_lines=[];trims=[]
def margin(q):return .16 if q['des']!='fill' or q['net'].endswith(('_HG','_GATE','_VBUS_SENSE','_NTC')) else .254
for b,dx in [(300,0),(400,31.30042)]:
 net=f'C{b//100}_GATE';ids=[l['id'] for l in state['lines'] if l['net']==net and l['layer']==2];remove+=ids;obs=[q for q in obs if q.get('id') not in ids];pts=[[11.125+dx,61.69936],[11.64999956+dx,61.12500094]];g=LineString(pts).buffer(.09);assert all(g.distance(q['shape'])>=margin(q) for q in obs if q['net']!=net and 2 in q['layers']);gate_lines.append({'net':net,'layer':2,'points':pts,'width_mm':.18});obs.append({'net':net,'des':'newtrack','layers':[2],'shape':g})
top=read('four_c_sense_top_proposal.json')
for b in [100,200,300,400]:
 net=f'C{b//100}_VBUS_SENSE';pin=next(q for q in obs if q['des']==f'U{b+1}' and q.get('number')=='24');rp=next(q for q in obs if q['des']==f'R{b+4}' and q.get('number')=='2');candidates=[];foreign=[q for q in obs if q['net']!=net];end=rp['center'];near=[q for q in foreign if q['shape'].distance(Point(end))<5];vb=union_all([q['shape'].buffer(.25+margin(q)+.008) for q in near]);lb=union_all([q['shape'].buffer(.09+margin(q)+.008) for q in near if 2 in q['layers']])
 if b<300:
  r=top[b//100-1];via=r['via'];pts=r['top_path'];polygon=r['top_polygon_mm'];stub=r['resistor_stub'];vias=[{'net':net,'xy':via}];paths=[]
 else:
  src=[11.89+(31.30042 if b==400 else 0),61.75];pts=[pin['center'],src];g=LineString(pts).buffer(.08).buffer(.00254);vs=Point(src).buffer(.25)
  assert all(vs.distance(q['shape'])>=margin(q)-1e-5 for q in foreign),('source via',net)
  assert all(g.distance(q['shape'])>=margin(q)-1e-5 for q in foreign if 1 in q['layers']),('source stub',net)
  assert Point(src).buffer(.15).distance(pin['shape'])>.04,(net,'hole must be outside pin pad')
  for dx,dy in [(x*.05,y*.05) for x in range(-45,46) for y in range(-45,46)]:
   xy=[end[0]+dx,end[1]+dy]
   if vb.covers(Point(xy)) or Point(xy).buffer(.25).distance(rp['shape'])<.1 or LineString([xy,end]).intersects(lb):continue
   if any(math.dist(xy,[v['x']*.0254,v['y']*.0254])<.61 for v in state['vias']):continue
   candidates.append(xy)
  candidates.sort(key=lambda xy:math.dist(xy,end));assert candidates
  paths=[];via=None
  for vv in candidates[:30]:
   for ly in [17,18,15]:
    try:f=route(net,ly,src,vv,.18);via=vv;paths=[f];break
    except (ValueError,AssertionError):continue
   if via:break
  assert via,(net,'no inner route');stub=[via,end];polygon=list(LineString(pts).buffer(.08).exterior.coords);vias=[{'net':net,'xy':src},{'net':net,'xy':via}]
 g=Polygon(polygon).buffer(.00254);cut=LineString(pts).buffer(.342);port=f'C{b//100}'
 for q in obs:
  if q['des']!='fill' or q['net']!=port+'_SW' or q['layers']!=[1] or g.distance(q['shape'])>=.254:continue
  old=q['shape'];shape=old.difference(cut);pieces=[shape] if shape.geom_type=='Polygon' else list(shape.geoms);pieces=[g for g in pieces if g.area>.05];assert pieces and all(g.geom_type=='Polygon' and g.is_valid and not g.interiors for g in pieces);pieces.sort(key=lambda x:x.area,reverse=True);q['shape']=union_all(pieces).buffer(.00254);trims.append({'id':q['id'],'net':q['net'],'layer':1,'polygon_mm':list(pieces[0].exterior.coords),'extra_polygons_mm':[list(g.exterior.coords) for g in pieces[1:]],'retained_area':sum(g.area for g in pieces)/old.area})
 bad=[]
 for shape,layers,kind in [(g,[1],'top'),(LineString(stub).buffer(.09),[2],'back')]+[(Point(v['xy']).buffer(.25),[1,2,15,16,17,18],'via') for v in vias]:
  for q in obs:
   if q['net']!=net and set(layers)&set(q['layers']) and shape.distance(q['shape'])<margin(q)-1e-5:bad.append((kind,q['net'],q['des'],q.get('id',q.get('number')),shape.distance(q['shape'])))
 assert not bad,bad
 r={'net':net,'top_polygon_mm':polygon,'top_path':pts,'vias':vias,'stub':stub,'paths':paths};rows.append(r);obs.append({'des':'newfill','net':net,'layers':[1],'shape':g});obs.append({'des':'newtrack','net':net,'layers':[2],'shape':LineString(stub).buffer(.09)})
 for v in vias:obs.append({'des':'newvia','net':net,'center':v['xy'],'layers':[1,2,15,16,17,18],'shape':Point(v['xy']).buffer(.25)})
 for f in paths:obs.append({'des':'newfill','net':net,'layers':[f['layer']],'shape':Polygon(f['polygon_mm']).buffer(.00254)})
 print(net,'qualified',len(vias),'vias','top',LineString(pts).length,'inner',sum(f['length_mm'] for f in paths),flush=True)
(p/'complete_four_c_sense_plan.json').write_text(json.dumps({'status':'OFFLINE_NOT_APPLIED','remove':remove,'gate_lines':gate_lines,'trims':trims,'rows':rows},indent=2),encoding='utf-8')
