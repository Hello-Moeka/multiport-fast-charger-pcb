# 850W 单压 220VAC 转 31.5VDC 高压功率板（`psu_v2`）：独立量产终审与放行报告

- **终审时间**：2026-12-09 10:49
- **审计身份与独立性声明**：`verifier`（纯只读独立量产审计员，全程未修改任何 `.esch2`、`.epcb2`、`outputs/` 或 `V2_CHANGE_MANIFEST.json` 设计源文件；所有电路仿真阻容值直接从终版网表 [psu_v2_schematic_netlist.json](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/project/psu_v2_schematic_netlist.json) 实时提取反演，所有钻孔/四层安规/盘中孔/丝印均直接解析终版 [Gerber_PSU_V2_850W_4L.zip](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/Gerber_PSU_V2_850W_4L.zip) 并与 [PCB2.epcb2](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/project/高压功率板_850W_v2/pcb/PCB2.epcb2) 双重交叉验证）
- **自动化终审脚本**：[audit_psu_v2_independent.py](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/scripts/audit_psu_v2_independent.py)（已在 `psu_v1` 上完成反向回归验证，100% 精准检出原报告全部 7 项 P0、4 项 P1 与 P3 缺陷；并在本轮初审中额外拦截 10 项 Post-Route 四层功率载流断颈与 400V 高压净距 P0 隐患，推动返修闭环后全量复审清零）
- **审计覆盖交付物**：
  - 工程源码：[P1_EMI_PFC.esch2](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/project/高压功率板_850W_v2/sch/Schematic2/P1_EMI_PFC.esch2)、[P2_LLC_Power.esch2](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/project/高压功率板_850W_v2/sch/Schematic2/P2_LLC_Power.esch2)、[P3_SR_Output_OVP.esch2](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/project/高压功率板_850W_v2/sch/Schematic2/P3_SR_Output_OVP.esch2)、[P4_Aux_Fan_Ctrl.esch2](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/project/高压功率板_850W_v2/sch/Schematic2/P4_Aux_Fan_Ctrl.esch2)、[PCB2.epcb2](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/project/高压功率板_850W_v2/pcb/PCB2.epcb2)、[psu_v2_schematic_netlist.json](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/project/psu_v2_schematic_netlist.json)
  - 制造包（`psu_v2/outputs/` 全部 7/7）：[Gerber_PSU_V2_850W_4L.zip](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/Gerber_PSU_V2_850W_4L.zip)、[BOM_PSU_V2_850W_EDA.xlsx](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/BOM_PSU_V2_850W_EDA.xlsx)、[BOM_PSU_V2_850W_Production.csv](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/BOM_PSU_V2_850W_Production.csv)、[CPL_PickAndPlace_PSU_V2_850W_RAW.xlsx](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/CPL_PickAndPlace_PSU_V2_850W_RAW.xlsx)、[CPL_PickAndPlace_PSU_V2_850W.csv](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/CPL_PickAndPlace_PSU_V2_850W.csv)、[CPL_PickAndPlace_PSU_V2_850W_Bottom_SMT.csv](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/CPL_PickAndPlace_PSU_V2_850W_Bottom_SMT.csv)、[PSU_V2_850W_4L_3D_OBJ.zip](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/PSU_V2_850W_4L_3D_OBJ.zip)
  - 规格与仿真文档：[DESIGN_SPEC_PSU_V2.md](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/DESIGN_SPEC_PSU_V2.md)、[MAGNETICS_WINDING_SPEC_V2.md](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/MAGNETICS_WINDING_SPEC_V2.md)、[V2_CHANGE_MANIFEST.json](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/V2_CHANGE_MANIFEST.json)、[SIMULATION_REPORT_PSU_V2.md](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/sim/SIMULATION_REPORT_PSU_V2.md)

---

## 一、独立终审总体结论

