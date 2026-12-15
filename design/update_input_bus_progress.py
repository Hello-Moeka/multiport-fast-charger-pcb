import json,base64
from pathlib import Path
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));r=read('input_bus_checkpoint_export.json')['result'];raw=base64.b64decode(r['base64']);assert len(raw)==r['size'];(p/'six_port_96x96_input_bus_connected.epro2').write_bytes(raw)
v=read('input_bus_connected_verified.json');assert len(v['reports'])==8 and v['native_clearance_hole_netlist_errors']==0
q=read('bus_kelvin_connectivity_audit.json');assert len(q)==12 and all(x['controller_to_pickup_connected'] and not x['fills_without_any_pad_in_all_layer_group'] for x in q);assert len(read('bus_kelvin_pickup_audit.json'))==12
f=p/'design_targets.json';d=read(f.name);d['routing_progress'].update({'lines':440,'vias':510,'local_fills':98,'native_DRC_remaining_connection_entries':344,'latest_copper':'copper_six_branch_bus_connected.json','latest_DRC':'drc_six_branch_bus_connected.json','latest_checkpoint':'six_port_96x96_input_bus_connected.epro2','main_bus_stage':{'verification':'input_bus_connected_verified.json','raw':'XT60 positive to main fuse;6mm top power copper','fused_bus':'main fuse output -> capacitor/TVS bank ->36 root vias ->L16/L17 ->outside-pad9via tap per branch ->all six fuse inputs','hand_assembly':'No via in branch fuse SMD pads;54 tap vias bottom tented','DC_model':'six_branch_bus_dc_model_refined.json','model_max_inner_sheet_drop_V':.0824679875,'model_inner_sheet_power_loss_W':1.6901270753,'model_boundary':'80C copper,31V,90pct efficiency;760W hardware allowance +12W aux; not a thermal test or A protocol power guarantee','kelvin':'bus_kelvin_connectivity_audit.json / bus_kelvin_pickup_audit.json','remaining':'IC VIN/bypass; A second input ceramics; output/control/protocol/fan; further compaction and manufacturing/procurement signoff','whole_design_complete':False}});f.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
f=p/'当前进度_96x96缩板.md';f.write_text(f.read_text(encoding='utf-8')+'''

2026-10-05 总输入及六路分配母线（最新权威状态）：
- XT60正极接总保险丝输入，约5.8mm长/6mm宽顶层实心功率铜；总保险丝输出经5.5mm顶层功率铜接输入电容组、TVS、泄放电阻。3段超过普通走线宽度上限的铜线已转换成同形状实心填铜，保留原规则和截面；原生连接自动在T点拆分过母线，统计以实际对象为准。
- 总母线通过36个0.6/0.3mm并联过孔进入L16/L17两层6mm根部，再经六路双内层2.5mm功率铜分配至六路保险丝输入。每路9个0.6/0.3mm过孔放在保险丝焊盘外，顶层短铜连接焊盘，避免保险丝焊盘内过孔吸锡。共新增90个功率过孔（36+6×9），未变更器件/封装/位置。
- 分层拓扑审计确认XT60–总保险丝输入、总保险丝输出–输入电容/TVS–六路保险丝输入，以及六路支路保险丝输出–MOS输入功率组均实际连通，无浮空功率填铜。六路12条采样连接/安静汇合点保持通过。
- 直流有限体积模型按31V输入、90%效率、铜温80℃、760W端口硬件预算+12W辅助预算计算（A口100W预算不是公版协议输出保证）。0.125mm网格最大内层分配铜压降82.47mV、内层铜损1.690W；0.25mm网格铜损1.724W，差约2%。模型未计算热传导，也未包含熔丝/连接器/过孔桶壁/外层串联铜的全部压降，不能据此宣称温升验证通过。
- 实际440段铜线、510过孔、98局部填铜、4地铺铜；原生DRC仅344连接条目，无间距、孔尺寸、网表错误。最新铜 `copper_six_branch_bus_connected.json`、DRC `drc_six_branch_bus_connected.json`、分层审计 `input_bus_connected_verified.json`、完整检查点 `six_port_96x96_input_bus_connected.epro2`。
- 仍待：六路控制器VIN和局部去耦、两路A第二输入陶瓷、输出/控制/协议/风扇连接，进一步缩板、热/制造/采购收尾。96×96mm板框未冻结，全板未完成，不能上电或下单制造。继续禁止原生自动布线。
''',encoding='utf-8');print('Saved input-bus checkpoint',len(raw),'bytes; current440tracks510vias98fills344connection entries')
