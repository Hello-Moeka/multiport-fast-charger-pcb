import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
mapping=json.loads((ROOT/'protection_pin_map.json').read_text(encoding='utf8'))
code="""const tab=await eda.dmt_EditorControl.openDocument('6989069574a28474');
await eda.dmt_EditorControl.activateDocument(tab);
const document=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(document?.uuid!=='6989069574a28474'||document.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw new Error('Wrong protection page');
if((await eda.sch_PrimitiveWire.getAll()).length)throw new Error('Already wired');
const map=MAP;
const expectedU={'1':'IN','2':'IN','3':'IN','4':'B_GATE','5':'DRV','6':'IN_SYS','7':'UVLO','8':'OVP','9':'GND','10':'dVdT','11':'ILIM','12':'MODE','13':'SHDN#','14':'IMON','15':'FLT#','16':'PGTH','17':'PGOOD','18':'OUT','19':'OUT','20':'OUT','21':'EP'};
const components=await eda.sch_PrimitiveComponent.getAll('part');
if(components.length!==90)throw new Error('Unexpected component count');
const audited=[];
for(const component of components){
 const des=component.getState_Designator();
 if(!map[des])throw new Error('Unexpected component '+des);
 const pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(component.getState_PrimitiveId());
 const expected=des.startsWith('U')?expectedU:des.startsWith('Q')&&des.endsWith('1')?{'1':'S','2':'S','3':'S','4':'G','5':'D','6':'D','7':'D','8':'D'}:des.startsWith('Q')?{'1':'G','2':'S','3':'D'}:null;
 if(pins.length!==Object.keys(map[des]).length)throw new Error('Pin count mismatch '+des);
 for(const pin of pins){const pn=String(pin.getState_PinNumber());if(!(pn in map[des]))throw new Error('Unknown pin '+des+'.'+pn);if(expected&&pin.getState_PinName()!==expected[pn])throw new Error('Pin name mismatch '+des+'.'+pn);}
 audited.push({des,pins});
}
let connected=0,nc=0;
for(const item of audited){
 for(const pin of item.pins){
  const pn=String(pin.getState_PinNumber()),net=map[item.des][pn];
  if(net===null){pin.setState_NoConnected(true);await pin.done();nc++;continue;}
  const x=pin.getState_X(),y=pin.getState_Y(),r=pin.getState_Rotation();
  const dx=r===0?30:r===180?-30:0,dy=r===90?30:r===270?-30:0;
  if(!dx&&!dy)throw new Error('Nonorthogonal pin');
  const wire=await eda.sch_PrimitiveWire.create([x,y,x+dx,y+dy],net);
  if(!wire)throw new Error('Wiring failed '+item.des+'.'+pn);
  connected++;
 }
}
for(const attr of await eda.sch_PrimitiveAttribute.getAll())if(attr.getState_Key()==='NET')await eda.sch_PrimitiveAttribute.modify(attr,{valueVisible:true,keyVisible:false,fontSize:5});
const saved=await eda.sch_Document.save();
const file=await eda.sch_ManufactureData.getNetlistFile('protection_draft','EasyEDA');
const drc=await eda.sch_Drc.check(true,false,true);
await eda.dmt_EditorControl.zoomToRegion(0,1400,0,990,tab);
return {saved,connected,nc,drc,source:await eda.sys_FileManager.getDocumentSource(),netlist:file?await file.text():null};
""".replace('MAP',json.dumps(mapping,ensure_ascii=False))
(ROOT/'wire_protection_page.js').write_text(code,encoding='utf8')
print('Prepared audited protection wiring')
