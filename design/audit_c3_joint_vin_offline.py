import json,math
from pathlib import Path
from shapely import affinity,union_all
from shapely.geometry import Point,Polygon,LineString,box
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_c3_vin_before.json','pcb_c2_controller_vin.json','pads_c2_controller_vin.json');r=read('c3_complete_vin_joint_plan.json');o=[q for q in o if q.get('id') not in r['remove']];c=r['cap'];oldc=next(q for q in read('pcb_c2_controller_vin.json')['result']['components'] if q['des']==c['des'])
for q in o:
 if q['des']==c['des']:
  q['shape']=affinity.translate(affinity.rotate(q['shape'],c['rotation']-oldc['rotation'],origin=c['old_xy']),c['new_xy'][0]-c['old_xy'][0],c['new_xy'][1]-c['old_xy'][1]);pt=affinity.translate(affinity.rotate(Point(q['center']),c['rotation']-oldc['rotation'],origin=c['old_xy']),c['new_xy'][0]-c['old_xy'][0],c['new_xy'][1]-c['old_xy'][1]);q['center']=[pt.x,pt.y]
bc=r['bypass'];oldbc=next(q for q in read('pcb_c2_controller_vin.json')['result']['components'] if q['des']==bc['des'])
for q in o:
 if q['des']==bc['des']:
  q['shape']=affinity.translate(affinity.rotate(q['shape'],bc['rotation']-oldbc['rotation'],origin=bc['old_xy']),bc['new_xy'][0]-bc['old_xy'][0],bc['new_xy'][1]-bc['old_xy'][1]);pt=affinity.translate(affinity.rotate(Point(q['center']),bc['rotation']-oldbc['rotation'],origin=bc['old_xy']),bc['new_xy'][0]-bc['old_xy'][0],bc['new_xy'][1]-bc['old_xy'][1]);q['center']=[pt.x,pt.y]
for v in r['extra_vias']:o.append({'des':'proposedvia','net':v['net'],'center':v['xy'],'layers':[1,2,15,16,17,18],'shape':Point(v['xy']).buffer(.25)})
for t in r['trims']:
 q=next(q for q in o if q.get('id')==t['id']);q['shape']=Polygon(t['polygon_mm']).buffer(.00254)
 for i,poly in enumerate(t['extra_polygons_mm']):o.append({'des':'fill','id':t['id']+'-piece'+str(i),'net':t['net'],'layers':[t['layer']],'shape':Polygon(poly).buffer(.00254)})
for s in r['sources']:
 o.extend([{'des':'proposedvia','net':s['net'],'center':s['via'],'layers':[1,2,15,16,17,18],'shape':Point(s['via']).buffer(.25)},{'des':'fill','id':s['net']+'-source','net':s['net'],'layers':[1],'shape':LineString(s['path']).buffer(.08).buffer(.00254)}])
for l in r['lines']:o.append({'des':'proposedline','net':l['net'],'layers':[l['layer']],'shape':LineString(l['points']).buffer(l['width_mm']/2)})
for f in r['fills']:o.append({'des':'fill','id':f['net']+'-remote','net':f['net'],'layers':[f['layer']],'shape':Polygon(f['polygon_mm']).buffer(.00254)})
reports=[];src=(p/'verify_a_input_caps_relocated.py').read_text(encoding='utf-8');exec(src[src.index('def check('):src.index("check('MAIN_IN_RAW'")])
check('C3_VIN',['F1001.2','U301.22','C305.1','C304.1','Q301.8']);check('C3_HG',['U301.21','Q301.4']);check('C3_GATE',['U301.23','Q303.4']);check('C3_BST',['U301.19','C312.1']);check('C3_SW',['U301.20','Q301.1','Q301.2','Q301.3','Q302.8','L301.1','C312.2'])
check('C3_VBUS',['Q303.1','J301.A4','R304.1'])
# All retained SW vias and every fill piece must remain in the same power component.
sw=[q for q in o if q['net']=='C3_SW'];regions={};parent={}
for ly in [1,2,15,16,17,18]:
 g=union_all([q['shape'].buffer(.00001) for q in sw if ly in q['layers']]);regions[ly]=[g] if g.geom_type=='Polygon' else list(g.geoms)
 for i,h in enumerate(regions[ly]):parent[(ly,i)]=(ly,i)
