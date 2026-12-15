const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"R302","x_mm":28.65,"y_mm":69.8,"rotation":0,"layer":1,"expectedFootprint":"0dbdfafbe9148de9","id":"e3e406f106d59b49"},{"des":"Q303","x_mm":20.5,"y_mm":75.7,"rotation":0,"layer":1,"expectedFootprint":"a6a6fa4087866a87","id":"e1b85e4828d3fc58"},{"des":"Q304","x_mm":29.1,"y_mm":75.7,"rotation":0,"layer":1,"expectedFootprint":"a6a6fa4087866a87","id":"0a4410791ede8bab"},{"des":"RT301","x_mm":3.2,"y_mm":67.0,"rotation":0,"layer":1,"expectedFootprint":"d8f52fe6484601f4","id":"bd02e2d00c51a9b7"},{"des":"J301","x_mm":37.5,"y_mm":5,"rotation":0,"layer":1,"expectedFootprint":"43966c80b3f0b27b","id":"c83a31b50150ae54"},{"des":"C313","x_mm":14.949999999999998,"y_mm":70.9000000000002,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"be1594a4672cb81b"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
