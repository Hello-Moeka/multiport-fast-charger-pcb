import json,base64
from pathlib import Path
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
r=read('local_bypass_checkpoint_export.json')['result'];raw=base64.b64decode(r['base64']);assert len(raw)==r['size'];(p/'six_port_96x96_local_bypass.epro2').write_bytes(raw)
s=read('copper_local_bypass_completed.json')['result'];drc=read('drc_local_bypass_completed.json')['result'];assert [g['name'] for g in drc['errors']]==['Connection Error'];remaining=sum(len(n['list']) for g in drc['errors'] for n in g['list']);assert remaining==380
audit=read('local_bypass_kelvin_connectivity_audit.json');assert len(audit)==12 and all(q['controller_to_pickup_connected'] and not q['fills_without_any_pad_in_all_layer_group'] for q in audit)
for net,pads in [('C1_VOUT',['U101.27','U101.28']),('C2_VOUT',['U201.27','U201.28']),('C3_VOUT',['U301.28','C309.1']),('C4_VOUT',['U401.28','C409.1'])]:
 row=next(q for q in audit if q['net']==net);assert any(all(d in group for d in pads) for group in row['pad_groups'].values())
assert len(read('local_bypass_kelvin_pickup_audit.json'))==12
active=['GND']+[f'{x}_{n}' for x in ['C1','C2','C3','C4','A1','A2'] for n in ['HG','GATE']]+[f'C{x}_CSN' for x in [1,2,3,4]];assert not any(n['name'] in active for g in drc['errors'] for n in g['list'])
counts={k:len(s[k]) for k in s};assert counts=={'lines':399,'vias':420,'fills':75},counts
f=p/'design_targets.json';d=read(f.name);d['routing_progress'].update({'lines':399,'vias':420,'local_fills':75,'native_DRC_remaining_connection_entries':380,'latest_copper':'copper_local_bypass_completed.json','latest_DRC':'drc_local_bypass_completed.json','latest_checkpoint':'six_port_96x96_local_bypass.epro2','local_bypass_stage':{'connected':['U101.27-U101.28','U201.27-U201.28','U301.28-C309.1','U401.28-C409.1'],'A_bypass':'C509/C609 already connected before this stage; redundant new tracks removed','VIN_control_escape':'no valid proposal yet; source escape constrained by gate/driver vias','C1_C2_bypass':'12mm candidates rejected; rigid nearby position survey found no valid direct connection','verification':'local_bypass_kelvin_connectivity_audit.json'}});f.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
note='''

2026-10-05 局部输出去耦续作（最新权威状态）：
- C1/C2同网引脚27–28短接，C3/C4的C309/C409输出100nF去耦连接至控制器VOUT同网引脚，分层审计确认新连接。新增实际12段铜线，没有新增过孔、器件移位或封装变化。
- A口C509/C609原本已通过功率铜连通，新增候选支路经审计认定冗余，已移除实际残留4段；原生API返回的微小端点线有两段被自动合并，不能按API创建数量统计实际铜对象。
- 四路C跨采样电容C113/C213/C313/C413实际为10µF/10V C17024；早先摘要写为100nF不准确。两路A C513/C613为100nF。
- 当前399段铜线、420过孔、75局部填充铜、4地铺铜，原生DRC仅380个其他网络连接条目，无间距、孔尺寸、网表关联或GND错误。六路既有采样连接/汇合点审计保持通过。
- C1/C2输出去耦候选绕行约12mm而未采用；附近直接移位试排没有通过全部间距约束。六路控制器VIN逃线尚无合格局部方案，须改变源端栅极/驱动过孔出口或调整布局。A跨端滤波仍待近端连接，不采用9–13mm长候选。
- 最新铜`copper_local_bypass_completed.json`、DRC`drc_local_bypass_completed.json`、分层审计`local_bypass_kelvin_connectivity_audit.json`、取样汇合点审计`local_bypass_kelvin_pickup_audit.json`；完整检查点`six_port_96x96_local_bypass.epro2`。
- 元件/焊盘仍为`pcb_after_c34_cap_escape.json`、`pads_after_c34_cap_escape.json`。板框96×96mm未冻结，布线、制造/热/采购收尾未完成；继续禁止原生自动布线，不能据本阶段检查下单制造。
'''
f=p/'当前进度_96x96缩板.md';f.write_text(f.read_text(encoding='utf-8')+note,encoding='utf-8');print('Verified four new local connections; nativeDRC380;399tracks420vias75fills;checkpoint',len(raw))
