const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C311", "x_mm": 14.1, "y_mm": 67.5, "rotation": 0, "layer": 2, "id": "8db19a41efb7360f", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C312", "x_mm": 11.15, "y_mm": 64.1, "rotation": 270, "layer": 2, "id": "f86862d4c554a63d", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C307", "x_mm": 20.1, "y_mm": 74.3, "rotation": 270, "layer": 2, "id": "5abca8998a290257", "expectedFootprint": "b525d74978469cce"}, {"des": "C308", "x_mm": 17.0, "y_mm": 74.3, "rotation": 270, "layer": 2, "id": "9b977525947f5bb6", "expectedFootprint": "b525d74978469cce"}, {"des": "R301", "x_mm": 18.0, "y_mm": 66.8, "rotation": 270, "layer": 2, "id": "a56ba0411357cf49", "expectedFootprint": "0dbdfafbe9148de9"}, {"des": "C313", "x_mm": 13.349999999999998, "y_mm": 59.50000000000004, "rotation": 180, "layer": 2, "id": "be1594a4672cb81b", "expectedFootprint": "79fbb29513a9eae8"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_back_orientation_corrected_unrouted'};
