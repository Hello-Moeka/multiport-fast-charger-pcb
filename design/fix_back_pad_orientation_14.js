const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "R501", "x_mm": 82.89999999999999, "y_mm": 42.5, "rotation": 270, "layer": 2, "id": "baece72074b1718b", "expectedFootprint": "0dbdfafbe9148de9"}, {"des": "C520", "x_mm": 79.3500000000002, "y_mm": 47.49999999999991, "rotation": 90, "layer": 2, "id": "40115424da1424cc", "expectedFootprint": "b525d74978469cce"}, {"des": "C521", "x_mm": 82.95000000000024, "y_mm": 36.89999999999995, "rotation": 0, "layer": 2, "id": "48a484af63ceeb96", "expectedFootprint": "b525d74978469cce"}, {"des": "C509", "x_mm": 82.95000000000024, "y_mm": 47.29999999999991, "rotation": 0, "layer": 2, "id": "42e1930fd5ca1046", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C513", "x_mm": 76.95000000000016, "y_mm": 46.899999999999906, "rotation": 270, "layer": 2, "id": "2a91599579ee45c4", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C514", "x_mm": 85.75000000000028, "y_mm": 42.89999999999992, "rotation": 270, "layer": 2, "id": "344c1be3d610b53d", "expectedFootprint": "79fbb29513a9eae8"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_back_orientation_corrected_unrouted'};
