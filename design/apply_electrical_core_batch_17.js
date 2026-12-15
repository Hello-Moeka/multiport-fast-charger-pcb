const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "J601", "x_mm": 89, "y_mm": 5, "rotation": 0, "layer": 1, "id": "0cc925effbf03098", "expectedFootprint": "9f952a936ed55337", "expectedUniqueId": "gge322"}, {"des": "C121", "x_mm": 7.5, "y_mm": 9.0, "rotation": 180, "layer": 1, "id": "0b93c7606b26721d", "expectedFootprint": "79fbb29513a9eae8", "expectedUniqueId": "gge150"}, {"des": "C221", "x_mm": 22.5, "y_mm": 9.0, "rotation": 180, "layer": 1, "id": "cc1bac8e371d83b6", "expectedFootprint": "79fbb29513a9eae8", "expectedUniqueId": "gge373"}, {"des": "C321", "x_mm": 37.5, "y_mm": 9.0, "rotation": 180, "layer": 1, "id": "fb5cbc8ba0ad240d", "expectedFootprint": "79fbb29513a9eae8", "expectedUniqueId": "gge408"}, {"des": "C421", "x_mm": 52.5, "y_mm": 9.0, "rotation": 180, "layer": 1, "id": "279d913753ece8fb", "expectedFootprint": "79fbb29513a9eae8", "expectedUniqueId": "gge443"}, {"des": "C519", "x_mm": 72.5, "y_mm": 9.2, "rotation": 270, "layer": 2, "id": "4afabde04fd201af", "expectedFootprint": "b525d74978469cce", "expectedUniqueId": "gge475"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint||c.getState_UniqueId()!==p.expectedUniqueId)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_relayout_unrouted'};