> [!TIP]
> **量产放行判定：✅ 100% PASS（GO FOR PRODUCTION — 满足嘉立创 4 层打样、Bottom 单面 SMT 贴片及 850W/27A 满载联调放行条件）**
> 经零盲区 5 大终审模块全量硬校验（含 `ngspice-42` 实网表反演、RS-274X Gerber/Excellon 直接解析、四层 33 项大电流载流瓶颈最大流求解、全四层高压净距/内层反焊盘审计及 11 张渲染图人工目检）：`psu_v1` 遗留的全部 **7 项 P0 致命缺陷、4 项 P1 工程隐患、3 项 P2 建议、1 项 P3 时间戳/膨胀问题**，以及 v2 额外发现的 **5 颗 `10V` MLCC 跨 `15V/12.2V` 隐患** 与 **初审拦截的 10 项 Post-Route 载流/400V 净距缺陷** 均已 100% 闭环清零（**`total_failures = 0`**）。

| 终审模块 | 对应验收红线 | 终版实测核心结果 | 判定 |
| :--- | :--- | :--- | :---: |
| **项 1：全量器件耐压与选型穷举** | P0-1 / P0-2 / 238 颗全检 | `RV101=C8852` (`14D471K`, `300VAC`)；`C211=C696256` (`1812 630V`, 焊盘净距 `3.10mm≥2.0mm`)；`C204/306/415/607/705=C15850` (`25V`)；`R317/R309` 彻底删除；238 颗三表料号 `0` 差异 | **✅ PASS** |
| **项 2：独立 `ngspice-42` 网表反演** | P0-3 / P0-4 / P0-5 / 三大失效安全 / P1-1 | `VIPER22A` `334.18ms` 起振（谷值 `14.253V>>8V`，稳态 `15.208V`/`VCC 14.652V`）；`K101`（`2N7002`）`41.5ms` 突破 `9V`、稳态 `11.937V/33.16mA`；`ISEN` 空载 `0.226V`/满载 `0.672V`/OCP `1.003V`/短路 `2.423V` + `ZD301 5.1V`；$f_{\min}=73.73\text{kHz}>65.77\text{kHz}$ (`+6.62°` 感性)；空载 Burst `31.618V`（峰值 `31.819V<<34.78V`）；三大失效安全 0 回归 | **✅ PASS** |
| **项 3：磁件封装与 3D 散热器几何** | P0-6 / `3×C81482` / 0 碰撞 | `T301` 排距 `35.50mm` + `4×Ø3.20/Ø5.80mm` 利兹大孔；`L301` 排距 `25.40mm` (`6+6P` 12 针)；`L201(21.0×37.5mm)` 距 `C201/C202/T301 = 1.80/1.80/1.75mm ≥ 1.50mm`；`3×C81482` 与 9 颗功率管 `0.000mm²` 干涉（腹板 `0.349~0.353mm`、翼齿 `1.322~12.622mm`） | **✅ PASS** |
| **项 4：Gerber 直解安规/盘中孔/丝印/极性/载流** | P0-7 / 四层安规 / P1-3 / 丝印 / 极性 / 四层载流 | `Drill_NPTH_Through.DRL` 仅 4 角 `Ø3.20mm M3` 孔（西侧 `(4.6,32)/(4.6,70)` `Ø3.5mm` 残孔清零）；Gerber 四层初次级净距 `GTL=8.018 / G1=8.078 / G2=8.537 / GBL=8.100 mm`（全部 `≥8.0mm`）；盘中孔 `=0`、擦碰 `=0`、Gerber VIP `=0`；`GTO(3170画)/GBO(10142画)` `0` 压焊盘；全极性引脚（含 `U505/D602A/D602B/ZD301/D306/Q601/C613`）`0` 反接；四层高压净距/反焊盘/33 项功率载流瓶颈 `0` 违规 | **✅ PASS** |
| **项 5：P1 升级、制造包清洗与时间戳门禁** | P1-1 / P1-2 / P1-4 / P3 | `U505=OPA2197IDR` (`36V`, `Vos≤100µV`, `±0.20A`) 且 `R518/R520` 距分流器 `3.90/3.18mm` 开尔文走线直达；`C201/C202=C3724881` (`270µF/450V`, `1.62A@120Hz≥1.5A`)；`Production.csv` 104 行 100% 展开 238 位号、`C601/C602` 独立；`F101=C3131`；定制磁件料号为空；`RAW.xlsx` 有效；`CPL` 剔除 `J101/J401`（236 行）；`Bottom_SMT.csv` 精确 190/190；`PCB2.epcb2` 瘦身 `4.085 MB`（`0` 墓碑、`2268` 走线），全部 7 份制造包晚于 `PCB2.epcb2` `+143.4s ~ +146.9s` | **✅ PASS** |

