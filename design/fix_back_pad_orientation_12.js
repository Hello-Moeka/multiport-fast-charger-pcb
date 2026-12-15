const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C419", "x_mm": 53.250000000000284, "y_mm": 68.50000000000017, "rotation": 90, "layer": 2, "id": "2ca7ef9293a657a7", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C420", "x_mm": 45.85000000000018, "y_mm": 71.10000000000021, "rotation": 180, "layer": 2, "id": "2b2e307d270a76a0", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C422", "x_mm": 62.05000000000041, "y_mm": 57.30000000000001, "rotation": 180, "layer": 2, "id": "80e8cabec34195fc", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "R403", "x_mm": 45.45000000000017, "y_mm": 73.70000000000024, "rotation": 90, "layer": 2, "id": "3db493a9c0e457ea", "expectedFootprint": "d8f52fe6484601f4"}, {"des": "R404", "x_mm": 42.850000000000136, "y_mm": 60.300000000000054, "rotation": 90, "layer": 2, "id": "2f0ed79ac5066190", "expectedFootprint": "d8f52fe6484601f4"}, {"des": "R405", "x_mm": 49.45000000000023, "y_mm": 58.10000000000002, "rotation": 180, "layer": 2, "id": "0e15037594270280", "expectedFootprint": "d8f52fe6484601f4"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_back_orientation_corrected_unrouted'};
