const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
const cs=await eda.pcb_PrimitiveComponent.getAll();const applied=[];
for(const [des,y] of [['U101',29.1],['C112',25.725]]){
 const c=await eda.pcb_PrimitiveComponent.get(cs.find(c=>c.getState_Designator()===des).getState_PrimitiveId());
 c.setState_Y(y/.0254);await c.done();applied.push({des,y_mm:y});await new Promise(r=>setTimeout(r,250));
}
await eda.pcb_Document.save();return {applied};
