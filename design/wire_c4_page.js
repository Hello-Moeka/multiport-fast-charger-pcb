const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument("1ac89735a2062d51");
await eda.dmt_EditorControl.activateDocument(tab);
if((await eda.sch_PrimitiveWire.getAll()).length)throw Error('C1 already wired; inspect before rerun');
const map={"U401": {"1": "C4_DM", "2": "C4_CC1", "3": "C4_CC2", "4": null, "5": null, "6": "C4_UNUSED_CC1", "7": "C4_UNUSED_CC2", "8": "C4_COMP", "9": "C4_NTC", "10": null, "11": null, "12": null, "13": null, "14": null, "15": "C4_VDD5", "16": null, "17": "C4_VDD3V3", "18": "C4_LG", "19": "C4_BST", "20": "C4_SW", "21": "C4_HG", "22": "C4_VIN", "23": "C4_GATE", "24": "C4_VBUS_SENSE", "25": "C4_CSN", "26": "C4_VOUT", "27": "C4_VOUT", "28": "C4_VOUT", "29": "C4_UNUSED_CSN", "30": "C4_UNUSED_GATE", "31": "C4_UNUSED_VBUS_SENSE", "32": "C4_DP", "33": "GND"}, "L401": {"1": "C4_SW", "2": "C4_VOUT"}, "R401": {"1": "C4_VOUT", "2": "C4_CSN"}, "R402": {"1": "C4_VOUT", "2": "C4_UNUSED_CSN"}, "R403": {"1": "C4_COMP_RC", "2": "GND"}, "R404": {"1": "C4_VBUS", "2": "C4_VBUS_SENSE"}, "R405": {"1": "C4_UNUSED_VBUS", "2": "C4_UNUSED_VBUS_SENSE"}, "J401": {"0": "GND", "A1": "GND", "B1": "GND", "A12": "GND", "B12": "GND", "A4": "C4_VBUS", "A9": "C4_VBUS", "B4": "C4_VBUS", "B9": "C4_VBUS", "A5": "C4_CC1", "B5": "C4_CC2", "A6": "C4_DP", "B6": "C4_DP", "A7": "C4_DM", "B7": "C4_DM", "A8": null, "B8": null}, "J402": {"1": "C4_NTC", "2": "GND"}, "Q401": {"1": "C4_SW", "2": "C4_SW", "3": "C4_SW", "4": "C4_HG", "5": "C4_VIN", "6": "C4_VIN", "7": "C4_VIN", "8": "C4_VIN"}, "Q402": {"1": "GND", "2": "GND", "3": "GND", "4": "C4_LG", "5": "C4_SW", "6": "C4_SW", "7": "C4_SW", "8": "C4_SW"}, "Q403": {"1": "C4_VBUS", "2": "C4_VBUS", "3": "C4_VBUS", "4": "C4_GATE", "5": "C4_CSN", "6": "C4_CSN", "7": "C4_CSN", "8": "C4_CSN"}, "Q404": {"1": "C4_UNUSED_VBUS", "2": "C4_UNUSED_VBUS", "3": "C4_UNUSED_VBUS", "4": "C4_UNUSED_GATE", "5": "C4_UNUSED_CSN", "6": "C4_UNUSED_CSN", "7": "C4_UNUSED_CSN", "8": "C4_UNUSED_CSN"}, "C401": {"1": "C4_VIN", "2": "GND"}, "C402": {"1": "C4_VIN", "2": "GND"}, "C403": {"1": "C4_VIN", "2": "GND"}, "C404": {"1": "C4_VIN", "2": "GND"}, "C405": {"1": "C4_VIN", "2": "GND"}, "C406": {"1": "C4_VOUT", "2": "GND"}, "C407": {"1": "C4_VOUT", "2": "GND"}, "C408": {"1": "C4_VOUT", "2": "GND"}, "C409": {"1": "C4_VOUT", "2": "GND"}, "C410": {"1": "C4_VDD3V3", "2": "GND"}, "C411": {"1": "C4_VDD5", "2": "GND"}, "C416": {"1": "C4_COMP", "2": "GND"}, "C417": {"1": "C4_CC1", "2": "GND"}, "C418": {"1": "C4_CC2", "2": "GND"}, "C419": {"1": "C4_UNUSED_CC1", "2": "GND"}, "C420": {"1": "C4_UNUSED_CC2", "2": "GND"}, "C421": {"1": "C4_VBUS", "2": "GND"}, "C422": {"1": "C4_UNUSED_VBUS", "2": "GND"}, "C412": {"1": "C4_BST", "2": "C4_SW"}, "C413": {"1": "C4_VOUT", "2": "C4_CSN"}, "C414": {"1": "C4_VOUT", "2": "C4_UNUSED_CSN"}, "C415": {"1": "C4_COMP", "2": "C4_COMP_RC"}}, expected={"1": "DM1", "2": "CC11", "3": "CC21", "4": "DP2", "5": "DM2", "6": "CC12", "7": "CC22", "8": "COMP", "9": "GPIO0", "10": "GPIO1", "11": "GPIO2", "12": "GPIO3", "13": "GPIO6", "14": "GPIO7", "15": "VDD5V", "16": "VD", "17": "VDD3V3", "18": "LG", "19": "BST", "20": "SW", "21": "HG", "22": "VIN", "23": "GATE1", "24": "VBUS1", "25": "CSN1", "26": "CSP1", "27": "DSC", "28": "CSP2", "29": "CSN2", "30": "GATE2", "31": "VBUS2", "32": "DP1", "33": "EPAD"}, labels={"U401": "SW3566H", "Q401": "CSD18540Q5B", "Q402": "CSD18540Q5B", "L401": "10uH", "Q403": "CSD18540Q5B", "Q404": "CSD18540Q5B", "R401": "3mΩ 1%", "R402": "3mΩ 1%", "R403": "20kΩ 1%", "R404": "510Ω 1%", "R405": "510Ω 1%", "C401": "220uF 50V", "C402": "220uF 50V", "C403": "10uF 50V X7R", "C404": "10uF 50V X7R", "C405": "100nF 50V", "C406": "220uF 50V", "C407": "10uF 50V X7R", "C408": "10uF 50V X7R", "C409": "100nF 50V", "C410": "1uF 50V", "C411": "10uF 10V", "C412": "100nF 50V", "C413": "10uF 10V", "C414": "10uF 10V", "C415": "2.2nF 50V", "C416": "100pF 50V NP0", "C417": "330pF 50V NP0", "C418": "330pF 50V NP0", "C419": "330pF 50V", "C420": "330pF 50V", "C421": "1uF 50V", "C422": "1uF 50V", "J401": "USB4145-03-0230-C", "J402": "NTC接线端"};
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
  if(des==='U401'&&p.getState_PinName()!==expected[pn])throw Error('SW3566 pin mismatch '+pn);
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
const f=await eda.sch_ManufactureData.getNetlistFile('c4_power_draft','EasyEDA');
const source=await eda.sys_FileManager.getDocumentSource();
const drc=await eda.sch_Drc.check(true,false,true);
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {page:"1ac89735a2062d51",tab,saved,connected,nc,netlist:f?await f.text():null,source,drc};
