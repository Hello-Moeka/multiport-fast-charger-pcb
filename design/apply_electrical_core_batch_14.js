const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "J1401", "x_mm": 8.5, "y_mm": 86.5, "rotation": 0, "layer": 1, "id": "c63b07f7d00bf6d3", "expectedFootprint": "0c6f857f567a66c3", "expectedUniqueId": "gge323"}, {"des": "F1401", "x_mm": 27, "y_mm": 83.6, "rotation": 0, "layer": 1, "id": "520404b03916a447", "expectedFootprint": "a824d3bddf7d29e4", "expectedUniqueId": "gge324"}, {"des": "C1404", "x_mm": 26, "y_mm": 93.1, "rotation": 0, "layer": 1, "id": "6257dd3b4615cadb", "expectedFootprint": "3f9224d5d15b43be", "expectedUniqueId": "gge332"}, {"des": "C1405", "x_mm": 39, "y_mm": 93.1, "rotation": 0, "layer": 1, "id": "e25c660a77bbd671", "expectedFootprint": "3f9224d5d15b43be", "expectedUniqueId": "gge333"}, {"des": "C1402", "x_mm": 18, "y_mm": 89.7, "rotation": 90, "layer": 1, "id": "5891331cfae55a99", "expectedFootprint": "b525d74978469cce", "expectedUniqueId": "gge329"}, {"des": "C1403", "x_mm": 18, "y_mm": 94.9, "rotation": 90, "layer": 1, "id": "8a0813b80e3553e1", "expectedFootprint": "b525d74978469cce", "expectedUniqueId": "gge331"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint||c.getState_UniqueId()!==p.expectedUniqueId)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_relayout_unrouted'};
