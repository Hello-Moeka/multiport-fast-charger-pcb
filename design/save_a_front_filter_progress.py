import json
from pathlib import Path
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));v=read('a_front_filter_verified.json');e=read('a_front_filter_export.json')['result'];parts=read('pcb_a_front_filter.json')['result']['components'];faces={str(l):sum(q['layer']==l for q in parts) for l in [1,2]};assert faces=={'1':108,'2':127};t=read('design_targets.json');t['latest_routing_checkpoint']={'stage':'A_filters_near_IC_and_quiet_branches_connected','native_components':'pcb_a_front_filter.json','native_pads':'pads_a_front_filter.json','native_copper':'copper_a_front_filter.json','native_drc':'drc_a_front_filter.json','verification':'a_front_filter_verified.json','main_current_verification':'a_front_filter_six_main_current_verified.json','quiet_pickups':'a_front_filter_native_quiet_star_audit.json','filter_branch_ids':'a_front_filter_apply.json','checkpoint':e['name'],'line_count':v['counts']['lines'],'via_count':v['counts']['vias'],'fill_count':v['counts']['fills'],'component_faces':faces,'connection_error_entries':v['connection_error_entries'],'overall_complete':False};(p/'design_targets.json').write_text(json.dumps(t,ensure_ascii=False,indent=2),encoding='utf-8')
note='''

## 两路 A 采样滤波电容移近芯片并接通（当前权威状态）

- C513/C613 保持 10uF/10V、0805，移至正面 (79.60076,42.40850)/(79.60076,83.10692) mm，旋转270度；距 CSPA 输入脚投影约2.41mm。普通阻容仍以背面为主，六控制器和功率器件面别不变。
- 两端均在正面以0.18mm短固定铜接原有安静取样支路中心线，CSNA支路约1.91/1.92mm、CSPA支路约0.99mm。没有新增过孔，不进入140W/大电流主铜。
- Native 回读证实两电容面别、焊盘坐标符合计划，U501/601.8/.9、C513/613.2/.1 与各自采样电阻对应端连通。原十二条 Kelvin 安静取样加本轮滤波分支未提前并入主电流铜，六路主电流路径和六路 SW 各层区域保持连通。
- 当前235件：108正面、127背面；427线、622过孔、175固定铜、4地铺铜，96×96mm六层板。原生DRC仅257个未连接条目，无其他类别；未全板布通，不代表EMI/热/制造签核。
- 权威元件/焊盘/铜/DRC分别 pcb_a_front_filter.json、pads_a_front_filter.json、copper_a_front_filter.json、drc_a_front_filter.json；依据 a_front_filter_verified.json（52项所列网络连接）、a_front_filter_six_main_current_verified.json、a_front_filter_native_quiet_star_audit.json；截图 a_front_filter_capture.png；检查点 six_port_96x96_a_front_filter.epro2（1800155字节）。
- apply_a_front_filter.js 已执行，不得重跑。新增四片滤波铜的用途与IDs见 a_front_filter_apply.json；它们是安静滤波支路，后续取样审查应作为安静支路检查，不能归类成主电流铜，否则会把正确的分支连接误判为提前合流。
- 四路 C 的近芯片滤波尚未修改。背面位置、顶面位置以及旧取样过孔直连/新过孔连接的联合扫描均未得到完整合格路线；主要限制含跨层输入母线、驱动和保留通道滤波器件，不能仅凭电容位置无碰撞视为可用。下一步联合重排 C105/C205 等输入去耦及 C109/C209/C114 等周边低功耗器件，腾出 CSP/CSN 附近滤波空间，保护既有输入供电/驱动/主母线与采样星点。
- 全部协议、NTC、辅助电源、剩余控制/保留通道、GND、进一步缩板、丝印及制造采购收尾仍未完成；没有使用原生自动布线。
'''
with (p/'当前进度_96x96缩板.md').open('a',encoding='utf-8') as f:f.write(note)
src=(p/'audit_remaining_vout_nodes.py').read_text(encoding='utf-8').replace('four_c_vout_transition','a_front_filter').replace('remaining_vout_nodes.json','remaining_vout_nodes_a_front_filter.json');exec(compile(src,'remaining_native_a_front_filter','exec'));print('Progress and latest checkpoint index saved')
