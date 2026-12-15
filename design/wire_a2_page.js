const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument("5aaa1f0dca3305ce");
await eda.dmt_EditorControl.activateDocument(tab);
if((await eda.sch_PrimitiveWire.getAll()).length)throw Error('A2 already wired; inspect before rerun');
const map={"U601": {"1": "A2_UNUSED_CC2", "2": "A2_UNUSED_CC1", "3": null, "4": null, "5": null, "6": "A2_VOUT", "7": "A2_UNUSED_CSN", "8": "A2_VBUS", "9": "A2_VOUT", "10": "A2_UNUSED_VBUS", "11": "A2_VBUS", "12": "A2_VDD", "13": "GND", "14": "A2_VDRV", "15": "A2_BST", "16": "A2_LG", "17": "A2_HG", "18": "A2_SW", "19": "A2_VIN", "20": null, "21": null, "22": "A2_UNUSED_GATE", "23": null, "24": "A2_NTC", "25": "A2_COMP", "26": "GND", "27": "A2_DP", "28": "A2_DM", "29": "GND"}, "L601": {"1": "A2_SW", "2": "A2_VOUT"}, "R601": {"1": "A2_VOUT", "2": "A2_VBUS"}, "R602": {"1": "A2_VOUT", "2": "A2_UNUSED_CSN"}, "R603": {"1": "A2_COMP_RC", "2": "GND"}, "R604": {"1": "A2_NTC_SERIES", "2": "A2_NTC"}, "RT601": {"1": "GND", "2": "A2_NTC_SERIES"}, "J601": {"1": "A2_VBUS", "2": "A2_DM", "3": "A2_DP", "4": "GND", "5": "GND", "6": "GND"}, "Q601": {"1": "A2_SW", "2": "A2_SW", "3": "A2_SW", "4": "A2_HG", "5": "A2_VIN", "6": "A2_VIN", "7": "A2_VIN", "8": "A2_VIN"}, "Q602": {"1": "GND", "2": "GND", "3": "GND", "4": "A2_LG", "5": "A2_SW", "6": "A2_SW", "7": "A2_SW", "8": "A2_SW"}, "Q603": {"1": "A2_UNUSED_VBUS", "2": "A2_UNUSED_VBUS", "3": "A2_UNUSED_VBUS", "4": "A2_UNUSED_GATE", "5": "A2_UNUSED_CSN", "6": "A2_UNUSED_CSN", "7": "A2_UNUSED_CSN", "8": "A2_UNUSED_CSN"}, "C601": {"1": "A2_VIN", "2": "GND"}, "C602": {"1": "A2_VIN", "2": "GND"}, "C603": {"1": "A2_VIN", "2": "GND"}, "C604": {"1": "A2_VIN", "2": "GND"}, "C605": {"1": "A2_VIN", "2": "GND"}, "C606": {"1": "A2_VOUT", "2": "GND"}, "C607": {"1": "A2_VOUT", "2": "GND"}, "C608": {"1": "A2_VOUT", "2": "GND"}, "C609": {"1": "A2_VOUT", "2": "GND"}, "C610": {"1": "A2_VDD", "2": "GND"}, "C611": {"1": "A2_VDRV", "2": "GND"}, "C616": {"1": "A2_COMP", "2": "GND"}, "C617": {"1": "A2_UNUSED_CC1", "2": "GND"}, "C618": {"1": "A2_UNUSED_CC2", "2": "GND"}, "C619": {"1": "A2_VBUS", "2": "GND"}, "C620": {"1": "A2_UNUSED_CSN", "2": "GND"}, "C621": {"1": "A2_UNUSED_VBUS", "2": "GND"}, "C612": {"1": "A2_BST", "2": "A2_SW"}, "C613": {"1": "A2_VOUT", "2": "A2_VBUS"}, "C614": {"1": "A2_VOUT", "2": "A2_UNUSED_CSN"}, "C615": {"1": "A2_COMP", "2": "A2_COMP_RC"}}, expected={"1": "CC2", "2": "CC1", "3": "DPC", "4": "DMC", "5": "IDC/FLED", "6": "CSPC", "7": "CSNC", "8": "CSNA", "9": "CSPA", "10": "VBUSC", "11": "VBUSA", "12": "VDD", "13": "DGND", "14": "VDRV", "15": "BST", "16": "LGATE", "17": "HGATE", "18": "SW", "19": "VIN", "20": "SDA", "21": "SCK", "22": "GATEC", "23": "GATEA", "24": "NTC", "25": "COMP", "26": "IDA", "27": "DPA", "28": "DMA", "29": "EP"}, labels={"U601": "SW3516H 公版默认固件", "Q601": "CSD18540Q5B", "Q602": "CSD18540Q5B", "L601": "22uH", "Q603": "CSD18540Q5B", "R601": "5mΩ 1%", "R602": "5mΩ 1%", "R603": "20kΩ 1%", "R604": "2kΩ 1%", "RT601": "103AT-2", "C601": "220uF 50V 固态", "C602": "220uF 50V 固态", "C603": "10uF 50V X7R", "C604": "10uF 50V X7R", "C605": "100nF 50V", "C606": "220uF 50V 固态", "C607": "10uF 50V X7R", "C608": "10uF 50V X7R", "C609": "100nF 50V", "C610": "1uF 50V", "C611": "1uF 50V", "C612": "100nF 50V", "C613": "100nF 50V", "C614": "100nF 50V", "C615": "2.2nF 50V", "C616": "100pF 50V NP0", "C617": "330pF 50V", "C618": "330pF 50V", "C619": "10uF 50V", "C620": "10uF 50V", "C621": "10uF 50V", "J601": "USB-125-W-CU-5A"};
const components=await eda.sch_PrimitiveComponent.getAll('part');
if(components.length!==32)throw Error('Unexpected component count '+components.length);
const work=[];
// Validate every library pin before making any connections.
for(const c of components){
 const des=c.getState_Designator();
 if(!map[des])throw Error('Unexpected designator '+des);
 const pp=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
 if(pp.length!==Object.keys(map[des]).length)throw Error('Pin count changed '+des);
 for(const p of pp){
  const pn=String(p.getState_PinNumber());
  if(!(pn in map[des]))throw Error('Unexpected pin '+des+'.'+pn);
  if(des==='U601'&&p.getState_PinName()!==expected[pn])throw Error('SW3516H library pin mismatch '+pn);
  if(des.startsWith('Q')&&p.getState_PinName()!==(Number(pn)<4?'S':pn==='4'?'G':'D'))throw Error('MOS pin mismatch '+des+'.'+pn);
  work.push({des,pn,p,net:map[des][pn]});
 }
 c.setState_Name(labels[des]);await c.done();
}
const connected=[],nc=[];
const segments=work.filter(w=>w.net!==null).map(w=>{
 const x=w.p.getState_X(),y=w.p.getState_Y(),r=w.p.getState_Rotation();
 const dx=r===0?30:r===180?-30:0,dy=r===90?30:r===270?-30:0;
 return {...w,x1:x,y1:y,x2:x+dx,y2:y+dy};
});
const eps=1e-6,between=(v,a,b)=>v>=Math.min(a,b)-eps&&v<=Math.max(a,b)+eps;
function touches(a,b){
 const ah=Math.abs(a.y1-a.y2)<eps,bh=Math.abs(b.y1-b.y2)<eps;
 if(ah&&bh)return Math.abs(a.y1-b.y1)<eps&&Math.max(Math.min(a.x1,a.x2),Math.min(b.x1,b.x2))<=Math.min(Math.max(a.x1,a.x2),Math.max(b.x1,b.x2))+eps;
 if(!ah&&!bh)return Math.abs(a.x1-b.x1)<eps&&Math.max(Math.min(a.y1,a.y2),Math.min(b.y1,b.y2))<=Math.min(Math.max(a.y1,a.y2),Math.max(b.y1,b.y2))+eps;
 const h=ah?a:b,v=ah?b:a;return between(v.x1,h.x1,h.x2)&&between(h.y1,v.y1,v.y2);
}
for(let i=0;i<segments.length;i++)for(let j=0;j<i;j++)if(segments[i].net!==segments[j].net&&touches(segments[i],segments[j]))throw Error('Different nets intersect: '+segments[i].des+'.'+segments[i].pn+' / '+segments[j].des+'.'+segments[j].pn);
for(const {des,pn,p,net}of work){
 if(net===null){p.setState_NoConnected(true);await p.done();nc.push({des,pn});continue;}
 const x=p.getState_X(),y=p.getState_Y(),r=p.getState_Rotation();
 const dx=r===0?30:r===180?-30:0,dy=r===90?30:r===270?-30:0;
 if(!dx&&!dy)throw Error('Non-orthogonal pin '+des+'.'+pn);
 const w=await eda.sch_PrimitiveWire.create([x,y,x+dx,y+dy],net);
 if(!w)throw Error('Failed to wire '+des+'.'+pn);
 connected.push({des,pn,net,id:w.getState_PrimitiveId()});
}
await eda.sch_PrimitiveText.create(20,1650,'库符号为旧SW3516：26脚标IDA，但H版v1.7定义为GND，此处已接地；5脚旧IDC/FLED按FLED悬空。',0,'#AA2222',undefined,14,true,false,false,1);
const saved=await eda.sch_Document.save();
const f=await eda.sch_ManufactureData.getNetlistFile('a2_power_draft','EasyEDA');
const source=await eda.sys_FileManager.getDocumentSource();
const drc=await eda.sch_Drc.check(true,false,true);
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {page:"5aaa1f0dca3305ce",tab,saved,connected,nc,netlist:f?await f.text():null,source,drc};
