from pathlib import Path
p=Path('design/当前进度_98x96旋转接口.md');s=p.read_text(encoding='utf-8')
s=s.replace('六路启动电容、内部供电去耦及HG/LG线路局部连接完成。**96段铜线、26个过孔、0个铺铜区**；这些局部网络未报未连接。原生DRC只报 **693个其他未连接条目**，未报间距、孔尺寸或关联错误。此结论不等于整板可生产。','六路启动电容、内部供电去耦、HG/LG及SW参考回流局部连接完成；输入陶瓷至上管VIN及下管源极至输入陶瓷地构建12块局部宽铜。四层地覆铜（L1/L2/L5/L6）已实际重建，每路控制器底焊盘和局部功率回流配置导热/接地过孔，剩余孤立地焊盘已补短线。当前**147段铜线、140个过孔、12块局部填充铜、4个地铺铜区**。最新原生DRC只报**473个其他网络未连接条目**，没有GND未连接、间距、孔尺寸或关联错误。地连接通过不等于高频回流/热设计已完成验证，更不等于整板可生产。')
s=s.replace('`routing_rotated_usb_six_local_verified.json`、`drc_rotated_usb_six_local_routes.json`：96段/26过孔的实际状态和DRC。','`copper_after_ground_residual_stitches.json`、`drc_after_ground_residual_stitches.json`：147段/140过孔/12块填充铜的实际状态和最新DRC。')
s=s.replace('`rotated_usb_native_board.png`：实际PCB截图，丝印尚未整理。','`ground_stitches_native_board.png`：最新实际PCB截图，丝印尚未整理。')
s=s.replace('`six_port_rotated_usb_98x96_local_routes.epro2`：包含当前布局、走线和过孔的完整检查点。','`six_port_rotated_usb_98x96_ground_planes.epro2`：包含当前布局、走线、过孔和地覆铜的完整检查点（1,230,412字节）。此前local_routes检查点仅96段/26过孔，保留用于回退。')
s=s.replace('六路MOS源极/开关节点、电感输入和短输入热环路；启动电容SW回流和去耦GND回流尚未完成。','六路承载主电流的SW节点（上管源极—下管漏极—电感输入）宽铜尚未完成；已布的细SW线只承担控制参考/启动回流，不可充当功率导体。输入局部热环路已有部分宽铜，仍需闭环检查。')
s=s.replace('主输入母线、总/分支保险配合、地平面和散热过孔；风扇电源局部布线。','主输入母线、总/分支保险配合；风扇电源局部布线。地覆铜与导热过孔已生成，随新增功率铜继续重建、检查回流及孤岛。')
s+='\n2026-10-04 地回流阶段补充：8? 不作为计数。实际新增10段GND短线和6个GND过孔，剩余10个GND未连接条目消除。过孔底面盖油不等同于树脂填孔，底焊盘焊接时仍需检查吸锡。当前98×96mm外形是可回退试排，尚无依据宣布这是最小尺寸；后续功率宽铜和机械检查完成后再优化。\n'
s=s.replace('8? 不作为计数。','')
p.write_text(s,encoding='utf-8')
