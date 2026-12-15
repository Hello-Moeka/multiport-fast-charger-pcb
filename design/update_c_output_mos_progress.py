import json,base64
from pathlib import Path
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
export=read('c_output_mos_checkpoint_export.json')['result'];raw=base64.b64decode(export['base64']);assert len(raw)==export['size'];(p/'six_port_98x96_c_output_mos.epro2').write_bytes(raw)
state=read('copper_c_output_ground_repaired.json')['result'];drc=read('drc_c_output_ground_repaired.json')['result'];errors=drc['errors'];assert [g['name'] for g in errors]==['Connection Error']
remaining=sum(len(n['list']) for g in errors for n in g['list']);ground=[e['obj1']['suffix'] for g in errors for n in g['list'] if n['name']=='GND' for e in n['list']]
assert (len(state['lines']),len(state['vias']),len(state['fills']),remaining,len(ground))==(181,372,66,434,8)
plan=read('sampling_cap_placement_proposal.json');positions={c['des']:c for c in read('pads_after_sampling_cap_placement.json')['result']}
for r in plan:
 c=positions[r['des']];assert c['layer']==2 and c['rotation']==270 and abs(c['x']*.0254-r['x_mm'])<.001 and abs(c['y']*.0254-r['y_mm'])<.001
f=p/'design_targets.json';d=read(f.name);r=d['routing_progress'];r.update({'native_DRC_remaining_connection_entries':remaining,'latest_components':'pcb_c_output_mos_current.json','latest_pad_positions':'pads_after_sampling_cap_placement.json','latest_copper':'copper_c_output_ground_repaired.json','latest_DRC':'drc_c_output_ground_repaired.json','latest_checkpoint':'six_port_98x96_c_output_mos.epro2','current_ground_connection_errors':ground,'c_output_mos_stage':{'shunt_negative_to_output_MOS_drain':'four_C_ports_applied','new_power_vias':36,'new_fills':8,'cap_placements':plan,'remaining':'8 ground reconnections; C sampling capacitor positive leads; two A CSNA power routes; Kelvin sensing; VBUS, input and remaining controls'}});f.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
f=p/'当前进度_98x96旋转接口.md';s=f.read_text(encoding='utf-8')
s=s.replace('当前**173段铜线、328个过孔、58块局部填充铜、4个地铺铜区**。最新原生DRC只报**430个其他网络未连接条目**，没有GND未连接、间距、孔尺寸或关联错误。','当前**181段铜线、372个过孔、66块局部填充铜、4个地铺铜区**。最新原生DRC仅报**434个连接条目（包含8个GND）**，没有间距、孔尺寸或关联错误。新增输出承载铜改变了局部地回流，旧阶段的GND清零结论不适用于当前状态。')
s=s.replace('`copper_output_ground_completed.json`、`drc_output_ground_completed.json`：173段/328过孔/58块填充铜的最新实际状态与DRC；六路SW和GND均未报未连接。','`copper_c_output_ground_repaired.json`、`drc_c_output_ground_repaired.json`：181段/372过孔/66块填充铜的最新实际状态与DRC；仍有8个局部GND连接待修复。')
s+='''

2026-10-05 四路C输出MOS承载铜阶段（优先于上方历史快照）：
- C113/C213/C313/C413移至背面(22.5,31.2)/(54.8,31.2)/(22.5,65.45)/(54.8,65.45)mm，旋转270°；保持0805及原网络，体/铜间距与原生DRC核对通过。A口跨端电容未移动，候选碰撞未采用。
- 四路C采样电阻负端CSN到输出MOS漏极建立正反面宽铜及36个0.6/0.3mm换层过孔；新增8块局部铜。输出MOS源极到插口VBUS尚未布线。底焊盘过孔仍须检查吸锡与载流。
- 新铜使部分小信号地回流形成孤岛，已补8处地短线/过孔；当前181段/372过孔/66块填充铜/4铺铜。原生DRC只有434个连接条目，其中8个GND：四只C118系列电容和四个地过孔；无间距、孔尺寸或网表关联错误。仍需继续修复，不能沿用上一阶段GND清零结论。
- 当前元件`pcb_c_output_mos_current.json`，焊盘`pads_after_sampling_cap_placement.json`，铜`copper_c_output_ground_repaired.json`，DRC`drc_c_output_ground_repaired.json`。
- 完整检查点`six_port_98x96_c_output_mos.epro2`，含当前暂未完成回流和走线的工作状态，不是制造文件。
- 下步先修复上述8个GND、接通C口跨端滤波电容正端；两路A口CSNA通道需要调整现有VOUT铜边界后建立。失败的候选脚本/提案未执行；不能直接重跑已应用的C1-C4承载铜脚本。
'''
f.write_text(s,encoding='utf-8');print('checkpoint',len(raw),'bytes; current DRC',remaining,'connections,',len(ground),'GND')
