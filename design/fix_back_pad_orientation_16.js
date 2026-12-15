const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C605", "x_mm": 78.39999999999999, "y_mm": 81.85, "rotation": 0, "layer": 2, "id": "38704f471aa9fe05", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C610", "x_mm": 74.8, "y_mm": 87.75, "rotation": 180, "layer": 2, "id": "2ac18390d047b436", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C611", "x_mm": 78.69999999999999, "y_mm": 88.0, "rotation": 0, "layer": 2, "id": "c48dd4f241308550", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C612", "x_mm": 75.75, "y_mm": 84.6, "rotation": 270, "layer": 2, "id": "09a082aa54f6660e", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C607", "x_mm": 83.1, "y_mm": 71.8, "rotation": 270, "layer": 2, "id": "def602591b3201a6", "expectedFootprint": "b525d74978469cce"}, {"des": "C608", "x_mm": 80.0, "y_mm": 71.8, "rotation": 270, "layer": 2, "id": "a12213d10b914007", "expectedFootprint": "b525d74978469cce"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_back_orientation_corrected_unrouted'};
