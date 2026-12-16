<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://shieldcn.dev/header/grid.svg?title=Multiport+Fast+Charger+PCB&subtitle=620W+6-Port+Independent+DC+Fast+Charger+%7C+EasyEDA+Pro&align=left&mode=dark" />
    <img alt="Multiport Fast Charger PCB" src="https://shieldcn.dev/header/grid.svg?title=Multiport+Fast+Charger+PCB&subtitle=620W+6-Port+Independent+DC+Fast+Charger+%7C+EasyEDA+Pro&align=left&mode=light" />
  </picture>
</p>

<p align="center">
  基于<strong>嘉立创 EDA 专业版（EasyEDA Pro）</strong>设计的 <strong>620 W 六口完全独立协议直流快充模块</strong>（<code>4× 140 W USB-C</code> + <code>2× 30 W USB-A</code>）与配套 <strong>850 W 前级高压功率电源板</strong>完整硬件工程。
</p>

<p align="center">
  <a href="#硬件规格与核心参数">硬件规格</a> ·
  <a href="#系统供电与功率分配架构">供电架构</a> ·
  <a href="#双板工程与制造文件">双板制造</a> ·
  <a href="#bom-与采购清单">BOM 与采购</a> ·
  <a href="#布局演进与-svg-预览">布局预览</a> ·
  <a href="#安全警告与打板装配须知">安全与装配</a>
</p>

<p align="center">
  <a href="./LICENSE"><img alt="License AGPL-3.0" src="https://shieldcn.dev/github/license/Hello-Moeka/multiport-fast-charger-pcb.svg?variant=secondary" /></a>
  <a href="#硬件规格与核心参数"><img alt="Output 620W 6-Port" src="https://shieldcn.dev/badge/Output-620W%206--Port-52525b.svg?variant=secondary" /></a>
  <a href="#双板工程与制造文件"><img alt="EDA EasyEDA Pro" src="https://shieldcn.dev/badge/EDA-EasyEDA%20Pro-52525b.svg?variant=secondary" /></a>
  <a href="#pcb-叠层与制造规范"><img alt="Layers 6L 100x100mm" src="https://shieldcn.dev/badge/Layers-6L%20100x100mm-52525b.svg?variant=secondary" /></a>
  <a href="#双板工程与制造文件"><img alt="PSU 850W PFC+LLC" src="https://shieldcn.dev/badge/PSU-850W%20PFC%2BLLC-52525b.svg?variant=secondary" /></a>
</p>

> [!WARNING]
> **高功率直流/交流电气安全与打板前复核提示**
> - **无主动防反接保护**：快充板 `v2.0.2` 采用一次性熔断器方案（已取消主动防反接 FET 与支路 eFuse），上电前务必用万用表核对 `J1401`（`XT60PW-M`）正负极极性，**严禁反接**，且避免在无软启动下使用长感性线缆热插拔。
> - **满载强制风冷**：`620 W` 联合满载工况必须配合顶置 `12 V` 主动风冷散热（无风扇仿真板面温升可达 `166.07 °C`）。
> - **打样就绪与量产门禁**：`v2.0.2` 与 `psu_v2_2_1` 均已完成打样前设计审计与 Gerber DFM 校验（`PROTOTYPE READY`），但仍处于待板厂书面叠层 EQ 确认与实物样机示波器/热成像验收阶段（量产签核 `NO-GO`）；`psu_v2_2_1` 含 `220 VAC` 高压市电与 `400 V` PFC 母线，仅限具备高压安全操作资质人员调试。

> [!NOTE]
> **工程基线说明**：本仓库主交付基线为第五次生产前终审定稿的快充板 [`v2.0.2/`](./v2.0.2)（`100 × 100 mm` 6 层板）与配套前级功率板 [`psu_v2_2_1/`](./psu_v2_2_1)（`150 × 100 mm` 4 层板 `850 W`），辅以 [`enclosure_modular/`](./enclosure_modular) 零支撑模块化外壳与 [`激光钢网制造文件/`](./激光钢网制造文件)。早期只读留档与布局迭代过程（如 `98×100 mm` → `98×96 mm` → `96×96 mm` 试排记录）完整保留在 [`v2/`](./v2) 与 [`design/`](./design) 中。

---

## 硬件规格与核心参数