---

## 二、五大终审模块第一性原理核验实证

### 2.1 项 1：P0-1 / P0-2 及全板 238 颗器件耐压与选型穷举

- **全板规模与三表一致性**：扫描 [PCB2.epcb2](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/project/高压功率板_850W_v2/pcb/PCB2.epcb2) 全部 **`238` 颗活跃器件**（`Top THT = 48`、`Bottom SMD = 190`、`0` 颗反面乱放、`0` 颗 QFN/DFN/0402/0603），并与 [BOM_PSU_V2_850W_EDA.xlsx](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/BOM_PSU_V2_850W_EDA.xlsx) 及 [BOM_PSU_V2_850W_Production.csv](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/BOM_PSU_V2_850W_Production.csv) 逐颗比对，`232` 颗立创采购件料号三方一致性误差 **`= 0`**，`4` 颗定制磁件（`T301 / L301 / L201 / T601`）料号均留空，`2` 颗直焊裸焊盘（`J101 / J401`）均标记 DNP。
- **P0-1 (`RV101`)**：已由 `C78352 (470KD14, 30VAC)` 替换为 **`C8852` (`14D471K`, `423~517V`, 额定 `300 VAC / 385 VDC`)**，三表完全一致。
- **P0-2 (`C211`)**：已从 `C49678 (50V 0805)` 拆出并替换为 **`C696256` (`1812B104K631NT`, `100nF / 630VDC / C1812`)**，直接在 `PCB2.epcb2` 实测两焊盘边缘净距为 **`3.100 mm ≥ 2.000 mm`**。
- **额外隐性过压消除**：全板 `≥ 10 V` 电压轨电容穷举核验确认，`15V / 12.2V` 轨上的 5 颗 `10µF 0805`（`C204 / C306 / C415 / C607 / C705`）均已升级为三星 **`C15850` (`10µF / 25V`)**，全板无任何低压器件跨接高压或超额工作。
- **废弃器件清理**：`R317`、`R309` 已从原理图、网表、PCB 与 BOM 中 100% 清除。

### 2.2 项 2：P0-3 / P0-4 / P0-5 及三大失效安全回归（独立 `ngspice-42` 反演实测）

所有电阻、电容、器件型号均由 [audit_psu_v2_independent.py](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/scripts/audit_psu_v2_independent.py) 直接从 [psu_v2_schematic_netlist.json](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/project/psu_v2_schematic_netlist.json) 自动提取并独立搭建 `ngspice-42` 网表反演：

