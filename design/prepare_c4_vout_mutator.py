import json
from pathlib import Path
p=Path('design');plan=json.loads((p/'c4_vout_transition_qualified.json').read_text(encoding='utf-8'))
src=(p/'apply_c123_vout_transition.js').read_text(encoding='utf-8');header=src[:src.index('const plan=')].replace('!==592','!==616').replace('!==162','!==168')
body=src[src.index('const polygon='):]
body=body.replace('await eda.pcb_Document.save();\nfor(const r of plan)',"""const g=await eda.pcb_PrimitiveFill.get(plan.trim_ground_id);if(!g||g.getState_Net()!=='GND'||g.getState_Layer()!==2)throw Error('Ground trim guard');await eda.pcb_Document.save();if(!await eda.pcb_PrimitiveFill.modify(plan.trim_ground_id,{complexPolygon:polygon(plan.ground_polygons_mm[0])}))throw Error('Ground trim');for(const q of plan.ground_polygons_mm.slice(1))if(!await eda.pcb_PrimitiveFill.create(2,polygon(q),'GND',0,0,false))throw Error('Ground piece');
for(const r of [plan])""")
body=body.replace('plan.map(r=>r.net)','[plan.net]').replace('added_vias:24,added_fills:6','added_vias:4,added_fills:3,preserved_ground_contacts:plan.preserved_back_ground_contact_count')
(p/'apply_c4_vout_transition.js').write_text(header+'const plan='+json.dumps(plan)+';\n'+body,encoding='utf-8')
