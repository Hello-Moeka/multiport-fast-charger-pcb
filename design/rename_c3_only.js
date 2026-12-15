const page=await eda.dmt_Schematic.getCurrentSchematicPageInfo();
if(page?.uuid!=='1de01243998cbe88')throw Error('Wrong active page');
return {ok:await eda.dmt_Schematic.modifySchematicPageName(page.uuid,'C3 - 140W Type-C'),pages:await eda.dmt_Schematic.getAllSchematicPagesInfo(),project:await eda.dmt_Project.getCurrentProjectInfo()};
