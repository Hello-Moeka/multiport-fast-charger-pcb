const tab=await eda.dmt_EditorControl.openDocument('82a8e1e205742c45');await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='82a8e1e205742c45'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong notes page');
const ts=await eda.sch_PrimitiveText.getAll();
return {texts:ts.map(t=>({id:t.getState_PrimitiveId(),text:t.getState_Content(),x:t.getState_X(),y:t.getState_Y()}))};
