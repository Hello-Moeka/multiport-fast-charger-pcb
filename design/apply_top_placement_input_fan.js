const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');
await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
const all=await eda.pcb_PrimitiveComponent.getAll();if(all.length!==233)throw Error('Unexpected part count');
const plan=[{"des":"J1401","x_mm":8.5,"y_mm":86.1,"rotation":0,"layer":1,"expectedFootprint":"0c6f857f567a66c3"},{"des":"F1401","x_mm":27,"y_mm":83.6,"rotation":0,"layer":1,"expectedFootprint":"a824d3bddf7d29e4"},{"des":"C1404","x_mm":26,"y_mm":93.1,"rotation":0,"layer":1,"expectedFootprint":"3f9224d5d15b43be"},{"des":"C1405","x_mm":39,"y_mm":93.1,"rotation":0,"layer":1,"expectedFootprint":"3f9224d5d15b43be"},{"des":"C1402","x_mm":18,"y_mm":89.7,"rotation":90,"layer":1,"expectedFootprint":"b525d74978469cce"},{"des":"C1403","x_mm":18,"y_mm":94.9,"rotation":90,"layer":1,"expectedFootprint":"b525d74978469cce"},{"des":"D1401","x_mm":40.1,"y_mm":83.52,"rotation":0,"layer":1,"expectedFootprint":"12f918334f1f3604"},{"des":"J701","x_mm":82,"y_mm":12.85,"rotation":0,"layer":1,"expectedFootprint":"b63111c50c77d196"},{"des":"U701","x_mm":49.9,"y_mm":84,"rotation":0,"layer":1,"expectedFootprint":"a0847eb9c16fdd1a"},{"des":"L701","x_mm":59,"y_mm":93.5,"rotation":0,"layer":1,"expectedFootprint":"22d9dad8c140b81c"},{"des":"C701","x_mm":55,"y_mm":85.1,"rotation":0,"layer":1,"expectedFootprint":"b525d74978469cce"},{"des":"C702","x_mm":60.2,"y_mm":85.1,"rotation":0,"layer":1,"expectedFootprint":"b525d74978469cce"},{"des":"C703","x_mm":49.9,"y_mm":92.1,"rotation":0,"layer":1,"expectedFootprint":"b525d74978469cce"},{"des":"C704","x_mm":49.9,"y_mm":96.5,"rotation":0,"layer":1,"expectedFootprint":"b525d74978469cce"},{"des":"C705","x_mm":49.9,"y_mm":89.3,"rotation":0,"layer":1,"expectedFootprint":"79fbb29513a9eae8"},{"des":"R703","x_mm":54.35,"y_mm":81.1,"rotation":0,"layer":1,"expectedFootprint":"d8f52fe6484601f4"},{"des":"R702","x_mm":58,"y_mm":81.1,"rotation":0,"layer":1,"expectedFootprint":"d8f52fe6484601f4"},{"des":"C707","x_mm":54.5,"y_mm":82.8,"rotation":0,"layer":1,"expectedFootprint":"79fbb29513a9eae8"},{"des":"C706","x_mm":46.500000000000014,"y_mm":89.89999999999944,"rotation":90,"layer":1,"expectedFootprint":"79fbb29513a9eae8"},{"des":"R701","x_mm":46.40000000000001,"y_mm":82.19999999999987,"rotation":90,"layer":1,"expectedFootprint":"d8f52fe6484601f4"},{"des":"R704","x_mm":46.40000000000001,"y_mm":86.29999999999964,"rotation":90,"layer":1,"expectedFootprint":"d8f52fe6484601f4"},{"des":"R1401","x_mm":18.0,"y_mm":82.0,"rotation":90,"layer":1,"expectedFootprint":"d8f52fe6484601f4"},{"des":"R1402","x_mm":33.25,"y_mm":78.75,"rotation":270,"layer":1,"expectedFootprint":"d8f52fe6484601f4"}];
const updated=[];
for(const p of plan){
 const first=all.find(c=>c.getState_Designator()===p.des);if(!first)throw Error('Missing '+p.des);
 const c=await eda.pcb_PrimitiveComponent.get(first.getState_PrimitiveId());
 if(c.getState_Footprint()?.uuid!==p.expectedFootprint||c.getState_Layer()!==1)throw Error('Unexpected footprint/side '+p.des);
 const before={x:c.getState_X(),y:c.getState_Y(),rotation:c.getState_Rotation()};
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();
 updated.push({des:p.des,before,target_mm:{x:p.x_mm,y:p.y_mm,rotation:p.rotation}});
 await new Promise(r=>setTimeout(r,220));
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();
await eda.dmt_EditorControl.zoomTo(50/.0254,50/.0254,1.7,tab);
return {updated,status:'initial_top_side_placement_unrouted_silkscreen_deferred'};
