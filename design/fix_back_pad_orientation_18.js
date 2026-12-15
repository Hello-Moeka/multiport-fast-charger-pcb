const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C615", "x_mm": 78.15000000000018, "y_mm": 80.10000000000021, "rotation": 180, "layer": 2, "id": "45b53bd80c1b95df", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C616", "x_mm": 75.35000000000014, "y_mm": 80.70000000000022, "rotation": 270, "layer": 2, "id": "0d04d9692c83d1f6", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C617", "x_mm": 81.95000000000023, "y_mm": 78.50000000000018, "rotation": 0, "layer": 2, "id": "3c27e8beb75c47de", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C618", "x_mm": 78.15000000000018, "y_mm": 78.30000000000018, "rotation": 180, "layer": 2, "id": "3bfac39b57991686", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "R603", "x_mm": 74.35000000000012, "y_mm": 77.90000000000018, "rotation": 180, "layer": 2, "id": "feaa52c1fd4cca31", "expectedFootprint": "d8f52fe6484601f4"}, {"des": "R604", "x_mm": 71.15000000000008, "y_mm": 86.9000000000003, "rotation": 0, "layer": 2, "id": "bc9e57ec4a2598c2", "expectedFootprint": "d8f52fe6484601f4"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_back_orientation_corrected_unrouted'};
