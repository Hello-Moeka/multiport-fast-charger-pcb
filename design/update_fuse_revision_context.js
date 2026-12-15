const overviewUpdates={
 'cbd9aad0e743e0e7':'六路独立转换和滤波，各有一次性输入保险；共地，不进行跨端口动态功率分配。',
 'b5bc3db4764309e3':'供电候选：31.5V标称，板端31～32V，电源最大限流40A；总输入与支路使用一次性熔断器。',
 'd6c1b7fd390bcc25':'当前：原理图233器件；已取消TPS与LM74700防反接。PCB尚待同步新保险丝方案。',
 '42645a1ccfdcd3ef':'验收：六口同时工作；正常逐口插拔不掉电、不重新协商；故障时其他口可能掉电。另测风扇失效。'
};
for(const uuid of ['82a8e1e205742c45','51634129074cf8ec','bc7077736ad0e819']){
const tab=await eda.dmt_EditorControl.openDocument(uuid);await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!==uuid||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong page');
for(const w of await eda.sch_PrimitiveWire.getAll())if(w.getState_Net()==='BUS_32V_PROTECTED')await eda.sch_PrimitiveWire.modify(w,{net:'BUS_32V_FUSED'});
for(const t of await eda.sch_PrimitiveText.getAll()){
 const id=t.getState_PrimitiveId(),s=t.getState_Content();
 if(uuid==='82a8e1e205742c45'&&overviewUpdates[id])await eda.sch_PrimitiveText.modify(t,{content:overviewUpdates[id]});
 if(uuid==='51634129074cf8ec'&&s.includes('整板快充通道及支路保护尚未完成'))await eda.sch_PrimitiveText.modify(t,{content:'参考：TI LM5164 Rev D Fig7-1；与六路转换共用保险后输入母线。PCB同步、布线、热与上电验证尚未完成。'});
 if(uuid==='bc7077736ad0e819'&&s.startsWith('主输入：'))await eda.sch_PrimitiveText.modify(t,{content:'主输入：31.5V标称，板端稳态31–32V；总输入熔断器＋六路分支熔断器。'});
}
await eda.sch_Document.save();
}
const pages=(await eda.dmt_Schematic.getAllSchematicPagesInfo()).filter(p=>p.parentSchematicUuid==='af6e4dffceb39746');
if(pages.length!==10)throw Error('Unexpected pages');
const order=['82a8e1e205742c45','bc7077736ad0e819','6989069574a28474','7a63fffd1e96f4ee','6f2bc2cb0ba04d1f','1de01243998cbe88','1ac89735a2062d51','336dddd7ed6f08e7','5aaa1f0dca3305ce','51634129074cf8ec'];
const reordered=await eda.dmt_Schematic.reorderSchematicPages('af6e4dffceb39746',order.map(uuid=>pages.find(p=>p.uuid===uuid)));
return {reordered,pages:await eda.dmt_Schematic.getAllSchematicPagesInfo()};
