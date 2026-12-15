const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');
const out=[];for(const c of await eda.pcb_PrimitiveComponent.getAll()){
 const pp=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());out.push({des:c.getState_Designator(),layer:c.getState_Layer(),x:c.getState_X(),y:c.getState_Y(),rotation:c.getState_Rotation(),pads:pp.map(p=>({number:p.getState_PadNumber(),net:p.getState_Net(),x:p.getState_X(),y:p.getState_Y()}))});
}return out;
