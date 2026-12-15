const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C603", "x_mm": 69.08, "y_mm": 84.8, "rotation": 90, "layer": 1, "id": "66b6ad801acf127a", "expectedFootprint": "b525d74978469cce", "expectedUniqueId": "gge303"}, {"des": "C604", "x_mm": 78.1, "y_mm": 76.7, "rotation": 0, "layer": 1, "id": "4c0d6e48d083cb9c", "expectedFootprint": "b525d74978469cce", "expectedUniqueId": "gge304"}, {"des": "U601", "x_mm": 78.39999999999999, "y_mm": 81.4, "rotation": 90, "layer": 1, "id": "0286bbeb832447ff", "expectedFootprint": "5b0f5e1612304b18", "expectedUniqueId": "gge291"}, {"des": "L601", "x_mm": 78.6, "y_mm": 68.5, "rotation": 0, "layer": 1, "id": "95645439b4fea5c4", "expectedFootprint": "198c26619e228e8a", "expectedUniqueId": "gge294"}, {"des": "R602", "x_mm": 91.3, "y_mm": 61.5, "rotation": 0, "layer": 1, "id": "2776f2e3c6012089", "expectedFootprint": "0dbdfafbe9148de9", "expectedUniqueId": "gge297"}, {"des": "Q603", "x_mm": 91.6, "y_mm": 56.7, "rotation": 90, "layer": 1, "id": "5e55a013f410132a", "expectedFootprint": "a6a6fa4087866a87", "expectedUniqueId": "gge295"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint||c.getState_UniqueId()!==p.expectedUniqueId)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'rotated_ports_compaction_trial'};
