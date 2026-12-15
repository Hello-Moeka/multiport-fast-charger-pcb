const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
const rows=await eda.pcb_PrimitiveLine.getAll();const ids=rows.map(c=>c.getState_PrimitiveId());
if(ids.length&&!await eda.pcb_PrimitiveLine.delete(ids))throw Error('Delete failed');
await eda.pcb_Document.save();const remaining=(await eda.pcb_PrimitiveLine.getAll()).length;
if(remaining!==0)throw Error('Tracks not empty: '+remaining);
return {removed:ids.length,remaining};