### 快充主板（[`v2.0.2/`](./v2.0.2) 定稿基线）

| 项目 | 实证规格与选型 | 说明与验证依据 |
| --- | --- | --- |
| **直流输入** | `31.5 V DC / 850 W`（`J1401` `XT60PW-M` 公头卧插，`C98732`） | `760 W` 保守包络仿真输入电流 `25.16 A`（日常 `356 W` 工况 `11.82 A`）；配 `2× 470 µF / 63 V`（`C1404/C1405`）+ `2× 2.2 µF / 100 V` |
| **一次输入保护** | 主保险 `F1401`：`Reomax R1245.60`（`60 A / 100 VDC`，`I²t = 2887 A²s`）<br>主 TVS `D1401`：`5.0SMDJ33A`（`5 kW`，`VRWM = 33 V`，`Vc = 53.3 V @ 93.9 A`） | 支路 `JFC2410-2100TS`（`I²t = 270.5 A²s`）相对主干 `F1401` 形成 `10.67×` 选择性熔断比；无主动防反接器件 |
| **USB-C 输出（C1–C4）** | `4× SW3566H`（`U101..U401`，QFN-32，预烧公版固件）<br>单口 `PD3.1 EPR 28 V / 5 A`（`140 W`），支持 PPS / UFCS / DPDM | 合计 `560 W`；每口配 `10 A` 支路保险 `F801..F1101`、`YSPI1050-100M` `10 µH` 电感、`3 mΩ` 采样电阻（`CUM2512-24FR003`）、`100 kΩ NTC` |
| **USB-A 输出（A1–A2）** | `2× SW3516H`（`U501/U601`，QFN-28，`Pin 26 = GND`）<br>单口 `30 W`（合计 `60 W`），支持 QC2/3 / SCP / FCP / AFC / PE2.0 | 联合满载 `620 W`（`4×140 W + 2×30 W`）；每口配 `8 A` 支路保险 `F1201/F1301`、`FCH1365-220M` `22 µH` 电感、`5 mΩ` 采样、`10 kΩ NTC + 2 kΩ` |
| **功率与隔离 MOS** | 统一采用 `18× BSC0702LS-MS`（`60 V`，`DFN-8 5×6`，`C51908845`） | 12 颗同步 Buck 上下管（`Qx01/Qx02`）+ 6 颗输出隔离管（`Qx03` / `Q504, Q604`）；`Drain PAD 8` 距 S/G 引脚 `1.115 mm` |
| **端口 ESD 与连接器** | C 口 `USB4145-03-0070-C`（`48 V / 5 A`）+ `USBLC6-2SC6` + `PESD36VS2UT,215`<br>A 口 `USB-125-W-CU-5A`（`30 V / 5 A`）+ `USBLC6-2SC6` | 6 路完全独立电源与协议通道，无跨口功率互锁；全板 `6` 组 USB 2.0 差分对等长差 `|ΔL| ≤ 0.923 mm` |
| **12 V 风扇辅源** | `U701` `TI LM5163DDAR` + `L701` `33 µH` → `J701`（`B2B-PH-K-S`） | 推荐 `12 V DC / 0.15–0.25 A` 静音高风压风扇，连续电流严控 `≤ 0.30 A`（启动瞬态 `< 0.50 A`） |
| **PCB 与对齐规模** | `100.0 × 100.0 × 1.6 mm` **6 层板**（四角 `R2.20 mm` 圆角）<br>外层 `1 oz` / 内层 `0.5 oz`，过孔塞油，仅顶面贴装（`215` 颗焊接件） | 原理图/PCB/BOM/CPL 对齐 `235` 个位号（含 `20` 个免焊 `TP101..TP405`）；DRC `totalCount = 0`、ERC `0 error`、929 引脚 `0` 短断路 |
| **仿真与热分析** | `ngspice` Miller 耦合：`ls_miller_peak ≤ 0.409 V << 1.25 V`<br>2D 焦耳热（`30 °C` 环温 + `6010` 风扇）：`760 W` 板面最高 `90.99 °C` | `760 W` 整板效率模型计算 `96.48%`（日常 `356 W` 效率 `95.54%`，板面最高 `81.20 °C`）；以实测样机验收为准 |

