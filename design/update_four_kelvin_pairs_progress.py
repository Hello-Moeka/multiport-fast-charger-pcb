import json,base64
from pathlib import Path
p=Path(__file__).resolve().parent
read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
r=read('four_kelvin_pairs_checkpoint_export.json')['result']
raw=base64.b64decode(r['base64']);assert len(raw)==r['size']
(p/'six_port_98x96_four_kelvin_pairs.epro2').write_bytes(raw)
s=read('copper_kelvin_four_pairs.json')['result'];drc=read('drc_kelvin_four_pairs.json')['result']
assert [g['name'] for g in drc['errors']]==['Connection Error']
remaining=sum(len(n['list']) for g in drc['errors'] for n in g['list']);assert remaining==394
assert (len(s['lines']),len(s['vias']),len(s['fills']))==(353,414,75)
f=p/'design_targets.json';d=read(f.name)
d['routing_progress'].update({'lines':353,'vias':414,'local_fills':75,'native_DRC_remaining_connection_entries':394,'latest_copper':'copper_kelvin_four_pairs.json','latest_DRC':'drc_kelvin_four_pairs.json','latest_checkpoint':'six_port_98x96_four_kelvin_pairs.epro2','Kelvin_stage':{'connected_pairs':['C1','C2','A1','A2'],'pending_pairs':['C3','C4'],'controller_to_shunt_lines':8,'connectivity_audit':'kelvin_four_pairs_connectivity_audit.json','quiet_pickup_audit':'kelvin_quiet_pickup_audit.json','limits':'Other bypass/filter/redundant-pin connections remain; geometry/DRC are not waveform/thermal signoff.'}})
f.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
f=p/'当前进度_98x96旋转接口.md'
t=f.read_text(encoding='utf-8')
t+='''

2026-10-05 四组Kelvin采样续作（覆盖上方历史统计）：
- 当前98×96mm、235件（106正面/129背面），六个USB接口在板面内旋转90°；未冻结最小外形，未调用原生自动布线。
- C1/C2/A1/A2控制器至采样电阻的正负取样线共8条已接通。功率铜避让薄采样支路，保留电阻端子处汇合；分层连通与提前碰接检查通过。四块无焊盘连接的悬浮铜碎片已删除。
- 当前353段铜线、414过孔、75局部填充铜、4铺铜。原生DRC仅394个连接条目，无间距、孔尺寸、网表关联或GND错误。C1/C2_CSN连接错误清零；其他网络仍有滤波、冗余引脚及端点待接。
- C3/C4的四条取样线待接，现有输出GATE顶层横线占据ADC逃线通道，需要重排；不得把已有4组取样称为全板完成。
- 权威铜对象`copper_kelvin_four_pairs.json`，DRC`drc_kelvin_four_pairs.json`，连通审计`kelvin_four_pairs_connectivity_audit.json`，汇合点审计`kelvin_quiet_pickup_audit.json`。
- 完整可恢复检查点`six_port_98x96_four_kelvin_pairs.epro2`；尚不可下单制造。继续完成剩余采样、输出VBUS、主输入/保险分配、协议/控制/风扇，再缩板、丝印与制造采购检查。
'''
f.write_text(t,encoding='utf-8')
print('Checkpoint',len(raw),'bytes; 353 tracks/414 vias/75 fills; 394 connection entries')
