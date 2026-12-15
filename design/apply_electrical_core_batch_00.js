const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C101", "x_mm": 6.0, "y_mm": 16.0, "rotation": 0, "layer": 1, "id": "8705e8f4a68d048b", "expectedFootprint": "a3a09be7fa54b7b3", "expectedUniqueId": "gge130"}, {"des": "C102", "x_mm": 16.5, "y_mm": 16.0, "rotation": 0, "layer": 1, "id": "c67e7f4d7e61e717", "expectedFootprint": "a3a09be7fa54b7b3", "expectedUniqueId": "gge131"}, {"des": "C106", "x_mm": 27.0, "y_mm": 39.3, "rotation": 0, "layer": 1, "id": "242fcfba3c946ca6", "expectedFootprint": "a3a09be7fa54b7b3", "expectedUniqueId": "gge135"}, {"des": "F801", "x_mm": 6.0, "y_mm": 22.75, "rotation": 0, "layer": 1, "id": "337972636b63d0e5", "expectedFootprint": "42af30e2cd43835e", "expectedUniqueId": "gge336"}, {"des": "Q101", "x_mm": 6.7, "y_mm": 28.5, "rotation": 90, "layer": 1, "id": "57154a390dec8fe5", "expectedFootprint": "a6a6fa4087866a87", "expectedUniqueId": "gge120"}, {"des": "Q102", "x_mm": 8.6, "y_mm": 36.3, "rotation": 0, "layer": 1, "id": "4d6347437f8fcb57", "expectedFootprint": "a6a6fa4087866a87", "expectedUniqueId": "gge121"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint||c.getState_UniqueId()!==p.expectedUniqueId)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_relayout_unrouted'};
