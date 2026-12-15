const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "R703", "x_mm": 75.09999999999998, "y_mm": 5.099999999999999, "rotation": 270, "layer": 2, "id": "d19050b13384db38", "expectedFootprint": "d8f52fe6484601f4", "expectedUniqueId": "gge490"}, {"des": "R704", "x_mm": 82.29999999999998, "y_mm": 4.899999999999999, "rotation": 0, "layer": 2, "id": "0ae0b4c331807732", "expectedFootprint": "d8f52fe6484601f4", "expectedUniqueId": "gge491"}, {"des": "R1401", "x_mm": 19.499999999999996, "y_mm": 78.69999999999999, "rotation": 0, "layer": 2, "id": "a2fba61963582313", "expectedFootprint": "d8f52fe6484601f4", "expectedUniqueId": "gge334"}, {"des": "R1402", "x_mm": 19.499999999999996, "y_mm": 80.49999999999999, "rotation": 180, "layer": 2, "id": "5a569fe4c60f0300", "expectedFootprint": "d8f52fe6484601f4", "expectedUniqueId": "gge335"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint||c.getState_UniqueId()!==p.expectedUniqueId)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'rotated_ports_compaction_trial'};
