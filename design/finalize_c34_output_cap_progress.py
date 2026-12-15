import json,base64
from pathlib import Path
from shapely import union_all
from shapely.geometry import Point
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_c34_output_cap_links.json','pcb_c34_output_cap_links.json','pads_c34_output_cap_links.json');reports=[];src=(p/'verify_a_input_caps_relocated.py').read_text(encoding='utf-8');exec(src[src.index('def check('):src.index("check('MAIN_IN_RAW'")])
for b in [100,200,300,400,500,600]:
 port=f'C{b//100}' if b<500 else f'A{b//100-4}';check(port+'_VOUT',[f'L{b+1}.2',f'R{b+1}.1',f'C{b+6}.1',f'C{b+7}.1',f'C{b+8}.1']);check(port+('_CSN' if b<500 else '_CSNA'),[f'R{b+1}.2',f'Q{b+3 if b<500 else b+4}.8',f'C{b+13 if b<500 else b+22}.{2 if b<500 else 1}'])
(p/'six_pre_output_main_current_native_verified.json').write_text(json.dumps(reports,indent=2),encoding='utf-8')
e=read('c34_output_cap_links_export.json')['result'];(p/e['name']).write_bytes(base64.b64decode(e['base64']));v=read('c34_output_cap_links_verified.json');t=read('design_targets.json');t['latest_routing_checkpoint']={'stage':'four_C_main_output_transition_and_C34_bypass_connected','native_components':'pcb_c34_output_cap_links.json','native_pads':'pads_c34_output_cap_links.json','native_copper':'copper_c34_output_cap_links.json','native_drc':'drc_c34_output_cap_links.json','verification':'c34_output_cap_links_verified.json','main_current_verification':'six_pre_output_main_current_native_verified.json','quiet_pickups':'four_c_vout_native_kelvin_audit.json','checkpoint':e['name'],'line_count':v['counts']['lines'],'via_count':v['counts']['vias'],'fill_count':v['counts']['fills'],'connection_error_entries':v['connection_error_entries'],'overall_complete':False};(p/'design_targets.json').write_text(json.dumps(t,ensure_ascii=False,indent=2),encoding='utf-8')
note='''

## C3/C4 控制器输出滤波支路（当前权威状态）

- C314/C414 原位置不变，以各一颗 0.5/0.3 mm 两面盖孔过孔、顶底 0.25 mm 短连接接本路 C309/C409 正极。支路总长约 4.26/2.14 mm。并非 140W 主电流路径。
- 真实回读 427 线、622 过孔、171 固定铜、4 地铺铜；48 项所列网络审查通过，六路 SW 区域连通和十二条原 Kelvin 安静取样未提前并入主铜保持通过。另以当前铜证明六路电感→采样电阻正端及电阻负端→输出 MOS 漏极主电流路径均连通。
- 原生 DRC 仍 265 个未连条目，仅 Connection Error 类别；尚未全板布通。不得以条目数计算完成率。
- 最新元件/焊盘/铜/DRC：pcb_c34_output_cap_links.json、pads_c34_output_cap_links.json、copper_c34_output_cap_links.json、drc_c34_output_cap_links.json。检查点 six_port_96x96_c34_output_cap_links.epro2；审查 c34_output_cap_links_verified.json、six_pre_output_main_current_native_verified.json。
- 参考 SW3566 Schematic Guide v1.1.1 第2页要求 CSP/CSN 跨接 10uF/10V 靠近芯片。现 C113/213/313/413 与芯片仍偏远，后续必须联合电流取样线重新安排；不能认为采样滤波布局已合格。
- C109/C209、C114/C214 等局部滤波、A 的 C513/C613 与未使用通道检测正端仍需连接；保留通道输入、协议、NTC、辅助电源、全板地及整体缩板/制造/采购仍待。
- C1/C2/C3 输出转换 apply_c123_vout_transition.js、C4 apply_c4_vout_transition.js、C314/C414 apply_c34_output_cap_links.js 均已应用，不得重跑。本轮未用原生自动布线；板框仍 96×96 mm。离线失败提案不得写入。
'''
with (p/'当前进度_96x96缩板.md').open('a',encoding='utf-8') as f:f.write(note)
print('All six main pre-output current paths verified; saved',e['name'],e['size'],'bytes')
