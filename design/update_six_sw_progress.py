import json
from pathlib import Path
p=Path('design');f=p/'当前进度_98x96旋转接口.md';s=f.read_text(encoding='utf-8')
s=s.replace('当前**147段铜线、140个过孔、12块局部填充铜、4个地铺铜区**。最新原生DRC只报**473个其他网络未连接条目**','六路SW承载主电流的功率铜已追加：顶层高侧源极铜、低侧漏极—电感输入铜及L3局部SW桥接铜；不是用细参考线承载负载。当前**151段铜线、244个过孔、38块局部填充铜、4个地铺铜区**。最新原生DRC只报**437个其他网络未连接条目**')
s=s.replace('`pcb_rotated_usb_verified_read.json`、`native_pad_positions_rotated_usb.json`：实际元件/焊盘坐标。','`pcb_after_a_shorter_switch_loop.json`、`pads_after_a_shorter_switch_loop.json`：最新实际元件/焊盘坐标。原rotated_usb文件为旋转初始快照，不能继续当作当前布线坐标。')
s=s.replace('`copper_after_ground_residual_stitches.json`、`drc_after_ground_residual_stitches.json`：147段/140过孔/12块填充铜的实际状态和最新DRC。','`copper_six_sw_power_verified.json`、`drc_six_sw_power_verified.json`：151段/244过孔/38块填充铜的最新实际状态与DRC；六路SW和GND均未报未连接。')
s=s.replace('`ground_stitches_native_board.png`：最新实际PCB截图','`six_sw_power_native_board.png`：最新实际PCB截图')
s=s.replace('`six_port_rotated_usb_98x96_ground_planes.epro2`：包含当前布局、走线、过孔和地覆铜的完整检查点（1,230,412字节）。此前local_routes检查点仅96段/26过孔，保留用于回退。','`six_port_98x96_six_sw_power.epro2`：包含当前布局、六路SW功率铜、过孔和地覆铜的完整检查点（1,274,526字节）。之前ground_planes（1,230,412字节）和local_routes（96段/26过孔）检查点保留用于回退。')
s=s.replace('六路承载主电流的SW节点（上管源极—下管漏极—电感输入）宽铜尚未完成；已布的细SW线只承担控制参考/启动回流，不可充当功率导体。输入局部热环路已有部分宽铜，仍需闭环检查。','六路SW功率连接已建立并通过原生连接与间距检查；仍需检查所有铜颈、过孔电镀载流/温升和高频回路，不可将连通性当作额定功率与EMI证明。四路C内层桥接铜的保守形态腐蚀连通宽度约1.6–2.6mm，尚不是整段热额定。输入局部热环路已有部分宽铜，仍需闭环检查。')
s+='''

2026-10-04 六路SW阶段补充：
- R104/R204/R304/R404（背面，尚未布线的反馈电阻）移出高侧源极过孔窗口，位号、封装及网络保持。
- A口两路电感从上方移至对应低侧MOS旁；输入电解移近输入MOS；输出电解和背面C507/C508/C607/C608跟随滤波路径重排。10件移动实际回读，231件身份、封装、面别和网络保持，无原生间距错误。
- 新增102个SW过孔，HS各8/7/8/7/9/9，LS各9；采用0.6/0.3mm通孔过孔。部分高侧源极焊盘和低侧漏极底焊盘内放孔，底面盖油不是树脂填孔，后续须审查吸锡、钢网及实际孔壁载流。
- 新增26块SW多边形铜（部分形状为无洞分割片）；四层地覆铜必须逐层重建，仅重建正反两层会留下内层旧铜与新过孔的碰撞。
- A口四个背面地焊盘因SW避让形成孤岛，补4段短线、共享2个接地过孔后已解决。最新原生DRC只有437个其他网络未连接条目，没有SW/GND未连接或间距、孔尺寸错误。
- 主输入、输出滤波/取样/USB VBUS、协议及控制小信号、风扇、最终压缩和采购/制造验证仍未完成。保持目标活动，不宣称可下单制造。
'''
f.write_text(s,encoding='utf-8')
f=p/'design_targets.json';d=json.loads(f.read_text(encoding='utf-8'));d['routing_progress']={'lines':151,'vias':244,'local_fills':38,'ground_pours':4,'six_sw_power_paths_native_connected':True,'native_DRC_remaining_connection_entries':437,'native_DRC_nonconnection_errors':0,'latest_components':'pcb_after_a_shorter_switch_loop.json','latest_pad_positions':'pads_after_a_shorter_switch_loop.json','latest_copper':'copper_six_sw_power_verified.json','latest_DRC':'drc_six_sw_power_verified.json','status':'unfinished; current connection/clearance pass is not current thermal or manufacturing qualification'};f.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
