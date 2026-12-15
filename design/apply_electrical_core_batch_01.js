const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C103", "x_mm": 4.48, "y_mm": 33.6, "rotation": 90, "layer": 1, "id": "2f40193c621b0e5a", "expectedFootprint": "b525d74978469cce", "expectedUniqueId": "gge132"}, {"des": "C104", "x_mm": 12.0, "y_mm": 23.75, "rotation": 90, "layer": 1, "id": "488e1c400f39ef63", "expectedFootprint": "b525d74978469cce", "expectedUniqueId": "gge133"}, {"des": "U101", "x_mm": 13.8, "y_mm": 29.2, "rotation": 90, "layer": 1, "id": "0c0ab85f6976b713", "expectedFootprint": "449a3d2ef63d7f5d", "expectedUniqueId": "gge119"}, {"des": "L101", "x_mm": 16.5, "y_mm": 39.3, "rotation": 0, "layer": 1, "id": "e16f78976c921c64", "expectedFootprint": "1fa06ebe68c24b09", "expectedUniqueId": "gge122"}, {"des": "R102", "x_mm": 4.8, "y_mm": 42.0, "rotation": 0, "layer": 1, "id": "761d845e7c7afe31", "expectedFootprint": "0dbdfafbe9148de9", "expectedUniqueId": "gge126"}, {"des": "Q103", "x_mm": 29.3, "y_mm": 27.9, "rotation": 0, "layer": 1, "id": "de6d44cc14bcc97e", "expectedFootprint": "a6a6fa4087866a87", "expectedUniqueId": "gge123"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint||c.getState_UniqueId()!==p.expectedUniqueId)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_relayout_unrouted'};
