import json
from pathlib import Path
from shapely.geometry import Point,LineString,box
from copper_geometry import load
p=Path('design');o,state=load('copper_after_main_input_bank.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');net='BUS_32V_FUSED';via_xy=[[38+(i-2.5)*.85,92.71+(j-2.5)*.85] for i in range(6) for j in range(6)];segments=[{'net':net,'layer':l,'a':[38,92.3],'b':[38,83.5],'width_mm':6} for l in [16,17]];fills=[{'net':net,'layer':l,'polygon_mm':[[35,89.96],[41,89.96],[41,95.46],[35,95.46],[35,89.96]]} for l in [16,17]];hits=[]
shapes=[(Point(x,y).buffer(.3,quad_segs=64),[1,15,16,17,18,2],'via') for x,y in via_xy]+[(LineString([s['a'],s['b']]).buffer(3),[s['layer']],'track') for s in segments]+[(box(35,89.96,41,95.46),[f['layer']],'fill') for f in fills]
for shape,layers,kind in shapes:
 for x in o:
  if x['net']==net or not set(layers)&set(x['layers']) or x['des']=='fill' and x['net']=='GND':continue
  limit=.254 if kind=='fill' or x['des']=='fill' else .18;gap=shape.distance(x['shape'])
  if gap<limit-1e-6:hits.append({'new_kind':kind,'object':x['des'],'pad_id':x.get('number',x.get('id')),'net':x['net'],'gap_mm':gap})
 assert shape.bounds[0]>=.5 and shape.bounds[1]>=.5 and shape.bounds[2]<=95.5 and shape.bounds[3]<=95.5
for xy in via_xy:
 assert box(35,89.96,41,95.46).covers(Point(xy).buffer(.3)),xy
assert min(Point(a).distance(Point(b)) for i,a in enumerate(via_xy) for b in via_xy[i+1:])>.849
(p/'main_bus_root_proposal.json').write_text(json.dumps({'net':net,'via_xy':via_xy,'via_diameter_mm':.6,'via_drill_mm':.3,'segments':segments,'fills':fills,'failures':hits,'note':'Only main root transition, branch distribution not completed; 36 vias to avoid one capacitor plated hole carrying main current'},indent=2),encoding='utf-8')
print('36 root vias, 2 inner6mm feed necks, 2 root fills; failures',json.dumps(hits,indent=2))
