const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C403","x_mm":40.3,"y_mm":65.6,"rotation":0,"layer":1,"expectedFootprint":"b525d74978469cce","id":"6a5277498016f805"},{"des":"C404","x_mm":47.3,"y_mm":65.6,"rotation":0,"layer":1,"expectedFootprint":"b525d74978469cce","id":"7e918ac246469b7e"},{"des":"U401","x_mm":44.3,"y_mm":71.65,"rotation":180,"layer":1,"expectedFootprint":"449a3d2ef63d7f5d","id":"65dea30f0ba726c6"},{"des":"C405","x_mm":38.5,"y_mm":69.0,"rotation":90,"layer":1,"expectedFootprint":"79fbb29513a9eae8","id":"3a6128ff42d57ab9"},{"des":"C412","x_mm":44.3,"y_mm":68.0,"rotation":0,"layer":1,"expectedFootprint":"79fbb29513a9eae8","id":"1c6e8a43c237e4ec"},{"des":"C409","x_mm":47.8,"y_mm":71.65,"rotation":90,"layer":1,"expectedFootprint":"79fbb29513a9eae8","id":"7401dfc187ad7650"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
