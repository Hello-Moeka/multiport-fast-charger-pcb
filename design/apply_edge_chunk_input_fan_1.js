const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==233)throw Error('Part count');
const plan=[{"des":"D1401","x_mm":40.1,"y_mm":83.52,"rotation":0,"layer":1,"expectedFootprint":"12f918334f1f3604","id":"b9362a7c62ae8f2d"},{"des":"J701","x_mm":60.2,"y_mm":81,"rotation":0,"layer":1,"expectedFootprint":"b63111c50c77d196","id":"00fa69834fa1597f"},{"des":"U701","x_mm":49.9,"y_mm":84,"rotation":0,"layer":1,"expectedFootprint":"a0847eb9c16fdd1a","id":"4e744279d665d50c"},{"des":"L701","x_mm":59,"y_mm":93.5,"rotation":0,"layer":1,"expectedFootprint":"22d9dad8c140b81c","id":"e7dd67ee9da46404"},{"des":"C701","x_mm":55,"y_mm":85.1,"rotation":0,"layer":1,"expectedFootprint":"b525d74978469cce","id":"c082b35445c58dc8"},{"des":"C702","x_mm":60.2,"y_mm":85.1,"rotation":0,"layer":1,"expectedFootprint":"b525d74978469cce","id":"12203e757408819f"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'two_sided_edge_ports_initial_placement_unrouted'};
