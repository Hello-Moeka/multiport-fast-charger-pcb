const main=await eda.dmt_Schematic.modifySchematicPageName('bc7077736ad0e819','主输入与总保险');
await new Promise(r=>setTimeout(r,1800));
const branch=await eda.dmt_Schematic.modifySchematicPageName('6989069574a28474','六路分支保险');
await new Promise(r=>setTimeout(r,1800));
return {main,branch,pages:await eda.dmt_Schematic.getAllSchematicPagesInfo()};
