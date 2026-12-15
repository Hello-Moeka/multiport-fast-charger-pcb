const p=await eda.dmt_Project.getCurrentProjectInfo();
if(p?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument('bc7077736ad0e819');
await eda.dmt_EditorControl.activateDocument(tab);
const parts=await eda.sch_PrimitiveComponent.getAll('part');
const list=[];
for(const c of parts)list.push({des:c.getState_Designator(),id:c.getState_PrimitiveId(),pins:(await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())).map(q=>({number:q.getState_PinNumber(),name:q.getState_PinName(),x:q.getState_X(),y:q.getState_Y(),rotation:q.getState_Rotation()}))});
return {page:await eda.dmt_SelectControl.getCurrentDocumentInfo(),parts:list,wireCount:(await eda.sch_PrimitiveWire.getAll()).length,source:await eda.sys_FileManager.getDocumentSource()};
