const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C703", "x_mm": 61.39999999999985, "y_mm": 92.80000000000021, "rotation": 180, "layer": 2, "id": "f3a0bacc5e3d2548", "expectedFootprint": "b525d74978469cce"}, {"des": "C704", "x_mm": 62.59999999999984, "y_mm": 96.00000000000026, "rotation": 180, "layer": 2, "id": "dc8e39695bc3afc9", "expectedFootprint": "b525d74978469cce"}, {"des": "C706", "x_mm": 60.999999999999844, "y_mm": 87.80000000000014, "rotation": 90, "layer": 2, "id": "536786344354b671", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C707", "x_mm": 47.599999999999895, "y_mm": 89.40000000000016, "rotation": 180, "layer": 2, "id": "d97d793d7b4f35a4", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "R701", "x_mm": 47.599999999999895, "y_mm": 95.40000000000025, "rotation": 0, "layer": 2, "id": "e7f551f5a57ba487", "expectedFootprint": "d8f52fe6484601f4"}, {"des": "R702", "x_mm": 48.19999999999989, "y_mm": 87.60000000000014, "rotation": 180, "layer": 2, "id": "f452252656702262", "expectedFootprint": "d8f52fe6484601f4"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_back_orientation_corrected_unrouted'};
