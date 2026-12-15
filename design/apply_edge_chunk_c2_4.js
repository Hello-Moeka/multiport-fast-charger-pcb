const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C214","x_mm":49.050000000000225,"y_mm":35.89999999999995,"rotation":90,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"442eebd14d35d6ac"},{"des":"C215","x_mm":43.05000000000014,"y_mm":39.499999999999936,"rotation":0,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"735a6835618a03d0"},{"des":"C216","x_mm":41.45000000000012,"y_mm":36.699999999999946,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"603ddeed0b4781a4"},{"des":"C217","x_mm":46.85000000000019,"y_mm":39.499999999999936,"rotation":0,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"bf2a0a0d56d2df00"},{"des":"C218","x_mm":45.05000000000017,"y_mm":41.299999999999926,"rotation":0,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"1270e85a49aea32a"},{"des":"C219","x_mm":41.250000000000114,"y_mm":41.299999999999926,"rotation":180,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"da80e9d003ce3966"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
