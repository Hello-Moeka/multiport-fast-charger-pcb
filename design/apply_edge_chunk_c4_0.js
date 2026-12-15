const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"C401","x_mm":38.3,"y_mm":51.0,"rotation":0,"layer":1,"expectedFootprint":"a3a09be7fa54b7b3","id":"1ee7151ac84ab141"},{"des":"C402","x_mm":48.8,"y_mm":51.0,"rotation":0,"layer":1,"expectedFootprint":"a3a09be7fa54b7b3","id":"4cbce06c7b958728"},{"des":"C406","x_mm":59.3,"y_mm":51.0,"rotation":0,"layer":1,"expectedFootprint":"a3a09be7fa54b7b3","id":"a77f20c4d5386f1f"},{"des":"F1101","x_mm":34.8,"y_mm":61.5,"rotation":90,"layer":1,"expectedFootprint":"42af30e2cd43835e","id":"cb6009790b69cecd"},{"des":"Q401","x_mm":40.3,"y_mm":60.4,"rotation":0,"layer":1,"expectedFootprint":"a6a6fa4087866a87","id":"d4d0ca3ac7a588d9"},{"des":"Q402","x_mm":46.3,"y_mm":60.35,"rotation":180,"layer":1,"expectedFootprint":"a6a6fa4087866a87","id":"1e885f3d2e2d5d8f"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
