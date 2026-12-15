"""Prepare reviewable native API batches, without executing any EDA mutation."""
import json,sys
from pathlib import Path
p=Path(__file__).resolve().parent
rotated='--rotated-usb' in sys.argv
prefix=('rotated_usb_' if rotated else '')+('standard_vias_' if '--standard-vias' in sys.argv else '')
r=json.loads((p/(prefix+'local_decoupling_gate_repair_proposal.json')).read_text(encoding='utf-8'))
assert not r['failures'] and not r['exact_geometry_clearance_failures']
old=json.loads((p/('routing_rotated_usb_verified.json' if rotated else 'routing_reconnected_state.json')).read_text(encoding='utf-8'))['result']['lines']
for port in ['C1','C2','C3','C4','A1','A2']:
 plans=[n for n in r['plans'] if n['net'].startswith(port+'_')]
 removals=[l['id'] for l in old if l['net']==port+'_HG'] if port[0]=='C' else []
 payload=json.dumps({'plans':plans,'remove':removals},ensure_ascii=False)
 script="""// Prepared only. Do not run until the prior native routing operation is cancelled/finished.
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
const proposal=PAYLOAD;
const oldLines=await eda.pcb_PrimitiveLine.getAll();
for(const id of proposal.remove){const line=oldLines.find(l=>l.getState_PrimitiveId()===id);if(line&&!line.getState_Net().endsWith('_HG'))throw Error('Unexpected replacement net');}
const present=proposal.remove.filter(id=>oldLines.some(l=>l.getState_PrimitiveId()===id));
if(present.length)await eda.pcb_PrimitiveLine.delete(present);
const created=[];
for(const n of proposal.plans){
 const existingVias=await eda.pcb_PrimitiveVia.getAll(n.net);
 for(const [x,y] of n.vias){
  if(existingVias.some(v=>Math.hypot(v.getState_X()*.0254-x,v.getState_Y()*.0254-y)<.003))continue;
  const via=await eda.pcb_PrimitiveVia.create(n.net,x/.0254,y/.0254,n.via_drill_mm/.0254,n.via_diameter_mm/.0254);
  if(!via)throw Error('Via failed');created.push({net:n.net,type:'via',id:via.getState_PrimitiveId()});
 }
 const existingLines=await eda.pcb_PrimitiveLine.getAll(n.net);
 for(const s of n.segments){
  if(Math.hypot(s.a[0]-s.b[0],s.a[1]-s.b[1])<.003)continue;
  if(existingLines.some(l=>l.getState_Layer()===s.layer&&Math.max(Math.abs(l.getState_StartX()*.0254-s.a[0]),Math.abs(l.getState_StartY()*.0254-s.a[1]),Math.abs(l.getState_EndX()*.0254-s.b[0]),Math.abs(l.getState_EndY()*.0254-s.b[1]),Math.abs(l.getState_LineWidth()*.0254-n.width_mm))<.003))continue;
  const line=await eda.pcb_PrimitiveLine.create(n.net,s.layer,s.a[0]/.0254,s.a[1]/.0254,s.b[0]/.0254,s.b[1]/.0254,n.width_mm/.0254,false);
  if(!line)throw Error('Line failed');created.push({net:n.net,type:'line',id:line.getState_PrimitiveId()});
 }
}
await eda.pcb_Document.save();return {removed:present,created};
""".replace('PAYLOAD',payload)
 (p/f'{prefix}apply_local_decoupling_{port}_prepared.js').write_text(script,encoding='utf-8')
 print(port,'prepared nets',len(plans),'segments',sum(len(n['segments']) for n in plans),'vias',sum(len(n['vias']) for n in plans),'replace HG segments',len(removals))
