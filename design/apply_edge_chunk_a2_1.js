const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C603","x_mm":72.6,"y_mm":74.6,"rotation":0,"layer":1,"expectedFootprint":"b525d74978469cce","id":"66b6ad801acf127a"},{"des":"C604","x_mm":79.0,"y_mm":74.6,"rotation":0,"layer":1,"expectedFootprint":"b525d74978469cce","id":"4c0d6e48d083cb9c"},{"des":"U601","x_mm":76.6,"y_mm":80.65,"rotation":180,"layer":1,"expectedFootprint":"5b0f5e1612304b18","id":"0286bbeb832447ff"},{"des":"C605","x_mm":70.8,"y_mm":78.0,"rotation":90,"layer":1,"expectedFootprint":"79fbb29513a9eae8","id":"38704f471aa9fe05"},{"des":"C610","x_mm":73.1,"y_mm":79.05,"rotation":90,"layer":1,"expectedFootprint":"79fbb29513a9eae8","id":"2ac18390d047b436"},{"des":"C611","x_mm":71.89999999999999,"y_mm":82.25,"rotation":0,"layer":1,"expectedFootprint":"79fbb29513a9eae8","id":"c48dd4f241308550"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
