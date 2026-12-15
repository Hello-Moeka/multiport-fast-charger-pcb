import json,base64
from pathlib import Path
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
v=read('width_compaction_verified.json');r=read('width_compaction_checkpoint_export.json')['result'];raw=base64.b64decode(r['base64']);assert len(raw)==r['size'];(p/'six_port_96x96_width_compaction.epro2').write_bytes(raw)
f=p/'design_targets.json';d=read(f.name)
for k,o in d.items():
 if isinstance(o,dict) and 'actual_outline_mm' in o:o['actual_outline_mm']=[96,96]
d['routing_progress'].update({'lines':353,'vias':414,'local_fills':75,'native_DRC_remaining_connection_entries':v['native_DRC_groups'].get('Connection Error',0),'latest_components':'pcb_after_width_compaction.json','latest_pad_positions':'pads_after_width_compaction.json','latest_copper':'copper_after_width_compaction.json','latest_DRC':'drc_after_width_compaction.json','latest_checkpoint':'six_port_96x96_width_compaction.epro2','width_compaction_stage':{'outline_mm':[96,96],'verification':'width_compaction_verified.json','source_plan':'rigid_width_compaction_proposal.json','original_98x100_area_reduction_percent':round((1-96*96/(98*100))*100,2),'native_autorouter_used':False}})
d['limitations']=[x.replace('Native 98x96mm placement fits','Native 96x96mm placement fits') if isinstance(x,str) else x for x in d.get('limitations',[])]
f.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
note=f'''# 当前进度：96×96mm缩板试排

2026-10-05。六口快充主板 / 六口快充PCB。

- 六个USB插口已在板面内旋转90°，仍垂直插入、集中在同一边。此步骤已在当前原生PCB回读确认。
- 当前板框96×96mm，比初始98×100mm面积减少7.84%，比上一版98×96mm减少2.04%。这是试排尺寸，不是全局最小或生产冻结尺寸；长方形偏好仍保留，当前优先减面积。
- 第二列C功率单元左移1mm，A功率单元与风扇单元左移2mm；146件器件及566个铜对象同步平移，三处局部功率填充铜边缘避让NTC/TVS焊盘。局部回路相对位置保持，六个插口位置保持。
- 235件、106正面/129背面，关联ID、封装、面别、旋转及逐针网络不变。六个快充QFN、功率器件与NTC保持正面。器件间距、背面热焊盘/通孔窗口及原铜连接无退化的离线检查通过；原生回读校验通过。
- 当前353段铜线、414过孔、75填充铜、4铺铜。原生DRC仅{v['native_DRC_groups'].get('Connection Error',0)}个其他网络连接条目；无间距、孔尺寸或网表关联错误，GND、六路实际GATE/HG及C1/C2_CSN未报未连接。
- C1/C2/A1/A2的8条控制器至电阻取样线已接；C3/C4仍待接。输出VBUS、主输入/保险分配、控制/协议/风扇、丝印、机械/热/采购及最终制造检查尚未完成，不能下单制造。
- 继续禁止原生自动布线；只使用明确铜线/过孔/填充API。地覆铜的原生重建不属于自动布线。
- 权威元件`pcb_after_width_compaction.json`、焊盘`pads_after_width_compaction.json`、铜`copper_after_width_compaction.json`、DRC`drc_after_width_compaction.json`、验证`width_compaction_verified.json`；可恢复工程`six_port_96x96_width_compaction.epro2`。
- 所有旧98×96mm布线提案的坐标均视为历史资料，下一步必须从新鲜元件/焊盘/铜对象重新生成，不可重跑旧mutator。
'''
(p/'当前进度_96x96缩板.md').write_text(note,encoding='utf-8')
for name in ['当前进度_98x96旋转接口.md','当前进度与继续事项.md','当前进度_电气布局及布线.md']:
 f=p/name;t=f.read_text(encoding='utf-8');f.write_text('> 最新权威状态：见 [当前进度_96x96缩板.md](当前进度_96x96缩板.md)。下方保留历史记录。\n\n'+t,encoding='utf-8')
print('saved 96x96 checkpoint',len(raw),'bytes')
