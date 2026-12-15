const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C310","x_mm":8.5,"y_mm":70.05,"rotation":90,"layer":1,"expectedFootprint":"79fbb29513a9eae8","id":"2f027441d106aa59"},{"des":"C311","x_mm":7.3,"y_mm":73.25,"rotation":0,"layer":1,"expectedFootprint":"79fbb29513a9eae8","id":"8db19a41efb7360f"},{"des":"L301","x_mm":22.7,"y_mm":62.0,"rotation":0,"layer":1,"expectedFootprint":"1fa06ebe68c24b09","id":"b1dc8c94ea860f83"},{"des":"C307","x_mm":29.8,"y_mm":64.7,"rotation":90,"layer":1,"expectedFootprint":"b525d74978469cce","id":"5abca8998a290257"},{"des":"C308","x_mm":29.8,"y_mm":59.6,"rotation":90,"layer":1,"expectedFootprint":"b525d74978469cce","id":"9b977525947f5bb6"},{"des":"R301","x_mm":20.5,"y_mm":69.8,"rotation":0,"layer":1,"expectedFootprint":"0dbdfafbe9148de9","id":"a56ba0411357cf49"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
