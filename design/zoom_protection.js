const tab='6989069574a28474@90cd93fd22eb4eec8737e57b1e9c960c';
await eda.dmt_EditorControl.activateDocument(tab);
return {bounds:await eda.dmt_EditorControl.zoomToAllPrimitives(tab)};
