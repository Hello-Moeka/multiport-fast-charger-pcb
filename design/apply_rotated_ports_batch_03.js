const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C303", "x_mm": 4.48, "y_mm": 67.85, "rotation": 90, "layer": 1, "id": "2566296fc498fa36", "expectedFootprint": "b525d74978469cce", "expectedUniqueId": "gge390"}, {"des": "C304", "x_mm": 12.0, "y_mm": 58.0, "rotation": 90, "layer": 1, "id": "2c50aceb979d6458", "expectedFootprint": "b525d74978469cce", "expectedUniqueId": "gge391"}, {"des": "U301", "x_mm": 13.8, "y_mm": 63.45, "rotation": 90, "layer": 1, "id": "26dd33dc954db718", "expectedFootprint": "449a3d2ef63d7f5d", "expectedUniqueId": "gge377"}, {"des": "L301", "x_mm": 16.5, "y_mm": 73.55, "rotation": 0, "layer": 1, "id": "b1dc8c94ea860f83", "expectedFootprint": "1fa06ebe68c24b09", "expectedUniqueId": "gge380"}, {"des": "R302", "x_mm": 4.8, "y_mm": 76.25, "rotation": 0, "layer": 1, "id": "e3e406f106d59b49", "expectedFootprint": "0dbdfafbe9148de9", "expectedUniqueId": "gge384"}, {"des": "Q303", "x_mm": 29.3, "y_mm": 62.15, "rotation": 0, "layer": 1, "id": "e1b85e4828d3fc58", "expectedFootprint": "a6a6fa4087866a87", "expectedUniqueId": "gge381"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint||c.getState_UniqueId()!==p.expectedUniqueId)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'rotated_ports_compaction_trial'};
