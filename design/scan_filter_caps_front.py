import json,math
from pathlib import Path
from shapely.geometry import Point,box
from shapely import affinity,union_all
from shapely.prepared import prep
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_pre_filter_relayout.json','pcb_c34_output_cap_links.json','pads_c34_output_cap_links.json');components={q['des']:q for q in read('pcb_c34_output_cap_links.json')['result']['components']};positions=read('pads_c34_output_cap_links.json')['result'];env=read('electrical_geometry_audit.json')['footprint_envelopes'];by={q['des']:q for q in positions}
def body(c,x=None,y=None,rotation=None):
 e=env[components[c['des']]['footprint']['uuid']];shape=box(*(e.get('body_bounds_mm') or e['bounds_mm']))
 if c['layer']==2 and x is None:shape=affinity.scale(shape,xfact=1,yfact=-1,origin=(0,0))
 return affinity.translate(affinity.rotate(shape,c['rotation'] if rotation is None else rotation,origin=(0,0)),c['x']*.0254 if x is None else x,c['y']*.0254 if y is None else y)
rows=[]
for b in [100,200,300,400,500,600]:
 des=f'C{b+13}';c=by[des];pads=[q for q in o if q['des']==des];pin=next(q for q in o if q['des']==f'U{b+1}' and q.get('number')==str(26 if b<500 else 9));px,py=pin['center'];samface=union_all([body(z).buffer(.15) for z in positions if z['layer']==1 and z['des']!=des]);same=prep(samface);obstacles={q['net']:prep(union_all([z['shape'].buffer(.264 if z['des']=='fill' else .185) for z in o if 1 in z['layers'] and z['net']!=q['net'] and z['des']!=des])) for q in pads};candidates=[]
 for rotation in [0,90,180,270]:
  # Favor a capacitor below the CSP/CSN pin pair, on the reverse face.
  for ix in range(-20,21):
   for iy in range(-16,21):
    x=px+ix*.2;y=py+iy*.2
    if same.intersects(body(c,x,y,rotation)):continue
    moved=[]
    for q in pads:
     shape=affinity.translate(affinity.rotate(affinity.scale(affinity.rotate(affinity.translate(q['shape'],-c['x']*.0254,-c['y']*.0254),-c['rotation'],origin=(0,0)),xfact=1,yfact=-1,origin=(0,0)),rotation,origin=(0,0)),x,y)
     if obstacles[q['net']].intersects(shape):break
     moved.append({'number':q['number'],'net':q['net'],'center':[shape.centroid.x,shape.centroid.y]})
    if len(moved)==2:candidates.append({'des':des,'id':components[des]['id'],'x_mm':x,'y_mm':y,'rotation':rotation,'pads':moved,'pin_distance_mm':math.hypot(x-px,y-py)})
 candidates.sort(key=lambda q:q['pin_distance_mm']);rows.append({'des':des,'candidates':candidates[:24]});print(des,'safe sites',len(candidates),'closest',candidates[:1],flush=True)
(p/'filter_caps_front_candidates.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
