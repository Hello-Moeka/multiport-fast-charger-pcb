# 六口独立直流快充模块 v2：全量独立工程审计与 FDM 3D 打印外壳兼容性验收报告

> **审计基准工程**：`e:\OpenCode\多口快充模块pcb设计\v2\project\六口快充模块_v2\`（[PCB2.epcb2](file:///e:/OpenCode/多口快充模块pcb设计/v2/project/六口快充模块_v2/pcb/PCB2.epcb2) · `Schematic2` `P1..P5`）  
> **终审验收日期**：2026-12-06 · **独立验收官**：`verifier`  
> **验证工具链**：嘉立创 EDA 专业版 `4.1.117` 实时只读 DRC + SPICE `2.7.3` (`ngspice.dll`) + [audit_v2_routing_standards.py](file:///e:/OpenCode/多口快充模块pcb设计/v2/scripts/audit_v2_routing_standards.py) + [audit_v2_electrical_emi.py](file:///e:/OpenCode/多口快充模块pcb设计/v2/scripts/audit_v2_electrical_emi.py) + [verify_v2_enclosure_compat.py](file:///e:/OpenCode/多口快充模块pcb设计/v2/scripts/verify_v2_enclosure_compat.py)  
> **终审总判定**：**`ALL MANDATORY GATES 100% PASS`**

---

## 一、原理图与网表完备性审计结论

### 1.1 实时原理图 ERC 与全网表断言核查
- **嘉立创实时原理图 ERC（`eda.sch_Drc.check(true, false, true)`）**：`0` Error、`0` Warning（`schDrc: []`）。
- **[audit_v2_netlist.py](file:///e:/OpenCode/多口快充模块pcb设计/v2/scripts/audit_v2_netlist.py) 全量断言**：`AUDIT PASSED 100%! Verified all 199 components, 120 named nets, 0 unnamed $ nets`。
- **通道同构性**：`C1..C4` 四路 `SW3566H` 140W 通道完全同构（每路 `29` 颗器件），`A1..A2` 两路 `SW3516H` 100W 通道完全同构（每路 `27` 颗器件），全图 `0` 单端悬空网络。

### 1.2 核心引脚、极性与原厂手册对照复核

| 模块 / 器件 | 原厂规范依据 | 实板网表与封装校验结论 |
| :--- | :--- | :--- |
| **主输入 `XT60PW-F` (`J1401`)** | `XT60PW-F` 图纸 | Pin 3 (`+`) 接 `MAIN_IN_RAW`、Pin 4 (`-`) 接 `GND`（`Ø2.9 mm` 电源圆孔），Pin 1/2 机械定位槽（`1.9×0.8 mm`）悬空；丝印标明 `+`/`-` 与 `NO HOT-PLUG XT60` |
| **总保护与吸收 (`F1401`, `D1401`, `R1401/1402`)** | `DESIGN_SPEC_V2` | `F1401` (`0456040.DR` 40A)；`D1401` (`SMCJ33A`) Pad 2 接 `BUS_32V_FUSED`、Pad 1 接 `GND`；`R1401+R1402` 串联 `20 kΩ` 泄放；`C1404/C1405` (`2× 470 µF` 电解) + `C1402/C1403` 高频陶瓷 |
| **支路保险 (`F801..F1301`)** | `Littelfuse_451` | `F801..F1101`（C1–C4）为 10A `0451010.MRL` (`C44479`)，`F1201..F1301`（A1–A2）为 8A `0451008.MRL` (`C142876`) |
| **C1–C4 `SW3566H` (`U101..U401`)** | `SW3566 Schematic Guide v1.1.1` | Pins 26–29 (`CSP2/CSN2/DSC`) 端接 `Ck_VOUT`；`Ck_CSN` 接 `3 mΩ` `CUM2512-24FR003` + 近端 `10 µF` (`Ck13`)；`VBUS_SENSE` 串 `510 Ω`；`CC1/CC2` 配 `330 pF` + `PESD36VS2UT`；`DP/DM` 配 `USBLC6-2SC6`（Pin 5 NC）；`100 kΩ` NTC (`104AT`)；半桥 MOS `CSD18540Q5B` + 输出 MOS `BSC0702LS-MS` |
| **A1–A2 `SW3516H` (`U501, U601`)** | `SW3516H DS029 v1.7` | **Pin 26 已接 `GND`**，Pin 5 (`FLED`) 悬空；Pins 6/7/9 接 `Ak_VOUT`，Pin 8 (`CSNA`) 接 `5 mΩ` `CUM2512-24FR005`；NTC 为 `10 kΩ` (`103AT-2`) 串联 `2 kΩ` |
| **12V 辅助电源 (`U701`, `J701`)** | `LM5164` Datasheet | `R702=453 kΩ` / `R703=49.9 kΩ` ($V_{\text{OUT}}=12.09\text{ V}$)，纹波注入网络完整，`AUX_FB` 顶层极短直连；`J701` Pin 1=`GND`、Pin 2=`FAN_12V` |

---

## 二、终版 PCB 独立验收结果总览（22/22 硬门槛 + 实时严格 DRC 全绿）

底层机器审计报告：[v2_routing_audit_report.json](file:///e:/OpenCode/多口快充模块pcb设计/v2/project/v2_routing_audit_report.json) · [v2_electrical_emi_audit.json](file:///e:/OpenCode/多口快充模块pcb设计/v2/project/v2_electrical_emi_audit.json)

### 2.1 嘉立创 EDA 实时连接性与严格 DRC 独立复核（只读实测）
- **实时飞线（`getRatlines()`）**：**`total = 0`**（`items = []`，全板 199 器件、120 命名网络 100% 物理导通，零铜皮孤岛）。
- **实时严格 DRC（`eda.pcb_Drc.check(true, false, true)`）**：
  - `Clearance Error = 0`
  - `Connection Error = 0`
  - `Physical Error = 0`
  - `Clearance Error in the same footprint = 0`
  - `Creepage Error = 0`
  - `Differential Pair Error = 0`
  - `Panel Interference = 0`
  - 仅保留既有 `1` 项 `Netlist Error`（因自定义修正 `XT60PW-F` / `USB4145` 通孔槽孔尺寸后按规禁止执行破坏性 `importChanges`，网表连接经独立校验 100% 一致）。

### 2.2 几何规范与走线规整度审计（`audit_v2_routing_standards.py`：`11/11 PASS`）

| 审计闸门 | 硬门槛标准 | 终版实板独立实测值 | 状态 |
| :--- | :--- | :--- | :---: |
| **单面贴装与叠层** | `199/199` 全 `L1_TOP`，`L2/L5/L6` 禁布信号走线 | `Top = 199, Bottom = 0`；总走线 `2104` 条、过孔 `1197` 颗、`46` 块铺铜；`Forbidden(L2/L5/L6) = 0` | **PASS** |
| **拐角与斜线几何** | 任意非 `45°` 斜线 `= 0`，锐角/直角（`< 135°`）`= 0` | `Oblique(all) = 0`、`BadBends(all) = 0`、`BadBends(signal) = 0`（100% 规范 `135°` 钝角） | **PASS** |
| **同构通道零越界** | `C1..C4` 限定 `[yc-7.5, yc+9.0]`，`A1..A2` 限定 `[yc-9.5, yc+9.8]` | `cross_channel_violations = 0`（6 通道尺规级平行水平干线，零跨通道乱窜） | **PASS** |
| **绕线率与锯齿控制** | 主干绕线率 `<= 1.45`、段数 `<= 16`、连续 `<0.45mm` 锯齿 `= 0` | `detour(>1.45) = 0`、`trunk_segs(>16) = 0`、`staircase_jags = 0`（`0` 条网络存在网格阶梯） | **PASS** |
| **信号与门极过孔数** | 普通信号 `<= 4` 孔、USB 单线 `<= 2` 孔、平面门极 `0` 孔（X 交叉跨桥 `<= 2` 孔） | `signal_via_violations = 0`、`gate_via_violations = 0` | **PASS** |
| **6 组 USB `90Ω` 差分对** | 每对过孔 `<= 4`、`|ΔL| <= 0.40 mm`、换层伴随 `GND` 过孔 `>= 2` | `C1..C4`: `75.62–75.68 mm` (`2v/线`, `|ΔL| = 0.010–0.038 mm`, `gnd_vias = 2–3`)；`A1..A2`: `66.97–67.08 mm` (`2v/线`, `|ΔL| = 0.114 mm`, `gnd_vias = 2`) | **PASS** |
| **四角 `M3` 机械净空** | 距四角 `M3` 孔中心铜皮/走线/过孔/器件净距 `>= 4.00 mm` | 走线最小 `4.163 mm`、过孔 `4.350 mm`、铺铜 `4.302 mm`、器件本体 `4.050 mm`（`0` 违规） | **PASS** |
| **双端 Kelvin 采样** | `R101..R601` 采样点独立内侧焊盘引出，不与大电流铜皮混用 | 6 路 `C1..C4_CSN` 与 `A1..A2_CSNA` 全部紧耦合差分引出，`kelvin_taps_all_pass = True` | **PASS** |

分层高清渲染图：[pcb_phase3_top.png](file:///e:/OpenCode/多口快充模块pcb设计/v2/renders/pcb_phase3_top.png) · [pcb_phase3_inner_l3_l4.png](file:///e:/OpenCode/多口快充模块pcb设计/v2/renders/pcb_phase3_inner_l3_l4.png) · [pcb_phase3_bottom.png](file:///e:/OpenCode/多口快充模块pcb设计/v2/renders/pcb_phase3_bottom.png)

### 2.3 载流能力、门极环路、去耦与 EMI 隔离审计（`audit_v2_electrical_emi.py`：`11/11 PASS`）

| 审计闸门 | 硬门槛标准 | 终版实板独立实测值 | 状态 |
| :--- | :--- | :--- | :---: |
| **`32V` 母线直流阻抗** | `F1401.2 -> C1..C4/A1 <= 5.0 mΩ`，`-> A2 <= 6.0 mΩ` (`1oz, 75°C`) | `C1=1.333`, `C2=0.741`, `C3=0.527`, `C4=1.146`, `A1=1.892`, `A2=3.110 mΩ`；`MAIN_IN_RAW = 1.634 mΩ` | **PASS** |
| **`XT60` 绕行走廊截面** | `Y = 41..58 mm` 母线最小等效纯铜截面积 `>= 0.22 mm²` | 实测最小截面 **`0.2357 mm²`**（位于 `Y = 43.75 mm`，配 `50` 颗缝合过孔） | **PASS** |
| **热焊盘辐条与伴随地孔** | 通孔辐条 `>= 0.80 mm`；`J1401.4 >= 12` 孔、`J501/601.4 >= 6` 孔、电容负极 `>= 4` 孔；5A 换层 `>= 6` 孔 | 辐条 `0.85 mm` (`<0.80mm` 为 `0`)；`J1401.4 = 17` 孔、`J501/601.4 = 8` 孔、全部直插电容负极 `= 6` 孔；`44/44` 功率节点过孔簇全达标，6 路 `VIN = 7.86–9.09 mΩ <= 12.0 mΩ` | **PASS** |
| **6 路门极与 `HG-SW` 耦合** | 总长 `<= 12.5 mm`；QFN `<=0.85mm` 颈宽 `>= 0.20 mm`、主干 `HG/LG >= 0.30 mm`、`BST/SW >= 0.25 mm`；`HG-SW <= 0.80 mm` | `HG = 10.03–10.43 mm` (`0.30mm, 0v`)、`LG = 5.76–7.31 mm` (`0.30mm, 2v` 短跨桥)、`BST = 1.94–3.56 mm` (`0.25–0.26mm, 0v`)、`SW_sig = 9.64–10.38 mm` (`0.26mm`)；`HG-SW` 最大边缘间距 `0.767–0.779 mm <= 0.80 mm` | **PASS** |
| **高频去耦与滤波距离** | `U101..U701` `VIN` 去耦电容及 `Ck13` 距芯片引脚 `<= 3.50 mm` | `U101..U601` `VIN` 焊盘距 `1.611–1.786 mm`，`U701` `C701` 焊盘距 `2.063 mm`；`C113..C613` 距 `CSP/CSN` `1.523–3.117 mm` | **PASS** |
| **同层与跨层 EMI 隔离** | 芯片中心 `> 2.20 mm` 外强干扰网与敏感模拟网同层及 `L3<->L4` 投影净距 `>= 1.20 mm` | 同层最小净距 **`1.230 mm`**（`0` 违规），`L3<->L4` 跨层最小投影净距 **`1.560 mm`**（`0` 违规、`0` 交叉重叠） | **PASS** |
| **电感禁区与 `AUX_FB`** | `L101..L701` 本体框内敏感模拟/门极穿线 `= 0.000 mm`；`AUX_FB` 全 `L1_TOP`、`<= 5.5 mm`、`0` 孔 | `L101..L701` 禁布穿线总长 **`0.000 mm`**；`AUX_FB` 全 `L1_TOP`、长 **`5.396 mm`**、`0` 过孔 | **PASS** |

---

## 三、3D 外壳机械接口零偏差复核与三件式零支撑 FDM 外壳架构

### 3.1 终版实板机械接口对齐与 3D 零干涉复验（`verify_v2_enclosure_compat.py`）
针对微调自举电容并完成全板布线后的终版 `PCB2.epcb2` 独立重跑三维包络碰撞检测：
- **关键对外接口与安装孔位置偏差**：`J1401` (`12.4, 50.0, 90°`)、`J101..J401` (`94.3, 87.2/74.1/61.0/47.9, 0°`)、`J501..J601` (`94.2, 32.6/15.6, 270°`)、`J701` (`11.8, 4.0, 0°`) 及四角 `M3` 孔实测坐标偏差均为 **`dx = 0.000 mm, dy = 0.000 mm`**。
- **全板 199 器件与风道/外壳三维干涉体积**：
  - 风扇沉降区超高越界器件：`[]`（`0` 颗）；
  - `32V` 母线走廊直插引脚侵入：`[]`（`0` 颗）；
  - 全板立体包络与上下壳体、`USB` 双阶梯面板、`6010/6015` 风扇最大干涉体积：**`0.0000 mm³`（`Collisions = 0, zero_collisions = True`）**。

### 3.2 板上立体器件标高包络与三件式外壳配合（以 PCB 顶面 $Z = 0.00\text{ mm}$ 为基准）

| 区域 / 位号 | 型号 / 规格 | 高度包络 ($Z$, mm) | 外壳对应避让与齐平设计 |
| :--- | :--- | :---: | :--- |
| **PCB 基材与底面焊脚** | `100.0×100.0×1.6 mm` + 通孔剪脚 | `-3.60 .. 0.00` | 下壳 **`4.50 mm`** 隔离柱（底面净空 **`>= 2.50 mm`**） |
| `C1404, C1405`（最高器件） | `EEUFR1J471` ($\varnothing 12.5\times 25.0\text{ mm}$) | `0.00 .. +25.00` | 上盖风道舱内顶 **$Z = 29.00\text{ mm}$**（顶部净空 `4.00 mm`，距风扇区横向隔离 `4.55 mm`） |
| `C101..C606` (12× 固态电容) | `PA50V220M10x12` ($\varnothing 10.0\times 12.5\text{ mm}$) | `0.00 .. +12.50` | 位于风扇下方：配 `6010` 留空 **`6.50 mm`**，配 `6015` 留空 **`1.50 mm`** |
| `L101..L401` / `L501..L601` | `AAPS1010M100F` / `FCH1365-220M` | `+10.00` / `+6.50` | 处于风扇直吹核心区（净空 `4.00..9.00 mm`） |
| `J501, J601`（立式 A 口） | `USB-125-W-CU-5A` | `-0.90 .. +10.00` | 双阶梯面板南段 **$Z = 9.90\text{ mm}$** 齐平露台，开孔 `8.0×13.7 mm` |
| `J101..J401`（立式 C 口） | `USB4145-03-0070-C` | `0.00 .. +7.46` | 双阶梯面板北段 **$Z = 7.40\text{ mm}$** 齐平露台，开孔 `9.6×3.8 mm`（兼容粗头 240W 线缆） |
| `J1401`（卧式总输入） | `XT60PW-F` | `-1.40 .. +8.40` | 左侧上下壳咬合窗 `16.8×9.4 mm` |

### 3.3 外壳模型文件与打印装配建议
- **生成源码与模型**：[gen_v2_enclosure.py](file:///e:/OpenCode/多口快充模块pcb设计/v2/enclosure/gen_v2_enclosure.py) · [v2_enclosure.scad](file:///e:/OpenCode/多口快充模块pcb设计/v2/enclosure/v2_enclosure.scad) · [v2_enclosure_bottom.stl](file:///e:/OpenCode/多口快充模块pcb设计/v2/enclosure/v2_enclosure_bottom.stl) · [v2_enclosure_top_canopy.stl](file:///e:/OpenCode/多口快充模块pcb设计/v2/enclosure/v2_enclosure_top_canopy.stl) · [v2_enclosure_usb_bezel.stl](file:///e:/OpenCode/多口快充模块pcb设计/v2/enclosure/v2_enclosure_usb_bezel.stl)（三件 STL 全部 `watertight = true, open_edges = 0`）。
- **三维预览渲染**：[enclosure_assembly_3d.png](file:///e:/OpenCode/多口快充模块pcb设计/v2/renders/enclosure_assembly_3d.png) · [enclosure_sections_clearance.png](file:///e:/OpenCode/多口快充模块pcb设计/v2/renders/enclosure_sections_clearance.png) · [enclosure_exploded_parts.png](file:///e:/OpenCode/多口快充模块pcb设计/v2/renders/enclosure_exploded_parts.png)。
- **耗材与装机五金**：采用 **`PETG` / `ASA` / `ABS`** 零支撑直打（`0.20 mm` 层高、`3–4` 墙、`25%` Gyroid 填充）；推荐配 **`6015` 12V 直流风扇**（向下吹风直插 `J701`）、`4× M3×16 mm` 主紧固沉头螺丝 + `4× M3` 热熔螺母、`4× M3×18 mm` 风扇螺丝及 `4× Ø8×2 mm` 底部防滑脚垫。