| 独立反演用例 | 网表实提参数 | 独立 `ngspice-42` 实测数据 | 验收判据 | 结论 |
| :--- | :--- | :--- | :--- | :---: |
| **P0-3 `VIPER22A` 冷启动与隔离** | `U601.4=VDD_VIPER` (`C613=22µF + C614=0.1µF`)，`D602A/D602B=ES1J`，`R615=10Ω` 供 `VCC_PRI_15V (120.3µF)`，`RT301=100kΩ / R318=1.8kΩ` | `t_start = 334.18 ms` 起振；起振后 `VDD_VIPER` 最低谷值 **`14.253 V >> 8.0 V (VDDoff)`**；稳态 `VDD_VIPER = 15.208 V`、`VCC_PRI_15V = 14.652 V`；25°C OTP 漏流 `0.145 mA`、95°C `V(DIS)=2.677V ≥ 1.85V` | 起振 `>14.5V`、不跌破 `8V`、OTP 正常 | **✅ PASS** |
| **P0-4 `K101` 继电器驱动** | `R610=33kΩ`, `C610=4.7µF`, `R611=10kΩ`, `R614=47kΩ`, `R612||R613=80Ω`, `Q601=2N7002 (C8545)` | 建立后 `41.5 ms` 达 `9.0 V` 吸合；稳态线圈 **`11.937 V / 33.16 mA`**，`Q601` 导通压降 `V_DS = 0.060 V` | 延迟吸合、稳态 `≈12V` 深度饱和 | **✅ PASS** |
| **P0-5A `L6599AD ISEN` 保护** | `R316=8.2Ω`, `R319=100Ω`, `C311=1nF`, `C312=1nF`, `ZD301=BZT52C5V1 (5.1V)` | 空载 **`0.226 V`**（`<<0.8V`）、27A 满载 **`0.672 V`**（`<0.74V`）、31.4A OCP **`1.003 V`**（触发 `0.8V` OCP1）、硬短路 **`2.423 V`**（触发 `1.5V` 锁死且受 `ZD301` 5.1V 钳位） | 全工况梯度正确且 `<5.5V` 钳位 | **✅ PASS** |
| **P0-5B `L6599AD RFMIN` ZVS** | `R305=13.7kΩ`, `C309=330pF`, `Cr=99nF` | $f_{\min} = \mathbf{73.73\text{ kHz}} > 65.77\text{ kHz}$ (31.4A OCP 零相位边界)；31.4A OCP 下 $Z_{\text{in}}$ 相位 **`+6.62°`**（严格感性 ZVS） | $f_{\min} > 65.8\text{ kHz}$ 感性区 | **✅ PASS** |
| **P0-5C `STBY` 空载 Burst** | 删 `R317/R309`，`R306A=2.7kΩ`, `R306B=2.0kΩ`, `C310=1nF` | 空载光耦饱和 `V(STBY)=0.954 V < 1.25 V` 自动切入 Burst Mode；400V 空载（仅 `4.15kΩ` 内负载）闭环稳态 **`31.618 V`**（峰值 **`31.819 V << 34.78 V` OVP**） | 空载 `~31.5V` 不触发 OVP | **✅ PASS** |
| **三大失效安全回归** | `R501/502/503/RV501`、`R510/511/512/R315=10k`、`RT701/R701` | `RV501` 动臂短接，调压 `29.882~33.060 V`，开路回落 **`29.304 V`**；独立 OVP 阈值 **`34.780 V`**（`R315=10kΩ≥500Ω`）；`RT701` 断线 `V(NTC)=0.0002 V`，风扇立即满速 **`12.017 V`** | 0 回归 | **✅ PASS** |
| **P1-1 次级 OCP 精度** | `U505=OPA2197IDR (36V, Vos_max=0.1mV)`, `R410||R411=0.50mΩ` | 运放失调折算电流误差由 v1 的 `±14.0 A` 降至 **`±0.20 A`**（提升 70 倍） | `≤ ±1.5 A` | **✅ PASS** |

### 2.3 项 3：P0-6 定制磁件封装与 `3×C81482` 3D 散热器真实几何核验

直接从 [PCB2.epcb2](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/project/高压功率板_850W_v2/pcb/PCB2.epcb2) 提取焊盘坐标、孔径与 53 顶点非凸 H 型散热器截面进行真值几何核算：

