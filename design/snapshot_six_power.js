const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const selected=[{"uuid": "7a63fffd1e96f4ee", "name": "01_C1_140W_功率级草稿"}, {"uuid": "6f2bc2cb0ba04d1f", "name": "02_C2_140W_功率级草稿"}, {"uuid": "1de01243998cbe88", "name": "03_C3_140W_功率级草稿"}, {"uuid": "1ac89735a2062d51", "name": "04_C4_140W_功率级草稿"}, {"uuid": "336dddd7ed6f08e7", "name": "05_A1_公版功率级草稿"}, {"uuid": "5aaa1f0dca3305ce", "name": "06_A2_公版功率级草稿"}];
const results=[];
for(const info of selected){
 const tab=await eda.dmt_EditorControl.openDocument(info.uuid);
 await eda.dmt_EditorControl.activateDocument(tab);
 const frames=await eda.sch_PrimitiveComponent.getAll('sheet');
 if(frames.length>1)throw Error('Unexpected drawing frames');
 if(frames.length===1)await eda.sch_PrimitiveComponent.delete(frames[0].getState_PrimitiveId());
 await eda.sch_Document.save();
 results.push({page:info.uuid,name:info.name,source:await eda.sys_FileManager.getDocumentSource(),wireCount:(await eda.sch_PrimitiveWire.getAll()).length});
}
const f=await eda.sch_ManufactureData.getNetlistFile('six_power_draft','EasyEDA');
return {pages:results,netlist:f?await f.text():null,drc:await eda.sch_Drc.check(true,false,true)};
