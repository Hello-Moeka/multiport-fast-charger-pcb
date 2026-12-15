import json,uuid
from pathlib import Path
from shapely.geometry import Point
from copper_geometry import load
p=Path('design');rows=json.loads((p/'a_bootstrap_vin_plan.json').read_text(encoding='utf-8'));o,s=load('copper_vin_joint_before.json','pcb_a_vbus_controller.json','pads_a_vbus_controller.json')
for r in rows:
 pad=next(q for q in o if q['des']==r['bypass']['des'] and q.get('number')=='2')
 for l in s['lines']:
  if l['net']=='GND' and l['layer']==2 and any(pad['shape'].covers(Point(x*.0254,y*.0254)) for x,y in [(l['x1'],l['y1']),(l['x2'],l['y2'])]):r['remove'].append(l['id'])
 r['stub_ids']=[uuid.uuid4().hex[:16],uuid.uuid4().hex[:16]]
code="""const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('PCB guard');
if((await eda.pcb_PrimitiveLine.getAll()).length!==442||(await eda.pcb_PrimitiveVia.getAll()).length!==578||(await eda.pcb_PrimitiveFill.getAll()).length!==127)throw Error('Copper changed');
const rows=PLAN;const polygon=q=>eda.pcb_MathPolygon.createPolygon([q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))]);
for(const r of rows){for(const [id,des,xy] of [[r.cap_id,r.cap,r.old_xy],[r.bypass.id,r.bypass.des,r.bypass.old_xy]]){const c=await eda.pcb_PrimitiveComponent.get(id);if(!c||c.getState_Designator()!==des||c.getState_Layer()!==2||Math.abs(c.getState_X()*.0254-xy[0])>.001||Math.abs(c.getState_Y()*.0254-xy[1])>.001)throw Error('Cap changed');}for(const t of r.trims){const f=await eda.pcb_PrimitiveFill.get(t.id);if(!f||f.getState_Net()!==t.net||f.getState_Layer()!==t.layer)throw Error('SW changed');}}
await eda.pcb_Document.save();
for(const r of rows){for(const id of r.remove){const v=await eda.pcb_PrimitiveVia.get(id);if(v){if(v.getState_Net()!==r.port+'_SW')throw Error('Via guard');await eda.pcb_PrimitiveVia.delete(id);}else{const l=await eda.pcb_PrimitiveLine.get(id);if(!l||![r.port+'_SW',r.port+'_BST','GND'].includes(l.getState_Net()))throw Error('Line guard');await eda.pcb_PrimitiveLine.delete(id);}}
 for(const [id,xy,rot] of [[r.cap_id,r.new_xy,r.rotation],[r.bypass.id,r.bypass.new_xy,r.bypass.rotation]])if(!await eda.pcb_PrimitiveComponent.modify(id,{x:xy[0]/.0254,y:xy[1]/.0254,rotation:rot}))throw Error('Move');
 for(const t of r.trims)if(!await eda.pcb_PrimitiveFill.modify(t.id,{complexPolygon:polygon(t.polygon_mm)}))throw Error('Trim');
 for(const v of r.vias)if(!await eda.pcb_PrimitiveVia.create(v.net,v.xy[0]/.0254,v.xy[1]/.0254,.3/.0254,.5/.0254,0,null,{bottomSolderMask:-.3/.0254},false))throw Error('New via');
 for(const l of r.lines){const a=l.points[0],b=l.points[1];if(!await eda.pcb_PrimitiveLine.create(l.net,l.layer,a[0]/.0254,a[1]/.0254,b[0]/.0254,b[1]/.0254,l.width_mm/.0254,false))throw Error('Connection');}
 for(const f of r.fills)if(!await eda.pcb_PrimitiveFill.create(f.layer,polygon(f.polygon_mm),f.net,0,0,false))throw Error('Supply route');
}
// Preserve two explicit fine-pitch fanout segments atomically; native sequential creation can merge them.
let source=await eda.sys_FileManager.getDocumentSource();let ticket=0;for(const line of source.split('\\n')){try{const h=JSON.parse(line.split('||')[0]);ticket=Math.max(ticket,h.ticket||0);}catch{}}
const records=[];for(const r of rows)for(let i=0;i<2;i++){const a=r.vin_stub[i],b=r.vin_stub[i+1];const h={type:'LINE',ticket:++ticket,id:r.stub_ids[i]};const v={partitionId:'',groupId:0,netName:r.port+'_VIN',layerId:1,startX:a[0]/.0254,startY:a[1]/.0254,endX:b[0]/.0254,endY:b[1]/.0254,width:.16/.0254,locked:false,zIndex:-1};records.push(JSON.stringify(h)+'||'+JSON.stringify(v)+'|');}
if(!await eda.sys_FileManager.setDocumentSource(source.trimEnd()+'\\n'+records.join('\\n')+'\\n'))throw Error('Source fanout append');
for(const p of await eda.pcb_PrimitivePour.getAll())if(!await p.rebuildCopperRegion())throw Error('Pour');await eda.pcb_Document.save();return {ports:rows.map(r=>r.port),stub_ids:rows.map(r=>r.stub_ids)};
""".replace('PLAN',json.dumps(rows))
(p/'apply_a_bootstrap_vin.js').write_text(code,encoding='utf-8')