- **`T301` (`PQ3535` 6+6P + 4 颗次级利兹飞线大孔)**：12 颗骨架针排距实测精确为 **`35.500 mm`**（目标 `35.50 mm`），额外配置 **4 颗次级直焊大孔**（钻孔均为 **`Ø3.20 mm`**、焊环均为 **`Ø5.80 mm`**），完全适配 `3 束 × (0.10mm × 200 股)` 利兹线直接穿焊。
- **`L301` (`PQ2620` 6+6P)**：12 颗通孔焊盘双排排距实测精确为 **`25.400 mm`**（目标 `25.40 mm`），彻底取代 v1 的 2 孔错误封装，提供四角刚性机械固定。
- **`L201` (`CS330060-H15` 绕线成品外廓 `21.0 × 37.5 mm`)**：实测外廓边界 `[63.75, 22.50, 84.75, 60.00] mm`，距 `C201 (Ø25.4mm)` **`1.800 mm`**、距 `C202 (Ø25.4mm)` **`1.800 mm`**、距 `T301 (38.0×36.0mm)` **`1.750 mm`**（全部 `≥ 1.50 mm` 且 `0.000 mm²` 重叠）。
- **`3× C81482` H 型双面凹槽散热器与 9 颗功率管**：`HS1 (BD101 / Q201)`、`HS2 (Q301, Q302 / D201)`、`HS3 (Q401, Q402 / Q403, Q404)` 全部 `0.000 mm²` 重叠，中心腹板间隙 **`0.349 ~ 0.353 mm`**，翼齿净距 **`1.322 ~ 12.622 mm`**，方向与前方 3.0mm 锁螺丝通道 100% 合格；全板 Top THT 器件两两净距无碰撞、板边内缩无越界。

### 2.4 项 4：终版 Gerber 直解安规、零盘中孔、丝印、极性及中段返修闭环记录

1. **P0-7 板边残孔彻底清零（直解 `Drill_NPTH_Through.DRL`）**：仅包含 4 个标准四角 M3 `Ø3.20 mm` 安装孔（四角净空最小 **`4.194 mm ≥ 4.000 mm`**），v1 西侧残留的 `(4.60, 32.00)` 与 `(4.60, 70.00)` 两个 `Ø3.50 mm` NPTH 危险孔已 100% 清零（`unexpected_npth_holes = 0`）。
2. **四层初次级加强绝缘（`PCB2.epcb2` 与终版 Gerber 四铜层双重交叉实测）**：
   - `L1 Top` / `Gerber_TopLayer.GTL`：**`8.018 mm`**（`≥ 8.00 mm`）
   - `L15 Inner1` / `Gerber_InnerLayer1.G1`：**`8.078 mm`**（`≥ 8.00 mm`）
   - `L16 Inner2` / `Gerber_InnerLayer2.G2`：**`8.587 mm` / `8.537 mm`**（`≥ 8.00 mm`）
   - `L2 Bottom` / `Gerber_BottomLayer.GBL`：**`8.100 mm`**（`≥ 8.00 mm`）
   - 配套 6 道机械铣槽（初次级 4 道 `w=2.00mm` 铣槽 + AC 输入 2 道 `w=1.20mm` 铣槽），沿面爬电距离均 `≥ 8.457 mm ≥ 8.00 mm`。
