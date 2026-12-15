import json
from pathlib import Path
p=Path('design');s=json.loads((p/'six_port_a_output_fixed.net.json').read_text(encoding='utf-8'));parts=json.loads((p/'pcb_after_c34_cap_escape.json').read_text(encoding='utf-8'))['result']['components']
for des in ['C105','C112','C505','C512']:
 c=next(c for c in s['components'].values() if c['props']['Designator']==des);q=c['props'];pcb=next(c for c in parts if c['des']==des)
 print(des,{k:q.get(k) for k in ['Name','Manufacturer Part','Supplier Part','Supplier Footprint','Footprint']},'PCB',pcb['footprint'],'rotation',pcb['rotation'],'xy',[pcb['x']*.0254,pcb['y']*.0254])
