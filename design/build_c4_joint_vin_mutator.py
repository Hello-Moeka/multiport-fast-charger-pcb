import json
from pathlib import Path
p=Path('design');r=json.loads((p/'c4_complete_vin_joint_plan.json').read_text(encoding='utf-8'));assert json.loads((p/'c4_joint_vin_offline_verified.json').read_text())['all_SW_layer_regions_connected']
code="""const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('PCB');if((await eda.pcb_PrimitiveLine.getAll()).length!==425||(await eda.pcb_PrimitiveVia.getAll()).length!==584||(await eda.pcb_PrimitiveFill.getAll()).length!==149)throw Error('Copper changed');
const r=PLAN;const polygon=q=>eda.pcb_MathPolygon.createPolygon([q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))]);const c=await eda.pcb_PrimitiveComponent.get(r.cap.id);if(!c||c.getState_Designator()!==r.cap.des||Math.abs(c.getState_X()*.0254-r.cap.old_xy[0])>.001||Math.abs(c.getState_Y()*.0254-r.cap.old_xy[1])>.001)throw Error('Cap guard');
const bc=await eda.pcb_PrimitiveComponent.get(r.bypass.id);if(!bc||bc.getState_Designator()!==r.bypass.des||bc.getState_Layer()!==2||Math.abs(bc.getState_X()*.0254-r.bypass.old_xy[0])>.001||Math.abs(bc.getState_Y()*.0254-r.bypass.old_xy[1])>.001)throw Error('Bypass guard');
for(const t of r.trims){const f=await eda.pcb_PrimitiveFill.get(t.id);if(!f||f.getState_Net()!==t.net||f.getState_Layer()!==t.layer)throw Error('SW guard');}
await eda.pcb_Document.save();for(const id of r.remove){const v=await eda.pcb_PrimitiveVia.get(id);if(v){if(!['C4_HG','C4_GATE','C4_BST','C4_SW','GND'].includes(v.getState_Net()))throw Error('Via guard');if(!await eda.pcb_PrimitiveVia.delete(id))throw Error('Delete via');}else{const l=await eda.pcb_PrimitiveLine.get(id);if(!l||!['C4_HG','C4_GATE','C4_BST','C4_SW','GND'].includes(l.getState_Net()))throw Error('Line guard');if(!await eda.pcb_PrimitiveLine.delete(id))throw Error('Delete line');}}
if(!await eda.pcb_PrimitiveComponent.modify(r.cap.id,{x:r.cap.new_xy[0]/.0254,y:r.cap.new_xy[1]/.0254,rotation:r.cap.rotation}))throw Error('Move');
if(!await eda.pcb_PrimitiveComponent.modify(r.bypass.id,{x:r.bypass.new_xy[0]/.0254,y:r.bypass.new_xy[1]/.0254,rotation:r.bypass.rotation}))throw Error('Bypass move');
for(const v of r.extra_vias)if(!await eda.pcb_PrimitiveVia.create(v.net,v.xy[0]/.0254,v.xy[1]/.0254,.3/.0254,.5/.0254,0,null,{topSolderMask:-.3/.0254,bottomSolderMask:-.3/.0254},false))throw Error('Ground via');
for(const t of r.trims){if(t.area_retained<.999999){if(!await eda.pcb_PrimitiveFill.modify(t.id,{complexPolygon:polygon(t.polygon_mm)}))throw Error('Trim');for(const q of t.extra_polygons_mm)if(!await eda.pcb_PrimitiveFill.create(t.layer,polygon(q),t.net,0,0,false))throw Error('SW piece');}}
for(const s of r.sources){if(!await eda.pcb_PrimitiveVia.create(s.net,s.via[0]/.0254,s.via[1]/.0254,.3/.0254,.5/.0254,0,null,{bottomSolderMask:-.3/.0254},false))throw Error('Source via');const pts=s.path;const coords=[];for(let i=0;i<pts.length;i++)coords.push(pts[i]);}
const srcPolygons=SOURCEPOLYS;for(const f of srcPolygons)if(!await eda.pcb_PrimitiveFill.create(1,polygon(f.polygon_mm),f.net,0,0,false))throw Error('Fine-pitch escape');
for(const l of r.lines){const a=l.points[0],b=l.points[1];if(!await eda.pcb_PrimitiveLine.create(l.net,l.layer,a[0]/.0254,a[1]/.0254,b[0]/.0254,b[1]/.0254,l.width_mm/.0254,false))throw Error('Reconnect');}
for(const f of r.fills)if(!await eda.pcb_PrimitiveFill.create(f.layer,polygon(f.polygon_mm),f.net,0,0,false))throw Error('Remote route');
for(const p of await eda.pcb_PrimitivePour.getAll())if(!await p.rebuildCopperRegion())throw Error('Pour');await eda.pcb_Document.save();return {cap:r.cap.des,connected_VIN:'U401.22',replanned:r.sources.map(s=>s.net)};
"""
from shapely.geometry import LineString
src=[{'net':s['net'],'polygon_mm':list(LineString(s['path']).buffer(.08).exterior.coords)} for s in r['sources']]
(p/'apply_c4_joint_vin.js').write_text(code.replace('PLAN',json.dumps(r)).replace('SOURCEPOLYS',json.dumps(src)),encoding='utf-8')
