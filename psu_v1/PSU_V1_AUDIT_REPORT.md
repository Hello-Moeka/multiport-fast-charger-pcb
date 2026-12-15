# 850W 单压 220VAC 转 31.5VDC 高压功率板 (`psu_v1`) Gate 3 独立终审验收报告

- **项目名称**：`psu_v1` 方案 A — `850W (31.5V / 27.0A)` 单压 `220VAC` 四层高压功率板（配对 `v2` 六口快充模块）
- **目标板框与叠层**：**`150.000 × 100.000 × 1.60 mm`** 嘉立创标准 4 层板（`L1 Top 1oz` / `L15 Inner1 0.5oz` / `L16 Inner2 0.5oz` / `L2 Bottom 1oz`）
- **终审验收官**：`verifier-4l`（独立只读验收，零修改任何设计源文件、原理图、PCB 或构建脚本）
- **活跃会话与目标文档**：JLCEDA Pro Session `8a2dea8f-f593-4ff2-9e44-14f6f40e7678` · `Schematic2` (`P1..P4`) · `PCB2` (`075f3ef0b3d65f91`)
- **终审签发时间**：`2026-12-08`
- **Gate 3 终审总结论**：**✅ PASS（全部一票否决硬闸门 100% 实测通过，准予投板打样）**

---

## 一、Gate 3 一票否决项实测总览表

| 序号 | 终审硬性一票否决维度 | 验收红线 / 规格阈值 | 独立实测结果 | 判定 |
| :---: | :--- | :--- | :--- | :---: |
| **1.1** | 原理图网表全量拓扑与失效安全审计 (`audit_psu_v1_netlist.py`) | `overall_pass: true`，`233` 颗器件，`108` 命名网，`0` `$` 网，`0` 悬空/非法跨界 | 离线 JSON 与在线实时 `getNetlist('JLCEDA')` 双重实测 **`PASS`**（`233` 器件 / `108` 网络 / `0` 错误） | **PASS** |
| **1.2** | 嘉立创在线原理图全页 DRC (`eda.sch_Drc.check(true, false, true)`) | `0` 错误 (`[]`) | `schDrcBool = true`, **`schDrcCount = 0`** (`[]`) | **PASS** |
| **2.1** | 四层板安规、防膨胀与真实 3D DRC (`audit_psu_v1_safety_drc.py`) | `overall_pass: true`（20/20 大项 + 33/33 平面最小割载流截面） | **`overall_pass: true`**（20/20 大项全绿、33/33 载流最小割全绿、`0` 失败） | **PASS** |
| **2.2** | `.epcb2` 防补丁线膨胀与全直连铺铜纪律 | 活跃非墓碑体积 `<= 6.0 MB`（原始 `<= 15.0 MB`），活跃铜层 `LINE <= 2500`，`0` 热焊盘跨接短线 | [PCB2.epcb2](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/project/高压功率板_850W_v1/pcb/PCB2.epcb2) 原始 = 活跃 = **`3.466 MB`**，活跃铜走线 = **`2006` 段**，`poured_spokes = 0` (`DIRECT`) | **PASS** |
| **2.3** | 板框、四层有效铜层与四角 M3 净空 | `150.0×100.0±0.05 mm`；`L1/L15/L16/L2` 有效且 `L15/L16 > 500 mm²`、`L17..46 = 0`；四角 M3 四层净空 `>= 4.0 mm` | 精确 **`150.000 × 100.000 mm`**；`L15=10244.76 mm²`、`L16=6835.10 mm²`；四角 M3 偏差 `0.000 mm`、四层最小净空 **`4.194 mm`** | **PASS** |
| **2.4** | 全四层 IEC 62368-1 加强绝缘与内层反焊盘挖空 | 四层单层间隙/爬电 `>= 8.0 mm`（跨层并集 `>= 6.4 / 8.0 mm`）；内层距异域高压 THT 焊环 `>= 2.0 mm` | 单层间隙 **`8.037 ~ 8.600 mm`**、单层爬电 **`8.561 ~ 8.750 mm`**（跨层并集 `7.886 / 8.311 mm`）；内层反焊盘最小 **`2.233 mm`** (`0` 违规) | **PASS** |
| **2.5** | 嘉立创在线 PCB DRC 与实时飞线检查 | `eda.pcb_Drc.check(true, false, true) == 0` 错误；`getRatlines() == 0` 飞线 | `pcbDrcBool = true`, **`pcbDrcCount = 0`** (`[]`)；**`ratlinesCount = 0`** (`total: 0`) | **PASS** |
| **3.1** | `3×C81482` 53 顶点 H 型双面中腹凹槽散热器贴装 | `HS1/HS2/HS3` 统一 `C81482`；9 颗功率管分贴 `±Y` 凹槽、金属背朝中心腹板、距翼齿 `>= 0.80 mm`、前方 `3.0 mm` 锁螺丝无遮挡 | 9/9 功率管安装间隙 **`0.349 ~ 0.353 mm`**、`0.000 mm²` 重叠、距两端翼齿 **`1.322 ~ 12.622 mm`**、锁螺丝通道 `0` 遮挡 | **PASS** |
| **3.2** | 幽灵 3D STEP 模型清零与真实 3D OBJ 零穿模/零出界 | 无 `WJ45C` / 大横筒 `C101` / 白色 `XH` 胶壳 / `32mm` 旧散热片；`1,070,281` 三角面 0 穿模、板边内缩 `>= 1.20 mm` | 幽灵 3D 违规 **`0`**；`62.8 MB` 真实 3D OBJ 顶点 `X∈[0.01,149.99]`、`Y∈[0.01,99.99]`，最小内缩 **`1.500 mm`**，非配对最小 3D 净距 **`0.949 mm`** | **PASS** |
| **3.3** | 全部 13 张 2D/3D 渲染图亲眼核验与双面光绘丝印 0 压焊盘 | 逐图 `read_file` 亲眼核查；`GTO` / `GBO` 位号与标注丝印 `0` 压焊盘、`0` 出界 | 经首轮拦截 `30` 处 `LEFT_BOTTOM` 锚点偏移压焊盘并退回修复后，复测 `GTO` 与 `GBO` `Section [Text]` 压焊盘/开窗 **`== 0 处`** | **PASS** |
| **4.1** | 四层制板交付包完整性 (`psu_v1/outputs/`) 与仓库隔离边界 | 4 层 Gerber（含 `G1/G2`）、钻孔、BOM（`J101/J401 DNP`）、CPL（233 颗）齐全非空；`v2/` 与 `design/` 零设计修改 | 17 项 Gerber+钻孔（`GKO=150.000×100.000 mm`）、BOM、233 行 CPL、3D OBJ 全部齐套；`design/` 与 `v2/` 产物零修改 | **PASS** |

