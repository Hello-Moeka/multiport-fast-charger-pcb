const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C212", "x_mm": 43.449999999999996, "y_mm": 29.1, "rotation": 270, "layer": 2, "id": "871908d31e788125", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C207", "x_mm": 52.4, "y_mm": 39.3, "rotation": 270, "layer": 2, "id": "95bf458e3e29588d", "expectedFootprint": "b525d74978469cce"}, {"des": "C208", "x_mm": 49.3, "y_mm": 39.3, "rotation": 270, "layer": 2, "id": "dfd5ea77e9af9c19", "expectedFootprint": "b525d74978469cce"}, {"des": "R201", "x_mm": 50.3, "y_mm": 31.8, "rotation": 270, "layer": 2, "id": "5d5b8d7d702360fb", "expectedFootprint": "0dbdfafbe9148de9"}, {"des": "C213", "x_mm": 45.650000000000176, "y_mm": 24.49999999999999, "rotation": 180, "layer": 2, "id": "3e0d1ac5ef48c855", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C214", "x_mm": 48.85000000000022, "y_mm": 25.899999999999984, "rotation": 90, "layer": 2, "id": "442eebd14d35d6ac", "expectedFootprint": "79fbb29513a9eae8"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_back_orientation_corrected_unrouted'};
