const tab=await eda.dmt_EditorControl.openDocument('7a63fffd1e96f4ee');
await eda.dmt_EditorControl.activateDocument(tab);
const wires=await eda.sch_PrimitiveWire.getAll();
return {wireCount:wires.length,wires,components:(await eda.sch_PrimitiveComponent.getAll('part')).map(c=>({des:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y()})),page:await eda.dmt_Schematic.getSchematicPageInfo('7a63fffd1e96f4ee'),sourcePrefix:(await eda.sys_FileManager.getDocumentSource()).slice(0,1600)};