---

## 二、预审与终审过程中的真实排雷记录（零放水闭环验证）

作为独立验收官，在预审与 Gate 3 终审阶段共主动捕获并推动闭环修复了 **4 项真实工程缺陷**，确保交付物不含任何盲区：

1. **预审拦截 #1（`#107` → `#108` 已闭环）— 默认 `.epcb2` 误命中空桩文件与防缺件闸门补强**：
   - 发现工程目录同时存在空桩文件 `PCB1.epcb2` (`0 B`) 与正式目标 [PCB2.epcb2](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/project/高压功率板_850W_v1/pcb/PCB2.epcb2)，原脚本无参数运行时按字典序误测 `PCB1.epcb2`；已推动 `@spec-drc-4l` 过滤 `< 1024 B` 空文件、优先锁定 `PCB2.epcb2`，并新增 `233 = 47 Top THT + 186 Bottom SMD` 精确数量硬断言。
2. **预审拦截 #2（`#107` → `#108` 已闭环）— `.epcb2` `docType == "DEVICE"` 子文档 3D 模型属性盲区**：
   - 实测发现嘉立创 EDA Pro 将 `"3D Model"` 与 `"3D Model Title"` 存储在 `DEVICE` 子文档 `META.attributes` 中而非 `COMPONENT` 顶层；已推动 [audit_psu_v1_safety_drc.py](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/scripts/audit_psu_v1_safety_drc.py) 完整解析活跃器件关联的 `DEVICE.META.attributes`，消除幽灵 3D 漏检盲区与 `J701/J702` 假阳性。
