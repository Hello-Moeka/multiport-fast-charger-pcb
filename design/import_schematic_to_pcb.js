const p=await eda.dmt_Project.getCurrentProjectInfo();
if(p?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');
await eda.dmt_EditorControl.activateDocument(tab);
if((await eda.pcb_PrimitiveComponent.getAll()).length)throw Error('PCB populated; inspect first');
const imported=await eda.pcb_Document.importChanges('af6e4dffceb39746');
return {imported,components:(await eda.pcb_PrimitiveComponent.getAll()).length,document:await eda.dmt_SelectControl.getCurrentDocumentInfo()};