### 配套高压功率板（[`psu_v2_2_1/`](./psu_v2_2_1)）与模块化外壳（[`enclosure_modular/`](./enclosure_modular)）

- **前级功率板 `psu_v2_2_1`**：`150.0 × 100.0 × 1.6 mm` **4 层板**（`1 / 0.5 / 0.5 / 1 oz`，过孔塞油，`322` 颗过孔，`194` 颗底面 SMT + `55` 颗顶面插件，共 `249` 器件）。面向中国大陆单相 `220 VAC / 50 Hz`（`198.0–235.4 VAC`），采用 `UCC28180DR` CCM PFC + `L6599ADTR` LLC 谐振半桥 + 定制 `T301 PQ3535` 主变压器（`19:3:3`，`Lm = 140 µH`，`3750 VAC`）+ `TEA2096T/1J` 同步整流（`4× CRST073N15N`），输出 **`31.5 VDC / 27.0 A`（`850.5 W`）**；初级辅源 `LNK306DN-TL` + 隔离辅源 `MORNSUN LD05-23B12R2` + 温控风扇 `LM358DR2G / XL1509-ADJE1`（`46 °C ON / 40 °C OFF`）。详见 [`SPEC_PSU_V2_2_1_SYSTEM_AND_STACKUP.md`](./psu_v2_2_1/docs/SPEC_PSU_V2_2_1_SYSTEM_AND_STACKUP.md)。
- **模块化 3D 打印外壳 `enclosure_modular`**：组合态包络 `154.8 × 104.8 × 125.9 mm`（`2.04 L`；含突出的 AC/DC 压线座最大 `163.2 × 113.2 × 125.9 mm`），可分离为功率板独立机（`154.8 × 104.8 × 72.4 mm`）与快充板独立机（`104.8 × 104.8 × 42.5 mm`），中层 `mid_thermal_duct` 进风静压面积 `3,102.2 mm²`。全套 `10` 件零支撑 STL 位于 [`enclosure_modular/print_ready/`](./enclosure_modular/print_ready)，净体积 `296.85 cm³`，已通过 `20/20` STL 水密与无碰撞自动化校验。详见 [`MODULAR_ENCLOSURE_DESIGN_REPORT.md`](./enclosure_modular/MODULAR_ENCLOSURE_DESIGN_REPORT.md)。

---

## 系统供电与功率分配架构

![620W 六口独立快充双板供电与功率分配架构](./assets/readme/power-architecture.svg)

整套双板系统采用**前级集中稳压 + 后级六路完全隔离转换**架构：
1. **集中稳压与直流接入**：`psu_v2_2_1` 将 `220 VAC` 经 PFC + LLC 转换为稳压 `31.5 V DC`（`J401` 直焊线束），经 `XT60H-F` 插头接入快充主板 `J1401`（`XT60PW-M`）。主干先经 `60 A` 熔断器 `F1401` 与 `5 kW` 瞬态抑制管 `D1401` 钳位，再通过 `2× 470 µF / 63 V` 储能电容构成 `BUS_32V_FUSED` 母线，同时分出 `U701 LM5163DDAR` 供 `12 V` 主动散热风扇。
2. **独立支路与协议控制**：母线并联分配至 6 条互相独立的通道——`C1–C4` 每路经 `10 A` 慢断保险进入基于 `SW3566H` 的同步降压与 `PD3.1 EPR` 协议控制级；`A1–A2` 每路经 `8 A` 慢断保险进入基于 `SW3516H` 的同步降压、外置输出隔离管 `Q504/Q604` 与多协议控制级。正常热插拔或协议协商互不干扰；单口极端短路时，支路 `2410` 保险以 `10.67×` 的 `I²t` 选择性比优先熔断以保护主干与其余支路器件（电容瞬态放电可能导致共用母线短时跌压重启）。

---

## 双板工程与制造文件

