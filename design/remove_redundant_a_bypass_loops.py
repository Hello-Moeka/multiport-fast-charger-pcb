import json
from pathlib import Path
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
prior=read('six_kelvin_pair_connectivity_audit.json')
for net,des in [('A1_VOUT','C509.1'),('A2_VOUT','C609.1')]:
 r=next(r for r in prior if r['net']==net)
 assert any(des in pads and ('U501.9' if net=='A1_VOUT' else 'U601.9') in pads for pads in r['pad_groups'].values())
rows=[r for r in read('short_local_connections_response.json')['result']['created'] if r['net'] in ['A1_VOUT','A2_VOUT']];assert len(rows)==6 and all(r['type']=='line' for r in rows)
actual={r['id']:r for r in read('copper_local_bypass_fresh.json')['result']['lines']}
rows=[r for r in rows if r['id'] in actual];assert len(rows)==4
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const rows="+json.dumps(rows)+";for(const r of rows){const l=await eda.pcb_PrimitiveLine.get(r.id);if(!l||l.getState_Net()!==r.net)throw Error('Line changed');}if(!await eda.pcb_PrimitiveLine.delete(rows.map(r=>r.id)))throw Error('delete');for(const p of await eda.pcb_PrimitivePour.getAll())if(!await p.rebuildCopperRegion())throw Error('pour');await eda.pcb_Document.save();return {removed:rows};"
(p/'remove_redundant_a_bypass_loops.js').write_text(code,encoding='utf-8');print('Remove6 redundant A VOUT tracks; C509/C609 already connected before this turn')
