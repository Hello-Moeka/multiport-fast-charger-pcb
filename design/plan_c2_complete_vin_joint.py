from pathlib import Path
exec(Path('design/plan_a_bootstrap_vin.py').read_text(encoding='utf-8-sig').split('for r in rows:')[0])
from shapely import affinity
obs,state=load('copper_c2_vin_before.json','pcb_c1_controller_vin.json','pads_c1_controller_vin.json');j=read('c2_joint_astar_sources.json');assert j['plan'];rem=j['remove'];cap='C212';c=components[cap];old=[c['x']*.0254,c['y']*.0254];obs=[q for q in obs if q.get('id') not in rem];cp=[q for q in obs if q['des']==cap];obs=[q for q in obs if q['des']!=cap];newobs=[];trims=[]
for r in j['plan']:
 newobs.extend([{'net':r['net'],'des':'newvia','layers':[1,2,15,16,17,18],'shape':Point(r['via']).buffer(.25)},{'net':r['net'],'des':'newfill','layers':[1],'shape':LineString(r['path']).buffer(.08).buffer(.00254)}])
for q in obs:
 if q['des']!='fill' or q['net']!='C2_SW':continue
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
bstvia=min([v for v in state['vias'] if v['net']=='C2_BST'],key=lambda v:math.dist([v['x']*.0254,v['y']*.0254],[42.05042,29.85]));bstxy=[bstvia['x']*.0254,bstvia['y']*.0254];swvia=min([v for v in state['vias'] if v['net']=='C2_SW'],key=lambda v:math.dist([v['x']*.0254,v['y']*.0254],[41.25042,28.1]));swxy=[swvia['x']*.0254,swvia['y']*.0254];caps=[]
for ang in [0,90,180,270]:
 for x,y in [(x*.1,y*.1) for x in range(75,111) for y in range(275,316)]:
  target=[x+31.30042,y];qs=[];ls=[];bad=False
  for q in cp:
   g=affinity.translate(affinity.rotate(q['shape'],ang-c['rotation'],origin=old),target[0]-old[0],target[1]-old[1]);pt=affinity.translate(affinity.rotate(Point(q['center']),ang-c['rotation'],origin=old),target[0]-old[0],target[1]-old[1]);center=[pt.x,pt.y];via=bstxy if q['net']=='C2_BST' else swxy;line=LineString([center,via]).buffer(.09)
   if local_bad(g,q['net']) or local_bad(line,q['net']):bad=True;break
   qs.append(dict(q,shape=g,center=center));ls.append({'net':q['net'],'layer':2,'points':[center,via],'width_mm':.18})
  if bad:continue
  if LineString(ls[0]['points']).buffer(.09).distance(LineString(ls[1]['points']).buffer(.09))<.16:continue
  caps.append((math.dist(target,old)+sum(LineString(l['points']).length for l in ls)*.3,target,ang,qs,ls))
assert caps,'No bootstrap placement';caps.sort(key=lambda t:t[0]);_,target,angle,qs,lines=caps[0];obs+=qs;print('Bootstrap',target,angle,[(l['net'],LineString(l['points']).length) for l in lines],flush=True)
for l in lines:obs.append({'des':'newtrack','net':l['net'],'layers':[2],'shape':LineString(l['points']).buffer(.09)})
backblocks.clear()
# Rejoin existing remote GATE back segment, HG MOS-end via, and the already connected C105 supply via.
gate=r=next(r for r in j['plan'] if r['net']=='C2_GATE');gateend=[44.12542102,27.82499896];line={'net':'C2_GATE','layer':2,'points':[gate['via'],gateend],'width_mm':.18};assert not local_bad(LineString(line['points']).buffer(.09),'C2_GATE');lines.append(line);obs.append({'des':'newtrack','net':'C2_GATE','layers':[2],'shape':LineString(line['points']).buffer(.09)})
hg=next(r for r in j['plan'] if r['net']=='C2_HG');vin=next(r for r in j['plan'] if r['net']=='C2_VIN');fills=[]
for net,start,end,width,lys in [('C2_HG',hg['via'],[41.50041992,31.250001],.18,[17,18,15]),('C2_VIN',vin['via'],read('c12_input_bypass_plan.json')[1]['via'],.25,[18,17,15])]:
 f=None
 for ly in lys:
  try:f=route(net,ly,start,end,width);break
  except (ValueError,AssertionError):continue
 assert f,(net,'No remote route');fills.append(f);obs.append({'des':'newfill','net':net,'layers':[f['layer']],'shape':Polygon(f['polygon_mm']).buffer(.00254)});print(net,'remote',f['layer'],f['length_mm'],flush=True)
plan={'status':'OFFLINE_NOT_APPLIED','remove':rem,'cap':{'des':cap,'id':c['id'],'old_xy':old,'new_xy':target,'rotation':angle},'trims':trims,'sources':j['plan'],'lines':lines,'fills':fills};(p/'c2_complete_vin_joint_plan.json').write_text(json.dumps(plan,indent=2),encoding='utf-8');print('Qualified full C1 VIN joint proposal',[(t['layer'],t['area_retained']) for t in trims])
