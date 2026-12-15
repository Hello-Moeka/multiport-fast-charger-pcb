import json
from pathlib import Path
p=Path('design');r=json.loads((p/'a_output_identity_netlist.json').read_text(encoding='utf-8'))['result']
s="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const before=await eda.pcb_Net.getNetlist();const ok=await eda.pcb_Net.setNetlist('EasyEDA',"+json.dumps(r['netlist'],ensure_ascii=False)+");await eda.pcb_Document.save();return {ok,before,after:await eda.pcb_Net.getNetlist()};"
(p/'sync_a_output_pcb_netlist.js').write_text(s,encoding='utf-8')
