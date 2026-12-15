// Authorized change: remove main reverse-polarity controller/MOS stage.
// Run only after before_removing_protections.epro2 exists locally.
const tab=await eda.dmt_EditorControl.openDocument('bc7077736ad0e819');
await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(doc?.uuid!=='bc7077736ad0e819'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong document');
const map={J1401:{'1':null,'2':null,'3':'MAIN_IN_RAW','4':'GND'},F1401:{'1':'MAIN_IN_RAW','2':'BUS_32V_FUSED'},C1402:{'1':'BUS_32V_FUSED','2':'GND'},D1401:{'1':'GND','2':'BUS_32V_FUSED'},C1403:{'1':'BUS_32V_FUSED','2':'GND'},C1404:{'1':'BUS_32V_FUSED','2':'GND'},C1405:{'1':'BUS_32V_FUSED','2':'GND'},R1401:{'1':'BUS_32V_FUSED','2':'MAIN_BLEED_MID'},R1402:{'1':'MAIN_BLEED_MID','2':'GND'}};
const remove=['U1401','Q1401','Q1402','C1401'];
const parts=await eda.sch_PrimitiveComponent.getAll('part');
if(parts.length!==13||parts.some(c=>!map[c.getState_Designator()]&&!remove.includes(c.getState_Designator())))throw Error('Unexpected main circuit; inspect before applying');
const stubs=[];
for(const c of parts)if(map[c.getState_Designator()]){
 const des=c.getState_Designator(),pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
 if(pins.length!==Object.keys(map[des]).length)throw Error('Unexpected pins '+des);
 for(const pin of pins){const n=String(pin.getState_PinNumber());if(!(n in map[des]))throw Error('Unexpected pin');if(map[des][n]===null)continue;const x=pin.getState_X(),y=pin.getState_Y(),r=pin.getState_Rotation();const dx=r===0?30:r===180?-30:0,dy=r===90?30:r===270?-30:0;if(!dx&&!dy)throw Error('Nonorthogonal pin');stubs.push({des,pin:n,net:map[des][n],points:[x,y,x+dx,y+dy]});}
}
const wires=await eda.sch_PrimitiveWire.getAll();
if(wires.length!==32)throw Error('Main wiring changed; inspect before applying');
if(!await eda.sch_PrimitiveWire.delete(wires))throw Error('Wire removal failed');
if(!await eda.sch_PrimitiveComponent.delete(parts.filter(c=>remove.includes(c.getState_Designator()))))throw Error('Component removal failed');
for(const s of stubs)if(!await eda.sch_PrimitiveWire.create(s.points,s.net))throw Error('Wire creation failed');
for(const a of await eda.sch_PrimitiveAttribute.getAll())if(a.getState_Key()==='NET')await eda.sch_PrimitiveAttribute.modify(a,{valueVisible:true,keyVisible:false,fontSize:5});
const texts=await eda.sch_PrimitiveText.getAll();if(texts.length)await eda.sch_PrimitiveText.delete(texts);
const notes=[
 [60,40,'主输入：32V标称，板端稳态31–33V；总输入熔断器＋六路分支熔断器。'],
 [60,105,'已按用户选择取消电子支路保护和输入防反接；供电必须极性正确，使用受控稳压电源。'],
 [60,560,'J1401：3脚正、4脚负；1/2为机械固定脚。XT60封装孔径待修正。'],
 [60,620,'D1401为33V TVS候选，其钳位可超过控制芯片36V上限，不能当作芯片过压保护。'],
 [60,680,'输入上电浪涌、保险丝分断能力与温升待验证；一次性保险丝不保证故障时其他口不断电。'],
 [60,1020,'草稿：总保险型号、输入插拔瞬态和PCB叠层尚未定版，不可直接投产。']
];
for(const [x,y,s]of notes)await eda.sch_PrimitiveText.create(x,y,s,0,'#555555',undefined,10,false,false,false,1);
await eda.sch_Document.save();
return {page:doc.uuid,removed:remove,parts:(await eda.sch_PrimitiveComponent.getAll('part')).map(c=>c.getState_Designator()),map,wires:stubs.length};
