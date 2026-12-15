import json
from pathlib import Path
p=Path(__file__).resolve().parent
sch=json.loads((p/'six_port_electrical_core.net.json').read_text(encoding='utf-8'))['components'];plan=[]
for c in sch.values():
 d=c['props']['Designator']
 if d.startswith('RT') or d in ['L501','L601']:plan.append({'des':d,'uid':c['props']['Unique ID'],'name':c['props']['Name'],'channel':c['props'].get('Channel ID','')})
s="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');\nconst plan="+json.dumps(plan,ensure_ascii=False)+";\n"+'''for(const p of plan){const id=(await eda.pcb_PrimitiveComponent.getAll()).find(c=>c.getState_Designator()===p.des)?.getState_PrimitiveId();if(!id)throw Error('Missing part');const c=await eda.pcb_PrimitiveComponent.get(id);if(c.getState_UniqueId()!==p.uid)throw Error('UID differs');c.setState_Name(p.name);c.setState_OtherProperty({...c.getState_OtherProperty(),'Channel ID':p.channel});await c.done();await new Promise(r=>setTimeout(r,220));}await eda.pcb_Document.save();return plan;'''
(p/'sync_new_part_metadata.js').write_text(s,encoding='utf-8')
