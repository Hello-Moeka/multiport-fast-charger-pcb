const project=await eda.dmt_Project.getCurrentProjectInfo();
if (project?.uuid !== '90cd93fd22eb4eec8737e57b1e9c960c') throw new Error('Not working project');
const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');
const lines=await eda.pcb_PrimitiveLine.getAll(undefined,11);
const bounds=await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {edgeCount:lines.length,edges:lines.map(l=>({x1:l.getState_StartX(),y1:l.getState_StartY(),x2:l.getState_EndX(),y2:l.getState_EndY()})),bounds};