| 目录 / 文件 | 用途与包含内容 | 状态说明 |
| --- | --- | --- |
| [`v2.0.2/`](./v2.0.2) | **快充主板终审工程与制造包**：`project/六口快充模块_v2/六口快充模块_v2.eprj3`、`outputs/FastCharger_V2_6L_Gerber.zip`、BOM、CPL、补采表、装配定位图及 [DESIGN_SPEC_V2.md](./v2.0.2/DESIGN_SPEC_V2.md) | **第五次终审闭环定稿**（`PROTOTYPE READY`） |
| [`psu_v2_2_1/`](./psu_v2_2_1) | **配套 850 W 高压功率板工程**：`project/高压功率板_850W_v2_2/`、`outputs/Gerber_PSU_V2_2_1_850W_4L.zip`、生产 BOM/CPL、`T301_主变压器定制图纸/` 与 `sim/` | **第 4 次审计锁版基线**（`PROTOTYPE READY`） |
| [`激光钢网制造文件/`](./激光钢网制造文件) | 双板贴片钢网 Gerber 与厂方参数说明：`1_快充板_..._仅开TOP顶层_100x100mm_Gerber.zip`、`2_功率板_..._仅开BOTTOM底层_150x100mm_Gerber.zip`、[激光钢网下单参数与厂家备注说明.txt](./激光钢网制造文件/激光钢网下单参数与厂家备注说明.txt) | 可直接用于拼网或单开钢网下单 |
| [`enclosure_modular/`](./enclosure_modular) | 模块化 3D 打印外壳：`print_ready/`（10 个零支撑 STL + `print_ready.zip`）、`renders/`（5 张 4K 渲染图）、OpenSCAD/Python 源码与 [MODULAR_ENCLOSURE_DESIGN_REPORT.md](./enclosure_modular/MODULAR_ENCLOSURE_DESIGN_REPORT.md) | 20/20 STL 水密与无碰撞验证通过 |
| [`design/`](./design) | 早期设计规格推导、保险丝选型依据、布局演进记录（`98×96` / `96×96`）、网表/坐标导出 JSON 与 4 张 `.svg` 布局规划图 | 历史设计与演算参考 |
| [`v2/`](./v2) | v2 原始基线只读存档（`PCB2.epcb2`、早期脚本与多物理场仿真报告） | **只读留档**（未随 `v2.0.2` 改动） |
| [`psu_v1/`](./psu_v1) ~ [`psu_v2_2/`](./psu_v2_2) | 前级功率板早期历史版本迭代工程（`psu_v1`、`psu_v2`、`psu_v2_1`、`psu_v2_2`） | 历史版本参考 |
| [`MCP功能验证报告.md`](./MCP功能验证报告.md) | 立创 EDA Pro `4.1.60` + MCP `1.1.0` 桥接工具链实测验证记录与扩展包（`.eext`） | 工具链实测记录 |

### PCB 叠层与制造规范

- **快充主板 `v2.0.2`（捷配 6 层板打样基线）**：
  - 板材与外形：`FR-4`（建议 `TG150/TG170`），`100.0 × 100.0 mm`，板厚 `1.600 mm`（实测 `63.000 mil`），四角 `R2.20 mm` 倒圆，绿油白字，推荐 **沉金（ENIG）**。
  - 铜厚叠层：`L1_TOP`（`1 oz`）/ `L2_GND`（`0.5 oz`）/ `L3_PWR`（`0.5 oz`，含 6 组 USB 差分线）/ `L4_OUT`（`0.5 oz`）/ `L5_GND`（`0.5 oz`）/ `L6_BOT`（`1 oz`，散热主平面 + 57 条短桥）。
  - DFM 工艺：`1,257` 颗通孔过孔（`0.200–0.300 mm`），最小线宽 `0.1039 mm`（`4.09 mil ≥ 3.5 mil`），**过孔塞油不开窗**（盘外过孔距 `GTS/GBS` 最小 `0.3577 mm ≥ 0.35 mm`），大功率 2 引脚焊盘无盘中孔；Gerber 包：[FastCharger_V2_6L_Gerber.zip](./v2.0.2/outputs/FastCharger_V2_6L_Gerber.zip)。
- **功率板 `psu_v2_2_1`（捷配 4 层板打样基线）**：
  - `150.0 × 100.0 × 1.600 mm`，四角 `R2.20 mm`，外层 `1 oz` / 内层 `0.5 oz`，**过孔塞油**（`322` 颗过孔，`0.2032–0.4013 mm`），仅底层 `.GBS` 保留 `12` 处大电流补锡开窗（总计 `285.58 mm²`）；Gerber 包：[Gerber_PSU_V2_2_1_850W_4L.zip](./psu_v2_2_1/outputs/Gerber_PSU_V2_2_1_850W_4L.zip)。
