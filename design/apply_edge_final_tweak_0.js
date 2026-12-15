const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C113","x_mm":14.749999999999996,"y_mm":35.89999999999995,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"841d3124acf18993"},{"des":"C114","x_mm":16.549999999999997,"y_mm":36.09999999999995,"rotation":90,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"31b8a6ec4054fa2d"},{"des":"C121","x_mm":17.749999999999996,"y_mm":23.299999999999994,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"0b93c7606b26721d"},{"des":"C122","x_mm":28.549999999999994,"y_mm":37.49999999999994,"rotation":180,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"309d56fc99a25c7e"},{"des":"R105","x_mm":19.149999999999995,"y_mm":37.49999999999994,"rotation":180,"layer":2,"expectedFootprint":"d8f52fe6484601f4","id":"de98019504b1ffce"},{"des":"C213","x_mm":47.050000000000196,"y_mm":35.89999999999995,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"3e0d1ac5ef48c855"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
