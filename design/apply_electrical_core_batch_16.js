const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C705", "x_mm": 49.5, "y_mm": 87, "rotation": 0, "layer": 1, "id": "36a6d6c9fcd8a791", "expectedFootprint": "79fbb29513a9eae8", "expectedUniqueId": "gge485"}, {"des": "J101", "x_mm": 7.5, "y_mm": 5, "rotation": 0, "layer": 1, "id": "70ea03c3163a942a", "expectedFootprint": "43966c80b3f0b27b", "expectedUniqueId": "gge152"}, {"des": "J201", "x_mm": 22.5, "y_mm": 5, "rotation": 0, "layer": 1, "id": "036e22e87ddf1fa3", "expectedFootprint": "43966c80b3f0b27b", "expectedUniqueId": "gge375"}, {"des": "J301", "x_mm": 37.5, "y_mm": 5, "rotation": 0, "layer": 1, "id": "c83a31b50150ae54", "expectedFootprint": "43966c80b3f0b27b", "expectedUniqueId": "gge410"}, {"des": "J401", "x_mm": 52.5, "y_mm": 5, "rotation": 0, "layer": 1, "id": "79a8e8fb10f42b15", "expectedFootprint": "43966c80b3f0b27b", "expectedUniqueId": "gge445"}, {"des": "J501", "x_mm": 69, "y_mm": 5, "rotation": 0, "layer": 1, "id": "dd1d4625ded7f38c", "expectedFootprint": "9f952a936ed55337", "expectedUniqueId": "gge478"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint||c.getState_UniqueId()!==p.expectedUniqueId)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_relayout_unrouted'};
