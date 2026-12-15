const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C314", "x_mm": 16.549999999999997, "y_mm": 60.90000000000006, "rotation": 90, "layer": 2, "id": "9d89f7460170d41f", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C315", "x_mm": 14.149999999999997, "y_mm": 69.30000000000018, "rotation": 180, "layer": 2, "id": "b848feedd9b47600", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C316", "x_mm": 19.349999999999994, "y_mm": 61.90000000000008, "rotation": 0, "layer": 2, "id": "0ff71fac52c88f0c", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C317", "x_mm": 19.349999999999994, "y_mm": 60.10000000000005, "rotation": 0, "layer": 2, "id": "2b62b8ef1fca1d54", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C318", "x_mm": 20.949999999999996, "y_mm": 64.70000000000012, "rotation": 90, "layer": 2, "id": "77a9beafb2745bcf", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C319", "x_mm": 20.949999999999996, "y_mm": 68.50000000000017, "rotation": 90, "layer": 2, "id": "73b4f83bca8dffe6", "expectedFootprint": "79fbb29513a9eae8"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_back_orientation_corrected_unrouted'};
