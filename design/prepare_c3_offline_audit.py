from pathlib import Path
p=Path('design');s=(p/'audit_c1_joint_vin_offline.py').read_text(encoding='utf-8').replace('copper_c_joint_astar_before.json','copper_c3_vin_before.json').replace('pcb_a_controller_vin.json','pcb_c2_controller_vin.json').replace('pads_a_controller_vin.json','pads_c2_controller_vin.json').replace('c1_complete_vin_joint_plan.json','c3_complete_vin_joint_plan.json').replace('c1_joint_vin_offline_verified.json','c3_joint_vin_offline_verified.json').replace('C1_','C3_')
for a,b in [('F801','F1001'),('U101','U301'),('Q101','Q301'),('Q102','Q302'),('Q103','Q303'),('C105','C305'),('C104','C304'),('C112','C312'),('L101','L301'),('J101','J301'),('R104','R304')]:s=s.replace(a,b)
before='for t in r[\'trims\']:'
extra="""bc=r['bypass'];oldbc=next(q for q in read('pcb_c2_controller_vin.json')['result']['components'] if q['des']==bc['des'])
for q in o:
 if q['des']==bc['des']:
  q['shape']=affinity.translate(affinity.rotate(q['shape'],bc['rotation']-oldbc['rotation'],origin=bc['old_xy']),bc['new_xy'][0]-bc['old_xy'][0],bc['new_xy'][1]-bc['old_xy'][1]);pt=affinity.translate(affinity.rotate(Point(q['center']),bc['rotation']-oldbc['rotation'],origin=bc['old_xy']),bc['new_xy'][0]-bc['old_xy'][0],bc['new_xy'][1]-bc['old_xy'][1]);q['center']=[pt.x,pt.y]
for v in r['extra_vias']:o.append({'des':'proposedvia','net':v['net'],'center':v['xy'],'layers':[1,2,15,16,17,18],'shape':Point(v['xy']).buffer(.25)})
"""
s=s.replace(before,extra+before)
s=s.replace("assert not bad,bad", """assert not bad,bad
# New bypass ground must reach the checked dedicated ground via.
gp=next(q for q in o if q['des']=='C305' and q.get('number')=='2');gv=r['extra_vias'][0]['xy'];ground=union_all([q['shape'] for q in o if q['net']=='GND' and 2 in q['layers']]);regions_g=[ground] if ground.geom_type=='Polygon' else list(ground.geoms);assert any(g.covers(Point(gp['center'])) and g.covers(Point(gv)) for g in regions_g)
""")
# Replace one-part body audit with all moved parts.
start=s.index("env=read('electrical_geometry_audit.json')")
end=s.index("(p/'c3_joint_vin_offline_verified.json')")
s=s[:start]+"""env=read('electrical_geometry_audit.json')['footprint_envelopes'];moves={r['cap']['des']:r['cap'],r['bypass']['des']:r['bypass']};sh=[]
for q in read('pcb_c2_controller_vin.json')['result']['components']:
 if q['layer']!=2:continue
 e=env.get(q['footprint']['uuid'])
 if not e:continue
 m=moves.get(q['des']);xy=m['new_xy'] if m else [q['x']*.0254,q['y']*.0254];rot=m['rotation'] if m else q['rotation'];g=affinity.translate(affinity.rotate(box(*e['bounds_mm']),rot,origin=(0,0)),*xy);sh.append((q['des'],g))
gaps=[]
for d,g in sh:
 if d in moves:
  nearby=sorted([(dd,g.distance(h)) for dd,h in sh if dd!=d],key=lambda t:t[1]);assert nearby[0][1]>.2,(d,nearby[:4]);gaps.append({'des':d,'nearest_gaps_mm':nearby[:4]})
"""+s[end:]
(p/'audit_c3_joint_vin_offline.py').write_text(s,encoding='utf-8')
