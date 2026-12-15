import json
from pathlib import Path
p=Path(__file__).resolve().parent
read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
dev=read('selected_compact_a_inductor.json')
sch=read('a_inductors_before_replace.json')['result']
pcb={c['des']:c for c in read('pcb_before_electrical_placement.json')['result']['components']}
for s in sch:
 s.pop('source');b=int(s['des'][1:])//100-4
 s['originalSchUniqueId']=s['uniqueId'];s['uniqueId']=pcb[s['des']]['uniqueId']
 s['nets']={'1':f'A{b}_SW','2':f'A{b}_VOUT'}
 touched=[]
 for w in s['wires']:
  line=w['line']
  if any(any(abs(line[k]-pin['x'])<.01 and abs(line[k+1]-pin['y'])<.01 for k in range(0,len(line)-1,2) if isinstance(line[k],(int,float)) and isinstance(line[k+1],(int,float))) for pin in s['pins']): touched.append(w['id'])
 if len(touched)!=2:raise ValueError(('Unexpected wires',s['des'],touched))
 s['wireIds']=touched;s.pop('wires');s['pcb']=pcb[s['des']]
header='const device='+json.dumps(dev,ensure_ascii=False)+';\nconst plan='+json.dumps(sch,ensure_ascii=False)+';\n'
schematic=header+"""const out=[];
for(const p of plan){
const tab=await eda.dmt_EditorControl.openDocument(p.page);await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!==p.page)throw Error('Wrong page');
let c=(await eda.sch_PrimitiveComponent.getAll('part')).find(c=>c.getState_Designator()===p.des);if(!c||![p.originalSchUniqueId,p.uniqueId].includes(c.getState_UniqueId()))throw Error('Changed inductor');
if(c.getState_SupplierId()!==device.supplierId){
if(c.getState_SupplierId()!==p.supplierId)throw Error('Unexpected supplier');
if(!await eda.sch_PrimitiveWire.delete(p.wireIds)||!await eda.sch_PrimitiveComponent.delete(c))throw Error('Cannot replace old inductor');
c=await eda.sch_PrimitiveComponent.create(device,p.x,p.y,undefined,p.rotation,false,true,true);if(!c)throw Error('Cannot create inductor');
c.setState_Designator(p.des);c.setState_UniqueId(p.uniqueId);c.setState_Name('22uH FCH1365-220M');await c.done();await new Promise(r=>setTimeout(r,220));
const pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());if(pins.length!==2)throw Error('Pin count');
for(const pin of pins){const n=String(pin.getState_PinNumber()),x=pin.getState_X(),y=pin.getState_Y(),a=pin.getState_Rotation();const dx=a===0?30:a===180?-30:0,dy=a===90?30:a===270?-30:0;if(!p.nets[n]||(!dx&&!dy))throw Error('Bad pin');if(!await eda.sch_PrimitiveWire.create([x,y,x+dx,y+dy],p.nets[n]))throw Error('Wire failure');}
}
await eda.sch_Document.save();const file=await eda.sch_ManufactureData.getNetlistFile('compact_inductor_'+p.des,'EasyEDA');out.push({des:p.des,netlist:await file.text(),source:await eda.sys_FileManager.getDocumentSource()});
}return out;
"""
pcbscript=header+"""const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');
const out=[];for(const p of plan){
let c=(await eda.pcb_PrimitiveComponent.getAll()).find(c=>c.getState_Designator()===p.des);if(!c||c.getState_UniqueId()!==p.uniqueId)throw Error('Changed PCB inductor');
if(c.getState_SupplierId()!==device.supplierId){if(c.getState_PrimitiveId()!==p.pcb.id)throw Error('Changed ID');if(!await eda.pcb_PrimitiveComponent.delete(c))throw Error('Delete failed');
c=await eda.pcb_PrimitiveComponent.create(device,1,p.pcb.x,p.pcb.y,p.pcb.rotation);if(!c)throw Error('Create failed');c.setState_Designator(p.des);c.setState_UniqueId(p.uniqueId);await c.done();await new Promise(r=>setTimeout(r,220));
for(const [num,net] of Object.entries(p.nets)){const pins=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());const pin=pins.find(q=>String(q.getState_PadNumber())===num);if(!pin)throw Error('Missing pad');pin.setState_Net(net);await pin.done();await new Promise(r=>setTimeout(r,220));}
}out.push({des:p.des,id:c.getState_PrimitiveId(),supplierId:c.getState_SupplierId()});
}await eda.pcb_Document.save();return out;
"""
(p/'replace_a_inductor_schematic.js').write_text(schematic,encoding='utf-8')
(p/'replace_a_inductor_pcb.js').write_text(pcbscript,encoding='utf-8')
print('Replacement scripts prepared for', [s['des'] for s in sch])