- **激光钢网下单参数**：
  - 快充板仅开 **TOP 顶层**（`765` SMD 焊盘 / `717` `GTP` 开孔），推荐 `0.12 mm` 电抛光，无光学 MARK 点，`>4×4 mm` 大散热焊盘建议田字格分段开孔（`60%–70%` 面积）。
  - 功率板仅开 **BOTTOM 底层**（`449` SMD 焊盘 / `449` `GBP` 开孔），务必要求厂商按行业常规 **底层镜像** 开孔（切勿当成 TOP 面直出），单开可选 `0.12–0.15 mm`，与快充板拼网可统一选 `0.12 mm`。

---

## BOM 与采购清单

仓库根目录提供已合并双板共用物料（去重省 MOQ）与扣除已购订单 `SO2612033529` 后的立创商城采购表，各单板目录亦保留完整 BOM 与贴片坐标（CPL）：

| 文件路径 | 适用范围 | 行数 / 条目说明 |
| --- | --- | --- |
| [`DualBoard_Final_Merged_BOM.xlsx`](./DualBoard_Final_Merged_BOM.xlsx) / [`DualBoard_Final_Merged_BOM_CostOpt.xlsx`](./DualBoard_Final_Merged_BOM_CostOpt.xlsx) | 双板合并总表（标准版 / 成本优化版） | 合并 `v2.0.2` 与 `psu_v2_2_1` 采购明细与备损汇总 |
| [`DualBoard_Full_Deduplicated_BOM.csv`](./DualBoard_Full_Deduplicated_BOM.csv) / [`_CostOpt.csv`](./DualBoard_Full_Deduplicated_BOM_CostOpt.csv) | 双板全量去重采购表 | `136` / `133` 条 SKU 记录，含双板用量、已购扣减与 MOQ 合并说明 |
| [`DualBoard_LCSC_Final_Order_Cart.csv`](./DualBoard_LCSC_Final_Order_Cart.csv) / [`_CostOpt.csv`](./DualBoard_LCSC_Final_Order_Cart_CostOpt.csv) | 双板立创最终下单购物车清单 | `109` / `101` 条待下单条目（已扣减 `SO2612033529` 已锁料） |
| [`DualBoard_LCSC_OneClick_Upload.csv`](./DualBoard_LCSC_OneClick_Upload.csv) / [`_CostOpt.csv`](./DualBoard_LCSC_OneClick_Upload_CostOpt.csv) | 立创商城一键导入上传格式 | 直接匹配立创 BOM 上传模板（`109` / `101` 条 SKU） |
| [`v2.0.2/outputs/FastCharger_V2_BOM.csv`](./v2.0.2/outputs/FastCharger_V2_BOM.csv) | 快充板 `v2.0.2` 整板 BOM | `46` 行物料涵盖 `215` 颗实际焊接器件 |
| [`v2.0.2/outputs/FastCharger_V2_LCSC_Order_15Items.csv`](./v2.0.2/outputs/FastCharger_V2_LCSC_Order_15Items.csv) / [`.xlsx`](./v2.0.2/outputs/FastCharger_V2_LCSC_Order_15Items.xlsx) | 快充板 `v2.0.2` 补采 15 项立创现货清单 | 含缺口替换、耐温升级与 5 项零备品高危件备损 |
| [`v2.0.2/outputs/FastCharger_V2_CPL.csv`](./v2.0.2/outputs/FastCharger_V2_CPL.csv) / [`.xlsx`](./v2.0.2/outputs/FastCharger_V2_CPL.xlsx) | 快充板 `v2.0.2` 贴片坐标 | `215/215` 与 BOM 严格一一对应（已剔除 20 个免焊 TP） |
| [`psu_v2_2_1/outputs/BOM_PSU_V2_2_1_850W_Production.csv`](./psu_v2_2_1/outputs/BOM_PSU_V2_2_1_850W_Production.csv) / [`LCSC_Procurement.csv`](./psu_v2_2_1/outputs/BOM_PSU_V2_2_1_LCSC_Procurement.csv) | 功率板 `psu_v2_2_1` 生产 BOM 与立创采购表 | 覆盖 `249` 颗器件（`194` 底面 SMT + `55` 顶面插件 + 定制 `T301`） |
| [`psu_v2_2_1/outputs/CPL_PickAndPlace_PSU_V2_2_1_850W_Bottom_SMT.csv`](./psu_v2_2_1/outputs/CPL_PickAndPlace_PSU_V2_2_1_850W_Bottom_SMT.csv) | 功率板底面 SMT 贴片坐标 | 对应底面 `194` 颗贴片器件（全板完整坐标见 [CPL_PickAndPlace_PSU_V2_2_1_850W.csv](./psu_v2_2_1/outputs/CPL_PickAndPlace_PSU_V2_2_1_850W.csv)） |

