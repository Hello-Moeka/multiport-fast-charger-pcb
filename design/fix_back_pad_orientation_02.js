const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C116", "x_mm": 19.349999999999994, "y_mm": 26.89999999999998, "rotation": 0, "layer": 2, "id": "ad2c5ae29c91f10f", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C117", "x_mm": 19.349999999999994, "y_mm": 25.099999999999987, "rotation": 0, "layer": 2, "id": "2915028fc875f2e4", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C118", "x_mm": 20.949999999999996, "y_mm": 29.69999999999997, "rotation": 90, "layer": 2, "id": "9bc262a9aad22ec3", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C119", "x_mm": 20.949999999999996, "y_mm": 33.49999999999996, "rotation": 90, "layer": 2, "id": "8b6b1a1b945165e5", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C120", "x_mm": 13.549999999999997, "y_mm": 36.09999999999995, "rotation": 180, "layer": 2, "id": "60d21a3afea8f8a5", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C122", "x_mm": 29.749999999999993, "y_mm": 22.299999999999997, "rotation": 180, "layer": 2, "id": "309d56fc99a25c7e", "expectedFootprint": "79fbb29513a9eae8"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_back_orientation_corrected_unrouted'};