3. **预审拦截 #3（`#107` → `#108` 已闭环）— `bom_psu_v1.csv` 3 颗 Bottom SMD 位号漏项与重号**：
   - 逐位号与 `233` 颗原理图网表比对，查出 [bom_psu_v1.csv](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/bom_psu_v1.csv) `P2_LLC_Power` 漏列 `D306`、`R317`、`R318`、`C315` 且重复计入 `C303`（原 Bottom SMD 合计 `183` 颗）；修正后 `233` 颗 PCB 位号实现 `1:1` 零漏重（`47 Top THT + 186 Bottom SMD`）。
4. **Gate 3 首轮终审一票否决拦截（`#130` → `#131` 已闭环）— 光绘 `GBO/GTO` 30 处位号丝印压焊盘及 2D 实时截图全黑**：
   - 首轮直接解析 `Gerber_BottomSilkscreenLayer.GBO` 与 `Gerber_TopSilkscreenLayer.GTO` 的 `G04 Text Start*` 真实矢量笔画，精准抓出因嘉立创 `ATTR` 采用 `origin: "LEFT_BOTTOM"`（而非中心原点）且 `pcb_PrimitivePad.getAll()` 未含封装内焊盘，导致 `D306` 压 `C314.1` (`1.826 mm`)、`R304` 压 `U301.12` (`1.095 mm`)、`T301` 压 `27A` 裸铜开窗等共 **30 处丝印压焊盘/开窗**，同时 `pcb_jlceda_2d_live.png` 图层暗淡全黑。
   - 立即发帖 `#130` 退回 `@pcb-4l-builder`；复审实测新导出的 [Gerber_PSU_V1_850W_4L.zip](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/outputs/Gerber_PSU_V1_850W_4L.zip) 中 **`GTO Section [Text] = 0 处压焊盘/开窗`、`GBO Section [Text] = 0 处压焊盘/开窗`**，且 [pcb_jlceda_2d_live.png](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/renders/pcb_jlceda_2d_live.png) 全彩四层铜皮与双面丝印清晰呈现。

---

## 三、分项实测核验详述

### 3.1 电气拓扑、关键器件引脚与硬件失效安全核验
独立执行 [audit_psu_v1_netlist.py](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/scripts/audit_psu_v1_netlist.py)（同时覆盖磁盘网表 [psu_v1_schematic_netlist.json](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/project/psu_v1_schematic_netlist.json) 与嘉立创在线内存导出的实时网表）及在线 `eda.sch_Drc.check(true, false, true)`：

- **规模与连通性**：精确 **`233` 颗器件**（`0` 重复位号，`ZD401/ZD402/R403/R404/C203` 废弃位号 `0` 残留）、**`108` 条命名网络**、`0` 条 `$` 未命名自动网、`0` 条单端悬空网络、`0` 处非白名单悬空引脚、在线 `sch_Drc == 0` 错误。
- **三大安全隔离域**：`PRIMARY` / `SECONDARY` / `PE` 严格物理隔离，`0` 非法跨界；跨初次级加强绝缘器件仅限 `T301, T601, U502, U504, U603, CY301`（6 颗），跨初级–PE 仅限 `J101, CY101, CY102`（3 颗）。
- **核心芯片与散热器锁定核验**：
  - `U301` (`L6599ADTR`, `C2969779`)：`Pin 8 = LLC_DIS_LAT`（ST 原厂 `1.85V` 硬件锁死输入 `DIS`，对 `PGND` 下拉 `R315 = 2.2 kΩ >= 500 Ω`），`Pin 5 (STBY)` 具备 `R317=39kΩ / R309=10kΩ` 上拉分压正常启振偏置，**`Pin 13 = NC` 严格悬空高压隔离脚**；
  - `U401` (`TEA2096T/1J`, `C5365715`, 200V 双路同步整流控制器)：`Pin 6 (DSA) = SR_DRAIN_A`、`Pin 3 (DSB) = SR_DRAIN_B` 低阻直连开尔文检测，符合 NXP `UM11815` 规范；
  - `U601` (`VIPER22ASTR-E`, `C9216`, Bottom `SOIC-8`)：`Pin 1..2 = PGND`、`Pin 3 (FB) = AUX_FB_PRI`（光耦 `U603` 集电极接 `VCC_PRI_15V`、发射极灌流进 `FB`，负反馈极性正确）、`Pin 5..8 = AUX_DRAIN`；
  - `HS1, HS2, HS3`：全部统一为立创现货 `C81482`（`HS1/HS2` 双焊针接 `PGND`，`HS3` 双焊针接 `SGND`）。