<details>
<summary>展开查看 v2.0.2 核心器件选型与 15 项补采 SKU 速查（依据 DESIGN_SPEC_V2.md）</summary>

1. **用户自购主控与外设（非立创现货直出）**：`4× SW3566H`（参考 `C5444674`，确认预烧 140 W 公版固件）、`2× SW3516H`（参考 `C406808`）、`1× 12 V` 冷却风扇（`PH2.0-2P`，推荐 `0.15–0.25 A`）。
2. **已购订单 `SO2612033529` 关键功率件与零备品补损项**：
   - `Q101..Q602, Q103..Q604`（18 颗）：`BSC0702LS-MS`（`C51908845`，建议加购 `3` 颗备损）
   - `L101..L401`（4 颗）：`YSPI1050-100M` `10 µH`（`C497897`，建议加购 `1` 颗备损）
   - `L501, L601`（2 颗）：`FCH1365-220M` `22 µH`（`C20415555`，建议加购 `1` 颗备损）
   - `U701`（1 颗）：`LM5163DDAR`（`C2873264`，建议加购 `1` 颗备损）
   - `J101..J401`（4 颗）：`USB4145-03-0070-C`（`C5815189`，建议加购 `1` 颗备损）
3. **关键替换与新增必补项**：
   - `J1401`：`XT60PW-M` 卧式公头（`C98732`，替换原误购母头 `C428722`）
   - `F1401`：`Reomax R1245.60` `60 A / 100 VDC`（`C2762530`，备选 `C2998198`；替换原 40 A `C720195`）
   - `D1401`：`BORN 5.0SMDJ33A` `5 kW TVS`（`C5125699`，备选 `C3036234` / `C2990367`；替换原 1.5 kW `C3039953`）
   - `C101..C601`：`PA50V220M10x12` `220 µF / 50 V` 固态电解（`C46550451`，补 6 颗与 `C106..C606` 同料；弃用液态 `C383039`）
   - `C113..C413` 升级及补齐：`CC0805KRX7R9BB104` `100 nF / 50 V X7R`（`C49678`，全板需 24 颗，补 `1×MOQ=20`）
   - `C111..C411`：`TCC0805X7R106K160FT` `10 µF / 16 V X7R`（`C380347`，替换 `10 V X5R C17024`）
   - `C703, C704`：`CS3225X7R226K250NRL` `22 µF / 25 V X7R`（`C2918511`，替代 `X5R C52306`）
   - `R105..R605, R506, R606`：`ERJP06J2R2V` `2.2 Ω 500 mW` 抗脉冲电阻（`C543414`，严禁降级为 `125 mW` 普通电阻）
   - `C123..C623`：`TCC0805X7R102K101DT` `1 nF / 100 V X7R`（`C282718`）；`R507, R607`：`FRC0805F2200TS` `220 Ω ±1%`（`C2933369`）

</details>

---

## 布局演进与 SVG 预览

在定稿 `v2.0.2`（`100 × 100 mm` 6 层板）之前，[`design/`](./design) 完整记录了从 `98×100 mm` 初始试排到 `98×96 mm` 旋转 USB 接口版（6 口 USB 在板面内旋转 90° 集中排布于同侧边缘、依然垂直插拔）、再压缩至 `96×96 mm` 试排板（面积较 `98×100 mm` 缩减 `7.84%`），最终为保证 `10 µH` 电感/`Ø10 mm` 固态电容 3D 解耦间隙与手焊良率而锁定 `100 × 100 mm` 终审规格的演进过程。

以下为 [`design/`](./design) 中保留的 4 张矢量布局规划图及 `v2.0.2` 顶层高清焊盘中心定位图：

