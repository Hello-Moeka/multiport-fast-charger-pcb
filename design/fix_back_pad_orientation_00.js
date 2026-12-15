const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C519", "x_mm": 72.5, "y_mm": 9.2, "rotation": 90, "layer": 2, "id": "4afabde04fd201af", "expectedFootprint": "b525d74978469cce"}, {"des": "C619", "x_mm": 92.5, "y_mm": 9.2, "rotation": 90, "layer": 2, "id": "ed631b721a9449c5", "expectedFootprint": "b525d74978469cce"}, {"des": "C105", "x_mm": 13.8, "y_mm": 26.35, "rotation": 0, "layer": 2, "id": "1be63896bda6342d", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C110", "x_mm": 10.2, "y_mm": 32.25, "rotation": 180, "layer": 2, "id": "512eb629d847deb6", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C111", "x_mm": 14.1, "y_mm": 32.5, "rotation": 0, "layer": 2, "id": "9d082034199aa57a", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C112", "x_mm": 11.15, "y_mm": 29.1, "rotation": 270, "layer": 2, "id": "7304731c9dca0267", "expectedFootprint": "79fbb29513a9eae8"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_back_orientation_corrected_unrouted'};
