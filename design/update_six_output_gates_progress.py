import json,base64,math
from pathlib import Path
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
r=read('six_output_gates_checkpoint_export.json')['result'];raw=base64.b64decode(r['base64']);assert len(raw)==r['size'];(p/'six_port_98x96_six_output_gates.epro2').write_bytes(raw)
s=read('copper_six_output_gates_connected.json')['result'];drc=read('drc_six_output_gates_connected.json')['result'];assert [g['name'] for g in drc['errors']]==['Connection Error'];remaining=sum(len(n['list']) for g in drc['errors'] for n in g['list']);assert remaining==406
active=[f'{port}_{kind}' for port in ('C1','C2','C3','C4','A1','A2') for kind in ('HG','GATE')]+['GND'];assert not any(n['name'] in active for g in drc['errors'] for n in g['list'])
assert (len(s['lines']),len(s['vias']),len(s['fills']))==(299,406,71)
old=read('pcb_c_output_mos_current.json')['result']['components'];new=read('pcb_six_output_gates_current.json')['result']['components'];old={c['des']:c for c in old};new={c['des']:c for c in new};assert set(old)==set(new) and len(new)==235
for des,c in new.items():
 a=old[des];assert a['uniqueId']==c['uniqueId'] and a['footprint']==c['footprint'] and a['layer']==c['layer']
 assert sorted((x['padNumber'],x.get('net')) for x in a['pads'])==sorted((x['padNumber'],x.get('net')) for x in c['pads'])
for r in read('c_high_side_escape_shift_proposal.json'):
 c=new[r['des']];assert abs(c['x']*.0254-r['x_mm'])<.001 and abs(c['y']*.0254-r['y_mm'])<.001
lengths={net:sum(math.hypot(l['x2']-l['x1'],l['y2']-l['y1'])*.0254 for l in s['lines'] if l['net']==net) for net in active if net!='GND'}
(p/'six_output_gates_verified.json').write_text(json.dumps({'components':235,'unchanged_identity_footprint_layer_pad_nets':True,'shifted_parts':list(r['des'] for r in read('c_high_side_escape_shift_proposal.json')),'native_DRC_remaining_connections':406,'active_gate_HG_ground_errors':0,'line_lengths_mm':lengths,'limits':['Unconnected Kelvin sensing, output VBUS, input distribution and other controls remain.','Connectivity and clearance checks do not certify switching waveform, current/thermal or manufacture.']},ensure_ascii=False,indent=2),encoding='utf-8')
f=p/'design_targets.json';d=read(f.name);d['routing_progress'].update({'native_DRC_remaining_connection_entries':remaining,'latest_components':'pcb_six_output_gates_current.json','latest_pad_positions':'pads_c_high_side_escape_shift.json','latest_copper':'copper_six_output_gates_connected.json','latest_DRC':'drc_six_output_gates_connected.json','latest_checkpoint':'six_port_98x96_six_output_gates.epro2','current_ground_connection_errors':[],'six_output_gates_stage':{'tracks':299,'vias':406,'fills':71,'ground_pours':4,'active_gate_HG_ground_errors':0,'verification':'six_output_gates_verified.json','next':'six Kelvin sense pairs; MOS-source-to-USB VBUS; main input and other controls; final compaction/checks/procurement'}});f.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
f=p/'当前进度_98x96旋转接口.md';t=f.read_text(encoding='utf-8');t=t.replace('当前**237段铜线、398个过孔、68块局部填充铜、4个地铺铜区**。最新原生DRC仅报**410个连接条目（不包含GND）**','当前**299段铜线、406个过孔、71块局部填充铜、4个地铺铜区**。最新原生DRC仅报**406个连接条目（不包含GND或六路实际GATE/HG）**');t=t.replace('`copper_a_output_gate_connected.json`、`drc_a_output_gate_connected.json`：237段/398过孔/68块填充铜的最新实际状态与DRC；GND及两路A_GATE均无未连接条目。','`copper_six_output_gates_connected.json`、`drc_six_output_gates_connected.json`：299段/406过孔/71块填充铜的最新实际状态与DRC；GND及六路实际GATE/HG均无未连接条目。')
t+='''

2026-10-05 六路输出栅极完成（当前权威资料）：
- 四路C栅极逃线被早先HG顶层及内层路径围住。Q101/Q201/Q301/Q401左移0.6mm，RT101/RT201/RT301/RT401左移0.35mm；同步修正输入铜、保留原功率接触。235件位号、关联ID、封装、面别和逐针网络与调整前一致。
- C口HG顶层逃线和L4(17)路径重排，维持原0.18mm线宽及原0.5/0.3mm过孔，不放宽DRC过孔规则。修改相关SW铜边界后检查原功率焊盘/过孔仍连通；原生DRC无新增HG、SW或地连接错误。
- 四路C输出GATE已逐段接通，新增8个0.5/0.3mm过孔；穿过局部SW区域的铜边界同步避让，原功率/地目标保持连通。六路实际使用的GATE和HG均未报未连接；未使用支路的UNUSED_GATE仍待整体收尾。
- 当前299段铜线/406过孔/71填充铜/4铺铜，原生DRC仅406个其他网络连接条目，无间距、孔尺寸、网表关联或GND错误。此检查不证明开关波形、热/载流或最终制造合格。
- 最新元件`pcb_six_output_gates_current.json`，焊盘`pads_c_high_side_escape_shift.json`，铜`copper_six_output_gates_connected.json`，DRC`drc_six_output_gates_connected.json`，逐件/网络复核`six_output_gates_verified.json`，截图`six_output_gates_native_board.png`。
- 完整检查点`six_port_98x96_six_output_gates.epro2`。外形仍98×96mm，尚需Kelvin采样、输出VBUS、输入/保险分配、控制/协议/风扇、缩板/丝印及采购制造检查。
''';f.write_text(t,encoding='utf-8');print('verified235; checkpoint',len(raw),'bytes; remaining',remaining,'; active gates/HG/GND clear')
