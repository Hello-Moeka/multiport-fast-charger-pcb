# 【历史版，仅供嘉立创】PSU v2.2（850W / 4 层）过孔塞油下单说明

> **供应商适用性：本文件是嘉立创专用历史稿，不适用于捷配 PCB 订单。** 下文的塞油规则、0.28/0.35 mm 距离判据和下单备注不得作为捷配验收规则或复制到捷配订单。捷配工艺待确认事项以 `../outputs/PRE_PRODUCTION_AUDIT_2026-12-12.md` 中的 B1 和捷配最终 DFM 回签为准。

> 本文数据全部来自 `outputs/audit_psu_v2_2_independent_report.json`（独立终审脚本对 `PCB2.epcb2` 与最终 Gerber 的实测），非估算。

## 1. 下单参数

| 项目 | 取值 |
|---|---|
| 板层 / 尺寸 | 4 层，150 × 100 mm，1.6 mm |
| 铜厚 | 外层 1 oz / 内层 0.5 oz |
| 过孔工艺 | **过孔塞油（油墨塞孔 / Solder-mask plugged vias）**，**不要选**树脂塞孔 / 盘中孔(POFV) |
| 过孔规格 | 信号孔 `0.30 / 0.60 mm`；功率孔 `0.50 / 0.95 mm` |
| 光绘文件 | `outputs/Gerber_PSU_V2_2_850W_4L.zip` |
| 贴片资料 | `BOM_PSU_V2_2_850W_Production.csv`、`CPL_PickAndPlace_PSU_V2_2_850W.csv`、`CPL_PickAndPlace_PSU_V2_2_850W_Bottom_SMT.csv` |

## 2. 为什么要做"防冒油上盘 / 防虚焊"设计

油墨塞孔时，孔内与孔口周边会溢出少量油墨。若过孔离焊盘太近（盘中孔或擦边），油墨会漫上焊盘（"冒油上盘"），或回流时焊锡沿孔芯吸走（虚焊 / 无法上锡）。因此本板对**每一个**过孔执行下列硬约束：

| 约束 | 要求 | 实测（307 个过孔，PCB2 与 Gerber 一致） |
|---|---|---|
| 盘中孔 / 压焊盘 | 0 个 | **0 个**（drill_in_pad = 0，ring_touch = 0） |
| 过孔环边到任意 SMD/THT 焊盘 `d_ring` | ≥ 0.20 mm | 最小 **0.200 mm** |
| 钻孔边到任意 SMD/THT 焊盘 `d_hole` | ≥ 0.35 mm | 最小 **0.350 mm** |
| 钻孔边到 L5/L6 铜排阻焊开窗 | ≥ 0.50 mm | 最小 **1.139 mm** |
| Gerber：`Drill_PTH_Through_Via.DRL` 对照 `GTS/GBS` | 0 个过孔暴露，孔边到阻焊开窗 ≥ 0.28 mm | **0 个暴露**，最小 **0.285 mm** |

> 注：`d_hole = 0.35 mm` 与 `d_ring = 0.20 mm` 为设计下限，实测恰好贴线，说明少数过孔已被自动避让算法推到下限。若嘉立创工程师对塞油可靠性有更高要求，可在下单备注中让其确认。

## 3. 下单备注建议（可直接粘贴）

```
4层板，过孔塞油（油墨塞孔），非树脂塞孔。
全板过孔均已避开焊盘：孔边距焊盘≥0.35mm，环边距焊盘≥0.20mm，无盘中孔。
底层(L2)有 2 处 27A 大电流铜排裸铜开窗（阻焊层 L6），请勿对该区域塞油覆盖。
板内含 6 条隔离铣槽与 4 个 M3 非金属化孔，请按 Gerber NPTH/Route 加工。
```

## 4. 已知遗留项（需知情，不影响过孔塞油工艺本身）

独立终审（`audit_psu_v2_2_independent.py`）当前仍有以下**与过孔塞油无关**、且在多轮布线迭代中数值保持不变的设计余量项，说明它们来自铺铜/布局本身而非本次布线：

1. **27A 铜排阻焊开窗面积不足**：`VOUT_27A_POS` 开窗面积 0 mm²（要求 ≥ 35），`SGND_27A_RET` 25.56 mm²（要求 ≥ 35）。原因是若干信号线穿过铜排区域（L2），把开窗切碎。试验性"把信号线移出铜排区"会使 `VOUT_31V5` / `SGND` 载流瓶颈变差，已回退，需人工决定铜排区的取舍。
2. **4 个载流瓶颈在 EasyEDA 实际铺铜后略低于门限**：`PFC_SW` 2.03 mm（要求 2.3）、`V_PFC_400V` 1.67 mm（要求 1.8）、`LLC_HB_SW` 2.17 mm（要求 2.25）、`VOUT_RET_NEG` 3.56 mm（要求 6.0）。
3. **2 对 Top 器件 3D 间距略小于 0.60 mm**：`C303–D202` 0.571 mm，`HS1B–RT201` 0.493 mm。
4. **PCB2 防膨胀阈值**：`active=8.26 MB`（阈值 6）、`tracks=2655`（阈值 2500）；原文件总大小 9.5 MB，低于 15 MB 硬上限。该阈值按旧版较少走线的设计设定，v2.2 走线更密，建议重新标定。

## 5. 复现步骤

```powershell
python psu_v2_2\scripts\gen_import_psu_ses.py                 # 布线（含塞油硬门禁）
python psu_v2_2\scripts\gen_psu_power_pours.py --post-route   # 布线后四层铺铜与瓶颈校验
# 将 apply_psu_power_pours.js / apply_psu_signals.js / apply_psu_silkscreen.js 依次应用到 PCB2
node   psu_v2_2\scripts\build_export_manufacture.mjs          # 导出 Gerber / BOM / CPL / 3D
python psu_v2_2\scripts\audit_psu_v2_2_independent.py --root psu_v2_2 --out <report.json>
```
