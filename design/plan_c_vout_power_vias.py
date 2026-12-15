import json,math
from pathlib import Path
from shapely.geometry import Point,Polygon,box
from shapely.geometry import LineString
from shapely import affinity,union_all
from copper_geometry import load
p=Path('design');o,state=load('copper_pre_output_before.json','pcb_four_c_sense_complete.json','pads_four_c_sense_complete.json');plans=[];allbad=[]
for b in [100,200,300,400]:
 net=f'C{b//100}_VOUT';dx=31.30042 if b in [200,400] else 0;dy=34.24936 if b>=300 else 0;vias=[[x+dx,y+dy] for x in [17.4,18.05,18.7,19.35] for y in [33.1,33.75]];fills=[{'net':net,'layer':2,'polygon_mm':list(affinity.translate(box(17.1,32.75,19.65,34.60),dx,dy).exterior.coords)},{'net':net,'layer':1,'polygon_mm':list(affinity.translate(box(17.1,32.75,20.70,35.40),dx,dy).exterior.coords)}];bad=[]
 for g,layers,kind in [(Point(xy).buffer(.3),[1,2,15,16,17,18],'via') for xy in vias]+[(Polygon(f['polygon_mm']).buffer(.00254),[f['layer']],'fill') for f in fills]:
  for q in o:
   if q['net']!=net and set(layers)&set(q['layers']) and g.distance(q['shape'])<(.254 if kind=='fill' or q['des']=='fill' else .16)-1e-5:bad.append([kind,q['net'],q['des'],q.get('id',q.get('number')),g.distance(q['shape'])])
 for xy in vias:
  for v in state['vias']:
   if math.dist(xy,[v['x']*.0254,v['y']*.0254])<.61:bad.append(['hole',v['id']])
 plans.append({'net':net,'vias':vias,'fills':fills,'conflicts':bad,'layer_transition_current_allowance_A':5,'via_diameter_mm':.6,'via_drill_mm':.3});print(net,'qualified' if not bad else 'conflicts',bad);allbad+=bad
(p/'c_vout_power_via_proposal.json').write_text(json.dumps({'status':'OFFLINE_NOT_APPLIED','plans':plans,'conflicts':allbad},indent=2),encoding='utf-8')
if plans[-1]['conflicts']:
 net='C4_VOUT';dx=31.30042;dy=34.24936
 for shift in [-.65,-1.3,-1.95,-2.6]:
  vias=[[x+dx,y+dy+shift] for x in [17.4,18.05,18.7,19.35] for y in [33.1,33.75]];fills=[{'net':net,'layer':2,'polygon_mm':list(affinity.translate(box(17.1,32.75+shift,19.65,34.60),dx,dy).exterior.coords)},{'net':net,'layer':1,'polygon_mm':list(affinity.translate(box(17.1,32.75+shift,20.70,35.40),dx,dy).exterior.coords)}];bad=[]
  for g,layers,kind in [(Point(xy).buffer(.3),[1,2,15,16,17,18],'via') for xy in vias]+[(Polygon(f['polygon_mm']).buffer(.00254),[f['layer']],'fill') for f in fills]:
   for q in o:
    if q['net']!=net and set(layers)&set(q['layers']) and g.distance(q['shape'])<(.254 if kind=='fill' or q['des']=='fill' else .16)-1e-5:bad.append([kind,q['net'],q['des'],q.get('id',q.get('number')),g.distance(q['shape'])])
  for xy in vias:
   for v in state['vias']:
    if math.dist(xy,[v['x']*.0254,v['y']*.0254])<.61:bad.append(['hole',v['id']])
  print('C4 shifted field',shift,'conflicts',len(bad))
  if not bad:
   plans[-1].update(vias=vias,fills=fills,conflicts=[],field_y_shift_mm=shift);break
 allbad=[x for r in plans for x in r['conflicts']];(p/'c_vout_power_via_proposal.json').write_text(json.dumps({'status':'OFFLINE_NOT_APPLIED','plans':plans,'conflicts':allbad},indent=2),encoding='utf-8')
if plans[-1]['conflicts']:
 net='C4_VOUT';vias=[[x,y] for x in [52.85,53.50] for y in [69.95,70.60]];rp=next(q for q in o if q['des']=='R401' and q.get('number')=='1');bridge=[rp['center'],[rp['center'][0],70.30],[52.85,70.30]];fills=[{'net':net,'layer':2,'polygon_mm':list(LineString(bridge).buffer(.575,quad_segs=32).exterior.coords)},{'net':net,'layer':2,'polygon_mm':list(box(52.50,69.725,53.85,70.90).exterior.coords)},{'net':net,'layer':1,'polygon_mm':list(box(49.925,69.05,54.10,71.55).exterior.coords)}];bad=[]
 for g,layers,kind in [(Point(xy).buffer(.3),[1,2,15,16,17,18],'via') for xy in vias]+[(Polygon(f['polygon_mm']).buffer(.00254),[f['layer']],'fill') for f in fills]:
  for q in o:
   if q['net']!=net and set(layers)&set(q['layers']) and g.distance(q['shape'])<(.254 if kind=='fill' or q['des']=='fill' else .16)-1e-5:bad.append([kind,q['net'],q['des'],q.get('id',q.get('number')),g.distance(q['shape'])])
 for xy in vias:
  for v in state['vias']:
   if math.dist(xy,[v['x']*.0254,v['y']*.0254])<.61:bad.append(['hole',v['id']])
 print('C4 right-side transition conflicts',bad)
 if not bad:plans[-1].update(vias=vias,fills=fills,conflicts=[],short_neck_width_mm=1.15,short_neck_length_mm=LineString(bridge).length,field_note='Right of inductor, avoiding input bus and SMD pads')
 allbad=[x for r in plans for x in r['conflicts']];(p/'c_vout_power_via_proposal.json').write_text(json.dumps({'status':'OFFLINE_NOT_APPLIED','plans':plans,'conflicts':allbad},indent=2),encoding='utf-8')
