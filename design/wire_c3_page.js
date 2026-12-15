const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument("1de01243998cbe88");
await eda.dmt_EditorControl.activateDocument(tab);
if((await eda.sch_PrimitiveWire.getAll()).length)throw Error('C1 already wired; inspect before rerun');
const map={"U301": {"1": "C3_DM", "2": "C3_CC1", "3": "C3_CC2", "4": null, "5": null, "6": "C3_UNUSED_CC1", "7": "C3_UNUSED_CC2", "8": "C3_COMP", "9": "C3_NTC", "10": null, "11": null, "12": null, "13": null, "14": null, "15": "C3_VDD5", "16": null, "17": "C3_VDD3V3", "18": "C3_LG", "19": "C3_BST", "20": "C3_SW", "21": "C3_HG", "22": "C3_VIN", "23": "C3_GATE", "24": "C3_VBUS_SENSE", "25": "C3_CSN", "26": "C3_VOUT", "27": "C3_VOUT", "28": "C3_VOUT", "29": "C3_UNUSED_CSN", "30": "C3_UNUSED_GATE", "31": "C3_UNUSED_VBUS_SENSE", "32": "C3_DP", "33": "GND"}, "L301": {"1": "C3_SW", "2": "C3_VOUT"}, "R301": {"1": "C3_VOUT", "2": "C3_CSN"}, "R302": {"1": "C3_VOUT", "2": "C3_UNUSED_CSN"}, "R303": {"1": "C3_COMP_RC", "2": "GND"}, "R304": {"1": "C3_VBUS", "2": "C3_VBUS_SENSE"}, "R305": {"1": "C3_UNUSED_VBUS", "2": "C3_UNUSED_VBUS_SENSE"}, "J301": {"0": "GND", "A1": "GND", "B1": "GND", "A12": "GND", "B12": "GND", "A4": "C3_VBUS", "A9": "C3_VBUS", "B4": "C3_VBUS", "B9": "C3_VBUS", "A5": "C3_CC1", "B5": "C3_CC2", "A6": "C3_DP", "B6": "C3_DP", "A7": "C3_DM", "B7": "C3_DM", "A8": null, "B8": null}, "J302": {"1": "C3_NTC", "2": "GND"}, "Q301": {"1": "C3_SW", "2": "C3_SW", "3": "C3_SW", "4": "C3_HG", "5": "C3_VIN", "6": "C3_VIN", "7": "C3_VIN", "8": "C3_VIN"}, "Q302": {"1": "GND", "2": "GND", "3": "GND", "4": "C3_LG", "5": "C3_SW", "6": "C3_SW", "7": "C3_SW", "8": "C3_SW"}, "Q303": {"1": "C3_VBUS", "2": "C3_VBUS", "3": "C3_VBUS", "4": "C3_GATE", "5": "C3_CSN", "6": "C3_CSN", "7": "C3_CSN", "8": "C3_CSN"}, "Q304": {"1": "C3_UNUSED_VBUS", "2": "C3_UNUSED_VBUS", "3": "C3_UNUSED_VBUS", "4": "C3_UNUSED_GATE", "5": "C3_UNUSED_CSN", "6": "C3_UNUSED_CSN", "7": "C3_UNUSED_CSN", "8": "C3_UNUSED_CSN"}, "C301": {"1": "C3_VIN", "2": "GND"}, "C302": {"1": "C3_VIN", "2": "GND"}, "C303": {"1": "C3_VIN", "2": "GND"}, "C304": {"1": "C3_VIN", "2": "GND"}, "C305": {"1": "C3_VIN", "2": "GND"}, "C306": {"1": "C3_VOUT", "2": "GND"}, "C307": {"1": "C3_VOUT", "2": "GND"}, "C308": {"1": "C3_VOUT", "2": "GND"}, "C309": {"1": "C3_VOUT", "2": "GND"}, "C310": {"1": "C3_VDD3V3", "2": "GND"}, "C311": {"1": "C3_VDD5", "2": "GND"}, "C316": {"1": "C3_COMP", "2": "GND"}, "C317": {"1": "C3_CC1", "2": "GND"}, "C318": {"1": "C3_CC2", "2": "GND"}, "C319": {"1": "C3_UNUSED_CC1", "2": "GND"}, "C320": {"1": "C3_UNUSED_CC2", "2": "GND"}, "C321": {"1": "C3_VBUS", "2": "GND"}, "C322": {"1": "C3_UNUSED_VBUS", "2": "GND"}, "C312": {"1": "C3_BST", "2": "C3_SW"}, "C313": {"1": "C3_VOUT", "2": "C3_CSN"}, "C314": {"1": "C3_VOUT", "2": "C3_UNUSED_CSN"}, "C315": {"1": "C3_COMP", "2": "C3_COMP_RC"}}, expected={"1": "DM1", "2": "CC11", "3": "CC21", "4": "DP2", "5": "DM2", "6": "CC12", "7": "CC22", "8": "COMP", "9": "GPIO0", "10": "GPIO1", "11": "GPIO2", "12": "GPIO3", "13": "GPIO6", "14": "GPIO7", "15": "VDD5V", "16": "VD", "17": "VDD3V3", "18": "LG", "19": "BST", "20": "SW", "21": "HG", "22": "VIN", "23": "GATE1", "24": "VBUS1", "25": "CSN1", "26": "CSP1", "27": "DSC", "28": "CSP2", "29": "CSN2", "30": "GATE2", "31": "VBUS2", "32": "DP1", "33": "EPAD"}, labels={"U301": "SW3566H", "Q301": "CSD18540Q5B", "Q302": "CSD18540Q5B", "L301": "10uH", "Q303": "CSD18540Q5B", "Q304": "CSD18540Q5B", "R301": "3mΩ 1%", "R302": "3mΩ 1%", "R303": "20kΩ 1%", "R304": "510Ω 1%", "R305": "510Ω 1%", "C301": "220uF 50V", "C302": "220uF 50V", "C303": "10uF 50V X7R", "C304": "10uF 50V X7R", "C305": "100nF 50V", "C306": "220uF 50V", "C307": "10uF 50V X7R", "C308": "10uF 50V X7R", "C309": "100nF 50V", "C310": "1uF 50V", "C311": "10uF 10V", "C312": "100nF 50V", "C313": "10uF 10V", "C314": "10uF 10V", "C315": "2.2nF 50V", "C316": "100pF 50V NP0", "C317": "330pF 50V NP0", "C318": "330pF 50V NP0", "C319": "330pF 50V", "C320": "330pF 50V", "C321": "1uF 50V", "C322": "1uF 50V", "J301": "USB4145-03-0230-C", "J302": "NTC接线端"};
const components=await eda.sch_PrimitiveComponent.getAll('part');
if(components.length!==35)throw Error('Unexpected component count '+components.length);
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
  if(des==='U301'&&p.getState_PinName()!==expected[pn])throw Error('SW3566 pin mismatch '+pn);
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
const saved=await eda.sch_Document.save();
const f=await eda.sch_ManufactureData.getNetlistFile('c3_power_draft','EasyEDA');
const source=await eda.sys_FileManager.getDocumentSource();
const drc=await eda.sch_Drc.check(true,false,true);
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {page:"1de01243998cbe88",tab,saved,connected,nc,netlist:f?await f.text():null,source,drc};
