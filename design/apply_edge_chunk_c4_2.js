const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C410","x_mm":40.8,"y_mm":70.05,"rotation":90,"layer":1,"expectedFootprint":"79fbb29513a9eae8","id":"78e79d1a862ed7ac"},{"des":"C411","x_mm":39.599999999999994,"y_mm":73.25,"rotation":0,"layer":1,"expectedFootprint":"79fbb29513a9eae8","id":"83feb239d8fb5815"},{"des":"L401","x_mm":55.0,"y_mm":62.0,"rotation":0,"layer":1,"expectedFootprint":"1fa06ebe68c24b09","id":"edac05c39d8297b0"},{"des":"C407","x_mm":62.099999999999994,"y_mm":64.7,"rotation":90,"layer":1,"expectedFootprint":"b525d74978469cce","id":"2c15d66bd055045f"},{"des":"C408","x_mm":62.099999999999994,"y_mm":59.6,"rotation":90,"layer":1,"expectedFootprint":"b525d74978469cce","id":"fdc347c5d978b2c4"},{"des":"R401","x_mm":52.8,"y_mm":69.8,"rotation":0,"layer":1,"expectedFootprint":"0dbdfafbe9148de9","id":"54a49b7572c2df5b"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
