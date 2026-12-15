const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
const all=await eda.pcb_PrimitiveComponent.getAll();if(all.length!==233)throw Error('Unexpected count');
const plan=[['J101',8,36.8],['J201',41,36.8],['J301',8,77.1],['J401',41,77.1],['J1401',8.5,86.5]];
const changes=[];
for(const [des,x,y] of plan){
 const first=all.find(c=>c.getState_Designator()===des);if(!first)throw Error('Missing '+des);
 const c=await eda.pcb_PrimitiveComponent.get(first.getState_PrimitiveId());
 const before={x:c.getState_X(),y:c.getState_Y(),rotation:c.getState_Rotation()};
 c.setState_X(x/.0254);c.setState_Y(y/.0254);await c.done();await new Promise(r=>setTimeout(r,220));
 changes.push({des,before,x_mm:x,y_mm:y});
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();
return {changes,reason:'Reserve provisional vertical USB plug clearance to tall neighboring capacitors and XT60; physical cable-fit confirmation remains'};
