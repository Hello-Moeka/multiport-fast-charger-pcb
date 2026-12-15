const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C414","x_mm":49.050000000000225,"y_mm":70.9000000000002,"rotation":90,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"4a53072735a8d56c"},{"des":"C415","x_mm":43.05000000000014,"y_mm":74.50000000000026,"rotation":0,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"1b54409ce2eeda03"},{"des":"C416","x_mm":41.45000000000012,"y_mm":71.70000000000022,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"23f0ba37ca73b392"},{"des":"C417","x_mm":46.85000000000019,"y_mm":74.50000000000026,"rotation":0,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"dbacc52545545dc5"},{"des":"C418","x_mm":45.05000000000017,"y_mm":76.30000000000028,"rotation":0,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"5aa70a30e5bab019"},{"des":"C419","x_mm":41.250000000000114,"y_mm":76.30000000000028,"rotation":180,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"2ca7ef9293a657a7"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
