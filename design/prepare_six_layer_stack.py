"""Prepare a guarded 4.1 native source edit for the manufacturer stackup.

4.1 lacks the 4.2 physical-stack API. Preserve all device/pad/net records;
only replace/add layer configuration records. Source format allows unique
layer IDs; 361 is the existing dielectric and 362..365 are unused IDs.
"""
import json
from pathlib import Path
r=Path(__file__).resolve().parent
before=json.loads((r/'pcb_after_c1_core.json').read_text(encoding='utf-8'))['result']
(r/'pcb_before_stack_source.epcb').write_text(before['source'],encoding='utf-8')
plan={'manufacturer':'JLCPCB','configuration':'JLC061621-3313','manufacturer_nominal_finished_thickness_mm':1.6,'source_url':'https://jlcpcb.com/impedance','selected_outer_copper_oz':2,'selected_inner_copper_oz':1,'source_read_date':'2026-10-04','layers':[
 {'id':1,'name':'Top - SMD & local power','material':'COPPER','thickness_mm':.07,'er':0,'zIndex':1000},
 {'id':361,'name':'Dielectric1 - PP3313','material':'FR4','thickness_mm':.092,'er':4.1,'zIndex':1001},
 {'id':15,'name':'L2 - GND return','material':'COPPER','thickness_mm':.03,'er':0,'zIndex':1002},
 {'id':362,'name':'Dielectric2 - Core','material':'FR4','thickness_mm':.45,'er':4.6,'zIndex':1003},
 {'id':16,'name':'L3 - DC bus','material':'COPPER','thickness_mm':.03,'er':0,'zIndex':1004},
 {'id':363,'name':'Dielectric3 - PP2116x2','material':'FR4','thickness_mm':.218,'er':4.16,'zIndex':1005},
 {'id':17,'name':'L4 - local power & signals','material':'COPPER','thickness_mm':.03,'er':0,'zIndex':1006},
 {'id':364,'name':'Dielectric4 - Core','material':'FR4','thickness_mm':.45,'er':4.6,'zIndex':1007},
 {'id':18,'name':'L5 - GND heat spread','material':'COPPER','thickness_mm':.03,'er':0,'zIndex':1008},
 {'id':365,'name':'Dielectric5 - PP3313','material':'FR4','thickness_mm':.092,'er':4.1,'zIndex':1009},
 {'id':2,'name':'Bottom - GND heat spread','material':'COPPER','thickness_mm':.07,'er':0,'zIndex':9000},
], 'notes':['Published dielectric/copper sum is 1.562mm; 1.6mm is manufacturer nominal finished board, not artificially padded dielectric','Inner 1oz core foil is listed as 0.03mm by this manufacturer, not assumed 0.035mm','Back thermal pad and enclosure are electrically insulated; do not make the DC bus the external contact plane','Draft stack chosen for routing; fabrication quote and thermal performance are not final']}
plan['published_layer_sum_mm']=round(sum(x['thickness_mm'] for x in plan['layers']),6)
(r/'six_layer_stack_plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
script="""const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
const before=await eda.sys_FileManager.getDocumentSource();
const records=before.split(/\\r?\\n/).filter(Boolean).map(line=>{const at=line.indexOf('||');if(at<0)throw Error('Invalid record');return {h:JSON.parse(line.slice(0,at)),b:JSON.parse(line.slice(at+2).replace(/\\|+$/,''))};});
const cs=await eda.pcb_PrimitiveComponent.getAll();if(cs.length!==233)throw Error('Unexpected part count');
const plan=PLAN;
const layers=records.filter(x=>x.h.type==='LAYER');const phys=records.filter(x=>x.h.type==='LAYER_PHYS');
const layerId=r=>r.b.layerId??(typeof r.h.id==='string'?JSON.parse(r.h.id)[1]:r.h.id);
if([362,363,364,365].some(id=>layers.some(x=>layerId(x)===id)))throw Error('New dielectric IDs already in use');
const diel=layers.find(x=>layerId(x)===361);const dielPhys=phys.find(x=>layerId(x)===361);if(!diel||!dielPhys)throw Error('No template dielectric');
let ticket=Math.max(...records.map(x=>x.h.ticket??0));
for(const l of plan.layers){
 let lr=layers.find(x=>layerId(x)===l.id);let pr=phys.find(x=>layerId(x)===l.id);
 if(!lr){lr={h:{type:'LAYER',ticket:++ticket,id:JSON.stringify(['LAYER',l.id])},b:{...diel.b,layerId:l.id,layerName:l.name,use:false,show:false}};records.push(lr);layers.push(lr);}
 else {lr.h.ticket=++ticket;lr.b.layerName=l.name;}
 if(!pr){pr={h:{type:'LAYER_PHYS',ticket:++ticket,id:JSON.stringify(['LAYER_PHYS',l.id])},b:{...dielPhys.b}};records.push(pr);phys.push(pr);}
 else pr.h.ticket=++ticket;
 Object.assign(pr.b,{material:l.material,thickness:l.thickness_mm/.0254,permittivity:l.er,lossTangent:0,isKeepIsland:true,zIndex:l.zIndex});
}
const after=records.map(r=>JSON.stringify(r.h)+'||'+JSON.stringify(r.b)+'|').join('\\n')+'\\n';
const result=await eda.sys_FileManager.setDocumentSource(after);
if(result)await eda.pcb_Document.save();return {applied:result,configuration:plan.configuration,before,submittedSource:after};
""".replace('PLAN',json.dumps(plan,ensure_ascii=False))
(r/'apply_six_layer_stack.js').write_text(script,encoding='utf-8')
print('Prepared',plan['configuration'],plan['published_layer_sum_mm'],'mm published layer sum; native write not yet verified')
