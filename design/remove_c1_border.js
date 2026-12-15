const p=await eda.dmt_Project.getCurrentProjectInfo();if(p?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument('7a63fffd1e96f4ee');await eda.dmt_EditorControl.activateDocument(tab);
const frames=await eda.sch_PrimitiveComponent.getAll('sheet');
if(frames.length!==1)throw Error('Unexpected drawing frame count');
const f=frames[0],props=f.getState_OtherProperty();
if(f.getState_PrimitiveId()!=='5c5ad9872b8a5476'||props?.Border!=='1')throw Error('Unexpected sheet frame');
const deleted=await eda.sch_PrimitiveComponent.delete(f.getState_PrimitiveId());
return {deleted,remainingFrames:(await eda.sch_PrimitiveComponent.getAll('sheet')).length,saved:await eda.sch_Document.save()};
