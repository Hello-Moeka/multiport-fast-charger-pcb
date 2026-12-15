const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
const cs=await eda.pcb_PrimitiveComponent.getAll();
// Move reference text only. Copper pads, bodies and electrical placement
// remain unchanged. A small font is used only in the narrow C104 gap.
const plan=[
 ['C101',6,11.7,0,32],['C102',17,11.7,0,32],['C106',28,11.7,0,32],
 ['Q101',7.5,13.45,0,32],['Q102',13.5,13.4,0,32],['L101',22.2,12.15,0,32],
 ['C103',4.9,23.4,90,32],['C104',16.72,23.4,90,26],
 ['C105',3.8,26.8,90,32],['C112',19,25.725,0,32],
 ['U101',11.5,32.4,0,32],['C107',32,26,90,32],['C108',32,29.5,90,32]
];
const changes=[];
for(const [des,x,y,rotation,fontSize] of plan){
 const c=cs.find(c=>c.getState_Designator()===des);if(!c)throw Error('Missing '+des);
 const attrs=await eda.pcb_PrimitiveAttribute.getAll(c.getState_PrimitiveId());
 const a=attrs.find(a=>a.getState_Key()==='Designator');if(!a)throw Error('No designator attribute '+des);
 const id=a.getState_PrimitiveId();
 const result=await eda.pcb_PrimitiveAttribute.modify(id,{x:x/.0254,y:y/.0254,rotation,fontSize,lineWidth:6,alignMode:5,keyVisible:false,valueVisible:true});
 if(!result)throw Error('Failed attribute update '+des);
 changes.push({des,id,x_mm:x,y_mm:y,rotation,fontSize_mil:fontSize});await new Promise(r=>setTimeout(r,220));
}
await eda.pcb_Document.save();return {changes};
