const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C620","x_mm":75.75000000000014,"y_mm":84.10000000000015,"rotation":0,"layer":2,"expectedFootprint":"b525d74978469cce","id":"5e2de116c021895c"},{"des":"C621","x_mm":73.1500000000001,"y_mm":79.90000000000009,"rotation":270,"layer":2,"expectedFootprint":"b525d74978469cce","id":"b37237bda29ed986"},{"des":"C609","x_mm":72.3500000000001,"y_mm":84.30000000000015,"rotation":90,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"998f14e0f40dc03a"},{"des":"C614","x_mm":79.3500000000002,"y_mm":82.30000000000013,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"1ca6bc3fd8b75114"},{"des":"C615","x_mm":80.35000000000021,"y_mm":79.50000000000009,"rotation":0,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"45b53bd80c1b95df"},{"des":"C618","x_mm":81.15000000000022,"y_mm":82.30000000000013,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"3bfac39b57991686"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
