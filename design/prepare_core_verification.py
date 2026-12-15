import json
from pathlib import Path
p=Path(__file__).resolve().parent
r=json.loads((p/'electrical_core_schematic_verified.json').read_text(encoding='utf-8'))['result']
(p/'six_port_electrical_core.net.json').write_text(r['netlist'],encoding='utf-8')
s=(p/'verify_compact_edge_layout.py').read_text(encoding='utf-8')
for a,b in [('pcb_compact_edge_verified_read.json','pcb_electrical_core_verified_read.json'),('pcb_compact_intermediate2.json','pcb_before_core_apply.json'),('compact_edge_ports_plan.json','electrical_core_placement_plan.json'),('ntc_geometry_audit.json','electrical_geometry_audit.json'),('six_port_onboard_ntc.net.json','six_port_electrical_core.net.json'),('!= 233','!= 231'),('compact_edge_layout_verified.json','electrical_core_layout_verified.json'),('initial_placement_unrouted','electrical_core_placement_unrouted')]:s=s.replace(a,b)
(p/'verify_electrical_core_layout.py').write_text(s,encoding='utf-8')
s=(p/'audit_electrical_placement.py').read_text(encoding='utf-8').replace('native_pad_positions_before_electrical_audit.json','native_pad_positions_after_core.json').replace('electrical_placement_audit_initial.json','electrical_placement_audit_after_core.json')
(p/'audit_electrical_placement_after_core.py').write_text(s,encoding='utf-8')
actual={c['des']:c for c in json.loads((p/'native_pad_positions_after_core.json').read_text(encoding='utf-8'))['result']}
pred=json.loads((p/'predicted_electrical_core_pad_positions.json').read_text(encoding='utf-8'))['result']
diff=[]
for c in pred:
 pp=actual[c['des']]['pads']
 for q in c['pads']:
  candidates=[a for a in pp if str(a['number'])==str(q['number']) and a['net']==q['net']]
  if not candidates:diff.append((c['des'],q['number'],'Missing pad'))
  elif min(max(abs(a['x']-q['x']),abs(a['y']-q['y'])) for a in candidates)*.0254>.002:diff.append((c['des'],q['number'],'XY differs'))
(p/'electrical_pad_prediction_verified.json').write_text(json.dumps({'components':len(actual),'failures':diff},ensure_ascii=False,indent=2),encoding='utf-8')
print('Native pad XY prediction failures:',len(diff))
