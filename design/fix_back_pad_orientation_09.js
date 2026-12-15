const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C320", "x_mm": 13.549999999999997, "y_mm": 71.10000000000021, "rotation": 180, "layer": 2, "id": "fffcdc553b3d65de", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C322", "x_mm": 29.749999999999993, "y_mm": 57.30000000000001, "rotation": 180, "layer": 2, "id": "6026be98f77688b7", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "R303", "x_mm": 13.149999999999997, "y_mm": 73.70000000000024, "rotation": 90, "layer": 2, "id": "5e8676e860836fc5", "expectedFootprint": "d8f52fe6484601f4"}, {"des": "R304", "x_mm": 10.549999999999997, "y_mm": 60.300000000000054, "rotation": 90, "layer": 2, "id": "2bce95c12098c1b6", "expectedFootprint": "d8f52fe6484601f4"}, {"des": "R305", "x_mm": 17.149999999999995, "y_mm": 58.10000000000002, "rotation": 180, "layer": 2, "id": "5903d07148bb7793", "expectedFootprint": "d8f52fe6484601f4"}, {"des": "C405", "x_mm": 46.099999999999994, "y_mm": 61.35, "rotation": 0, "layer": 2, "id": "3a6128ff42d57ab9", "expectedFootprint": "79fbb29513a9eae8"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_back_orientation_corrected_unrouted'};
