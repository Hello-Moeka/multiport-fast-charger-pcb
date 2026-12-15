const pages=await eda.dmt_Schematic.getAllSchematicPagesInfo();
const result=[];
for(const uuid of ['82a8e1e205742c45','51634129074cf8ec','bc7077736ad0e819','6989069574a28474']){
const tab=await eda.dmt_EditorControl.openDocument(uuid);await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!==uuid||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong page');
result.push({uuid,texts:(await eda.sch_PrimitiveText.getAll()).map(t=>({id:t.getState_PrimitiveId(),text:t.getState_Content()})),wires:(await eda.sch_PrimitiveWire.getAll()).map(w=>({id:w.getState_PrimitiveId(),net:w.getState_Net()})),parts:(await eda.sch_PrimitiveComponent.getAll('part')).map(c=>c.getState_Designator())});
}
return {pages,result};