3. **P1-3 零盘中孔门禁（`PCB2` + `Drill_PTH_Through_Via.DRL` vs `GBP` 双重校验）**：`epcb2_drill_in_smd_pad = 0`、`epcb2_ring_touch_smd_pad = 0`、`gerber_via_in_gbp_pad = 0`（嘉立创 4 层标准普通“过孔盖油”即可可靠贴焊，无需加价树脂塞孔）。
4. **Gerber 丝印 `GTO / GBO` 0 压焊盘**：直接解析 `Gerber_TopSilkscreenLayer.GTO`（`3,170` 条文本矢量笔画）与 `Gerber_BottomSilkscreenLayer.GBO`（`10,142` 条文本矢量笔画），压在任意元件焊盘或 27A 阻焊裸铜开窗上的文本块数为 **`0` / `0`**。
5. **全极性引脚物理丝印级交叉核验（0 反接）**：除复核全部既有 IC/MOS/TL431/桥堆/电解电容外，专项拆解了 `PCB2.epcb2` 内封装局部丝印阴极线与焊盘坐标：
   - **`D602A / D602B`**（`C7428234`, `SMA-RD`）：阴极线在 `-X` 侧对应 `Pad 1 (-2.20, 0)`，分别正确接 `VDD_VIPER` 与 `AUX_PRI_RECT`；`Pad 2 (+2.20, 0)` 阳极共接 `AUX_PRI_AC`；
   - **`ZD301`**（`C42441812`, `SOD-123-FD`）：丝印二极管箭头指向 `+X` 侧阴极线对应 `Pad 2 (+1.70, 0)`，正确接 `LLC_ISEN`；`Pad 1 (-1.70, 0)` 阳极接 `PGND`；
   - **`D306`**（`C2099`, 初级 OTP）：`Pad 1(K) -> LLC_DIS_LAT`、`Pad 2(A) -> PRI_OTP_DIV` 未回归；
   - **`U505`**（`C139363`, `OPA2197IDR`）、**`Q601`**（`C8545`, `2N7002`, `1=G/2=S/3=D`）、**`C613`**（`C432364`, `1(+)=VDD_VIPER, 2(-)=PGND`）全部 100% 正确。
6. **中段独立审计拦截与闭环返修记录（关键把关成果）**：
   - 本轮首审中，独立脚本在项 4.6 捕获了 10 项 Post-Route P0 隐蔽缺陷（`LLC_RES_NODE` 与 `LLC_HB_SW` 等 8 条大电流走廊被 FreeRouting 信号线/过孔割断或仅靠 `0.30~0.35mm` 细线连通，以及 `V_PFC_400V / LLC_RES_NODE / AC_L_NTC` 4 处四层高压对低压/地净距仅 `0.35~0.69mm < 2.00mm`）。
   - 经打回 `pcb-layout` 重构功率走廊护栏、完成 4 层安全重布线与 `L15/L16` 反焊盘重挖，并由 `sch-eda` 无脏写重导终版 7 份制造包与 7 张铜皮渲染图后，复审实测 **33/33 功率载流走廊、四层高压净距（`≥2.0mm`）与内层反焊盘（`≥2.0mm`）全部 0 违规 PASS**，且目检新版 [pcb_top_copper.png](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/renders/pcb_top_copper.png)、[pcb_inner1_copper.png](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/renders/pcb_inner1_copper.png)、[pcb_inner2_copper.png](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/renders/pcb_inner2_copper.png)、[pcb_bottom_copper.png](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/renders/pcb_bottom_copper.png) 确认全部主功率通道宽阔连续、内层高压隔离护城河清晰完好。

### 2.5 项 5：P1-1 / P1-2 / P1-4 与 P3 防膨胀及时间戳门禁

- **P1-1 (`U505` + 开尔文引出)**：`U505` 为 TI 36V 轨到轨低失调双运放 **`OPA2197IDR` (`C139363`, `Vos_typ=25µV`)**；`R518`（距分流器 `3.90 mm`）与 `R520`（距分流器 `3.18 mm`）均经独立开尔文感测走线直接引自 `R410/R411`。
- **P1-2 (`C201 / C202` 高纹波主电解)**：已更换为 2 颗红宝石 **`450MXG270MEFCSN25X45` (`C3724881`, `270µF / 450V / 105°C / Ø25×45mm P=10mm`)**，单颗额定纹波 **`1.62 A @ 120Hz ≥ 1.50 A`**（满载 `1.452 A` 留 `+10.3%` 余量）。
- **P1-4 制造包规范性（7/7 全部达标）**：
  - [BOM_PSU_V2_850W_Production.csv](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/BOM_PSU_V2_850W_Production.csv)：UTF-8 BOM 编码，104 行 100% 展开全部 238 颗独立位号，`0` 处 `..` 缩写，`0` 处 `BASIC_SMD` 合并，`C601` 与 `C602` 分行独立，`0` 缺失位号，`0` 无效立创编号；
  - [BOM_PSU_V2_850W_EDA.xlsx](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/BOM_PSU_V2_850W_EDA.xlsx)：有效 XLSX，`F101 = C3131`，`RV101 / C211 / U505 / C201 / C202` 全部精准，定制磁件 `T301 / L301 / L201 / T601` 料号均为空；
  - [CPL_PickAndPlace_PSU_V2_850W_RAW.xlsx](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/CPL_PickAndPlace_PSU_V2_850W_RAW.xlsx)：正确 `.xlsx` 扩展名与 `PK\x03\x04` 有效压缩包头；
  - [CPL_PickAndPlace_PSU_V2_850W.csv](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/CPL_PickAndPlace_PSU_V2_850W.csv)：236 行纯文本 CSV，已彻底剔除 `J101 / J401` DNP 焊盘；
  - [CPL_PickAndPlace_PSU_V2_850W_Bottom_SMT.csv](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/CPL_PickAndPlace_PSU_V2_850W_Bottom_SMT.csv)：精确 **190 行**，与 `PCB2.epcb2` 全部 190 颗 Bottom 贴片件 1:1 完全吻合（`0` 缺失、`0` 多余、`0` Top 件混入）。
