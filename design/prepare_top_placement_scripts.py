import json,re
from pathlib import Path
root=Path(__file__).resolve().parent
plan=json.loads((root/'complete_top_placement_plan.json').read_text(encoding='utf-8'))['plan']
before=json.loads((root/'pcb_before_complete_placement.json').read_text(encoding='utf-8'))['result']
parts={c['des']:c for c in before['components']}
assert len(parts)==233 and set(parts)=={r['des'] for r in plan}
(root/'pcb_before_complete_placement.epcb').write_text(before['source'],encoding='utf-8')
groups={g:[] for g in ['C1','C2','C3','C4','A1','A2','INPUT_FAN']}
for p in plan:
 n=int(re.sub(r'\D','',p['des'])); k=n//100
 g={1:'C1',2:'C2',3:'C3',4:'C4',5:'A1',6:'A2',8:'C1',9:'C2',10:'C3',11:'C4',12:'A1',13:'A2'}.get(k,'INPUT_FAN')
 groups[g].append({**p,'expectedFootprint':parts[p['des']]['footprint']['uuid']})
head="""const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');
await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
const all=await eda.pcb_PrimitiveComponent.getAll();if(all.length!==233)throw Error('Unexpected part count');
"""
tail="""const updated=[];
for(const p of plan){
 const first=all.find(c=>c.getState_Designator()===p.des);if(!first)throw Error('Missing '+p.des);
 const c=await eda.pcb_PrimitiveComponent.get(first.getState_PrimitiveId());
 if(c.getState_Footprint()?.uuid!==p.expectedFootprint||c.getState_Layer()!==1)throw Error('Unexpected footprint/side '+p.des);
 const before={x:c.getState_X(),y:c.getState_Y(),rotation:c.getState_Rotation()};
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();
 updated.push({des:p.des,before,target_mm:{x:p.x_mm,y:p.y_mm,rotation:p.rotation}});
 await new Promise(r=>setTimeout(r,220));
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();
await eda.dmt_EditorControl.zoomTo(50/.0254,50/.0254,1.7,tab);
return {updated,status:'initial_top_side_placement_unrouted_silkscreen_deferred'};
"""
for g,rows in groups.items():
 (root/f'apply_top_placement_{g.lower()}.js').write_text(head+'const plan='+json.dumps(rows,separators=(',',':'))+';\n'+tail,encoding='utf-8')
print({k:len(v) for k,v in groups.items()})
