import json,math
from pathlib import Path
from shapely.geometry import box,Point
from shapely import affinity,union_all
from copper_geometry import load
p=Path('design');objs,state=load('copper_output_ground_completed.json','pcb_a_output_corrected_verified.json','pads_before_sampling_layout.json')
pos=json.loads((p/'pads_before_sampling_layout.json').read_text(encoding='utf-8'))['result'];comp={c['des']:c for c in json.loads((p/'pcb_a_output_corrected_verified.json').read_text(encoding='utf-8'))['result']['components']};env=json.loads((p/'electrical_geometry_audit.json').read_text(encoding='utf-8'))['footprint_envelopes'];by={c['des']:c for c in pos}
def body(c,x=None,y=None,rotation=None):
 bounds=env[comp[c['des']]['footprint']['uuid']]['bounds_mm'];q=box(*bounds)
 if c['layer']==2:q=affinity.scale(q,xfact=1,yfact=-1,origin=(0,0))
 return affinity.translate(affinity.rotate(q,c['rotation'] if rotation is None else rotation,origin=(0,0)),c['x']*.0254 if x is None else x,c['y']*.0254 if y is None else y)
rows=[]
for i in range(1,5):
 des=f'C{i}13';c=by[des];x,y=(23.4+(32.3 if i in (2,4) else 0),31.8+(34.25 if i in (3,4) else 0)) if i<=4 else (88,42.5+(40.7 if i==6 else 0))
 sameface=union_all([body(z) for z in pos if z['des']!=des and z['layer']==c['layer']])
 oldpad=[o for o in objs if o['des']==des];assert len(oldpad)==2
 shunt=by[f'R{i}01'];sx,sy=shunt['x']*.0254,shunt['y']*.0254
 candidates=[(x,y)]+[(sx+dx,sy+dy) for dx in (-5.4,-4.5,-3.6,3.6,4.5,5.4) for dy in (0,-.6,.6,-1.2,1.2)]
 valid=[]
 foreigns={o['number']:union_all([z['shape'] for z in objs if z['des']!=des and 2 in z['layers'] and z['net']!=o['net']]) for o in oldpad}
 for x,y in candidates:
  gap=body(c,x,y,270).distance(sameface)
  if gap<.15:continue
  moved=[]
  for o in oldpad:
   shape=affinity.translate(affinity.rotate(affinity.translate(o['shape'],-c['x']*.0254,-c['y']*.0254),270-c['rotation'],origin=(0,0)),x,y)
   clearance=shape.distance(foreigns[o['number']])
   if clearance<.18:break
   moved.append({'pad':o['number'],'net':o['net'],'center':[shape.centroid.x,shape.centroid.y],'foreign_clearance':clearance})
  if len(moved)==2:valid.append((math.hypot(x-sx,y-sy),x,y,gap,moved))
 assert valid,(des,'no safe closer placement')
 _,x,y,gap,moved=min(valid,key=lambda r:r[0])
 rows.append({'des':des,'id':comp[des]['id'],'x_mm':x,'y_mm':y,'rotation':270,'body_gap_mm':gap,'pads':moved})
(p/'sampling_cap_placement_proposal.json').write_text(json.dumps(rows,indent=2))
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const plan="+json.dumps(rows)+";const done=[];for(const r of plan){const c=await eda.pcb_PrimitiveComponent.get(r.id);if(!c||c.getState_Designator()!==r.des||c.getState_Layer()!==2)throw Error('component changed');const a=c.toAsync();a.setState_X(r.x_mm/.0254);a.setState_Y(r.y_mm/.0254);a.setState_Rotation(r.rotation);await a.done();done.push(r.des);}await new Promise(r=>setTimeout(r,250));for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {done};"
(p/'apply_sampling_cap_placement.js').write_text(code)
print([(r['des'],round(r['body_gap_mm'],3)) for r in rows])
