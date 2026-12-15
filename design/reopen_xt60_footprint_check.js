const uuid='f0386f308a504260ada3efc968dc09f4',library='9d12505a4e644070825fc7292186f23f';
await eda.dmt_EditorControl.closeDocument(uuid+'@'+library);
const tab=await eda.lib_Footprint.openInEditor(uuid,library);if(!tab)throw Error('Cannot reopen private footprint');await eda.dmt_EditorControl.activateDocument(tab);
return {document:await eda.dmt_SelectControl.getCurrentDocumentInfo(),source:await eda.sys_FileManager.getDocumentSource()};