- **P3 防膨胀与严格时间戳门禁**：
  - [PCB2.epcb2](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/project/高压功率板_850W_v2/pcb/PCB2.epcb2)：原始与活跃体积均为 **`4.085 MB`**（`≤ 6.0 MB` 活跃上限 / `≤ 15.0 MB` 原始上限），**`0` 条 CRDT 墓碑行**，活跃铜层走线段 **`2,268 ≤ 2,500`**，`mtime = 2026-12-09 10:45:33`；
  - 全部 7 份终版制造包 `mtime = 2026-12-09 10:47:57 ~ 10:48:00`，严格晚于 `PCB2.epcb2` **`+143.37 s ~ +146.89 s`**，彻底杜绝导出后二次脏写。

---

## 三、嘉立创打样下单与首板装联调试放行须知

1. **PCB 制板参数**：4 层板 `150.0 × 100.0 × 1.6 mm`，外层 `1 oz` / 内层 `0.5 oz`，普通“过孔盖油”即可（全板 0 盘中孔）；直接上传 [Gerber_PSU_V2_850W_4L.zip](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/Gerber_PSU_V2_850W_4L.zip)。
2. **单面 SMT 贴片**：若交嘉立创仅贴 Bottom 面 190 颗 SMD，直接上传 [BOM_PSU_V2_850W_Production.csv](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/BOM_PSU_V2_850W_Production.csv)（选 Bottom 贴片项）与 [CPL_PickAndPlace_PSU_V2_850W_Bottom_SMT.csv](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/outputs/CPL_PickAndPlace_PSU_V2_850W_Bottom_SMT.csv)。
3. **定制磁件与手工装联要点**：
   - `T301 (PQ3535)`、`L301 (PQ2620)`、`L201 (CS330060-H15)`、`T601 (EE19 TIW)` 严格按 [MAGNETICS_WINDING_SPEC_V2.md](file:///e:/OpenCode/多口快充模块pcb设计/psu_v2/MAGNETICS_WINDING_SPEC_V2.md) 绕制并全检 `3750 VAC / 60 s` Hi-Pot；
   - `27A` 输出母线在 Top/Bottom 阻焊开窗裸铜区（`90.9 mm² / 66.8 mm²`）满焊镀锡紫铜条或粗镀锡铜线补强；
   - 初级测温 `RT301` 水滴头引线弯折贴靠 `HS2` 时**务必全程套覆铁氟龙（PTFE）耐高温绝缘套管**；
   - 首板空载上电联调配对 `v2` 快充板前，微调 `RV501` 将输出稳态校准于推荐区间 **`30.5 ~ 31.0 VDC`**，并验证 `34.78 V` OVP 锁死与 `RT701` 拔线风扇满速保护动作正常。
