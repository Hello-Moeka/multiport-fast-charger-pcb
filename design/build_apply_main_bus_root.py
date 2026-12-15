import json
from pathlib import Path
from shapely import union_all
from shapely.geometry import Polygon,LineString
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));r=read('main_bus_root_proposal.json');assert not r['failures'] and len(r['via_xy'])==36
fills=[]
for f in r['fills']:
 seg=next(s for s in r['segments'] if s['layer']==f['layer']);shape=union_all([Polygon(f['polygon_mm']),LineString([seg['a'],seg['b']]).buffer(seg['width_mm']/2,quad_segs=32)]);assert shape.geom_type=='Polygon' and not shape.interiors
 fills.append({'net':r['net'],'layer':f['layer'],'polygon_mm':list(shape.exterior.coords)})
r['applied_fills']=fills;(p/'main_bus_root_applied_plan.json').write_text(json.dumps(r,indent=2),encoding='utf-8')
code="""const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');if((await eda.pcb_PrimitiveLine.getAll()).length!==440||(await eda.pcb_PrimitiveVia.getAll()).length!==420||(await eda.pcb_PrimitiveFill.getAll()).length!==78)throw Error('Board changed');const plan="""+json.dumps(r)+""";const created=[];for(const r of plan.applied_fills){const q=r.polygon_mm;const poly=eda.pcb_MathPolygon.createPolygon([q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))]);const f=await eda.pcb_PrimitiveFill.create(r.layer,poly,r.net,0,0,false);if(!f)throw Error('fill');created.push({type:'fill',id:f.getState_PrimitiveId(),layer:r.layer});}for(const xy of plan.via_xy){const v=await eda.pcb_PrimitiveVia.create(plan.net,xy[0]/.0254,xy[1]/.0254,.3/.0254,.6/.0254,0,null,{bottomSolderMask:-.3/.0254},false);if(!v)throw Error('via');created.push({type:'via',id:v.getState_PrimitiveId()});}for(const p of await eda.pcb_PrimitivePour.getAll())if(!await p.rebuildCopperRegion())throw Error('pour');await eda.pcb_Document.save();return {created};"""
(p/'apply_main_bus_root.js').write_text(code,encoding='utf-8');print('36 .6/.3 vias; 2 solid inner-layer root feeds, no wide track primitives')
