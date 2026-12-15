const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"R402","x_mm":60.949999999999996,"y_mm":69.8,"rotation":0,"layer":1,"expectedFootprint":"0dbdfafbe9148de9","id":"99753f229c3b603f"},{"des":"Q403","x_mm":52.8,"y_mm":75.7,"rotation":0,"layer":1,"expectedFootprint":"a6a6fa4087866a87","id":"2c5f8330167fa353"},{"des":"Q404","x_mm":61.4,"y_mm":75.7,"rotation":0,"layer":1,"expectedFootprint":"a6a6fa4087866a87","id":"349f5b4e76424e63"},{"des":"RT401","x_mm":35.5,"y_mm":67.0,"rotation":0,"layer":1,"expectedFootprint":"d8f52fe6484601f4","id":"e607512c7e2d60d6"},{"des":"J401","x_mm":52.5,"y_mm":5,"rotation":0,"layer":1,"expectedFootprint":"43966c80b3f0b27b","id":"79a8e8fb10f42b15"},{"des":"C413","x_mm":47.2500000000002,"y_mm":70.9000000000002,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"e4421d2a36e28d20"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
