const p=await eda.dmt_Project.getCurrentProjectInfo();
if(p?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');
await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.documentType!==3)throw Error('Wrong active PCB');
const before=await eda.sys_FileManager.getDocumentSource();
if((await eda.pcb_PrimitiveLine.getAll()).length)throw Error('PCB has lines; inspect first');
let id=null,error=null;
try{const l=await eda.pcb_PrimitiveLine.create('',11,0,0,3937.007874,0,5,false);id=l?.getState_PrimitiveId()??null;}catch(e){error=String(e);}
await eda.pcb_Document.save();
return {doc,before,id,error,lines:(await eda.pcb_PrimitiveLine.getAll()).length};