<table>
  <tr>
    <td align="center" width="50%">
      <a href="./design/compact_edge_ports_plan.svg"><img src="./design/compact_edge_ports_plan.svg" width="380" alt="Compact edge ports placement plan" /></a><br/>
      <sub><a href="./design/compact_edge_ports_plan.svg"><code>design/compact_edge_ports_plan.svg</code></a> — 边缘集中接口紧凑布局方案</sub>
    </td>
    <td align="center" width="50%">
      <a href="./design/compact_two_sided_placement_plan.svg"><img src="./design/compact_two_sided_placement_plan.svg" width="380" alt="Compact two-sided placement plan" /></a><br/>
      <sub><a href="./design/compact_two_sided_placement_plan.svg"><code>design/compact_two_sided_placement_plan.svg</code></a> — 双面紧凑器件布局方案（紫框为背面阻容）</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <a href="./design/complete_top_placement_plan.svg"><img src="./design/complete_top_placement_plan.svg" width="380" alt="Complete top placement plan" /></a><br/>
      <sub><a href="./design/complete_top_placement_plan.svg"><code>design/complete_top_placement_plan.svg</code></a> — 全顶面布局试排图</sub>
    </td>
    <td align="center" width="50%">
      <a href="./design/electrical_core_placement_plan.svg"><img src="./design/electrical_core_placement_plan.svg" width="380" alt="Electrical core placement plan" /></a><br/>
      <sub><a href="./design/electrical_core_placement_plan.svg"><code>design/electrical_core_placement_plan.svg</code></a> — 电气核心功率单元布局草图</sub>
    </td>
  </tr>
</table>

> **焊接定位提示**：`v2.0.2` 为满足捷配最小丝印要求（字高 `≥ 31.5 mil`，线宽 `≥ 6.0 mil`，零引出线），顶层仅保留 `148 / 215` 颗关键器件位号，其余 `67` 颗高密贴片阻容/协议 IC 位号在丝印层隐藏，手工焊接与检修请配合 [`v2.0.2/outputs/FastCharger_V2_Assembly_Map_Top.png`](./v2.0.2/outputs/FastCharger_V2_Assembly_Map_Top.png)（`6000×6400 px`）与 [`FastCharger_V2_CPL.csv`](./v2.0.2/outputs/FastCharger_V2_CPL.csv)。

<details>
<summary>展开查看 design/ 目录与核心审计文档完整索引</summary>

| 文档路径 | 阶段 / 说明 |
| --- | --- |
| [`v2.0.2/DESIGN_SPEC_V2.md`](./v2.0.2/DESIGN_SPEC_V2.md) | **当前快充板权威基线**：v2.0.2 第五次生产前终审修正与工程设计规格 |
| [`v2.0.2/FOURTH_PREPRODUCTION_AUDIT_V2_CLOSURE.md`](./v2.0.2/FOURTH_PREPRODUCTION_AUDIT_V2_CLOSURE.md) | v2.0.2 A-01~A-19 异常闭环、P0/P1 门禁、仿真汇总与 SHA-256 校验清单 |
| [`v2.0.2/BOM_V2_COMPLETE_AUDIT.md`](./v2.0.2/BOM_V2_COMPLETE_AUDIT.md) | v2 全量元器件参数复核与立创选型依据 |
| [`psu_v2_2_1/docs/SPEC_PSU_V2_2_1_SYSTEM_AND_STACKUP.md`](./psu_v2_2_1/docs/SPEC_PSU_V2_2_1_SYSTEM_AND_STACKUP.md) | **当前功率板权威基线**：850 W 系统接口、捷配 4 层叠层、过孔塞油与 `J401` 接线 SOP |
| [`enclosure_modular/MODULAR_ENCLOSURE_DESIGN_REPORT.md`](./enclosure_modular/MODULAR_ENCLOSURE_DESIGN_REPORT.md) | 双板极限超薄模块化 FDM/SLS 3D 打印外壳报告与五金清单 |
| [`design/设计规格与方案.md`](./design/设计规格与方案.md) | 早期设计规格推导与 760 W 保守硬件裕量包络由来 |
| [`design/采购与配置核对清单.md`](./design/采购与配置核对清单.md) | `SW3566H` / `SW3516H` 采购批次与默认配置核对要点 |
| [`design/一次性保险丝方案依据.md`](./design/一次性保险丝方案依据.md) | 取消主动防反接与 eFuse、改用一次性保险丝方案的电气依据 |
| [`design/当前进度_98x96旋转接口.md`](./design/当前进度_98x96旋转接口.md) | 历史 `98×96 mm` 旋转接口版布局、A 口外接 MOS 纠错与过孔记录 |
| [`design/当前进度_96x96缩板.md`](./design/当前进度_96x96缩板.md) | 历史 `96×96 mm` 缩板试排、USB4145 定位孔修正与 Kelvin 采样记录 |
| [`design/当前进度_电气布局及布线.md`](./design/当前进度_电气布局及布线.md) | 早期电气重排前草稿状态记录 |
| [`design/当前进度与继续事项.md`](./design/当前进度与继续事项.md) | 早期开发过程进度记录 |
| [`design/参考工程审核记录.md`](./design/参考工程审核记录.md) / [`design/立创商城器件与资料核验.md`](./design/立创商城器件与资料核验.md) | 参考四路 `SW3566H` 工程与早期立创器件资料核验 |
| [`design/设计规格_旧双140双100评审.md`](./design/设计规格_旧双140双100评审.md) | 已取消的早期双 140 W + 双 100 W 方案评审归档 |

