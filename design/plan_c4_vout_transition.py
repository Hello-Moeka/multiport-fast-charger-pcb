import json,math
from pathlib import Path
from shapely.geometry import Point,Polygon,LineString,box
from shapely import union_all
from copper_geometry import load
p=Path('design');o,state=load('copper_c123_vout_transition.json','pcb_c123_vout_transition.json','pads_c123_vout_transition.json')
net='C4_VOUT';vias=[[x,y] for x in [52.85,53.50] for y in [69.95,70.60]]
rp=next(q for q in o if q['des']=='R401' and q.get('number')=='1')
bridge=[rp['center'],[rp['center'][0],70.30],[52.85,70.30]]
fills=[{'net':net,'layer':2,'polygon_mm':list(LineString(bridge).buffer(.575,quad_segs=16).exterior.coords)},{'net':net,'layer':2,'polygon_mm':list(box(52.50,69.725,53.85,70.90).exterior.coords)},{'net':net,'layer':1,'polygon_mm':list(box(49.925,69.05,54.10,71.55).exterior.coords)}]
gid='ca826195c41635ef';old=next(q for q in o if q.get('id')==gid)
cut=union_all([Point(xy).buffer(.3+.265) for xy in vias]+[Polygon(f['polygon_mm']).buffer(.00254+.265) for f in fills if f['layer']==2])
# Trim source polygon, not its expanded stroke; retain native 0.2 mil boundary.
raw=old['shape'].buffer(-.00254);trim=raw.difference(cut)
pieces=[trim] if trim.geom_type=='Polygon' else list(trim.geoms)
assert all(not g.interiors for g in pieces),'Hole requires decomposition'
newground=[{'net':'GND','layers':[2],'shape':g.buffer(.00254),'des':'fill','id':'proposed_ground'} for g in pieces]
contacts=[q for q in o if q['net']=='GND' and 2 in q['layers'] and q.get('id')!=gid and q['shape'].intersects(old['shape'])]
oldreturn=union_all([q['shape'].buffer(.00001) for q in o if q['net']=='GND' and 2 in q['layers']])
newreturn=union_all([q['shape'].buffer(.00001) for q in o if q['net']=='GND' and 2 in q['layers'] and q.get('id')!=gid]+[q['shape'].buffer(.00001) for q in newground])
regions=lambda m:[m] if m.geom_type=='Polygon' else list(m.geoms)
anchors=[q['shape'].intersection(old['shape']).representative_point() for q in contacts]
for a in anchors:assert newreturn.covers(a),('Ground contact removed',a.x,a.y)
for i,a in enumerate(anchors):
 for b in anchors[i+1:]:
  if any(r.covers(a) and r.covers(b) for r in regions(oldreturn)):assert any(r.covers(a) and r.covers(b) for r in regions(newreturn)),'Ground return split'
proposed=[{'net':net,'layers':[1,2,15,16,17,18],'shape':Point(xy).buffer(.3),'des':'via','id':'proposed'} for xy in vias]+[{'net':net,'layers':[f['layer']],'shape':Polygon(f['polygon_mm']).buffer(.00254),'des':'fill','id':'proposed'} for f in fills]
bad=[]
for a in proposed:
 for q in [q for q in o if q.get('id')!=gid]+newground:
  if q['net']!=net and set(a['layers'])&set(q['layers']) and a['shape'].distance(q['shape'])<(.254 if a['des']=='fill' or q['des']=='fill' else .16)-1e-5:bad.append([a['des'],q['net'],q['des'],q.get('id',q.get('number'))])
for xy in vias:
 for v in state['vias']:assert math.dist(xy,[v['x']*.0254,v['y']*.0254])>=.61
assert not bad,bad
o=[q for q in o if q.get('id')!=gid]+newground+proposed
reports=[];src=(p/'verify_a_input_caps_relocated.py').read_text(encoding='utf-8');exec(src[src.index('def check('):src.index("check('MAIN_IN_RAW'")]);check(net,['L401.2','R401.1','C406.1','C407.1','C408.1'])
planned_fills=fills;obs=o;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));src=(p/'audit_six_kelvin_pair_pickups.py').read_text(encoding='utf-8');src=src[src.index('plans=read('):].replace('six_kelvin_pair_pickup_audit.json','c4_vout_offline_kelvin_audit.json');exec(src);fills=planned_fills
plan={'net':net,'vias':vias,'fills':fills,'trim_ground_id':gid,'ground_polygons_mm':[list(g.exterior.coords) for g in pieces],'preserved_back_ground_contact_count':len(contacts),'ground_area_before_mm2':old['shape'].area,'ground_area_after_mm2':sum(q['shape'].area for q in newground),'verified':reports,'short_neck_width_mm':1.15,'short_neck_length_mm':LineString(bridge).length}
(p/'c4_vout_transition_qualified.json').write_text(json.dumps(plan,indent=2),encoding='utf-8');print('C4 qualified; preserved',len(contacts),'back ground contacts;',len(pieces),'ground regions')
