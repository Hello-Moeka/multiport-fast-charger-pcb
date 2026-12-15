# v2 关键电路 SPICE 仿真报告（嘉立创 EDA 仿真引擎 `2.7.3`）

> 仿真引擎：`C:\Program Files\lceda-pro-sim\ngspice.dll`（嘉立创 EDA 仿真引擎 `2.7.3` 内核）  
> 执行脚本：[run_v2_sims.py](file:///e:/OpenCode/多口快充模块pcb设计/v2/sim/run_v2_sims.py) · 汇总数据：[sim_results.json](file:///e:/OpenCode/多口快充模块pcb设计/v2/sim/sim_results.json)

---

## 一、仿真总览与结论

| 仿真项目 | 建模工况 | 关键实测指标 | 设计限值 / 评估标准 | 结论与后续工程动作 |
|---|---|---|---|---|
| **Sim-1**：主输入热插拔浪涌与过冲 | 32V 阶跃输入（15 mΩ 线缆 + 0.5/1.5 µH 线感 → 3,580 µF 整板电容 + `SMCJ33A`） | 0.5 µH 线感峰值 **32.18 V**；1.5 µH 线感峰值 **37.40 V**；浪涌峰值 **874–1,121 A**（`F1401` $I^2t \approx 95.4\text{ A}^2\text{s}$） | `SMCJ33A` 钳位 37.4V 低于 `SW3566H` 45V / `SW3516H` 50V 绝对最大耐压（略超 36V 推荐上限）；`F1401` 熔断 $I^2t = 191\text{ A}^2\text{s}$ | ⚠️ **带条件通过**：正常 0.5 µH 短线无过冲；长线硬热插拔时 22 µF 小 RC 阻尼无法抑制 3,580 µF 大电容阵过冲（37.37V vs 37.40V），且理想强电源下 $I^2t$ 达总保险 50%，**须严禁带电热插拔 XT60（应先插 XT60 再开稳压电源软启动）** |
| **Sim-2**：140W C 口 Buck 功率级 | 160 kHz 最坏频率、8.0 µH (`-20%` `AAPS1010M100F`)、220 µF 固态 + 10 µF 降容陶瓷 | 28V/5A 纹波 **66.6 mV**、$I_{L,\text{pk}}=6.22\text{A}$；16V/5A 最坏纹波 **150.8 mV**、**$I_{L,\text{pk}}=8.22\text{A}$**、$I_{L,\text{rms}}=5.32\text{A}$、固态纹波 **$1.67\text{A}_{\text{rms}}$**；DCR 铜损 **0.35–0.39W** | `AAPS1010M100F` $I_{\text{sat}}=17.5\text{A}$、$I_{\text{rms}}=15.5\text{A}$；`PA50V220M` 纹波额定 $3.5\text{A}$ | ✅ **高裕量通过**：电感峰值与有效值裕量均 >2×，固态电容纹波电流不到额定值一半 |
| **Sim-3**：32V→12V 辅助风扇电源 (`LM5164`) | 闭环纹波注入（$R_{702}=453\text{k}, R_{703}=49.9\text{k}, R_{704}=220\text{k}, C_{706}=3.3\text{n}, C_{707}=56\text{p}$），$L_{701}=26.4\,\mu\text{H}$ (`-20%`), 0.1A→1.0A 阶跃 | 0.1A 稳态 **12.084V**，1.0A 稳态 **12.090V**，阶跃跌落最低 **12.054V**；**$I_{L,\text{pk}}=1.145\text{A}$**、$I_{L,\text{rms}}=1.004\text{A}$、DCR 损耗 **0.171W** | `LVS606045L-330M-N` 额定 **1.6A**；目标输出 12.0V±2% | ✅ **通过**：闭环稳压与抗阶跃均达标，6×6 mm 紧凑电感电流裕量充足（1.145A < 1.6A） |
| **Sim-4**：多口耦合与支路故障瞬态 | **4A**：5 口 400W 稳态下第 6 口 140W 阶跃；**4B**：C1 支路 10 mΩ 硬短路 | **4A**：`BUS_32V_FUSED` 仅跌落 **286.6 mV**（最低 31.213V）；**4B**：总线在 `F801` (10A) 达 $26.46\text{ A}^2\text{s}$ 熔断前（约 **21 µs**）被拉低至 **1.62V** | 正常热插拔不影响其他口；一次性保险丝允许故障时拖低总线 | ✅ **符合设计预期**：正常插拔满载跌落 <1%，完全不影响其余口工作；硬短路确认如实拉低总线，与“取消电子隔离、采用一次性保险丝”规格边界一致 |

---

## 二、波形图与原始网表索引

- **Sim-1**：[sim1_inrush_overshoot.png](file:///e:/OpenCode/多口快充模块pcb设计/v2/sim/sim1_inrush_overshoot.png)（网表：`sim1_nom_0p5uH.cir`、`sim1_worst_1p5uH_nodamp.cir`、`sim1_worst_1p5uH_rcdamp.cir`）
- **Sim-2**：[sim2_c_buck_140w.png](file:///e:/OpenCode/多口快充模块pcb设计/v2/sim/sim2_c_buck_140w.png)（网表：`sim2_28v_5a.cir`、`sim2_16v_5a_worst_ripple.cir`、`sim2_5v_5a.cir`）
- **Sim-3**：[sim3_aux_12v_lm5164.png](file:///e:/OpenCode/多口快充模块pcb设计/v2/sim/sim3_aux_12v_lm5164.png)（网表：`sim3_aux_12v_lm5164.cir`）
- **Sim-4**：[sim4_bus_fault_coupling.png](file:///e:/OpenCode/多口快充模块pcb设计/v2/sim/sim4_bus_fault_coupling.png)（网表：`sim4a_normal_step.cir`、`sim4b_branch_short.cir`）

---

## 三、对原理图与使用规范的指导结论

1. **原理图参数全部通过，无需更改主器件值**：`LM5164` 的 `453k/49.9k/220k/3.3n/56p` 闭环稳压精确、`AAPS1010M100F` 与 `LVS606045L-330M-N` 电流裕量充裕，可直接冻结进 Phase 1 原理图。
2. **明确上电操作规范（丝印标注建议）**：由于 `Sim-1` 证实 3,580 µF 低 ESR 电容阵对硬热插拔会产生 ~870–1,120A 瞬时充电尖峰及 ~37.4V 振铃，建议在 PCB 丝印上标注 **「先接 XT60 后开启电源 / 勿带电热插拔 XT60」**。
3. **建模边界声明**：`SW3566H` / `SW3516H` 采用行为开关功率级建模，`LM5164` 采用闭环 COT 行为比较器建模；协议握手、轻载跳跃波形与整机温升仍须在样机阶段实测验收。

---

## 四、方案 C 电容缩减复验结论（已锁定）

经五组电容方案（A–E）对比仿真（脚本：[sim_cap_reduction_study.py](file:///e:/OpenCode/多口快充模块pcb设计/v2/sim/sim_cap_reduction_study.py)，汇总：[cap_reduction_results.json](file:///e:/OpenCode/多口快充模块pcb设计/v2/sim/cap_reduction_results.json)，对比图：[sim_cap_reduction_compare.png](file:///e:/OpenCode/多口快充模块pcb设计/v2/sim/sim_cap_reduction_compare.png)），已锁定采用 **方案 C**：保留主输入 `2×470 µF`（`C1404/C1405`），将四路 Type-C 输入固态从每口 2 颗缩减为每口 1 颗（移除 `C102/C202/C302/C402`），A1/A2 口维持每口 `1×220 µF`，整板大容量为 **2,260 µF**（不含陶瓷电容），兼顾面积释放、过冲安全裕量与支路故障快断性能：

- **Sim-1（短线 0.5 µH 热插拔浪涌）**：峰值浪涌 **997.1 A**，`F1401`（40A）耗散 $I^2t = \mathbf{58.42\text{ A}^2\text{s}}$（占熔断极限 `191 A²s` 的 **30.6%**，较基线 `43.5%` 明显下降），总线峰值 **33.221 V**。
- **Sim-1（长线 1.5 µH 最坏过冲）**：`SMCJ33A` 钳位峰值 **39.559 V**（距离 `SW3566H` 45 V 绝对最大极限仍有 **5.44 V** 裕量），TVS 耗散能量 **14.46 mJ**。
- **Sim-2（16V/5A 最坏输入开关应力）**：单颗 `PA50V220M10x12` 固态电容纹波电流 **$2.189\text{ A}_{\text{rms}}$**（额定 $3.5\text{ A}_{\text{rms}}$ 的 62.5%；28V/5A 时为 $1.334\text{ A}_{\text{rms}}$），`C1_VIN` 纹波 **137.93 mVpp**（仅占 32 V 总线的 0.43%）。
- **Sim-4A / 4C（多口耦合）**：400 W 满载下第 6 口突加 140 W 总线跌落 **290.7 mV**（最低 31.209 V）；四路 C 口最坏同相开关下总线纹波 **75.70 mVpp**，单颗主电解 `EEUFR1J471` 纹波电流 **$0.862\text{ A}_{\text{rms}}$**。
- **Sim-4B（支路短路保护）**：保留主输入 `2×470 µF` 电解后，`F801`（10A）预估熔断时间保持 **0.026 ms**（未发生砍光主电解方案 E 的 0.427 ms 延时恶化）。
