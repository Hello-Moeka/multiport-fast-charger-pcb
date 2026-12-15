const tab=await eda.dmt_EditorControl.openDocument('bc7077736ad0e819');await eda.dmt_EditorControl.activateDocument(tab);
const c=(await eda.sch_PrimitiveComponent.getAll('part')).find(c=>c.getState_Designator()==='J1401');if(!c)throw Error('XT60 missing');
return {component:c,personalLibrary:await eda.lib_LibrariesList.getPersonalLibraryUuid(),projectLibrary:await eda.lib_LibrariesList.getProjectLibraryUuid(),sourceAPI:typeof eda.lib_Footprint.getDocumentSource,updateSourceAPI:typeof eda.lib_Footprint.updateDocumentSource,copyAPI:typeof eda.lib_Footprint.copy};
