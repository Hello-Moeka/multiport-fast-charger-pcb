const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C222", "x_mm": 62.05000000000041, "y_mm": 22.299999999999997, "rotation": 180, "layer": 2, "id": "f87591604a8609be", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "R203", "x_mm": 45.45000000000017, "y_mm": 38.69999999999994, "rotation": 90, "layer": 2, "id": "e007d817625f71fe", "expectedFootprint": "d8f52fe6484601f4"}, {"des": "R204", "x_mm": 42.850000000000136, "y_mm": 25.299999999999986, "rotation": 90, "layer": 2, "id": "3e7f6e0fd9c47a77", "expectedFootprint": "d8f52fe6484601f4"}, {"des": "R205", "x_mm": 49.45000000000023, "y_mm": 23.099999999999994, "rotation": 180, "layer": 2, "id": "49a1d19f3bd1041f", "expectedFootprint": "d8f52fe6484601f4"}, {"des": "C305", "x_mm": 13.8, "y_mm": 61.35, "rotation": 0, "layer": 2, "id": "71ca5fc1fba28c6c", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C310", "x_mm": 10.2, "y_mm": 67.25, "rotation": 180, "layer": 2, "id": "2f027441d106aa59", "expectedFootprint": "79fbb29513a9eae8"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_back_orientation_corrected_unrouted'};
