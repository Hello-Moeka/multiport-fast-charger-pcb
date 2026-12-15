const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C505", "x_mm": 78.39999999999999, "y_mm": 37.85, "rotation": 0, "layer": 2, "id": "43964f1f65e635d2", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C510", "x_mm": 74.8, "y_mm": 43.75, "rotation": 180, "layer": 2, "id": "a626907764a7e4d3", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C511", "x_mm": 78.69999999999999, "y_mm": 44.0, "rotation": 0, "layer": 2, "id": "782f05a26ffe52bc", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C512", "x_mm": 75.75, "y_mm": 40.6, "rotation": 270, "layer": 2, "id": "8f6ab43d206f7a2f", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C507", "x_mm": 83.1, "y_mm": 27.8, "rotation": 270, "layer": 2, "id": "3563dd3ebd33c607", "expectedFootprint": "b525d74978469cce"}, {"des": "C508", "x_mm": 80.0, "y_mm": 27.8, "rotation": 270, "layer": 2, "id": "8abd5c6c82112868", "expectedFootprint": "b525d74978469cce"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_back_orientation_corrected_unrouted'};
