import json
from pathlib import Path
p=Path('design');plan=json.loads((p/'a_vbus_controller_plan.json').read_text(encoding='utf-8'))
code="""const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('PCB guard');
if((await eda.pcb_PrimitiveLine.getAll()).length!==440||(await eda.pcb_PrimitiveVia.getAll()).length!==576||(await eda.pcb_PrimitiveFill.getAll()).length!==123)throw Error('Copper changed');
const rows=PLAN;
const polygon=q=>eda.pcb_MathPolygon.createPolygon([q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))]);
for(const r of rows){const c=await eda.pcb_PrimitiveComponent.get(r.cap_id);if(!c||c.getState_Designator()!==r.cap||c.getState_Layer()!==2||c.getState_Rotation()!==0||Math.abs(c.getState_X()*.0254-r.old_xy[0])>.001||Math.abs(c.getState_Y()*.0254-r.old_xy[1])>.001)throw Error('Cap changed');const f=await eda.pcb_PrimitiveFill.get(r.sw_fill_id);if(!f||f.getState_Layer()!==1||f.getState_Net()!==r.net.replace('VBUS','SW'))throw Error('SW guard');}
await eda.pcb_Document.save();const changes=[];
for(const r of rows){
 if(!await eda.pcb_PrimitiveComponent.modify(r.cap_id,{x:r.new_xy[0]/.0254,y:r.new_xy[1]/.0254}))throw Error('Cap move');
 if(!await eda.pcb_PrimitiveFill.modify(r.sw_fill_id,{complexPolygon:polygon(r.trim_polygon_mm)}))throw Error('SW trim');
 const a=r.top_stub_mm[0],b=r.top_stub_mm[1];if(!await eda.pcb_PrimitiveLine.create(r.net,1,a[0]/.0254,a[1]/.0254,b[0]/.0254,b[1]/.0254,.18/.0254,false))throw Error('Stub');
 const v=await eda.pcb_PrimitiveVia.create(r.net,r.via_xy[0]/.0254,r.via_xy[1]/.0254,.3/.0254,.5/.0254,0,null,{bottomSolderMask:-.3/.0254},false);if(!v)throw Error('Via');
 if(!await eda.pcb_PrimitiveFill.create(1,polygon(r.top_polygon_mm),r.net,0,0,false))throw Error('Top escape');
 if(!await eda.pcb_PrimitiveFill.create(r.layer,polygon(r.route_polygon_mm),r.net,0,0,false))throw Error('Sense route');
 changes.push({net:r.net,cap:r.cap,via:v.getState_PrimitiveId()});
}
for(const p of await eda.pcb_PrimitivePour.getAll())if(!await p.rebuildCopperRegion())throw Error('Pour');await eda.pcb_Document.save();return {changes};
""".replace('PLAN',json.dumps(plan))
(p/'apply_a_vbus_controller.js').write_text(code,encoding='utf-8')
