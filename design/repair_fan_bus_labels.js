const tab=await eda.dmt_EditorControl.openDocument('51634129074cf8ec');await eda.dmt_EditorControl.activateDocument(tab);
if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='51634129074cf8ec')throw Error('Wrong page');
const ids=(await eda.sch_PrimitiveWire.getAll()).filter(w=>w.getState_Net()==='BUS_32V_PROTECTED').map(w=>w.getState_PrimitiveId());
const done=[];
for(const id of ids){const w=await eda.sch_PrimitiveWire.get(id);if(!w)throw Error('Wire missing');w.setState_Net('BUS_32V_FUSED');await w.done();await new Promise(r=>setTimeout(r,250));done.push(id);}
await eda.sch_Document.save();
return {repaired:done};
