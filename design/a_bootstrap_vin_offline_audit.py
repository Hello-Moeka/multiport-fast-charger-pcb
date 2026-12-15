import json,math
from pathlib import Path
from shapely import affinity,union_all
from shapely.geometry import Point,Polygon,LineString,box
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_vin_joint_before.json','pcb_a_vbus_controller.json','pads_a_vbus_controller.json');rows=read('a_bootstrap_vin_plan.json');cs={c['des']:c for c in read('pcb_a_vbus_controller.json')['result']['components']};envelopes=read('electrical_geometry_audit.json')['footprint_envelopes'];moves={};reports=[]
for r in rows:
 ground=next(x for x in o if x['des']==r['bypass']['des'] and x.get('number')=='2');removed=set(r['remove'])
 for l in state['lines']:
  if l['net']=='GND' and l['layer']==2 and any(ground['shape'].covers(Point(x*.0254,y*.0254)) for x,y in [(l['x1'],l['y1']),(l['x2'],l['y2'])]):removed.add(l['id'])
 o=[x for x in o if x.get('id') not in removed]
 for d,new,rot in [(r['cap'],r['new_xy'],r['rotation']),(r['bypass']['des'],r['bypass']['new_xy'],r['bypass']['rotation'])]:
  c=cs[d];old=[c['x']*.0254,c['y']*.0254];moves[d]=(new,rot)
  for q in o:
   if q['des']==d:
    q['shape']=affinity.translate(affinity.rotate(q['shape'],rot-c['rotation'],origin=old),new[0]-old[0],new[1]-old[1]);pt=affinity.translate(affinity.rotate(Point(q['center']),rot-c['rotation'],origin=old),new[0]-old[0],new[1]-old[1]);q['center']=[pt.x,pt.y]
 for t in r['trims']:next(q for q in o if q.get('id')==t['id'])['shape']=Polygon(t['polygon_mm']).buffer(.00254)
 for v in r['vias']:o.append({'des':'proposedvia','net':v['net'],'center':v['xy'],'layers':[1,2,15,16,17,18],'shape':Point(v['xy']).buffer(.25)})
 for l in r['lines']:o.append({'des':'proposedline','net':l['net'],'layers':[l['layer']],'shape':LineString(l['points']).buffer(l['width_mm']/2)})
 for a,b in zip(r['vin_stub'],r['vin_stub'][1:]):o.append({'des':'proposedline','net':r['port']+'_VIN','layers':[1],'shape':LineString([a,b]).buffer(.08)})
 for f in r['fills']:o.append({'des':'fill','net':f['net'],'id':'proposed '+r['port'],'layers':[f['layer']],'shape':Polygon(f['polygon_mm']).buffer(.00254)})
# Exact proposed topology check uses the same geometric disjoint-set procedure as native audits,
# but remains explicitly offline and does not substitute for a native DRC or readback.
src=(p/'verify_a_input_caps_relocated.py').read_text(encoding='utf-8');exec(src[src.index('def check('):src.index("check('MAIN_IN_RAW'")])
check('MAIN_IN_RAW',['J1401.3','F1401.1']);check('BUS_32V_FUSED',['F1401.2']+[d+'.1' for d in ['F801','F901','F1001','F1101','F1201','F1301']])
for b,fd in [(100,'F801'),(200,'F901'),(300,'F1001'),(400,'F1101'),(500,'F1201'),(600,'F1301')]:
 port=f'C{b//100}' if b<500 else f'A{b//100-4}';check(port+'_VIN',[fd+'.2',f'Q{b+1}.8',f'C{b+4}.1']+([f'U{b+1}.19',f'C{b+5}.1'] if b>=500 else []))
 check(port+'_VBUS',[f'Q{b+3 if b<500 else b+4}.1',f'J{b+1}.A4' if b<500 else f'J{b+1}.1']+([f'R{b+4}.1'] if b<500 else [f'U{b+1}.11']))
 if b>=500:
  check(port+'_SW',[f'U{b+1}.18',f'Q{b+1}.1',f'Q{b+2}.8',f'L{b+1}.1',f'C{b+12}.2']);check(port+'_BST',[f'U{b+1}.15',f'C{b+12}.1']);check(port+'_VDRV',[f'U{b+1}.14',f'C{b+11}.1'])
body=[];sh=[]
for c in cs.values():
 e=envelopes.get(c['footprint']['uuid'])
 if not e:continue
 xy,rot=moves.get(c['des'],([c['x']*.0254,c['y']*.0254],c['rotation']));g=affinity.translate(affinity.rotate(box(*e['bounds_mm']),rot,origin=(0,0)),*xy);sh.append((c['des'],c['layer'],g))
for d,l,g in sh:
 if d in moves:
  near=sorted([(q,g.distance(h)) for q,ll,h in sh if ll==l and q!=d],key=lambda x:x[1]);assert near[0][1]>.2,(d,near[:2]);body.append({'des':d,'nearest_body_gaps_mm':near[:4]})
bad=[]
for q in o:
 if q['des'] not in ['proposedline','proposedvia'] and q.get('id','') not in ['proposed A1','proposed A2']:continue
 for t in o:
  if q is t or q['net']==t['net'] or not set(q['layers'])&set(t['layers']):continue
  limit=.254 if 'fill' in [q['des'],t['des']] else .1524
  gap=q['shape'].distance(t['shape'])
  if gap<limit-1e-5:bad.append((q['net'],t['des'],t.get('number',t.get('id')),gap))
assert not bad,bad
result={'status':'OFFLINE_PROPOSAL_NOT_APPLIED','source_checkpoint':'six_port_96x96_a_vbus_controller.epro2','proposed_net_checks':reports,'body_checks':body,'proposed_spacing_conflicts':bad,'native_drc_pending':True};(p/'a_bootstrap_vin_offline_verified.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print('Offline topology',len(reports),'checks; body',len(body),'parts; new copper conflicts',len(bad))
