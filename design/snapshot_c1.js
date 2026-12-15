const p=await eda.dmt_Project.getCurrentProjectInfo();if(p?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument('7a63fffd1e96f4ee');await eda.dmt_EditorControl.activateDocument(tab);
const f=await eda.sch_ManufactureData.getNetlistFile('c1_power_draft','EasyEDA');
const source=await eda.sys_FileManager.getDocumentSource();
return {netlist:f?await f.text():null,source,drc:await eda.sch_Drc.check(true,false,true),wireCount:(await eda.sch_PrimitiveWire.getAll()).length};
