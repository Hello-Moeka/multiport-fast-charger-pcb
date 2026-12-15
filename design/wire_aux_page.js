const project=await eda.dmt_Project.getCurrentProjectInfo();
if (project?.uuid !== '90cd93fd22eb4eec8737e57b1e9c960c') throw new Error('Not working project');
const tab=await eda.dmt_EditorControl.openDocument('51634129074cf8ec');
const wires=await eda.sch_PrimitiveWire.getAll();
if (wires.length) throw new Error('Auxiliary page already wired; inspect instead of rerun');
const map={
 U701:{'1':'GND','2':'BUS_32V_PROTECTED','3':'BUS_32V_PROTECTED','4':'AUX_RON','5':'AUX_FB','6':null,'7':'AUX_BST','8':'AUX_SW','9':'GND'},
 L701:{'1':'AUX_SW','2':'FAN_12V'},
 C701:{'1':'BUS_32V_PROTECTED','2':'GND'},
 C702:{'1':'BUS_32V_PROTECTED','2':'GND'},
 C703:{'1':'FAN_12V','2':'GND'},
 C704:{'1':'FAN_12V','2':'GND'},
 C705:{'1':'AUX_SW','2':'AUX_BST'},
 C706:{'1':'AUX_RIPPLE','2':'FAN_12V'},
 C707:{'1':'AUX_RIPPLE','2':'AUX_FB'},
 R701:{'1':'AUX_RON','2':'GND'},
 R702:{'1':'FAN_12V','2':'AUX_FB'},
 R703:{'1':'AUX_FB','2':'GND'},
 R704:{'1':'AUX_SW','2':'AUX_RIPPLE'},
 J701:{'1':'GND','2':'FAN_12V','3':null,'4':null}
};
const expected={1:'GND',2:'VIN',3:'EN/UVLO',4:'RON',5:'FB',6:'PGOOD',7:'BST',8:'SW',9:'EP'};
const components=await eda.sch_PrimitiveComponent.getAll('part');
if (components.length !== 14) throw new Error('Unexpected auxiliary component count: '+components.length);
const created=[];
for (const comp of components) {
 const des=comp.getState_Designator();
 if (!map[des]) throw new Error('Unknown auxiliary component '+des);
 const pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(comp.getState_PrimitiveId());
 for (const pin of pins) {
  const pn=String(pin.getState_PinNumber());
  if (des==='U701' && pin.getState_PinName()!==expected[pn]) throw new Error('LM5164 library pin mapping disagrees with TI at pin '+pn);
  if (!(pn in map[des])) throw new Error('Unexpected pin '+des+'.'+pn);
  const net=map[des][pn];
  if (net===null) { pin.setState_NoConnected(true); await pin.done(); continue; }
  const x=pin.getState_X(),y=pin.getState_Y(),r=pin.getState_Rotation();
  const dx=r===0?25:r===180?-25:0,dy=r===90?25:r===270?-25:0;
  if (!dx && !dy) throw new Error('Non-orthogonal pin '+des+'.'+pn);
  const wire=await eda.sch_PrimitiveWire.create([x,y,x+dx,y+dy],net);
  if (!wire) throw new Error('Failed to connect '+des+'.'+pn);
  created.push({des,pn,net,id:wire.getState_PrimitiveId()});
 }
}
await eda.sch_PrimitiveText.create(60,760,'R701=60.4k，约497kHz；L701=33uH；R704=220k按32V调整纹波注入。常规阻容0805，输入/输出电容1210。',0,undefined,undefined,13,false,false,false,1);
await eda.sch_PrimitiveText.create(60,810,'J701：1 GND / 2 +12V / 3 TACH预留 / 4 PWM预留；首版风扇常供电，限0.5A，暂不装调速MCU。',0,undefined,undefined,13,false,false,false,1);
await eda.sch_PrimitiveText.create(60,860,'参考：TI LM5164 Rev D Fig7-1；引脚与芯片手册已核对。整板快充通道及支路保护尚未完成，禁止按当前工程打样。',0,'#AA2222',undefined,13,false,false,false,1);
const saved=await eda.sch_Document.save();
const netfile=await eda.sch_ManufactureData.getNetlistFile('auxiliary_draft','EasyEDA');
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {saved,connectedPins:created,netlist:netfile?await netfile.text():null,source:await eda.sys_FileManager.getDocumentSource()};
