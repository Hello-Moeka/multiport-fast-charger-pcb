const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C521","x_mm":73.1500000000001,"y_mm":35.89999999999998,"rotation":270,"layer":2,"expectedFootprint":"b525d74978469cce","id":"48a484af63ceeb96"},{"des":"C509","x_mm":72.3500000000001,"y_mm":40.29999999999996,"rotation":90,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"42e1930fd5ca1046"},{"des":"C514","x_mm":79.3500000000002,"y_mm":38.29999999999997,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"344c1be3d610b53d"},{"des":"C515","x_mm":80.35000000000021,"y_mm":35.49999999999998,"rotation":0,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"3d6fcf5433703762"},{"des":"C518","x_mm":81.15000000000022,"y_mm":38.29999999999997,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"de1a2e049001dc0a"},{"des":"R504","x_mm":75.95000000000014,"y_mm":33.09999999999999,"rotation":90,"layer":2,"expectedFootprint":"d8f52fe6484601f4","id":"fbafcd428b21dad9"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
