const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"R305","x_mm":19.149999999999995,"y_mm":72.50000000000023,"rotation":180,"layer":2,"expectedFootprint":"d8f52fe6484601f4","id":"5903d07148bb7793"},{"des":"C413","x_mm":47.050000000000196,"y_mm":70.9000000000002,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"e4421d2a36e28d20"},{"des":"C414","x_mm":48.85000000000022,"y_mm":71.10000000000021,"rotation":90,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"4a53072735a8d56c"},{"des":"C422","x_mm":60.85000000000039,"y_mm":72.50000000000023,"rotation":180,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"80e8cabec34195fc"},{"des":"R405","x_mm":51.45000000000026,"y_mm":72.50000000000023,"rotation":180,"layer":2,"expectedFootprint":"d8f52fe6484601f4","id":"0e15037594270280"},{"des":"C520","x_mm":75.75000000000014,"y_mm":40.099999999999966,"rotation":0,"layer":2,"expectedFootprint":"b525d74978469cce","id":"40115424da1424cc"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