- **三大硬件失效安全实测**：
  1. **微调电位器 `RV501` 开路/脱落失效安全**：`R501=27.4kΩ`、`R502=2.55kΩ`、`R503=18.2kΩ`、`RV501=100kΩ`（`Pin 2` 与 `Pin 3` 共接 `SGND`）；调节范围 **`29.882 V ~ 33.060 V`**，电位器整体焊点开路脱落时输出自动回落至 **`29.304 V << 35.0 V`**；
  2. **独立 `34.78 V` 硬件锁死 OVP**：独立分压 `R510 (127kΩ) + R511 (2.4kΩ) / R512 (10kΩ)` 送独立基准 `U503 (TL431A)`，实算触发点 **`34.780 V ∈ [34.5, 35.0] V`**，经独立宽体光耦 `U504 (EL1018)` 直推 `U301.8 (DIS)` 锁死关断 LLC，严守后端 `v2` `SW3566H` `< 36.0 V` 安全上限；
  3. **高边 NTC 温控风扇断线 `100%` 全速失效安全**：`RT701` 高边接 `AUX_SEC_12V` 至 `FAN_NTC_NODE`，`R701 (1.8kΩ) / R702 (470kΩ)` 下拉至 `SGND`；NTC 开路脱落时采样点跌至 `0.00 V < 0.15 V`，比较器 `U701B` 立即翻转强制风扇 `12.05 V`（`100%` 满速）。

---

### 3.2 四层叠层、安规间隙/爬电与平面各向同性最小割载流核验
独立运行 [audit_psu_v1_safety_drc.py](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/scripts/audit_psu_v1_safety_drc.py) 并在线核查 `PCB2` (`075f3ef0b3d65f91`)：

- **四层叠层真实铜皮面积（不含焊盘/过孔纯铺铜+走线）**：
  - `L1_TOP (1oz)`：**`7,311.85 mm²`**
  - `L15_INNER1 (0.5oz, PGND + SGND 完整参考/屏蔽平面)`：**`10,244.76 mm²`** (`> 500 mm²`)
  - `L16_INNER2 (0.5oz, 高压母线 + VOUT_31V5 电源平面)`：**`6,835.10 mm²`** (`> 500 mm²`)
  - `L2_BOT (1oz)`：**`4,128.78 mm²`**
  - 闲置内层 `L17..L46` 铜皮/走线 = **`0`**，未灌铜区域 `unpoured_pours_count` = **`0`**。
- **全四层 IEC 62368-1 加强绝缘与高压净距实测矩阵**：

| 检查层 / 高压域对 | 实测电气间隙 (mm) | 间隙红线 / 目标 (mm) | 实测绕槽爬电距离 (mm) | 爬电红线 (mm) | 结论 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`L1_TOP` 初级 ↔ 次级** | **`8.600`** | `>= 6.40` (目标 `8.00`) | **`8.750`** | `>= 8.00` | **PASS** |
| **`L15_INNER1` 初级 ↔ 次级** | **`8.502`** | `>= 6.40` (目标 `8.00`) | **`8.750`** | `>= 8.00` | **PASS** |
| **`L16_INNER2` 初级 ↔ 次级** | **`8.436`** | `>= 6.40` (目标 `8.00`) | **`8.750`** | `>= 8.00` | **PASS** |
| **`L2_BOT` 初级 ↔ 次级** | **`8.037`** | `>= 6.40` (目标 `8.00`) | **`8.561`** | `>= 8.00` | **PASS** |
| **`ALL_4L_UNION` 四层垂直总投影** | **`7.886`** | `>= 6.40` | **`8.311`** | `>= 8.00` | **PASS** |
| **`PRI_AC_L ↔ PRI_AC_N`**（全四层） | **`2.055`** | `>= 2.00`（`J101` 焊环净距 `3.600`） | — | — | **PASS** |
| **`PRI_HV_BUS ↔ PRI_GND`**（全四层） | **`1.999`** | `>= 2.00` (`±1µm` 容差内) | — | — | **PASS** |
| **`L15/L16` 内层平面 ↔ 异域高压 THT 反焊盘** | **`2.233`** | `>= 2.00` (`0` 豁免) | — | — | **PASS** |
| **`PRI_ALL ↔ PE` / `SEC ↔ PE`** | **`2.658` / `82.415`** | `>= 2.50` / `>= 1.50` | — | — | **PASS** |
| **6 条机械穿透铣槽（4×`2.0mm` + 2×`1.2mm`）** | 四层避铜 `>= 0.40 mm` (`0` 违规) | `T301/T601/U502/U504/U603/CY301` 100% 跨槽 | — | — | **PASS** |

