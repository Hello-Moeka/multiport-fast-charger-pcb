import json
from pathlib import Path
p=Path(__file__).resolve().parent
pcb={c['des']:c for c in json.loads((p/'pcb_electrical_core_verified_read.json').read_text(encoding='utf-8'))['result']['components']}
rows=[r for r in json.loads((p/'electrical_core_placement_plan.json').read_text(encoding='utf-8'))['plan'] if r['layer']==2]
template=(p/'apply_edge_chunk_c1_0.js').read_text(encoding='utf-8')
prefix=template.split('const plan=')[0].replace('!==233','!==231');tail=template.split('const updated=[];')[1].replace('two_sided_edge_ports_initial_placement_unrouted','electrical_core_back_orientation_corrected_unrouted')
names=[]
for i in range(0,len(rows),6):
 group=rows[i:i+6]
 for r in group:r.update(id=pcb[r['des']]['id'],expectedFootprint=pcb[r['des']]['footprint']['uuid'])
 name=f'fix_back_pad_orientation_{i//6:02d}.js';names.append(name)
 (p/name).write_text(prefix+'const plan='+json.dumps(group)+';\nconst updated=[];'+tail,encoding='utf-8')
ps='''$ErrorActionPreference='Stop'
$batchFiles=@(
'''+''.join("'"+n+"'\n" for n in names)+''')
$index=0
foreach($batchFile in $batchFiles){
 $index++
 $out=Join-Path $PSScriptRoot ($batchFile.Replace('.js','.json'))
 & (Join-Path $PSScriptRoot 'eda_request.ps1') -CodePath (Join-Path $PSScriptRoot $batchFile) -OutputPath $out -TimeoutSec 45 | Out-Null
 $r=Get-Content -Raw -LiteralPath $out | ConvertFrom-Json
 if(-not $r.success){throw ('Orientation batch failed '+$batchFile)}
 Write-Output ('Corrected back batch '+$index+'/'+$batchFiles.Count)
}
'''
(p/'fix_back_pad_orientation_batches.ps1').write_text(ps,encoding='utf-8')
sch=json.loads((p/'six_port_electrical_core.net.json').read_text(encoding='utf-8'))['components']
missing=[]
for c in sch.values():
 d=c['props']['Designator'];uid=c['props'].get('Unique ID','')
 if uid!=pcb[d]['uniqueId']:
  if not 500<=int(''.join(filter(str.isdigit,d)))<600:raise ValueError(('Unexpected page',d))
  if {(n,q.get('net') or None) for n,q in c['pinInfoMap'].items()}!={(q['padNumber'],q['net'] or None) for q in pcb[d]['pads'] if q['padNumber'] in c['pinInfoMap']}:raise ValueError(('Different nets',d))
  missing.append({'des':d,'uid':pcb[d]['uniqueId'],'originalSchUid':uid})
for i in range(0,len(missing),10):
 group=missing[i:i+10]
 script="const tab=await eda.dmt_EditorControl.openDocument('336dddd7ed6f08e7');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='336dddd7ed6f08e7')throw Error('Wrong page');\nconst plan="+json.dumps(group)+";\n"+'''for(const p of plan){const id=(await eda.sch_PrimitiveComponent.getAll('part')).find(c=>c.getState_Designator()===p.des)?.getState_PrimitiveId();if(!id)throw Error('Missing '+p.des);const c=await eda.sch_PrimitiveComponent.get(id);if(c.getState_UniqueId()&&c.getState_UniqueId()!==p.uid)throw Error('Changed UID');c.setState_UniqueId(p.uid);await c.done();await new Promise(r=>setTimeout(r,220));}await eda.sch_Document.save();return plan;'''
 script=script.replace("c.getState_UniqueId()&&c.getState_UniqueId()!==p.uid", "c.getState_UniqueId()&&! [p.uid,p.originalSchUid].includes(c.getState_UniqueId())")
 (p/f'repair_a1_schematic_uids_{i//10}.js').write_text(script,encoding='utf-8')
print('Back orientation batches:',len(names),'Empty A1 UIDs to restore:',len(missing))
