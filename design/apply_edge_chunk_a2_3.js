const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C619","x_mm":70.8,"y_mm":88.0,"rotation":0,"layer":1,"expectedFootprint":"b525d74978469cce","id":"ed631b721a9449c5"},{"des":"RT601","x_mm":67.8,"y_mm":76.0,"rotation":0,"layer":1,"expectedFootprint":"d8f52fe6484601f4","id":"3bdc34454366f968"},{"des":"Q603","x_mm":93.3,"y_mm":95.5,"rotation":90,"layer":1,"expectedFootprint":"a6a6fa4087866a87","id":"5e55a013f410132a"},{"des":"J601","x_mm":89,"y_mm":5,"rotation":0,"layer":1,"expectedFootprint":"9f952a936ed55337","id":"0cc925effbf03098"},{"des":"C620","x_mm":75.75000000000014,"y_mm":84.30000000000015,"rotation":0,"layer":2,"expectedFootprint":"b525d74978469cce","id":"5e2de116c021895c"},{"des":"C621","x_mm":72.9500000000001,"y_mm":80.1000000000001,"rotation":270,"layer":2,"expectedFootprint":"b525d74978469cce","id":"b37237bda29ed986"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
