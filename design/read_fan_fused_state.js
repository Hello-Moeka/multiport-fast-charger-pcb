const tab=await eda.dmt_EditorControl.openDocument('51634129074cf8ec');await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='51634129074cf8ec')throw Error('Wrong page');
return {source:await eda.sys_FileManager.getDocumentSource(),wires:await eda.sch_PrimitiveWire.getAll(),attributes:await eda.sch_PrimitiveAttribute.getAll()};
