const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "R703", "x_mm": 45.5999999999999, "y_mm": 91.20000000000019, "rotation": 180, "layer": 2, "id": "d19050b13384db38", "expectedFootprint": "d8f52fe6484601f4"}, {"des": "R704", "x_mm": 51.39999999999988, "y_mm": 89.40000000000016, "rotation": 180, "layer": 2, "id": "0ae0b4c331807732", "expectedFootprint": "d8f52fe6484601f4"}, {"des": "R1401", "x_mm": 19.599999999999994, "y_mm": 78.80000000000001, "rotation": 180, "layer": 2, "id": "a2fba61963582313", "expectedFootprint": "d8f52fe6484601f4"}, {"des": "R1402", "x_mm": 19.599999999999994, "y_mm": 80.60000000000004, "rotation": 0, "layer": 2, "id": "5a569fe4c60f0300", "expectedFootprint": "d8f52fe6484601f4"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_back_orientation_corrected_unrouted'};
