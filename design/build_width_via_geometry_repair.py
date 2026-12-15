import json
from pathlib import Path
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
drc=read('drc_after_width_compaction.json')['result'];physical=[g for g in drc['errors'] if g['name']!='Connection Error'];assert len(physical)==1
ids=[]
for n in physical[0]['list']:
 assert n['name']=='Via Diameter',n['name']
 for r in n['list']:ids.append(r['explanation']['errData']['obj1'])
vias={r['id']:r for r in read('copper_after_width_compaction.json')['result']['vias']}
rows=[vias[i] for i in ids];assert len(rows)==34 and all(abs(r['diameter']*.0254-.5)<.003 for r in rows)
for r in rows:r['diameter']=.5/.0254;r['holeDiameter']=.3/.0254
guard="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');\n"
names=[]
for i in range(0,len(rows),8):
 code=guard+'const rows='+json.dumps(rows[i:i+8])+";const replaced=[];for(const r of rows){const v=await eda.pcb_PrimitiveVia.get(r.id);if(!v||v.getState_Net()!==r.net)throw Error('via identity');if(!await eda.pcb_PrimitiveVia.delete(r.id))throw Error('via delete');const n=await eda.pcb_PrimitiveVia.create(r.net,r.x,r.y,r.holeDiameter,r.diameter,undefined,null,r.mask,false);if(!n)throw Error('via create');replaced.push({oldId:r.id,newId:n.getState_PrimitiveId()});}await eda.pcb_Document.save();return {replaced};"
 name=f'width_repair_via_geometry_{i//8:02d}.js';(p/name).write_text(code,encoding='utf-8');names.append(name)
(p/'width_via_geometry_repair_batches.json').write_text(json.dumps(names),encoding='utf-8');print('Recreate',len(rows),'0.5/0.3mm vias at unchanged coordinates in',len(names),'batches')
