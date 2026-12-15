const tab=await eda.lib_Footprint.openInEditor('f0386f308a504260ada3efc968dc09f4','9d12505a4e644070825fc7292186f23f');
if(!tab)throw Error('Private footprint not opened');await eda.dmt_EditorControl.activateDocument(tab);
return {tab,document:await eda.dmt_SelectControl.getCurrentDocumentInfo(),source:await eda.sys_FileManager.getDocumentSource()};