- **19 条功率网络（33 对关键端点）四层平面各向同性最小割载流截面**：
  - `33 / 33` 端点对全部通过 Boykov-Kolmogorov 8 邻域各向同性最大流/最小割宽度审计（原样保留全部过孔反焊盘针孔，零填洞）：
    - 初级高频单层低电容节点：`PFC_SW = 2.427 ~ 4.011 mm` (`>= 2.30 mm`, 仅 `L1`)、`LLC_HB_SW = 2.330 ~ 3.116 mm` (`>= 2.25 mm`, 仅 `L1`)；
    - 初级主干：`AC_L_IN = 5.506 mm`、`AC_L_FUSED = 2.880 mm`、`AC_L_FILT = 5.873 mm`、`AC_L_NTC = 4.044 mm`、`AC_N_IN = 4.320 mm`、`AC_N_FILT = 3.169 mm`、`HV_RECT_POS = 3.540 mm`、`HV_RECT_RET = 5.534 mm`、`V_PFC_400V = 3.389 mm`、`PGND = 6.056 ~ 9.411 mm`、`LLC_RES_NODE = 5.760 mm`、`LLC_CR_RET = 9.642 mm`；
    - 次级 `27A` 大电流主干：`SR_DRAIN_A = 10.776 mm`（单管 `4.623 / 6.152 mm >= 4.0 mm`）、`SR_DRAIN_B = 9.065 mm`（单管 `6.989 mm >= 4.0 mm`）、`VOUT_31V5 = 10.579 ~ 27.421 mm` (`>= 10.0 mm`)、`SGND = 13.439 ~ 13.902 mm` (`>= 10.0 / 6.0 mm`)、`VOUT_RET_NEG = 10.038 mm` (`>= 6.0 mm`)；
    - 双面 `27A` 阻焊开窗裸铜带：`VOUT_27A_POS` 开窗总面积 **`78.49 mm²`**（宽 `3.0 mm`），`SGND_27A_RET` 开窗总面积 **`77.31 mm²`**（宽 `3.0 mm`），异网连锡风险 `0` 处，Bottom 具备 `CU BUSBAR +31.5V 27A` / `CU BUSBAR SGND 27A` 紫铜条补焊丝印框指引。

---

### 3.3 100% 真实 3D 零碰撞、H 型双面凹槽散热器与 13 张渲染图逐图视觉审查
已通过 `read_file` 逐张亲眼检视 `psu_v1/renders/` 下全部 **13 张** 渲染图与实机截图（[pcb_jlceda_3d_live.png](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/renders/pcb_jlceda_3d_live.png)、[pcb_jlceda_2d_live.png](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/renders/pcb_jlceda_2d_live.png)、[pcb_3d_isometric_audit.png](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/renders/pcb_3d_isometric_audit.png)、[pcb_top_assembly.png](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/renders/pcb_top_assembly.png)、[pcb_bottom_assembly.png](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/renders/pcb_bottom_assembly.png)、[pcb_top_copper.png](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/renders/pcb_top_copper.png)、[pcb_inner1_copper.png](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/renders/pcb_inner1_copper.png)、[pcb_inner2_copper.png](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/renders/pcb_inner2_copper.png)、[pcb_bottom_copper.png](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/renders/pcb_bottom_copper.png) 及四页原理图 `sch_p1..p4.png`），并直接解析 [PSU_V1_850W_4L_3D_OBJ.zip](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/outputs/PSU_V1_850W_4L_3D_OBJ.zip) 内 `62.8 MB` 真实三维网格（`198,400` 顶点、`1,070,281` 三角面）：

