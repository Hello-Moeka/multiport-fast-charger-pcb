const tab=await eda.dmt_EditorControl.openDocument('7a63fffd1e96f4ee');await eda.dmt_EditorControl.activateDocument(tab);
const frames=await eda.sch_PrimitiveComponent.getAll('sheet');
const zoom=await eda.dmt_EditorControl.zoomTo(1150,620,55,tab);
return {zoom,frames};
