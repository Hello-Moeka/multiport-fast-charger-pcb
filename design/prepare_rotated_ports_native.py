import json,re
from pathlib import Path
p=Path(__file__).resolve().parent
read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
proposal=read('rotated_usb_compaction_trial.json');assert not proposal['failures']
baseline={c['des']:c for c in read('pcb_before_rotated_ports_trial.json')['result']['components']}
changes=[]
for q in proposal['plan']:
 c=baseline[q['des']]
 if max(abs(c['x']*.0254-q['x_mm']),abs(c['y']*.0254-q['y_mm']),abs(c['rotation']-q['rotation']))<.001 and c['layer']==q['layer']:continue
 changes.append({**q,'id':c['id'],'expectedFootprint':c['footprint']['uuid'],'expectedUniqueId':c['uniqueId']})
template=(p/'apply_electrical_core_batch_00.js').read_text(encoding='utf-8')
files=[]
for i in range(0,len(changes),6):
 script=re.sub(r'const plan=.*?;\nconst updated=',lambda _: 'const plan='+json.dumps(changes[i:i+6],ensure_ascii=False)+';\nconst updated=',template,flags=re.S)
 script=script.replace('electrical_core_relayout_unrouted','rotated_ports_compaction_trial')
 name=f'apply_rotated_ports_batch_{i//6:02d}.js';(p/name).write_text(script,encoding='utf-8');files.append(name)
ps=(p/'apply_electrical_core_batches.ps1').read_text(encoding='utf-8')
ps=re.sub(r'\$batchFiles = @\(.*?\)',lambda _: '$batchFiles = @(\n'+ '\n'.join("  '"+f+"'" for f in files)+'\n)',ps,flags=re.S)
(p/'apply_rotated_ports_batches.ps1').write_text(ps,encoding='utf-8-sig')
tracks=[]
for l in read('routing_before_rotated_ports_trial.json')['result']['lines']:
 if l['net'].startswith(('C3_','C4_')):dy=-.75
 elif l['net'].startswith('A2_'):dy=-3.3
 else:continue
 tracks.append({**l,'target_y1':l['y1']+dy/.0254,'target_y2':l['y2']+dy/.0254})
script="""const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');
const plan=PAYLOAD;const moved=[];
for(const p of plan){let l=await eda.pcb_PrimitiveLine.get(p.id);if(!l||l.getState_Net()!==p.net)throw Error('Track changed');
 if(Math.max(Math.abs(l.getState_StartY()-p.target_y1),Math.abs(l.getState_EndY()-p.target_y2))<.01)continue;
 if(Math.max(Math.abs(l.getState_StartY()-p.y1),Math.abs(l.getState_EndY()-p.y2),Math.abs(l.getState_StartX()-p.x1),Math.abs(l.getState_EndX()-p.x2))>.01)throw Error('Unexpected track position');
 l=l.toAsync();l.setState_StartY(p.target_y1);l.setState_EndY(p.target_y2);await l.done();moved.push(p.id);
}await eda.pcb_Document.save();return {moved};""".replace('PAYLOAD',json.dumps(tracks))
(p/'translate_rotated_ports_gate_tracks.js').write_text(script,encoding='utf-8')
script=(p/'shrink_outline_98x100.js').read_text(encoding='utf-8').replace('100/.0254','96/.0254').replace('height_mm:100','height_mm:96')
(p/'shrink_outline_98x96.js').write_text(script,encoding='utf-8')
print('Prepared',len(changes),'component updates in',len(files),'batches and',len(tracks),'track translations')