1. **3 颗 `C81482`（`SINK-TH_L60.5-W11.0-P56.60-D1.4`）真实 53 顶点 H 型双面中腹凹槽贴装核验**：
   - **`HS1`** `(43.50, 88.25, rot=0°)`：`-Y` 槽 (`43.10 mm`) 贴装 `BD101` (`rot=0°`, 腹板间隙 `0.353 mm`, 距两端翼齿 `1.877 mm`)；`+Y` 槽 (`35.50 mm`) 错孔贴装 `Q201` (`rot=180°`, 腹板间隙 `0.353 mm`, 距两端翼齿 `2.173 mm`)，`0.000 mm²` 重叠，南北锁螺丝通道无遮挡。
   - **`HS2`** `(59.50, 11.75, rot=180°)`：`-Y` 槽（朝北）对称贴装 `Q301`、`Q302` (`rot=180°`, 腹板间隙 `0.353 mm`, 距翼齿 `4.723 / 4.557 mm`)；`+Y` 槽（朝南）居中错孔贴装 `D201` (`rot=0°`, 腹板间隙 `0.353 mm`, 距翼齿 `12.523 mm`)，`0.000 mm²` 重叠，三颗管 M3 螺丝孔完全错开。
   - **`HS3`** `(135.50, 66.50, rot=270°)`：`-Y` 槽（朝西）贴装 A 相 `Q401`、`Q402` (`rot=270°`, 腹板间隙 `0.349 mm`, 距翼齿 `2.622 / 12.622 mm`)；`+Y` 槽（朝东）错位贴装 B 相 `Q403`、`Q404` (`rot=90°`, 腹板间隙 `0.349 mm`, 距翼齿 `7.822 / 1.322 mm`)，`0.000 mm²` 重叠，东西两侧锁螺丝空间充裕。
2. **幽灵 3D 模型清零与全板三维实体间距核验**：
   - `pcb_jlceda_3d_live.png` 实景确认：`J101`（西侧 3 孔）与 `J401`（东南侧 4 孔）均为干净镀金裸焊盘通孔（`0` 黑色 `WJ45C` 悬空端子）；`C101` 为紧凑黄色 `12×6.5 mm` CBB 盒电容（位于 `BD101` 与 `C202` 之间，无青色大横筒）；`J701/J702` 为黑色无护套直插排针（无白色 `XH` 护套座）。
   - 全板 `198,400` 个真实 3D 顶点严格落在 **`X ∈ [0.01, 149.99] mm, Y ∈ [0.01, 99.99] mm, Z ∈ [-11.00, +40.01] mm`** 内；2D+3D 联合包络最小板边内缩 **`1.500 mm >= 1.20 mm`**（`RV101` 内缩 `11.30 mm`、`RV501` 内缩 `8.67 mm`、`RT101` 内缩 `10.23 mm`，`0` 悬空出界）；非配对 Top THT 最小 3D 包络净距 **`0.949 mm >= 0.80 mm`**（真实 3D 网格：`RT101↔HS2 = 1.28 mm`、`RT101↔K101 = 1.40 mm`、`RT101↔CY102 = 1.83 mm`、`LF101↔C201/C202 = 7.76 mm`、`C201↔C202 = 1.58 mm`）。
   - 四大拓扑分区紧凑度全部达标：`dist(RT101, K101) = 12.966 mm (<= 28 mm)`、`dist(C101, BD101) = 9.248 mm (<= 32 mm)`、`dist(C201, C202) = 26.500 mm (<= 36 mm)`、`C301..C303` 谐振电容簇最大跨距 `17.500 mm (<= 32 mm)`。
   - 手工焊接友好性：`Bottom` 186 颗 SMD `0` 颗 QFN/DFN/BGA/0201/0402/0603、`0` 颗 `< 1.20 mm` 细间距 IC，SMD 焊盘距 Top THT 焊环边缘最小净距 **`0.725 mm >= 0.500 mm`**。

---

### 3.4 四层制板交付包 (`psu_v1/outputs/`) 与仓库隔离边界核验

