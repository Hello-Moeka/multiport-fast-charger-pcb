const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "R502", "x_mm": 91.3, "y_mm": 20.8, "rotation": 0, "layer": 1, "id": "2ab0381e146ddca4", "expectedFootprint": "0dbdfafbe9148de9", "expectedUniqueId": "gge453"}, {"des": "C601", "x_mm": 70.6, "y_mm": 56.7, "rotation": 0, "layer": 1, "id": "087f866ff0b367e2", "expectedFootprint": "a3a09be7fa54b7b3", "expectedUniqueId": "gge301"}, {"des": "C606", "x_mm": 91.6, "y_mm": 68.5, "rotation": 0, "layer": 1, "id": "2f9374f801e03c4b", "expectedFootprint": "a3a09be7fa54b7b3", "expectedUniqueId": "gge306"}, {"des": "F1301", "x_mm": 82.1, "y_mm": 56.7, "rotation": 0, "layer": 1, "id": "b299547018b82fe2", "expectedFootprint": "42af30e2cd43835e", "expectedUniqueId": "gge341"}, {"des": "Q601", "x_mm": 71.3, "y_mm": 79.7, "rotation": 90, "layer": 1, "id": "3b30710442188bdc", "expectedFootprint": "a6a6fa4087866a87", "expectedUniqueId": "gge292"}, {"des": "Q602", "x_mm": 73.19999999999999, "y_mm": 87.5, "rotation": 0, "layer": 1, "id": "45604a9aa1667cc3", "expectedFootprint": "a6a6fa4087866a87", "expectedUniqueId": "gge293"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint||c.getState_UniqueId()!==p.expectedUniqueId)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'rotated_ports_compaction_trial'};
