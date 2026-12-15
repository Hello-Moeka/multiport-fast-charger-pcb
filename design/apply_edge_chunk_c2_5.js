const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C220","x_mm":39.65000000000009,"y_mm":38.49999999999994,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"e9c0b291abb3ef9f"},{"des":"C221","x_mm":34.85000000000002,"y_mm":22.299999999999997,"rotation":0,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"cc1bac8e371d83b6"},{"des":"C222","x_mm":60.85000000000039,"y_mm":37.699999999999946,"rotation":180,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"f87591604a8609be"},{"des":"R203","x_mm":45.05000000000017,"y_mm":43.09999999999992,"rotation":0,"layer":2,"expectedFootprint":"d8f52fe6484601f4","id":"e007d817625f71fe"},{"des":"R204","x_mm":46.250000000000185,"y_mm":33.09999999999996,"rotation":180,"layer":2,"expectedFootprint":"d8f52fe6484601f4","id":"3e7f6e0fd9c47a77"},{"des":"R205","x_mm":49.65000000000023,"y_mm":39.69999999999993,"rotation":270,"layer":2,"expectedFootprint":"d8f52fe6484601f4","id":"49a1d19f3bd1041f"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
