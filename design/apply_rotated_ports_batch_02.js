const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C301", "x_mm": 6.0, "y_mm": 50.25, "rotation": 0, "layer": 1, "id": "f19338ac22dd30bd", "expectedFootprint": "a3a09be7fa54b7b3", "expectedUniqueId": "gge388"}, {"des": "C302", "x_mm": 16.5, "y_mm": 50.25, "rotation": 0, "layer": 1, "id": "0d4b5e965b508cd7", "expectedFootprint": "a3a09be7fa54b7b3", "expectedUniqueId": "gge389"}, {"des": "C306", "x_mm": 27.0, "y_mm": 73.55, "rotation": 0, "layer": 1, "id": "08ddc20fe6575504", "expectedFootprint": "a3a09be7fa54b7b3", "expectedUniqueId": "gge393"}, {"des": "F1001", "x_mm": 6.0, "y_mm": 57.0, "rotation": 0, "layer": 1, "id": "54e6ef5a40bc0298", "expectedFootprint": "42af30e2cd43835e", "expectedUniqueId": "gge338"}, {"des": "Q301", "x_mm": 6.7, "y_mm": 62.75, "rotation": 90, "layer": 1, "id": "c434929a0892ddf4", "expectedFootprint": "a6a6fa4087866a87", "expectedUniqueId": "gge378"}, {"des": "Q302", "x_mm": 8.6, "y_mm": 70.55, "rotation": 0, "layer": 1, "id": "c2a96366d490b5a4", "expectedFootprint": "a6a6fa4087866a87", "expectedUniqueId": "gge379"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint||c.getState_UniqueId()!==p.expectedUniqueId)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'rotated_ports_compaction_trial'};
