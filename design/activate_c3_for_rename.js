const tab=await eda.dmt_EditorControl.openDocument('1de01243998cbe88');await eda.dmt_EditorControl.activateDocument(tab);
return {doc:await eda.dmt_SelectControl.getCurrentDocumentInfo(),page:await eda.dmt_Schematic.getCurrentSchematicPageInfo()};
