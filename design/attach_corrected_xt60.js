const tab=await eda.dmt_EditorControl.openDocument('bc7077736ad0e819');await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='bc7077736ad0e819'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong page');
const parts=await eda.sch_PrimitiveComponent.getAll('part');if(parts.length!==9)throw Error('Expected nine input parts');
const old=parts.find(c=>c.getState_Designator()==='J1401');if(!old||old.getState_Footprint()?.uuid!=='c98a0b63ef002e12')throw Error('Unexpected XT60; inspect first');
const x=old.getState_X(),y=old.getState_Y(),rot=old.getState_Rotation(),uid=old.getState_UniqueId();
const newpart=await eda.sch_PrimitiveComponent.create({uuid:'856a7b3aa7d046bc872360eb122f401f',libraryUuid:'9d12505a4e644070825fc7292186f23f'},x+1800,y,undefined,rot,false,true,true);
if(!newpart)throw Error('Corrected device placement failed');
const pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(newpart.getState_PrimitiveId());
const expected={'1':'1','2':'2','3':'+','4':'-'};
if(pins.length!==4||pins.some(p=>expected[String(p.getState_PinNumber())]!==p.getState_PinName()))throw Error('Copied symbol pins mismatch');
const wires=await eda.sch_PrimitiveWire.getAll();if(wires.length!==18)throw Error('Unexpected main wires; new unconnected device retained for inspection');
if(!await eda.sch_PrimitiveWire.delete(wires))throw Error('Wire removal failed');
if(!await eda.sch_PrimitiveComponent.delete(old))throw Error('Old connector removal failed');
newpart.setState_X(x);newpart.setState_Y(y);newpart.setState_Designator('J1401');newpart.setState_Name('XT60PW-F / 修订孔径');newpart.setState_UniqueId(uid);await newpart.done();
await new Promise(r=>setTimeout(r,350));
const map={J1401:{'1':null,'2':null,'3':'MAIN_IN_RAW','4':'GND'},F1401:{'1':'MAIN_IN_RAW','2':'BUS_32V_FUSED'},C1402:{'1':'BUS_32V_FUSED','2':'GND'},D1401:{'1':'GND','2':'BUS_32V_FUSED'},C1403:{'1':'BUS_32V_FUSED','2':'GND'},C1404:{'1':'BUS_32V_FUSED','2':'GND'},C1405:{'1':'BUS_32V_FUSED','2':'GND'},R1401:{'1':'BUS_32V_FUSED','2':'MAIN_BLEED_MID'},R1402:{'1':'MAIN_BLEED_MID','2':'GND'}};
for(const c of await eda.sch_PrimitiveComponent.getAll('part')){
const des=c.getState_Designator();if(!map[des])throw Error('Unknown part');
for(const p of await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())){
const n=String(p.getState_PinNumber()),net=map[des][n];if(net===null){p.setState_NoConnected(true);await p.done();continue;}if(!net)throw Error('Unexpected pin');
const px=p.getState_X(),py=p.getState_Y(),a=p.getState_Rotation(),dx=a===0?30:a===180?-30:0,dy=a===90?30:a===270?-30:0;if(!dx&&!dy)throw Error('Unknown pin rotation');
if(!await eda.sch_PrimitiveWire.create([px,py,px+dx,py+dy],net))throw Error('Wire failed');
}}
for(const t of await eda.sch_PrimitiveText.getAll())if(t.getState_Content().includes('XT60封装孔径待修正')){t.setState_Content('J1401：3脚正、4脚负；1/2机械固定脚。私有封装：电源孔2.9mm、槽1.9×0.8mm。');await t.done();}
await eda.sch_Document.save();return {designator:'J1401',uniqueId:uid,footprint:newpart.getState_Footprint(),map};
