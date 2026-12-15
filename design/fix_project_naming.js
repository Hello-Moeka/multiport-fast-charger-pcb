const p=await eda.dmt_Project.getCurrentProjectInfo();
if(p?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const pause=()=>new Promise(r=>setTimeout(r,1800));
const changes=[
 ['82a8e1e205742c45','设计说明与电源总览'],
 ['6989069574a28474','六路输入保护'],
 ['7a63fffd1e96f4ee','C1 - 140W Type-C'],
 ['6f2bc2cb0ba04d1f','C2 - 140W Type-C'],
 ['1de01243998cbe88','C3 - 140W Type-C'],
 ['1ac89735a2062d51','C4 - 140W Type-C'],
 ['336dddd7ed6f08e7','A1 - 公版 Type-A'],
 ['5aaa1f0dca3305ce','A2 - 公版 Type-A'],
 ['51634129074cf8ec','12V 风扇电源'],
];
const results=[];
for(const [uuid,name] of changes){
 const before=await eda.dmt_Schematic.getSchematicPageInfo(uuid);
 if(before?.name!==name){
  await eda.dmt_Schematic.modifySchematicPageName(uuid,name);await pause();
 }
 const after=await eda.dmt_Schematic.getSchematicPageInfo(uuid);
 results.push({uuid,name:after?.name});
 if(after?.name!==name)throw Error('Rename not applied '+uuid);
}
let pages=await eda.dmt_Schematic.getAllSchematicPagesInfo();
const ordered=changes.map(([uuid])=>pages.find(x=>x.uuid===uuid));
if(ordered.some(x=>!x)||pages.length!==ordered.length)throw Error('Unexpected page set');
await eda.dmt_Schematic.reorderSchematicPages('af6e4dffceb39746',ordered);await pause();
await eda.dmt_Schematic.modifySchematicName('af6e4dffceb39746','六路独立快充原理图');await pause();
await eda.dmt_Pcb.modifyPcbName('fbf1394b3f9c5b81','六口快充 PCB');await pause();
await eda.dmt_Panel.modifyPanelName('3888c8c2ce78065b','拼板预留');await pause();
await eda.dmt_Board.modifyBoardName('Board1','六口快充主板');await pause();
return {results,project:await eda.dmt_Project.getCurrentProjectInfo(),pages:await eda.dmt_Schematic.getAllSchematicPagesInfo()};
