const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C612","x_mm":76.6,"y_mm":77.0,"rotation":0,"layer":1,"expectedFootprint":"79fbb29513a9eae8","id":"09a082aa54f6660e"},{"des":"L601","x_mm":89.39999999999999,"y_mm":73.9,"rotation":180,"layer":1,"expectedFootprint":"502443cf1739c01a","id":"c0f2d6e5075cc043"},{"des":"C607","x_mm":87.0,"y_mm":83.7,"rotation":0,"layer":1,"expectedFootprint":"b525d74978469cce","id":"def602591b3201a6"},{"des":"C608","x_mm":92.69999999999999,"y_mm":83.7,"rotation":0,"layer":1,"expectedFootprint":"b525d74978469cce","id":"a12213d10b914007"},{"des":"R601","x_mm":87.19999999999999,"y_mm":87.7,"rotation":0,"layer":1,"expectedFootprint":"0dbdfafbe9148de9","id":"f76378c12ebad021"},{"des":"R602","x_mm":85.64999999999999,"y_mm":91.6,"rotation":0,"layer":1,"expectedFootprint":"0dbdfafbe9148de9","id":"2776f2e3c6012089"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
