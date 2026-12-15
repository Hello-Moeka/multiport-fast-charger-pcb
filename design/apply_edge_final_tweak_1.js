const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C214","x_mm":48.85000000000022,"y_mm":36.09999999999995,"rotation":90,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"442eebd14d35d6ac"},{"des":"C222","x_mm":60.85000000000039,"y_mm":37.49999999999994,"rotation":180,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"f87591604a8609be"},{"des":"R205","x_mm":51.45000000000026,"y_mm":37.49999999999994,"rotation":180,"layer":2,"expectedFootprint":"d8f52fe6484601f4","id":"49a1d19f3bd1041f"},{"des":"C313","x_mm":14.749999999999996,"y_mm":70.9000000000002,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"be1594a4672cb81b"},{"des":"C314","x_mm":16.549999999999997,"y_mm":71.10000000000021,"rotation":90,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"9d89f7460170d41f"},{"des":"C322","x_mm":28.549999999999994,"y_mm":72.50000000000023,"rotation":180,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"6026be98f77688b7"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
