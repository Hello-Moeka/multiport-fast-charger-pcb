import json
from pathlib import Path
from shapely.geometry import Point,LineString
from shapely import union_all
from copper_geometry import load
p=Path('design');proposal=json.loads((p/'six_output_gate_routes_proposal.json').read_text(encoding='utf-8'));rows=proposal['plans'];assert len(rows)==2 and {r['net'] for r in rows}=={'A1_GATE','A2_GATE'} and not proposal['exact_geometry_clearance_failures']
objects,state=load('copper_a_separate_ground_exits.json','pcb_c_output_mos_current.json','pads_after_sampling_cap_placement.json')
for r in rows:
 for shape,layers in [(LineString([s['a'],s['b']]).buffer(r['width_mm']/2),[s['layer']]) for s in r['segments']]+[(Point(xy).buffer(r['via_diameter_mm']/2,quad_segs=64),[1,15,16,17,18,2]) for xy in r['vias']]:
  normal=union_all([o['shape'] for o in objects if o['net']!=r['net'] and o['des']!='fill' and any(l in o['layers'] for l in layers)]);fills=union_all([o['shape'] for o in objects if o['net']!=r['net'] and o['des']=='fill' and any(l in o['layers'] for l in layers)])
  assert (normal.is_empty or shape.distance(normal)>=.18) and (fills.is_empty or shape.distance(fills)>=.254),(r['net'],'clearance',shape.distance(normal),shape.distance(fills))
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const rows="+json.dumps(rows)+";const created=[];for(const r of rows){for(const xy of r.vias){const v=await eda.pcb_PrimitiveVia.create(r.net,xy[0]/.0254,xy[1]/.0254,r.via_drill_mm/.0254,r.via_diameter_mm/.0254,undefined,null,{bottomSolderMask:-.3/.0254},false);if(!v)throw Error('via');created.push(v.getState_PrimitiveId());}for(const s of r.segments){const l=await eda.pcb_PrimitiveLine.create(r.net,s.layer,s.a[0]/.0254,s.a[1]/.0254,s.b[0]/.0254,s.b[1]/.0254,r.width_mm/.0254,false);if(!l)throw Error('line');created.push(l.getState_PrimitiveId());}}for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {created};"
(p/'apply_a_output_gate_routes.js').write_text(code,encoding='utf-8');print([(r['net'],len(r['segments']),len(r['vias']),r['length_mm']) for r in rows])
