const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument("6f2bc2cb0ba04d1f");
await eda.dmt_EditorControl.activateDocument(tab);
if((await eda.sch_PrimitiveWire.getAll()).length)throw Error('C1 already wired; inspect before rerun');
const map={"U201": {"1": "C2_DM", "2": "C2_CC1", "3": "C2_CC2", "4": null, "5": null, "6": "C2_UNUSED_CC1", "7": "C2_UNUSED_CC2", "8": "C2_COMP", "9": "C2_NTC", "10": null, "11": null, "12": null, "13": null, "14": null, "15": "C2_VDD5", "16": null, "17": "C2_VDD3V3", "18": "C2_LG", "19": "C2_BST", "20": "C2_SW", "21": "C2_HG", "22": "C2_VIN", "23": "C2_GATE", "24": "C2_VBUS_SENSE", "25": "C2_CSN", "26": "C2_VOUT", "27": "C2_VOUT", "28": "C2_VOUT", "29": "C2_UNUSED_CSN", "30": "C2_UNUSED_GATE", "31": "C2_UNUSED_VBUS_SENSE", "32": "C2_DP", "33": "GND"}, "L201": {"1": "C2_SW", "2": "C2_VOUT"}, "R201": {"1": "C2_VOUT", "2": "C2_CSN"}, "R202": {"1": "C2_VOUT", "2": "C2_UNUSED_CSN"}, "R203": {"1": "C2_COMP_RC", "2": "GND"}, "R204": {"1": "C2_VBUS", "2": "C2_VBUS_SENSE"}, "R205": {"1": "C2_UNUSED_VBUS", "2": "C2_UNUSED_VBUS_SENSE"}, "J201": {"0": "GND", "A1": "GND", "B1": "GND", "A12": "GND", "B12": "GND", "A4": "C2_VBUS", "A9": "C2_VBUS", "B4": "C2_VBUS", "B9": "C2_VBUS", "A5": "C2_CC1", "B5": "C2_CC2", "A6": "C2_DP", "B6": "C2_DP", "A7": "C2_DM", "B7": "C2_DM", "A8": null, "B8": null}, "J202": {"1": "C2_NTC", "2": "GND"}, "Q201": {"1": "C2_SW", "2": "C2_SW", "3": "C2_SW", "4": "C2_HG", "5": "C2_VIN", "6": "C2_VIN", "7": "C2_VIN", "8": "C2_VIN"}, "Q202": {"1": "GND", "2": "GND", "3": "GND", "4": "C2_LG", "5": "C2_SW", "6": "C2_SW", "7": "C2_SW", "8": "C2_SW"}, "Q203": {"1": "C2_VBUS", "2": "C2_VBUS", "3": "C2_VBUS", "4": "C2_GATE", "5": "C2_CSN", "6": "C2_CSN", "7": "C2_CSN", "8": "C2_CSN"}, "Q204": {"1": "C2_UNUSED_VBUS", "2": "C2_UNUSED_VBUS", "3": "C2_UNUSED_VBUS", "4": "C2_UNUSED_GATE", "5": "C2_UNUSED_CSN", "6": "C2_UNUSED_CSN", "7": "C2_UNUSED_CSN", "8": "C2_UNUSED_CSN"}, "C201": {"1": "C2_VIN", "2": "GND"}, "C202": {"1": "C2_VIN", "2": "GND"}, "C203": {"1": "C2_VIN", "2": "GND"}, "C204": {"1": "C2_VIN", "2": "GND"}, "C205": {"1": "C2_VIN", "2": "GND"}, "C206": {"1": "C2_VOUT", "2": "GND"}, "C207": {"1": "C2_VOUT", "2": "GND"}, "C208": {"1": "C2_VOUT", "2": "GND"}, "C209": {"1": "C2_VOUT", "2": "GND"}, "C210": {"1": "C2_VDD3V3", "2": "GND"}, "C211": {"1": "C2_VDD5", "2": "GND"}, "C216": {"1": "C2_COMP", "2": "GND"}, "C217": {"1": "C2_CC1", "2": "GND"}, "C218": {"1": "C2_CC2", "2": "GND"}, "C219": {"1": "C2_UNUSED_CC1", "2": "GND"}, "C220": {"1": "C2_UNUSED_CC2", "2": "GND"}, "C221": {"1": "C2_VBUS", "2": "GND"}, "C222": {"1": "C2_UNUSED_VBUS", "2": "GND"}, "C212": {"1": "C2_BST", "2": "C2_SW"}, "C213": {"1": "C2_VOUT", "2": "C2_CSN"}, "C214": {"1": "C2_VOUT", "2": "C2_UNUSED_CSN"}, "C215": {"1": "C2_COMP", "2": "C2_COMP_RC"}}, expected={"1": "DM1", "2": "CC11", "3": "CC21", "4": "DP2", "5": "DM2", "6": "CC12", "7": "CC22", "8": "COMP", "9": "GPIO0", "10": "GPIO1", "11": "GPIO2", "12": "GPIO3", "13": "GPIO6", "14": "GPIO7", "15": "VDD5V", "16": "VD", "17": "VDD3V3", "18": "LG", "19": "BST", "20": "SW", "21": "HG", "22": "VIN", "23": "GATE1", "24": "VBUS1", "25": "CSN1", "26": "CSP1", "27": "DSC", "28": "CSP2", "29": "CSN2", "30": "GATE2", "31": "VBUS2", "32": "DP1", "33": "EPAD"}, labels={"U201": "SW3566H", "Q201": "CSD18540Q5B", "Q202": "CSD18540Q5B", "L201": "10uH", "Q203": "CSD18540Q5B", "Q204": "CSD18540Q5B", "R201": "3mΩ 1%", "R202": "3mΩ 1%", "R203": "20kΩ 1%", "R204": "510Ω 1%", "R205": "510Ω 1%", "C201": "220uF 50V", "C202": "220uF 50V", "C203": "10uF 50V X7R", "C204": "10uF 50V X7R", "C205": "100nF 50V", "C206": "220uF 50V", "C207": "10uF 50V X7R", "C208": "10uF 50V X7R", "C209": "100nF 50V", "C210": "1uF 50V", "C211": "10uF 10V", "C212": "100nF 50V", "C213": "10uF 10V", "C214": "10uF 10V", "C215": "2.2nF 50V", "C216": "100pF 50V NP0", "C217": "330pF 50V NP0", "C218": "330pF 50V NP0", "C219": "330pF 50V", "C220": "330pF 50V", "C221": "1uF 50V", "C222": "1uF 50V", "J201": "USB4145-03-0230-C", "J202": "NTC接线端"};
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
  if(des==='U201'&&p.getState_PinName()!==expected[pn])throw Error('SW3566 pin mismatch '+pn);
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
const f=await eda.sch_ManufactureData.getNetlistFile('c2_power_draft','EasyEDA');
const source=await eda.sys_FileManager.getDocumentSource();
const drc=await eda.sch_Drc.check(true,false,true);
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {page:"6f2bc2cb0ba04d1f",tab,saved,connected,nc,netlist:f?await f.text():null,source,drc};
