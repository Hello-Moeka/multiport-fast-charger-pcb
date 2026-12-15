import json
from pathlib import Path
from shapely.geometry import LineString
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));state=read('copper_after_main_input_bank.json')['result'];rows=[]
for l in state['lines']:
 if l['net'] not in ['MAIN_IN_RAW','BUS_32V_FUSED'] or l['width']*.0254<5:continue
 shape=LineString([[l['x1']*.0254,l['y1']*.0254],[l['x2']*.0254,l['y2']*.0254]]).buffer(l['width']*.0254/2,quad_segs=32)
 rows.append({'id':l['id'],'net':l['net'],'layer':l['layer'],'width_mm':l['width']*.0254,'polygon_mm':list(shape.exterior.coords)})
assert len(rows)==3
(p/'main_wide_track_fill_conversion.json').write_text(json.dumps(rows,indent=2),encoding='utf-8');print([(r['net'],r['id'],r['width_mm']) for r in rows])
code="""const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');if((await eda.pcb_PrimitiveLine.getAll()).length!==443)throw Error('Board changed');const rows="""+json.dumps(rows)+""";for(const r of rows){const l=await eda.pcb_PrimitiveLine.get(r.id);if(!l||l.getState_Net()!==r.net)throw Error('Wide track changed');}const created=[];for(const r of rows){const q=r.polygon_mm;const poly=eda.pcb_MathPolygon.createPolygon([q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))]);const f=await eda.pcb_PrimitiveFill.create(r.layer,poly,r.net,0,0,false);if(!f)throw Error('fill');created.push({id:f.getState_PrimitiveId(),net:r.net});}if(!await eda.pcb_PrimitiveLine.delete(rows.map(r=>r.id)))throw Error('delete wide tracks');for(const p of await eda.pcb_PrimitivePour.getAll())if(!await p.rebuildCopperRegion())throw Error('pour');await eda.pcb_Document.save();return {created,removed:rows.map(r=>r.id)};"""
(p/'apply_main_wide_track_fill_conversion.js').write_text(code,encoding='utf-8')
