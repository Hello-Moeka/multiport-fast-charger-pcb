import json
from pathlib import Path
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
plan=read('c34_input_cap_escape_proposal.json');targets={r['des']:r for r in plan['parts']}
components=read('pcb_after_width_compaction.json')
for c in components['result']['components']:
 if c['des'] in targets:c['y']=targets[c['des']]['new_y']
pads=read('pads_after_width_compaction.json')
for c in pads['result']:
 if c['des'] not in targets:continue
 delta=targets[c['des']]['new_y']-c['y'];c['y']+=delta
 for q in c['pads']:q['y']+=delta
copper=read('copper_after_c34_gate_reroute.json');fills={r['id']:r for r in copper['result']['fills']}
for r in plan['fills']:
 q=r['polygon_mm'];fills[r['id']]['polygon']=[q[0][0]/.0254,q[0][1]/.0254,'L']+[v/.0254 for xy in q[1:] for v in xy]
for name,data in [('pcb_c34_cap_escape_simulation.json',components),('pads_c34_cap_escape_simulation.json',pads),('copper_c34_cap_escape_simulation.json',copper)]:
 (p/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
s=(p/'plan_c34_kelvin_narrow.py').read_text(encoding='utf-8').replace('pcb_after_width_compaction.json','pcb_c34_cap_escape_simulation.json').replace('pads_after_width_compaction.json','pads_c34_cap_escape_simulation.json').replace('copper_after_c34_gate_reroute.json','copper_c34_cap_escape_simulation.json')
(p/'plan_c34_kelvin_simulated_escape.py').write_text(s,encoding='utf-8')
print('Offline simulated cap+fill edits, not applied')
