import json,base64
from pathlib import Path
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
export=read('six_output_mos_checkpoint_export.json')['result'];raw=base64.b64decode(export['base64']);assert len(raw)==export['size'];(p/'six_port_98x96_six_output_mos.epro2').write_bytes(raw)
s=read('copper_six_output_mos_current.json')['result'];drc=read('drc_six_output_mos_current.json')['result'];assert [g['name'] for g in drc['errors']]==['Connection Error'];remaining=sum(len(n['list']) for g in drc['errors'] for n in g['list']);ground=[e['obj1']['suffix'] for g in drc['errors'] for n in g['list'] if n['name']=='GND' for e in n['list']];assert (len(s['lines']),len(s['vias']),len(s['fills']),remaining,len(ground))==(217,390,68,420,6)
f=p/'design_targets.json';d=read(f.name);r=d['routing_progress'];r.update({'latest_copper':'copper_six_output_mos_current.json','latest_DRC':'drc_six_output_mos_current.json','latest_checkpoint':'six_port_98x96_six_output_mos.epro2','native_DRC_remaining_connection_entries':remaining,'current_ground_connection_errors':ground,'six_output_MOS_stage':{'tracks':217,'vias':390,'fills':68,'ground_pours':4,'shunt_negative_to_output_MOS_drain':'six_ports_applied; Kelvin/controller sense and VBUS still incomplete','C_sampling_cap_positive_leads':'four_connected','A_ground_next_action':'Separate ground exits for C517/C521 and C617/C621; single joined corridor interrupts power copper and was rejected; verify remaining C504/C604 ground clusters after opening exits'}});f.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
f=p/'当前进度_98x96旋转接口.md';t=f.read_text(encoding='utf-8');t=t.replace('当前**181段铜线、372个过孔、66块局部填充铜、4个地铺铜区**。最新原生DRC仅报**434个连接条目（包含8个GND）**','当前**217段铜线、390个过孔、68块局部填充铜、4个地铺铜区**。最新原生DRC仅报**420个连接条目（包含6个GND）**');t=t.replace('`copper_c_output_ground_repaired.json`、`drc_c_output_ground_repaired.json`：181段/372过孔/66块填充铜的最新实际状态与DRC；仍有8个局部GND连接待修复。','`copper_six_output_mos_current.json`、`drc_six_output_mos_current.json`：217段/390过孔/68块填充铜的最新实际状态与DRC；仍有6个A口局部GND连接待修复。')
t+='''

2026-10-05 六路输出MOS与C滤波接线续作（当前权威状态）：
- 四路C的CSN和VOUT背面铜重塑，为C118系列到C119系列的地回流开通道，原生检查消除8个地连接条目。新增4段内层地桥接、12段背面地线；两条功率网络的采样电阻、原输出滤波焊盘及换层过孔仍保持几何连通。
- 四路C113跨端滤波正端已用0.18mm短段走线连接采样电阻正端，路径约7.46mm；仅供滤波信号，不承载输出电流。无原生自动布线调用。
- 两路A的VOUT背面铜调整，为R501/R601负端CSNA到Q504/Q604漏极开出正反面承载铜及18个0.6/0.3mm换层过孔，包含C522/C622正端。输出MOS源极到USB VBUS、控制器Kelvin采样和GATEA仍待接通。
- 当前217段铜线、390个过孔、68块填充铜、4铺铜；原生DRC仅420个连接条目，其中6个GND（C517、C521、C617、C621、C504、C604的地端）。无原生间距、孔尺寸或网表关联错误。
- A口联接两个检测电容地端的统一回流槽会切断功率铜，离线检查拒绝，未执行`apply_a_detect_ground_corridors.js`（该文件未成功生成）。下一步尝试各自独立出口，随后检查去耦地群是否接回整板地。
- 权威铜对象`copper_six_output_mos_current.json`，DRC`drc_six_output_mos_current.json`；元件和焊盘仍用`pcb_c_output_mos_current.json`及`pads_after_sampling_cap_placement.json`。
- 全工程检查点`six_port_98x96_six_output_mos.epro2`已导出；未完成布线和回流修复，禁止用作制造交付。外形仍98×96mm，继续手工布线、最终压缩/丝印/额定热机械及立创采购验证。
''';f.write_text(t,encoding='utf-8');print('Saved',len(raw),'bytes;',remaining,'remaining connections; GND',len(ground))
