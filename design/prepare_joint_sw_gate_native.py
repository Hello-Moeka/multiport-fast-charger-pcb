import json
from pathlib import Path
p=Path(__file__).resolve().parent
read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
proposal=read('joint_sw_gate_LG_SW_REF_BST_HG_SW_BST.json')
assert not proposal['failures'] and not proposal['exact_geometry_clearance_failures']
assert len(proposal['plans'])==30
old=read('routing_before_joint_sw_gate_return.json')['result']
template=(p/'rotated_usb_standard_vias_apply_local_decoupling_C1_prepared.js').read_text(encoding='utf-8')
for port in ['C1','C2','C3','C4','A1','A2']:
 plans=[r for r in proposal['plans'] if r['net'].startswith(port+'_')]
 nets={port+'_'+s for s in ['HG','LG','BST']}
 removals=[{'type':'line','id':r['id'],'net':r['net']} for r in old['lines'] if r['net'] in nets]
 removals += [{'type':'via','id':r['id'],'net':r['net']} for r in old['vias'] if r['net'] in nets]
 start=template.index('const proposal=');end=template.index('const created=[];')
 replacement='const proposal='+json.dumps({'plans':plans,'remove':removals})+";\nconst present=[];for(const r of proposal.remove){const api=r.type==='line'?eda.pcb_PrimitiveLine:eda.pcb_PrimitiveVia;const v=await api.get(r.id);if(!v)continue;if(v.getState_Net()!==r.net)throw Error('Primitive changed');await api.delete(r.id);present.push(r.id);}\n"
 script=template[:start]+replacement+template[end:]
 script=script.replace('// Prepared only. Do not run until the prior native routing operation is cancelled/finished.','// Joint HG/LG/BST/SW-reference plan; explicit primitives only, no native autorouter.')
 (p/f'apply_joint_sw_gate_{port}.js').write_text(script,encoding='utf-8')
 print(port,'driver/reference paths',len(plans),'remove primitives',len(removals),'new vias',sum(len(r['vias']) for r in plans))
