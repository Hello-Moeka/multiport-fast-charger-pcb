

## 2026-10-05 四路 C 插口局部 VBUS 布线
实际回读：452 条线、534 过孔、102 局部铜皮、4 GND 铺铜。四个 C 插座各自四个 VBUS 焊脚、近端电容正极与六个双面盖油电源过孔连通；主母线及六路支路输入连通性复核保持通过。原生 DRC 仅剩 328 个 Connection Error 条目，无新增其他错误。此阶段尚未接通 MOS 到插口主输出路径。
证据：copper_usb_c_local_power.json、drc_usb_c_local_power.json、usb_c_local_power_verified.json；检查点 six_port_96x96_usb_c_local_power.epro2。不得重跑 apply_usb_c_local_power.js。
机械新发现：制造导出 usb_mechanical_audit_unfinished.zip 中 Drill_NPTH_Through.DRL 明确给出四个 C 插座上侧定位孔 T01C0.51999，坐标各连接器中心 x、y=1.20001mm。GCT USB4145 图纸推荐两个定位孔直径 0.71mm；塑料定位柱直径 0.56±0.05mm。另一侧为特殊槽，需在 GKO 中测量实际宽度并一并核验。封装修正尚未应用；不能投板。局部新电源线和过孔位于中央 y≈3.65..6.35，远离两端定位孔。
下一步：修正 USB4145 定位孔/槽并核验制造输出；继续输出 MOS 端扇出和主输出铜路、控制器 VIN；其后进一步压缩尺寸与采购收尾。
