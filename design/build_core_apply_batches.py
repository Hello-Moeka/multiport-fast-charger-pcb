import json
from pathlib import Path
p=Path(__file__).resolve().parent
pcb={c['des']:c for c in json.loads((p/'pcb_before_core_apply.json').read_text(encoding='utf-8'))['result']['components']}
plan=json.loads((p/'electrical_core_placement_plan.json').read_text(encoding='utf-8'))['plan']
assert len(plan)==len(pcb)==231 and set(pcb)=={r['des'] for r in plan}
for r in plan:r.update(id=pcb[r['des']]['id'],expectedFootprint=pcb[r['des']]['footprint']['uuid'],expectedUniqueId=pcb[r['des']]['uniqueId'])
template=(p/'apply_edge_chunk_c1_0.js').read_text(encoding='utf-8')
prefix=template.split('const plan=')[0].replace('!==233','!==231')
tail=template.split('const updated=[];')[1]
tail=tail.replace("c.getState_Footprint()?.uuid!==p.expectedFootprint", "c.getState_Footprint()?.uuid!==p.expectedFootprint||c.getState_UniqueId()!==p.expectedUniqueId")
tail=tail.replace('two_sided_edge_ports_initial_placement_unrouted','electrical_core_relayout_unrouted')
names=[]
for i in range(0,len(plan),6):
 name=f'apply_electrical_core_batch_{i//6:02d}.js';names.append(name)
 code=prefix+'const plan='+json.dumps(plan[i:i+6],ensure_ascii=False)+';\nconst updated=[];'+tail
 (p/name).write_text(code,encoding='utf-8')
ps='''$ErrorActionPreference = 'Stop'
$batchFiles = @(
'''+''.join("  '"+n+"'\n" for n in names)+''')
$index=0
foreach ($batchFile in $batchFiles) {
 $index++
 $outputPath = Join-Path $PSScriptRoot ($batchFile.Replace('.js','.json'))
 & (Join-Path $PSScriptRoot 'eda_request.ps1') -CodePath (Join-Path $PSScriptRoot $batchFile) -OutputPath $outputPath -TimeoutSec 45 | Out-Null
 $response = Get-Content -Raw -LiteralPath $outputPath | ConvertFrom-Json
 if (-not $response.success) { throw ('Native layout batch failed: '+$batchFile+' '+($response | ConvertTo-Json -Compress -Depth 5)) }
 Write-Output ('Applied batch '+$index+'/'+$batchFiles.Count+': '+($response.result.updated -join ', '))
}
'''
(p/'apply_electrical_core_batches.ps1').write_text(ps,encoding='utf-8')
print('Prepared',len(names),'small native batches for',len(plan),'parts')
