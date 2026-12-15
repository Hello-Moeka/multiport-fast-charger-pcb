import json
from pathlib import Path
p=Path('design');r=json.loads((p/'kelvin_layer_connectivity_audit.json').read_text(encoding='utf-8'));items=[{'net':x['net'],'id':i} for x in r for i in x['fills_without_any_pad_in_all_layer_group']];assert len(items)==4 and all(x['controller_to_pickup_connected'] for x in r)
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const rows="+json.dumps(items)+";const deleted=[];for(const r of rows){const f=await eda.pcb_PrimitiveFill.get(r.id);if(!f||f.getState_Net()!==r.net)throw Error('fill changed');await eda.pcb_PrimitiveFill.delete(r.id);deleted.push(r.id);}for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {deleted};"
(p/'remove_kelvin_floating_fills.js').write_text(code,encoding='utf-8')