def find(k):
 while parent[k]!=k:parent[k]=parent[parent[k]];k=parent[k]
 return k
def node(ly,pt):
 k=[(ly,i) for i,g in enumerate(regions[ly]) if g.covers(Point(pt))];assert len(k)==1;return k[0]
for q in sw:
 if len(q['layers'])<2:continue
 pt=q.get('center') or [q['shape'].centroid.x,q['shape'].centroid.y];ks=[node(ly,pt) for ly in q['layers']]
 for k in ks[1:]:parent[find(k)]=find(ks[0])
root=next(q for q in sw if q['des']=='Q301' and q.get('number')=='1');master=find(node(1,root['center']))
assert all(find((ly,i))==master for ly,gg in regions.items() for i,g in enumerate(gg)), 'Floating SW region after cuts'
new=[q for q in o if q['des'] in ['proposedvia','proposedline'] or (q['des']=='fill' and q['id'].endswith(('-source','-remote')))];bad=[]
for q in new:
 for t in o:
  if q is t or q['net']==t['net'] or not set(q['layers'])&set(t['layers']):continue
  limit=.254 if t['des']=='fill' and t['id'] not in [s['net']+'-source' for s in r['sources']] else .1524
  gap=q['shape'].distance(t['shape'])
  if gap<limit-1e-5:bad.append((q['net'],t['des'],t.get('number',t.get('id')),gap))
assert not bad,bad
# New bypass ground must reach the checked dedicated ground via.
gp=next(q for q in o if q['des']=='C305' and q.get('number')=='2');gv=r['extra_vias'][0]['xy'];ground=union_all([q['shape'] for q in o if q['net']=='GND' and 2 in q['layers']]);regions_g=[ground] if ground.geom_type=='Polygon' else list(ground.geoms);assert any(g.covers(Point(gp['center'])) and g.covers(Point(gv)) for g in regions_g)

vias=[q for q in o if q['des'] in ['via','proposedvia']];holes=[]
for q in [q for q in new if q['des']=='proposedvia']:
 for t in vias:
  if q is t:continue
  a=q['center'];b=t.get('center') or [t['shape'].centroid.x,t['shape'].centroid.y]
  assert math.dist(a,b)>=.6-1e-5,('Hole to hole',q['net'],t.get('id'),math.dist(a,b))
env=read('electrical_geometry_audit.json')['footprint_envelopes'];moves={r['cap']['des']:r['cap'],r['bypass']['des']:r['bypass']};sh=[]
for q in read('pcb_c2_controller_vin.json')['result']['components']:
 if q['layer']!=2:continue
 e=env.get(q['footprint']['uuid'])
 if not e:continue
 m=moves.get(q['des']);xy=m['new_xy'] if m else [q['x']*.0254,q['y']*.0254];rot=m['rotation'] if m else q['rotation'];g=affinity.translate(affinity.rotate(box(*e['bounds_mm']),rot,origin=(0,0)),*xy);sh.append((q['des'],g))
gaps=[]
for d,g in sh:
 if d in moves:
  nearby=sorted([(dd,g.distance(h)) for dd,h in sh if dd!=d],key=lambda t:t[1]);assert nearby[0][1]>.2,(d,nearby[:4]);gaps.append({'des':d,'nearest_gaps_mm':nearby[:4]})
(p/'c3_joint_vin_offline_verified.json').write_text(json.dumps({'status':'OFFLINE_NOT_APPLIED','topology':reports,'all_SW_layer_regions_connected':True,'new_copper_conflicts':bad,'body_gaps':gaps[:4],'native_drc_pending':True},indent=2),encoding='utf-8');print('Offline passed',len(reports),'nets; all SW regions connected; body',gaps[:4])
