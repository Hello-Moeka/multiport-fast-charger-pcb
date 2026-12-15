const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');
const rules=await eda.pcb_Drc.getCurrentRuleConfiguration();
const lines=await eda.pcb_PrimitiveLine.getAll(),vias=await eda.pcb_PrimitiveVia.getAll(),pours=await eda.pcb_PrimitivePour.getAll();
const errors=await eda.pcb_Drc.check(true,false,true);
return {rules,lineCount:lines.length,viaCount:vias.length,pourCount:pours.length,errors};
