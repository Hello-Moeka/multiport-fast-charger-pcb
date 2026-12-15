if((await eda.dmt_Project.getCurrentProjectInfo())?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const out=[];for(const [des,page] of [['L501','336dddd7ed6f08e7'],['L601','5aaa1f0dca3305ce']]){
 const tab=await eda.dmt_EditorControl.openDocument(page);await eda.dmt_EditorControl.activateDocument(tab);
 if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!==page)throw Error('Wrong page');
 const c=(await eda.sch_PrimitiveComponent.getAll('part')).find(c=>c.getState_Designator()===des);if(!c)throw Error('Missing inductor');
 const pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
 out.push({des,page,id:c.getState_PrimitiveId(),uniqueId:c.getState_UniqueId(),x:c.getState_X(),y:c.getState_Y(),rotation:c.getState_Rotation(),supplierId:c.getState_SupplierId(),pins:pins.map(q=>({number:q.getState_PinNumber(),x:q.getState_X(),y:q.getState_Y(),rotation:q.getState_Rotation()})),wires:(await eda.sch_PrimitiveWire.getAll()).map(q=>({id:q.getState_PrimitiveId(),net:q.getState_Net(),line:q.getState_Line()})),source:await eda.sys_FileManager.getDocumentSource()});
}return out;