</details>

---

## 安全警告与打板装配须知

1. **输入极性与热插拔约束**：`v2.0.2` 已移除 `LM74700` 等主动防反接保护，配线对接 `psu_v2_2_1` `J401`（推荐双股并联 `14 AWG` 或 `12 AWG` `200 °C` 硅胶线 + `XT60H-F` 母头）时须 **100% 核对正负极**。此外，`5.0SMDJ33A` 钳位压高于 `SW3566H/SW3516H` `40 V` 绝对极限，`Sim-1` 仿真表明 `34.8 V / 1.5 µH` 无软启硬插拔峰值可达 `41.758 V`，**禁止用长电感线缆带电硬插拔**。
2. **功率板绝缘与补锡红线**：
   - `psu_v2_2_1` 底层 `L6` 设 `12` 处大电流补焊露铜窗（`285.58 mm²`），仅可逐窗独立挂锡加厚，**严禁刮开各露铜窗之间的绿油阻焊桥**（下方 `L2` 走有次级检测/栅极线）。
   - 安装 `psu_v2_2_1` 外壳及散热片时，四角必须使用 **`M3×20 mm` 纯尼龙沉头螺丝**（严禁金属螺丝），并严格安装 `Q201 / D201 / Q401..Q404` 绝缘垫片与 `RT201/RT301` PTFE 套管。
3. **快充板手焊与散热检查**：
   - 焊接 `L101..L401`（`YSPI1050-100M`，`3.10×4.60 mm` 焊盘）需确认侧边吃锡润湿；`Q101..Q602`（`BSC0702LS-MS`）检查 `1.115 mm` Drain-S/G 间隙无连锡；`U101..U601` QFN 底部 EP 接地焊透。
   - 快充板 `J701` 风扇电流上限 `≤ 0.30 A`，功率板 `J701` 风扇额定电流**严禁超过 `0.25 A`**（防止拉垮 `PS601`）；快充板背面散热片与 `J1401` XT60 引脚之间须贴高温 Kapton / 麦拉绝缘片。
4. **首件上电验收**：首次上电请先断开下游快充板，单独确认功率板 `AUX_SEC_12V` 与 `31.5 VDC` 稳压正常（经 `RV501` 建议校准至 `30.5–31.0 VDC`），再串联限流电源逐口验证 `SW3566H`（PD3.1 EPR `28 V / 5 A`）与 `SW3516H`（QC/SCP）握手及过温降额。

---

## EasyEDA Pro MCP 验证与辅助工具

本仓库在自动化检查、网表核对与生产文件导出过程中使用了立创 EDA Pro MCP 工具链，实测验证边界记录于 [`MCP功能验证报告.md`](./MCP功能验证报告.md)（测试环境：立创 EDA 专业版 `4.1.60` / `MCP 1.1.0` / `local-fix2` 桥接扩展，对应根目录 `.eext` 扩展包）。

---

## 许可证

本项目硬件工程、脚本与文档采用 [`AGPL-3.0-only`](./LICENSE) 开源许可证发布。
