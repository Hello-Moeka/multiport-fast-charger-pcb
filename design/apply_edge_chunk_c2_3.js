const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"R202","x_mm":60.949999999999996,"y_mm":34.8,"rotation":0,"layer":1,"expectedFootprint":"0dbdfafbe9148de9","id":"ab71c1890fe5d4f5"},{"des":"Q203","x_mm":52.8,"y_mm":40.7,"rotation":0,"layer":1,"expectedFootprint":"a6a6fa4087866a87","id":"6051941fd6495097"},{"des":"Q204","x_mm":61.4,"y_mm":40.7,"rotation":0,"layer":1,"expectedFootprint":"a6a6fa4087866a87","id":"92cc33fc1d126743"},{"des":"RT201","x_mm":35.5,"y_mm":32.0,"rotation":0,"layer":1,"expectedFootprint":"d8f52fe6484601f4","id":"5d99308eb22272f9"},{"des":"J201","x_mm":22.5,"y_mm":5,"rotation":0,"layer":1,"expectedFootprint":"43966c80b3f0b27b","id":"036e22e87ddf1fa3"},{"des":"C213","x_mm":47.2500000000002,"y_mm":35.89999999999995,"rotation":270,"layer":2,"expectedFootprint":"79fbb29513a9eae8","id":"3e0d1ac5ef48c855"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
