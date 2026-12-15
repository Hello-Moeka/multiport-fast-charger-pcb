import json,base64
from pathlib import Path
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));e=read('four_c_vout_export.json')['result'];(p/e['name']).write_bytes(base64.b64decode(e['base64']));v=read('four_c_vout_transition_verified.json');t=read('design_targets.json');t['latest_routing_checkpoint']={'stage':'four_C_inductor_to_back_shunt_power_transition_connected','native_components':'pcb_four_c_vout_transition.json','native_pads':'pads_four_c_vout_transition.json','native_copper':'copper_four_c_vout_transition.json','native_drc':'drc_four_c_vout_transition.json','verification':'four_c_vout_transition_verified.json','quiet_pickups':'four_c_vout_native_kelvin_audit.json','checkpoint':e['name'],'line_count':v['counts']['lines'],'via_count':v['counts']['vias'],'fill_count':v['counts']['fills'],'connection_error_entries':v['connection_error_entries'],'overall_complete':False};(p/'design_targets.json').write_text(json.dumps(t,ensure_ascii=False,indent=2),encoding='utf-8')
note='''

## 四路 C 电感至背面采样电阻的主电流转换（最新）

- C1–C3 每路补 8 个 0.6/0.3 mm 过孔和顶底铜连接；C4 使用右侧 4 个同规格过孔及 1.15 mm 短铜颈，避开双内层输入母线。
- C4 背面固定地铜局部收边；离线验证原有 8 处接入接点连通保留，未修改输入母线。
- 原生回读：421 线、620 过孔、171 固定铜、4 地铺铜；46 项所列网络连接检查通过，六路 SW 铜区域连通和 12 条安静 Kelvin 取样无提前合流检查通过。
- 原生 DRC 仍有 268 个未连接条目，仅 Connection Error 类别。这些条目含 GND；不代表全板地已完成，也不能作为完成百分比。
- 存档：six_port_96x96_four_c_vout_transition.epro2；依据：four_c_vout_transition_verified.json / four_c_vout_native_kelvin_audit.json。
- 下一步：两路 A 主电流 VOUT/CSNA；输出剩余旁路/未使用通道输入；协议、NTC、风扇、全板地；进一步缩板、电热机械审查、制造文件和采购收尾。未使用原生自动布线，板框仍 96×96 mm。
'''
with (p/'当前进度_96x96缩板.md').open('a',encoding='utf-8') as f:f.write(note)
print('Saved',e['name'],e['size'],'bytes; progress updated')
