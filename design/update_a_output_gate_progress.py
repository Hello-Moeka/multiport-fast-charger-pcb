import json,base64
from pathlib import Path
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
r=read('a_output_gate_checkpoint_export.json')['result'];raw=base64.b64decode(r['base64']);assert len(raw)==r['size'];(p/'six_port_98x96_a_output_gate.epro2').write_bytes(raw)
s=read('copper_a_output_gate_connected.json')['result'];drc=read('drc_a_output_gate_connected.json')['result'];assert [g['name'] for g in drc['errors']]==['Connection Error'];remaining=sum(len(n['list']) for g in drc['errors'] for n in g['list']);assert remaining==410
assert not any(n['name'] in ('GND','A1_GATE','A2_GATE') for g in drc['errors'] for n in g['list'])
assert (len(s['lines']),len(s['vias']),len(s['fills']))==(237,398,68)
f=p/'design_targets.json';d=read(f.name);d['routing_progress'].update({'native_DRC_remaining_connection_entries':remaining,'latest_copper':'copper_a_output_gate_connected.json','latest_DRC':'drc_a_output_gate_connected.json','latest_checkpoint':'six_port_98x96_a_output_gate.epro2','current_ground_connection_errors':[],'A_output_gate_stage':{'tracks':237,'vias':398,'fills':68,'ground_pours':4,'A_gate_connections':'native DRC clear for A1_GATE and A2_GATE','ground_connections':'native DRC clear','C_gate_connections':'unrouted; local three-layer proposals found no path','next':'Wider C output gate escape; Kelvin sensing; MOS source to USB VBUS; main input distribution and remaining controls'}});f.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
f=p/'当前进度_98x96旋转接口.md';t=f.read_text(encoding='utf-8');t=t.replace('当前**217段铜线、390个过孔、68块局部填充铜、4个地铺铜区**。最新原生DRC仅报**420个连接条目（包含6个GND）**','当前**237段铜线、398个过孔、68块局部填充铜、4个地铺铜区**。最新原生DRC仅报**410个连接条目（不包含GND）**');t=t.replace('`copper_six_output_mos_current.json`、`drc_six_output_mos_current.json`：217段/390过孔/68块填充铜的最新实际状态与DRC；仍有6个A口局部GND连接待修复。','`copper_a_output_gate_connected.json`、`drc_a_output_gate_connected.json`：237段/398过孔/68块填充铜的最新实际状态与DRC；GND及两路A_GATE均无未连接条目。')
t+='''

2026-10-05 A口独立地出口与栅极线续作（当前状态）：
- C517/C521和C617/C621分别建立独立接地出口，新增4个0.6/0.3mm地过孔、4段背面0.3mm短线；CSNA及VOUT背面铜切出相应槽，并检查原采样电阻、滤波焊盘和功率过孔保持同一连通铜区。原生DRC六处A地未连接全部消除。
- A1_GATE/A2_GATE由控制器至Q504/Q604栅极采用顶层—L4(17)—顶层显式走线，新增4个0.5/0.3mm过孔；长度约18.00/18.08mm，逐段离线间距及原生DRC通过。不是原生自动布线。
- 四路C_GATE局部三层候选未找到路径，未执行；需扩大检查范围或调整逃线布局。两路A方案已执行，禁止重跑其mutator。
- 桥接短暂换窗口后仅重新执行只读检查；已保存线路实际存在。当前237线/398过孔/68填充/4铺铜，原生DRC仅410个其他网络连接条目，GND/A1_GATE/A2_GATE未报未连接，无间距/孔尺寸/网表关联错误。
- 最新铜`copper_a_output_gate_connected.json`，DRC`drc_a_output_gate_connected.json`，完整工程`six_port_98x96_a_output_gate.epro2`。元件、焊盘和98×96mm板框未再移动。
- 继续完成四路C栅极、六路Kelvin采样、MOS源极到USB VBUS、输入/保险分配、协议/控制/风扇；然后缩板、丝印和电气/热/机械/采购制造收尾。当前仍不是可制造交付。
''';f.write_text(t,encoding='utf-8');print('checkpoint',len(raw),'bytes;',remaining,'remaining; GND and A_GATE clear')
