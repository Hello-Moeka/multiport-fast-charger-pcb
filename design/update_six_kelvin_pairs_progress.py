import json,base64
from pathlib import Path
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
r=read('six_kelvin_pairs_checkpoint_export.json')['result'];raw=base64.b64decode(r['base64']);assert len(raw)==r['size'];(p/'six_port_96x96_six_kelvin_pairs.epro2').write_bytes(raw)
s=read('copper_six_kelvin_pairs.json')['result'];drc=read('drc_six_kelvin_pairs.json')['result'];assert [g['name'] for g in drc['errors']]==['Connection Error'];remaining=sum(len(n['list']) for g in drc['errors'] for n in g['list'])
assert (len(s['lines']),len(s['vias']),len(s['fills']))==(387,420,75)
audit=read('six_kelvin_pair_connectivity_audit.json');assert len(audit)==12 and all(r['controller_to_pickup_connected'] and not r['fills_without_any_pad_in_all_layer_group'] for r in audit)
quiet=read('six_kelvin_pair_pickup_audit.json');assert len(quiet)==12 and all(r['power_fill_overlap_outside_pickup_mm2']<1e-6 for r in quiet)
active=['GND']+[f'{x}_{n}' for x in ['C1','C2','C3','C4','A1','A2'] for n in ['HG','GATE']]+['C1_CSN','C2_CSN','C3_CSN','C4_CSN']
assert not any(n['name'] in active for g in drc['errors'] for n in g['list'])
old={c['des']:c for c in read('pcb_after_width_compaction.json')['result']['components']};new={c['des']:c for c in read('pcb_after_c34_cap_escape.json')['result']['components']};assert set(old)==set(new) and len(new)==235
for d,c in new.items():
 a=old[d];assert a['uniqueId']==c['uniqueId'] and a['footprint']==c['footprint'] and a['layer']==c['layer'] and abs((a['rotation']-c['rotation']+180)%360-180)<.00001
 assert abs(a['x']-c['x'])<.01 and abs(a['y']-c['y']-(.15/.0254 if d in ['C304','C404'] else 0))<.01
 assert sorted((q['padNumber'],q.get('net')) for q in a['pads'])==sorted((q['padNumber'],q.get('net')) for q in c['pads'])
f=p/'design_targets.json';d=read(f.name);d['routing_progress'].update({'lines':387,'vias':420,'local_fills':75,'native_DRC_remaining_connection_entries':remaining,'latest_components':'pcb_after_c34_cap_escape.json','latest_pad_positions':'pads_after_c34_cap_escape.json','latest_copper':'copper_six_kelvin_pairs.json','latest_DRC':'drc_six_kelvin_pairs.json','latest_checkpoint':'six_port_96x96_six_kelvin_pairs.epro2','Kelvin_stage':{'connected_pairs':['C1','C2','C3','C4','A1','A2'],'pending_pairs':[],'controller_to_shunt_lines':12,'connectivity_audit':'six_kelvin_pair_connectivity_audit.json','quiet_pickup_audit':'six_kelvin_pair_pickup_audit.json','limits':'Other bypass/filter/redundant-pin connections remain; sense escape near SW, waveform/thermal and manufacturer rules remain to be checked.'},'next':'Connect remaining local VIN/bypass/filter terminals, redundant VOUT pins, six output VBUS paths, main input/fuses, protocol/control/fan; final compaction/silkscreen/manufacturing and procurement checks.'});f.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
note=f'''

2026-10-05 六组取样接线完成（最新权威状态）：
- C3/C4输出GATE挡路的顶层长段改到L5(18)，新增两个0.5/0.3mm过孔；两路仍原生连通。C304/C404上移0.15mm，相邻SW铜边缘避让；235件关联ID、封装、面别、旋转及逐针网络保持。
- 六路控制器至采样电阻的正负取样线共12条已接，C3/C4用0.16mm线宽、0.18mm间距规划、0.5/0.3mm过孔。分层连接与汇合点审计通过，薄取样线路未提前碰接同网功率填充铜。两块无焊盘连接的悬浮铜已删除。
- 当前387段铜线、420过孔、75局部填充、4地铺铜，原生DRC仅{remaining}个其他网络连接条目，无间距、孔尺寸或网表关联错误。GND、实际HG/GATE及四路C_CSN未报未连接。
- 这只证明上述连接和间距；其他局部去耦/滤波/冗余VOUT引脚仍待接。C304/C404 VIN端在上移前即未接入输入局部铜，不能声称六路输入所有陶瓷已连接。取样逃线近SW区域的耦合与高频波形/热/制造规则仍需完整复核。
- 元件`pcb_after_c34_cap_escape.json`、焊盘`pads_after_c34_cap_escape.json`、铜`copper_six_kelvin_pairs.json`、DRC`drc_six_kelvin_pairs.json`；审计`six_kelvin_pair_connectivity_audit.json`、`six_kelvin_pair_pickup_audit.json`；完整检查点`six_port_96x96_six_kelvin_pairs.epro2`。
- 板框仍96×96mm未冻结，不使用原生自动布线。下一步补局部输入/滤波端点及六路VBUS，随后主输入/保险、协议/控制/风扇、缩板丝印和制造采购收尾。工程尚不可制造。
'''
f=p/'当前进度_96x96缩板.md';f.write_text(f.read_text(encoding='utf-8')+note,encoding='utf-8')
print('Saved',len(raw),'bytes; remaining',remaining,';12 pickup routes connected; 235 parts verified')
