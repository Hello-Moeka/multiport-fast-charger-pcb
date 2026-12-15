import json
from pathlib import Path
p=Path(__file__).resolve().parent
sch=json.loads((p/'a_input_caps_before_remove.json').read_text(encoding='utf-8'))['result']
pcb={c['des']:c for c in json.loads((p/'pcb_after_compact_a_inductors.json').read_text(encoding='utf-8'))['result']['components']}
plan=[]
for s in sch:
 wires=[]
 for w in s['wires']:
  line=w['line']
  if any(any(isinstance(line[k],(int,float)) and isinstance(line[k+1],(int,float)) and abs(line[k]-pin['x'])<.01 and abs(line[k+1]-pin['y'])<.01 for k in range(0,len(line)-1,2)) for pin in s['pins']):wires.append(w['id'])
 if len(wires)!=2:raise ValueError(('Unexpected cap wires',s['des'],wires))
 plan.append({'des':s['des'],'page':s['page'],'id':s['id'],'supplierId':s['supplierId'],'wireIds':wires,'pcbId':pcb[s['des']]['id'],'pcbUniqueId':pcb[s['des']]['uniqueId']})
code='const plan='+json.dumps(plan,ensure_ascii=False)+';\n'+"""
const out=[];for(const p of plan){const tab=await eda.dmt_EditorControl.openDocument(p.page);await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!==p.page)throw Error('Wrong page');
const c=(await eda.sch_PrimitiveComponent.getAll('part')).find(c=>c.getState_Designator()===p.des);if(c){if(c.getState_PrimitiveId()!==p.id||c.getState_SupplierId()!==p.supplierId)throw Error('Changed capacitor');if(!await eda.sch_PrimitiveWire.delete(p.wireIds)||!await eda.sch_PrimitiveComponent.delete(c))throw Error('Remove failed');}
await eda.sch_Document.save();out.push({des:p.des,page:p.page});}
const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');
for(const p of plan){const c=(await eda.pcb_PrimitiveComponent.getAll()).find(c=>c.getState_Designator()===p.des);if(c){if(c.getState_PrimitiveId()!==p.pcbId||c.getState_UniqueId()!==p.pcbUniqueId)throw Error('Changed PCB capacitor');if(!await eda.pcb_PrimitiveComponent.delete(c))throw Error('PCB remove failed');await new Promise(r=>setTimeout(r,220));}}
await eda.pcb_Document.save();return {removed:out,status:'Input capacitor ratings screened; startup and ripple remain to be measured'};
"""
(p/'remove_a_redundant_input_caps.js').write_text(code,encoding='utf-8')
print('Prepared removal of', [s['des'] for s in plan])