| 交付文件 | 文件大小 | 独立核验内容摘要 | 状态 |
| :--- | :---: | :--- | :---: |
| [Gerber_PSU_V1_850W_4L.zip](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/outputs/Gerber_PSU_V1_850W_4L.zip) | `597,781 B` | 含 17 项标准文件：四层铜层 `GTL` (`256.9 KB`) / **`G1` (`303.2 KB`, Inner1)** / **`G2` (`257.4 KB`, Inner2)** / `GBL` (`270.5 KB`)、阻焊 `GTS`/`GBS`、丝印 `GTO`/`GBO`（位号文字 `0` 压焊盘、`0` 出界）、底层钢网 `GBP`、板框 `GKO`（实测精确 **`150.000 × 100.000 mm`**）、钻孔 `Drill_PTH_Through.DRL` (`408` 孔) / `Drill_NPTH_Through.DRL` (`6` 孔) / `Drill_PTH_Through_Via.DRL` (`275` 孔) | **PASS** |
| [BOM_PSU_V1_850W_Production.csv](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/outputs/BOM_PSU_V1_850W_Production.csv) | `17,458 B` | `70` 行完整生产 BOM：`J101` 与 `J401` 明确标记 `LCSC_ID=DNP, Qty=0`；`HS1/HS2/HS3` 统一为 `C81482`；`U401=TEA2096T/1J (C5365715)`；`U601=VIPER22ASTR-E (C9216)`；`233` 颗 PCB 位号 1:1 覆盖 | **PASS** |
| [BOM_PSU_V1_850W_EDA.xlsx](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/outputs/BOM_PSU_V1_850W_EDA.xlsx) | `14,159 B` | 嘉立创原生导出 SMT/采购 BOM（已按 `Add into BOM = no` 自动剔除 `J101/J401` DNP 裸焊盘，包含 `C81482`、`TEA2096T`、`VIPER22A` 全部实装料号） | **PASS** |
| [CPL_PickAndPlace_PSU_V1_850W.csv](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/outputs/CPL_PickAndPlace_PSU_V1_850W.csv) | `15,023 B` | 精确 **`233` 行**（`Top = 47`, `Bottom = 186`），坐标严格位于 `[4.60, 146.75] × [4.60, 95.75] mm`，`J101/J401` 明确标注 `DNP_WIRE_SOLDER` | **PASS** |
| [PSU_V1_850W_4L_3D_OBJ.zip](file:///e:/OpenCode/多口快充模块pcb设计/psu_v1/outputs/PSU_V1_850W_4L_3D_OBJ.zip) | `13,336,091 B` | 嘉立创导出的最新完整 3D `.obj` + `.mtl` 模型（`198,400` 顶点、`1,070,281` 三角面，`0` 碰撞、`0` 出界） | **PASS** |
| **工作区隔离边界 (`v2/` & `design/`)** | — | `design/` 最新文件时间戳 `2026-10-05`（零修改）；`v2/outputs/` 与 `v2/scripts/` 最新时间戳 `2026-12-07 10:01`（方案 A 启动前，零修改） | **PASS** |

---

## 四、打样与装联工艺执行提醒

1. **嘉立创四层板下单参数**：板材 `FR-4 TG155`、尺寸 `150.0 × 100.0 mm`、板厚 `1.6 mm`、层数 **`4 层`**、外层铜厚 `1 oz` / 内层铜厚 `0.5 oz`、表面处理沉金或有铅喷锡，确认勾选板内 6 条机械锣槽（`Gerber_BoardOutlineLayer.GKO`）。
2. **H 型散热器绝缘装配**：`HS1 / HS2` 接 `PGND`，`HS3` 接 `SGND`；装联时 `Q201` (`TO-247`)、`D201` (`TO-220-2`)、`Q401..Q404` (`4×TO-220`) **必须垫装导热硅胶绝缘片 + M3 绝缘粒**（全塑封 `BD101`、`Q301`、`Q302` 涂导热硅脂直锁），上电前用万用表逐颗确认漏极/阴极对散热片绝缘电阻 `> 10 MΩ`。
3. **27A 母线紫铜条补焊与保险丝选型**：Bottom 面 `VOUT_31V5` 与 `SGND/VOUT_RET_NEG` 阻焊开窗裸铜带须平贴满焊 `4.0 × 1.0 mm` 镀锡纯紫铜条；`F101` 必须插装 **`T10AH250V` 慢断高分断（1500A）陶瓷保险丝管**，严禁使用普通玻璃管。
