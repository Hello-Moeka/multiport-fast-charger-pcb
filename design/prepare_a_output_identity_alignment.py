import json
from pathlib import Path
p=Path('design');pages=json.loads((p/'a_output_schematic_after_fix.json').read_text(encoding='utf-8'))['result'];rows=[]
for page in pages:
 for c in page['components']:
  if c['des'] not in ['Q504','Q604','C522','C622']:continue
  rows.append({'page':page['page'],'des':c['des'],'id':c['id'],'uniqueId':c['uniqueId'],'name':'CSD18540Q5B' if c['des'].startswith('Q') else '10uF'})
code="const plan="+json.dumps(rows)+";for(const q of plan){const tab=await eda.dmt_EditorControl.openDocument(q.page);await eda.dmt_EditorControl.activateDocument(tab);const c=(await eda.sch_PrimitiveComponent.getAll('part')).find(c=>c.getState_Designator()===q.des);if(!c||c.getState_PrimitiveId()!==q.id)throw Error('Identity');c.setState_Name(q.name);await c.done();await new Promise(r=>setTimeout(r,220));await eda.sch_Document.save();}const f=await eda.sch_ManufactureData.getNetlistFile('a_output_identity_final','EasyEDA');const netlist=await f.text();const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);for(const q of plan){const c=(await eda.pcb_PrimitiveComponent.getAll()).find(c=>c.getState_Designator()===q.des);if(!c)throw Error('Missing PCB');c.setState_UniqueId(q.uniqueId);c.setState_Name(q.name);await c.done();await new Promise(r=>setTimeout(r,220));}const sync=await eda.pcb_Net.setNetlist('EasyEDA',netlist);await eda.pcb_Document.save();return {sync,plan,schematicNetlist:netlist,pcbNetlist:await eda.pcb_Net.getNetlist()};"
(p/'align_a_output_part_identities.js').write_text(code,encoding='utf-8')
