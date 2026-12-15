const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
const all=await eda.pcb_PrimitiveComponent.getAll();if(all.length!==233)throw Error('Unexpected PCB count');
// First electrical placement trial: MOS pair has a common SW edge; VIN/GND
// ceramics sit beside the opposite edge. Gate/sense routing is still pending.
// Final cell size and the other 5 cells are intentionally not claimed here.
const plan=[
 ['Q101',7.5,18,0],['Q102',13.5,18,180],
 ['C103',8,23.4,0],['C104',13.9,23.4,0],
 ['U101',11.5,28.7,180],['C105',5.7,26.8,90],
 ['C112',11.5,25.8,0],['L101',22.2,18.7,0],
 ['C107',27.9,26,0],['C108',27.9,29.5,0],
 ['C101',6.0,6.0,0],['C102',17.0,6.0,0],['C106',28.0,6.0,0]
];
const result=[];
for(const [des,x,y,rotation] of plan){
 const first=all.find(c=>c.getState_Designator()===des);if(!first)throw Error('Missing '+des);
 const c=await eda.pcb_PrimitiveComponent.get(first.getState_PrimitiveId());
 const before={x:c.getState_X(),y:c.getState_Y(),rotation:c.getState_Rotation(),layer:c.getState_Layer()};
 if(before.layer!==1)throw Error('Unexpected component side '+des);
 c.setState_X(x/.0254);c.setState_Y(y/.0254);c.setState_Rotation(rotation);await c.done();
 result.push({des,before,target_mm:{x,y,rotation}});await new Promise(r=>setTimeout(r,220));
}
await eda.pcb_Document.save();
await eda.dmt_EditorControl.zoomTo(17/.0254,18/.0254,80,tab);
return {placed:result,status:'first_C1_power_core_trial_not_routed'};
