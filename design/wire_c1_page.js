const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument("7a63fffd1e96f4ee");
await eda.dmt_EditorControl.activateDocument(tab);
if((await eda.sch_PrimitiveWire.getAll()).length)throw Error('C1 already wired; inspect before rerun');
const map={"U101": {"1": "C1_DM", "2": "C1_CC1", "3": "C1_CC2", "4": null, "5": null, "6": "C1_UNUSED_CC1", "7": "C1_UNUSED_CC2", "8": "C1_COMP", "9": "C1_NTC", "10": null, "11": null, "12": null, "13": null, "14": null, "15": "C1_VDD5", "16": null, "17": "C1_VDD3V3", "18": "C1_LG", "19": "C1_BST", "20": "C1_SW", "21": "C1_HG", "22": "C1_VIN", "23": "C1_GATE", "24": "C1_VBUS_SENSE", "25": "C1_CSN", "26": "C1_VOUT", "27": "C1_VOUT", "28": "C1_VOUT", "29": "C1_UNUSED_CSN", "30": "C1_UNUSED_GATE", "31": "C1_UNUSED_VBUS_SENSE", "32": "C1_DP", "33": "GND"}, "L101": {"1": "C1_SW", "2": "C1_VOUT"}, "R101": {"1": "C1_VOUT", "2": "C1_CSN"}, "R102": {"1": "C1_VOUT", "2": "C1_UNUSED_CSN"}, "R103": {"1": "C1_COMP_RC", "2": "GND"}, "R104": {"1": "C1_VBUS", "2": "C1_VBUS_SENSE"}, "R105": {"1": "C1_UNUSED_VBUS", "2": "C1_UNUSED_VBUS_SENSE"}, "J101": {"0": "GND", "A1": "GND", "B1": "GND", "A12": "GND", "B12": "GND", "A4": "C1_VBUS", "A9": "C1_VBUS", "B4": "C1_VBUS", "B9": "C1_VBUS", "A5": "C1_CC1", "B5": "C1_CC2", "A6": "C1_DP", "B6": "C1_DP", "A7": "C1_DM", "B7": "C1_DM", "A8": null, "B8": null}, "J102": {"1": "C1_NTC", "2": "GND"}, "Q101": {"1": "C1_SW", "2": "C1_SW", "3": "C1_SW", "4": "C1_HG", "5": "C1_VIN", "6": "C1_VIN", "7": "C1_VIN", "8": "C1_VIN"}, "Q102": {"1": "GND", "2": "GND", "3": "GND", "4": "C1_LG", "5": "C1_SW", "6": "C1_SW", "7": "C1_SW", "8": "C1_SW"}, "Q103": {"1": "C1_VBUS", "2": "C1_VBUS", "3": "C1_VBUS", "4": "C1_GATE", "5": "C1_CSN", "6": "C1_CSN", "7": "C1_CSN", "8": "C1_CSN"}, "Q104": {"1": "C1_UNUSED_VBUS", "2": "C1_UNUSED_VBUS", "3": "C1_UNUSED_VBUS", "4": "C1_UNUSED_GATE", "5": "C1_UNUSED_CSN", "6": "C1_UNUSED_CSN", "7": "C1_UNUSED_CSN", "8": "C1_UNUSED_CSN"}, "C101": {"1": "C1_VIN", "2": "GND"}, "C102": {"1": "C1_VIN", "2": "GND"}, "C103": {"1": "C1_VIN", "2": "GND"}, "C104": {"1": "C1_VIN", "2": "GND"}, "C105": {"1": "C1_VIN", "2": "GND"}, "C106": {"1": "C1_VOUT", "2": "GND"}, "C107": {"1": "C1_VOUT", "2": "GND"}, "C108": {"1": "C1_VOUT", "2": "GND"}, "C109": {"1": "C1_VOUT", "2": "GND"}, "C110": {"1": "C1_VDD3V3", "2": "GND"}, "C111": {"1": "C1_VDD5", "2": "GND"}, "C116": {"1": "C1_COMP", "2": "GND"}, "C117": {"1": "C1_CC1", "2": "GND"}, "C118": {"1": "C1_CC2", "2": "GND"}, "C119": {"1": "C1_UNUSED_CC1", "2": "GND"}, "C120": {"1": "C1_UNUSED_CC2", "2": "GND"}, "C121": {"1": "C1_VBUS", "2": "GND"}, "C122": {"1": "C1_UNUSED_VBUS", "2": "GND"}, "C112": {"1": "C1_BST", "2": "C1_SW"}, "C113": {"1": "C1_VOUT", "2": "C1_CSN"}, "C114": {"1": "C1_VOUT", "2": "C1_UNUSED_CSN"}, "C115": {"1": "C1_COMP", "2": "C1_COMP_RC"}}, expected={"1": "DM1", "2": "CC11", "3": "CC21", "4": "DP2", "5": "DM2", "6": "CC12", "7": "CC22", "8": "COMP", "9": "GPIO0", "10": "GPIO1", "11": "GPIO2", "12": "GPIO3", "13": "GPIO6", "14": "GPIO7", "15": "VDD5V", "16": "VD", "17": "VDD3V3", "18": "LG", "19": "BST", "20": "SW", "21": "HG", "22": "VIN", "23": "GATE1", "24": "VBUS1", "25": "CSN1", "26": "CSP1", "27": "DSC", "28": "CSP2", "29": "CSN2", "30": "GATE2", "31": "VBUS2", "32": "DP1", "33": "EPAD"}, labels={"U101": "SW3566H", "Q101": "CSD18540Q5B", "Q102": "CSD18540Q5B", "L101": "10uH", "Q103": "CSD18540Q5B", "Q104": "CSD18540Q5B", "R101": "3mΩ 1%", "R102": "3mΩ 1%", "R103": "20kΩ 1%", "R104": "510Ω 1%", "R105": "510Ω 1%", "C101": "220uF 50V", "C102": "220uF 50V", "C103": "10uF 50V X7R", "C104": "10uF 50V X7R", "C105": "100nF 50V", "C106": "220uF 50V", "C107": "10uF 50V X7R", "C108": "10uF 50V X7R", "C109": "100nF 50V", "C110": "1uF 50V", "C111": "10uF 10V", "C112": "100nF 50V", "C113": "10uF 10V", "C114": "10uF 10V", "C115": "2.2nF 50V", "C116": "100pF 50V NP0", "C117": "330pF 50V NP0", "C118": "330pF 50V NP0", "C119": "330pF 50V", "C120": "330pF 50V", "C121": "1uF 50V", "C122": "1uF 50V", "J101": "USB4145-03-0230-C", "J102": "NTC接线端"};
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
  if(des==='U101'&&p.getState_PinName()!==expected[pn])throw Error('SW3566 pin mismatch '+pn);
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
const f=await eda.sch_ManufactureData.getNetlistFile('c1_power_draft','EasyEDA');
const source=await eda.sys_FileManager.getDocumentSource();
const drc=await eda.sch_Drc.check(true,false,true);
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {page:"7a63fffd1e96f4ee",tab,saved,connected,nc,netlist:f?await f.text():null,source,drc};
