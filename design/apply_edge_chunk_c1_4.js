const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C114","x_mm":16.749999999999996,"y_mm":35.89999999999995,"rotation":90,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"31b8a6ec4054fa2d"},{"des":"C115","x_mm":10.749999999999998,"y_mm":39.499999999999936,"rotation":0,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"fe2512c900485be3"},{"des":"C116","x_mm":9.149999999999999,"y_mm":36.699999999999946,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"ad2c5ae29c91f10f"},{"des":"C117","x_mm":14.549999999999997,"y_mm":39.499999999999936,"rotation":0,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"2915028fc875f2e4"},{"des":"C118","x_mm":12.749999999999996,"y_mm":41.299999999999926,"rotation":0,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"9bc262a9aad22ec3"},{"des":"C119","x_mm":8.949999999999998,"y_mm":41.299999999999926,"rotation":180,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"8b6b1a1b945165e5"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
