const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C203","x_mm":40.3,"y_mm":30.6,"rotation":0,"layer":1,"expectedFootprint":"b525d74978469cce","id":"a55a419be58eecde"},{"des":"C204","x_mm":47.3,"y_mm":30.6,"rotation":0,"layer":1,"expectedFootprint":"b525d74978469cce","id":"558f382ac61052bb"},{"des":"U201","x_mm":44.3,"y_mm":36.65,"rotation":180,"layer":1,"expectedFootprint":"449a3d2ef63d7f5d","id":"ed6d3a93595d9d94"},{"des":"C205","x_mm":38.5,"y_mm":34.0,"rotation":90,"layer":1,"expectedFootprint":"79fbb29513a9eae8","id":"c0aad846334dde94"},{"des":"C212","x_mm":44.3,"y_mm":33.0,"rotation":0,"layer":1,"expectedFootprint":"79fbb29513a9eae8","id":"871908d31e788125"},{"des":"C209","x_mm":47.8,"y_mm":36.65,"rotation":90,"layer":1,"expectedFootprint":"79fbb29513a9eae8","id":"9dfd652da370e568"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
