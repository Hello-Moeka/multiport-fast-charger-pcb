const tab=await eda.dmt_EditorControl.openDocument('bc7077736ad0e819');
await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(doc?.uuid!=='bc7077736ad0e819'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong main input page');
if((await eda.sch_PrimitiveWire.getAll()).length)throw Error('Already wired; inspect before retry');
const map={
 J1401:{'1':null,'2':null,'3':'MAIN_IN_RAW','4':'GND'},
 F1401:{'1':'MAIN_IN_RAW','2':'MAIN_IN_FUSED'},
 Q1401:{'1':'MAIN_ID_GATE','2':'BUS_32V_PROTECTED','3':'MAIN_IN_FUSED'},
 Q1402:{'1':'MAIN_ID_GATE','2':'BUS_32V_PROTECTED','3':'MAIN_IN_FUSED'},
 U1401:{'1':'MAIN_VCAP','2':'GND','3':'MAIN_IN_FUSED','4':'BUS_32V_PROTECTED','5':'MAIN_ID_GATE','6':'MAIN_IN_FUSED'},
 C1401:{'1':'MAIN_VCAP','2':'MAIN_IN_FUSED'},
 C1402:{'1':'MAIN_IN_FUSED','2':'GND'},
 D1401:{'1':'GND','2':'BUS_32V_PROTECTED'},
 C1403:{'1':'BUS_32V_PROTECTED','2':'GND'},
 C1404:{'1':'BUS_32V_PROTECTED','2':'GND'},
 C1405:{'1':'BUS_32V_PROTECTED','2':'GND'},
 R1401:{'1':'BUS_32V_PROTECTED','2':'MAIN_BLEED_MID'},
 R1402:{'1':'MAIN_BLEED_MID','2':'GND'}
};
const expected={J1401:{'1':'1','2':'2','3':'+','4':'-'},Q1401:{'1':'G','2':'D','3':'S'},Q1402:{'1':'G','2':'D','3':'S'},U1401:{'1':'VCAP','2':'GND','3':'EN','4':'CATHODE','5':'GATE','6':'ANODE'},D1401:{'1':'A','2':'K'}};
const parts=await eda.sch_PrimitiveComponent.getAll('part');
if(parts.length!==13)throw Error('Expected 13 main input parts');
const audited=[];const segments=[];
for(const c of parts){
 const des=c.getState_Designator(),pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
 if(!map[des]||pins.length!==Object.keys(map[des]).length)throw Error('Unexpected part/pin count '+des);
 for(const pin of pins){
  const n=String(pin.getState_PinNumber());if(!(n in map[des]))throw Error('Unknown pin '+des+'.'+n);
  if(expected[des]&&pin.getState_PinName()!==expected[des][n])throw Error('Incorrect pin name '+des+'.'+n);
  const net=map[des][n];if(net===null)continue;
  const x=pin.getState_X(),y=pin.getState_Y(),r=pin.getState_Rotation();
  const dx=r===0?30:r===180?-30:0,dy=r===90?30:r===270?-30:0;
  if(!dx&&!dy)throw Error('Nonorthogonal pin');
  segments.push({des,n,net,points:[x,y,x+dx,y+dy]});
 }
 audited.push({des,pins});
}
// Check all planned orthogonal stubs for crossings between different nets.
function touch(a,b){
 const [x1,y1,x2,y2]=a,[u1,v1,u2,v2]=b;const e=1e-6;
 return Math.max(Math.min(x1,x2),Math.min(u1,u2))<=Math.min(Math.max(x1,x2),Math.max(u1,u2))+e&&Math.max(Math.min(y1,y2),Math.min(v1,v2))<=Math.min(Math.max(y1,y2),Math.max(v1,v2))+e;
}
for(let i=0;i<segments.length;i++)for(let j=0;j<i;j++)if(segments[i].net!==segments[j].net&&touch(segments[i].points,segments[j].points))throw Error('Crossing stubs '+segments[i].des+'.'+segments[i].n+' / '+segments[j].des+'.'+segments[j].n);
let nc=0;
for(const a of audited)for(const pin of a.pins)if(map[a.des][String(pin.getState_PinNumber())]===null){pin.setState_NoConnected(true);await pin.done();nc++;}
for(const s of segments){if(!await eda.sch_PrimitiveWire.create(s.points,s.net))throw Error('Wire failed '+s.des+'.'+s.n);}
for(const attr of await eda.sch_PrimitiveAttribute.getAll())if(attr.getState_Key()==='NET')await eda.sch_PrimitiveAttribute.modify(attr,{valueVisible:true,keyVisible:false,fontSize:5});
const notes=[
 [60,105,'输入经40A熔断器，再由理想二极管MOS接入母线；六路输入保护与风扇均由BUS_32V_PROTECTED供电。'],
 [60,560,'J1401：3脚为正、4脚为负；1/2为机械固定脚，无网络。封装孔径待按当前商城手册修正。'],
 [480,560,'Q1401/1402并联候选：对称铜路、热耦合；总输入防反接不承担限流和软启动。'],
 [900,560,'D1401阴极接保护后母线；电解正极接母线。33V TVS仅作瞬态钳位。'],
 [60,1020,'器件热裕量、熔断配合与带载上电仍待验证；本页为待优化候选电路，尚非生产定版。']
];
for(const [x,y,s]of notes)await eda.sch_PrimitiveText.create(x,y,s,0,'#555555',undefined,9,false,false,false,1);
await eda.sch_Document.save();
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {page:doc.uuid,connected:segments.length,nc,map};
