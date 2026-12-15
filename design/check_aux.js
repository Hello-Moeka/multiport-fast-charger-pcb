const project=await eda.dmt_Project.getCurrentProjectInfo();
if (project?.uuid !== '90cd93fd22eb4eec8737e57b1e9c960c') throw new Error('Not working project');
const tab=await eda.dmt_EditorControl.openDocument('51634129074cf8ec');
const violations=await eda.sch_Drc.check(true,false,true);
const bounds=await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {violations,bounds};
