import json
from pathlib import Path
p=Path('design');f=p/'当前进度_98x96旋转接口.md';s=f.read_text(encoding='utf-8')
s=s.replace('全板231件，**正面104、背面127**','全板235件，**正面106、背面129**').replace('最新原生DRC只报**437个其他网络未连接条目**','最新原生DRC只报**451个其他网络未连接条目**')
s=s.replace('`pcb_after_a_shorter_switch_loop.json`、`pads_after_a_shorter_switch_loop.json`：最新实际元件/焊盘坐标。','`pcb_a_output_corrected_verified.json`、`pads_a_output_corrected_verified.json`：最新实际元件/焊盘坐标（235件，A口外接输出MOS修正版）。')
s=s.replace('`copper_six_sw_power_verified.json`、`drc_six_sw_power_verified.json`：151段/244过孔/38块填充铜的最新实际状态与DRC','`copper_a_output_corrected_verified.json`、`drc_a_output_properties_verified.json`：151段/244过孔/38块填充铜的最新实际状态与DRC')
s=s.replace('`six_sw_power_native_board.png`：最新实际PCB截图','`a_output_corrected_native_board.png`：最新实际PCB截图')
s=s.replace('`six_port_98x96_six_sw_power.epro2`：包含当前布局、六路SW功率铜、过孔和地覆铜的完整检查点（1,274,526字节）。','`six_port_98x96_a_output_corrected.epro2`：包含A口外接输出MOS修正、当前布局和六路SW功率铜的完整检查点（1,306,917字节）。前一个six_sw_power（1,274,526字节）检查点仍包含A口旧接法，不能用于制造。')
s=s.replace('39组SKU、231件，按当前104/127面别重新生成','39组SKU、235件，按当前106/129面别重新生成')
s+='''

2026-10-04 A口输出路径纠错（优先于继续布线）：
- 重新放大核对原厂DS029 v1.7第11页，A通路有外接NMOS；旧草稿把CSNA/VBUSA误当作内部功率输出并将GATEA悬空，不能用于制造。
- 现已增加Q504/Q604（C86513/CSD18540Q5B，顶层），C522/C622（C77102/10uF 50V 1210，背面）。原有未引出的C检测支路保持，因此235件、106正面/129背面。
- U501/U601 pin8=CSNA，pin9=CSPA=VOUT，pin11=VBUSA=插座VBUS，pin23=GATEA；R501/R601和C513/C613的负端改为独立CSNA网络。Q504/Q604的漏极接CSNA，源极接VBUS，栅极接GATEA。不是功率档位变更。
- 原生逐针核对覆盖全235件的唯一关联ID、位号、封装和每个PCB焊盘网络，另对A口厂商路径独立断言，无失败；报告`a_output_reference_fix_verified.json`。原生DRC无网表差异、间距或孔尺寸错误，仅451个尚未完成的连接条目。新增输出组件尚未布线，未连接数因此增加，不可把旧437数继续作为当前状态。
- 正式针脚地图及BOM草稿已更新；历史verify_six_power的“GATEA应悬空”错误断言已撤换。全工程ERC/额定与热、制造验证仍未完成。
- 最新原理图网表` six_port_a_output_fixed.net.json `；PCB元件/焊盘文件换用a_output_corrected_verified版本。后续离线几何规划必须使用这组当前坐标与网络，不能回用原231件快照。
'''
f.write_text(s,encoding='utf-8')
f=p/'design_targets.json';d=json.loads(f.read_text(encoding='utf-8'));d['actual_components'].update({'count':235,'top':106,'bottom':129});d['routing_progress'].update({'native_DRC_remaining_connection_entries':451,'latest_components':'pcb_a_output_corrected_verified.json','latest_pad_positions':'pads_a_output_corrected_verified.json','latest_copper':'copper_a_output_corrected_verified.json','latest_DRC':'drc_a_output_properties_verified.json'});d['a_output_reference_correction']={'source':'SW3516H DS029 v1.7 page11','external_output_MOS':['Q504','Q604'],'pre_MOS_bypass':['C522','C622'],'path':'VOUT -> 5mohm -> CSNA -> drain/source external NMOS -> VBUSA','gate_control':'pin23 GATEA; pin8 CSNA and pin11 VBUSA are sense pins','verification':'a_output_reference_fix_verified.json','routing':'not_yet_completed'};f.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
