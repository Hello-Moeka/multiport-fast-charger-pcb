const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c') throw new Error('Not working project');
const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');
const activated=await eda.dmt_EditorControl.activateDocument(tab);
return {tab,activated,document:await eda.dmt_SelectControl.getCurrentDocumentInfo()};
