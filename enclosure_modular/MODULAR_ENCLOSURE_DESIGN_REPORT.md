# 850W 高压功率板（`psu_v2_2_1`）与 760W 六口快充板（`v2.0.2`）极限超薄模块化 FDM 3D 打印外壳设计报告（方案 2）

> **设计目录**：`e:\OpenCode\多口快充模块pcb设计\enclosure_modular\`  
> **校验基准工程与最终版实装 BOM**：  
> - 功率板：`psu_v2_2_1\project\高压功率板_850W_v2_2\pcb\PCB2.epcb2`（`150.0 × 100.0 × 1.6 mm` 4 层板，249 器件；顶面 `C201/C202 = Ø25×45 mm`、底面 `L601 = 8.0 mm` / `C705 = 7.7 mm` + **`8010`** 风扇）  
> - 快充板：`v2.0.2\project\六口快充模块_v2\pcb\PCB2.epcb2`（`100.0 × 100.0 × 1.6 mm` 6 层板，235 器件；最终版 BOM `C1404/C1405 = Ø13×20 mm`、`C101..C606 = Ø10×12.5 mm` + **`6010`** 风扇 + `80×80×7` 底散热片）  
> **总体验证结果**：**`20/20` 个 STL 100% 水密闭合且全部单连通壳体（`open_edges = 0, non_manifold_edges = 0, connected_shells = 1`）｜`10/10` 零件 FDM 无支撑零悬臂｜全套散热开窗最大水平桥宽 `≤ 4.4 mm`｜12 处沉头孔全内置 `0.20 mm` 牺牲桥接膜｜蜂窝最小筋宽 `1.80 mm`（0 细角）｜USB 刻字 `0` 截断｜功率板 `248/248` 项 0 碰撞｜快充板 `238/238` 项 0 碰撞｜模块与互锁 0 干涉｜安规指标全绿**

---

## 一、极限超薄模块化架构（体积 `2.04 L`，较初版减容 `20%` / 降高 `21.4 mm`）

### 1.1 核心几何与尺寸包络
- **组合态主机身包络**：**`154.8 × 104.8 × 125.9 mm`**（`2.04 L`；含带 45° 斜撑托座的左端 AC 压线座 `X = -10.8 mm` 与前侧 DC 压线座 `Y = -10.8 mm` 局部凸台后最大包络为 `163.2 × 113.2 × 125.9 mm`）。
- **分离态单机包络**：
  - **850W 功率板独立机**：主体 **`154.8 × 104.8 × 72.4 mm`**（去除了板外加厚合盖端壁，外壁 100% 平整；顶面 `3.0 mm` 燕尾滑槽与 **`8010`** 蜂窝进风网共面齐平）。
  - **760W 快充板独立机**：**`104.8 × 104.8 × 42.5 mm`**（按最终 BOM `20.0 mm` / `12.5 mm` 电容精确收紧；`1.8 mm` 加厚散热片底唇；底部 `2.8 mm` 深 45° 燕尾导轨兼作防滑脚垫并完整埋入标准 M3 沉头螺丝）。
- **50 mm 左侧露台 & 强弱电物理分离**：
  - 两板同宽 `104.8 mm`（`Y = -2.4 .. +102.4 mm`）且右端面 `100%` 齐平（`X_world = 152.4 mm`）；快充板左端让出 **`50.0 mm` 露台**（`X_world = -2.4 .. +47.6 mm`）用于 `XT60H-F` 插拔与弯折；`220 VAC` 在左端底层，6 个 USB 在右端顶层。

### 1.2 核心瘦身与安规技术细节
1. **功率板四角全尼龙直连合盖 + L 型连壁加强筋**：
   - 功率板底壳四角设 `8.0 mm` 高尼龙绝缘隔离柱，上盖四角向下伸出 `Ø6.6 mm` 实心绝缘立柱（`Z = +0.20 .. +56.80 mm`，柱底内孔 `Ø2.80 mm`），同时在 `Z = 14.0 .. 56.8 mm` 通过 `3.2 mm` 宽 L 型加强筋直接与四角内外墙融为一体（右侧百叶窗止于 `X ≤ 137.5`，零切口），由 **`4× M3×20 mm` 尼龙沉头螺丝**从底壳穿过 PCB 四角直锁上盖。
2. **底壳局部盲沉槽与 45° 斜撑压线座（全零支撑 FDM）**：
   - 常规隔离柱 `8.00 mm`、常规底板厚 `3.00 mm`；`L601 (8.0 mm)` 与 `C705 (7.7 mm)` 下方开 **`1.50 mm` 深盲沉槽**（保留 `1.50 mm` 净空与 `1.50 mm` 实心底壁）；`X = 104.8 mm` 初次级隔离筋距底层 SMD 留空 `3.20 mm`；AC/DC 外凸压线座（宽 `8.4 mm`）下方设 **45° 实心斜撑托座**，彻底消除悬垂。
3. **顶盖共面蜂窝与 `3.0 mm` 加深燕尾滑槽（0 支撑）**：
   - **`8010`** 风扇位于 `Z = 46.80 .. 56.80 mm`（距 `45 mm` 主电容留空 `1.80 mm`）；顶面 `3.00 mm` 共面层（`Z = 56.80 .. 59.80 mm`）含 `Ø76 mm` 蜂窝网与两侧 `3.00 mm` 深 45° 母燕尾滑槽（槽底封板厚 `1.80 mm`）；快充导轨 `2.80 mm` 高，配 `1.90 mm` 深 90° 锥形沉孔，可将标准 M3 沉头螺丝头完整埋入。
4. **超薄中层隔热风道板（仅增高 `13.8 mm`）与 FDM 极致免支撑微调**：
   - 中层包含 `9.0 mm` 四向静压腔（左右贯通 + 6 对称侧窗 `26/28 mm` + `X = 40..45 mm` 朝天直吸区，总进风面积 **`3,102.2 mm²`** > `8010` 有效通流面 `~2,420 mm²`）+ `1.80 mm` 隔热板 + 后缘 `M3` 联锁耳（无侧面线卡，外观整洁）。
   - **散热开窗 45° 自支撑收口**：快充底壳下排 24 处散热片风道（原平桥 `7.9 mm`）与中层风道两侧 6 处侧窗（打印顶边，原平桥 `6.4 mm`）均已改为 **45° 梯形拱顶收口**，顶边桥接分别缩至 **`2.4 mm`** 与 **`1.6 mm`**，全套 10 件外壳最大开窗水平桥宽降至 **`≤ 4.4 mm`**。
   - **12 处沉头孔内置 `0.20 mm` 牺牲桥接膜**：功率底壳 4 孔、功率顶壳 `8010` 风扇 4 孔与快充顶罩 `6010` 风扇 4 孔全部消除平底朝上悬空，切片零支撑。
   - 快充上盖与平底 USB 面板之间通过右侧 `Z = 5.4..7.0 mm` 配套 **45° 自支撑斜楔舌片**四边互锁压紧不翘缝；XT60 引脚下方采用**方案 2**：取消打印悬臂，装配时在铝散热片对应位置贴高温聚酰亚胺（Kapton）/ 麦拉绝缘片即可。

---

## 二、全套可打印 STL 零件清单与零支撑打印指南

所有文件均已按**零支撑平放姿态**自动摆正并归零底面（`Z_min = 0.0`），位于 `enclosure_modular\print_ready\`，**SLS 尼龙（如嘉立创 `3201PA-F`）与封闭仓 FDM（如 `ABS/ASA`）均无需开启支撑（Supports = OFF）**。

| 序号 | 打印 STL 文件 (`print_ready\`) | 数量 | 打印尺寸 (mm) | 体积 (cm³) | 热床接触面 (`Z=0` 面积) | 关键结构与零支撑特性 |
| :---: | :--- | :---: | :---: | :---: | :---: | :--- |
| 1 | [psu_bottom_tray_print.stl](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/print_ready/psu_bottom_tray_print.stl) | 1 | `163.2 × 113.2 × 26.6` | `75.24` | 外底面 (`15,369.6 mm²`) | 带 **45° 斜撑**的 AC 槽 & **2 等宽 7 mm DC 槽 + 5 mm 中心隔墙**、`L601/C705` 盲沉槽 |
| 2 | [psu_top_shell_print.stl](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/print_ready/psu_top_shell_print.stl) | 1 | `154.8 × 104.8 × 59.6` | `84.24` | 顶面朝下倒扣 (`12,277.2 mm²`) | **L 型筋连壁尼龙柱**、`8010` **1.8 mm 粗筋蜂窝 (61 孔)** + **4 处风扇孔 `0.2 mm` 桥接膜**、`3.0 mm` 燕尾槽 |
| 3 | [psu_cable_clamp_ac_print.stl](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/print_ready/psu_cable_clamp_ac_print.stl) | 1 | `8.4 × 22.0 × 6.0` | `0.95` | 平面顶朝下倒扣 (`164.3 mm²`) | 倒扣使锯齿朝上 0 悬空；加宽至 `8.4 mm`，孔周壁厚 **`2.5 mm`** 防裂 |
| 4 | [psu_cable_clamp_dc_print.stl](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/print_ready/psu_cable_clamp_dc_print.stl) | 1 | `29.0 × 8.4 × 6.0` | `1.24` | 平面顶朝下倒扣 (`220.3 mm²`) | 倒扣使锯齿朝上 0 悬空；**2 等宽 7 mm 压线槽 + 5 mm 隔离墙**，每槽 3 道防拉齿 |
| 5 | [mid_thermal_duct_print.stl](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/print_ready/mid_thermal_duct_print.stl) | 1 | `16.6 × 104.8 × 113.9` | `59.73` | 右端宽面倒立 (`573.8 mm²`) | 无外凸线卡；6 侧窗**顶部 45° 梯形收口（桥宽 `1.6 mm`）**、`9 mm` 静压腔、M3 联锁耳 |
| 6 | [charger_bottom_tray_print.stl](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/print_ready/charger_bottom_tray_print.stl) | 1 | `114.3 × 104.8 × 19.3` | `38.55` | 外底面 (`4,295.0 mm²`) | **下排 24 风道 45° 拱形收口（桥宽 `2.4 mm`）**、`1.8 mm` 底唇、贴底 M3 联锁耳、方案 2 |
| 7 | [charger_top_canopy_print.stl](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/print_ready/charger_top_canopy_print.stl) | 1 | `88.8 × 104.8 × 25.6` | `28.16` | 顶面朝下倒扣 (`7,565.8 mm²`) | 左柱连壁筋 + `6010` **1.8 mm 粗筋蜂窝 (37 孔)** + **4 处风扇孔 `0.2 mm` 桥接膜** + 右侧 45° 舌片 |
| 8 | [charger_usb_bezel_print.stl](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/print_ready/charger_usb_bezel_print.stl) | 1 | `17.4 × 104.8 × 4.5` | `4.02` | 平底全贴床 (`1,279.2 mm²`) | **0 悬空**；左侧 45° 压紧槽、`A2` 边距 **`2.40 mm`**、**`C1..A2` 完整无截断刻字** |
| 9 | [charger_dock_rail_front_print.stl](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/print_ready/charger_dock_rail_front_print.stl) | 1 | `100.0 × 10.1 × 3.3` | `2.36` | 纯平宽底朝下 (`851.3 mm²`) | **底面纯平无凹槽**；`2.8 mm` 45° 公燕尾 + `1.9 mm` 90° 锥形沉孔埋入 M3 沉头 |
| 10 | [charger_dock_rail_back_print.stl](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/print_ready/charger_dock_rail_back_print.stl) | 1 | `100.0 × 10.1 × 3.3` | `2.36` | 纯平宽底朝下 (`851.3 mm²`) | **底面纯平无凹槽**；`2.8 mm` 45° 公燕尾 + `1.9 mm` 90° 锥形沉孔埋入 M3 沉头 |

- **打印总计耗材与克重估算**：净体积 **`296.85 cm³`**（若选 ABS `1.04 g/cm³`、`4 墙 + 25%` 填充且小件 `100%` 实心，成品净重约 **`297 g`**，含 Brim 与擦料总耗材约 **`312 g`** / 按 **`310–325 g`** 核价；配套商家说明见 [ABS_3D打印要求说明.txt](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/print_ready/ABS_3D打印要求说明.txt)）。
- **推荐工艺与材料**：嘉立创首选 **SLS 灰黑色尼龙 `3201PA-F`**（HDT `147 °C`）；若选淘宝/闲鱼 FDM 农场请用**封闭仓纯 `ABS` 或 `ASA`**（严禁 PLA 与碳纤维 `CF` 导电料），`0.20 mm` 层高、`4 墙`、`25%` 填充、`0 支撑`（`mid_thermal_duct` 建议开 `5 mm Brim`）。
- **后处理捅膜提醒（重要）**：全部 **12 处平底沉头孔**（[psu_bottom_tray_print.stl](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/print_ready/psu_bottom_tray_print.stl) 底面 4 个尼龙螺丝沉孔、[psu_top_shell_print.stl](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/print_ready/psu_top_shell_print.stl) `8010` 风扇 4 孔、[charger_top_canopy_print.stl](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/print_ready/charger_top_canopy_print.stl) `6010` 风扇 4 孔）在沉头阶梯上方内置了 **`0.20 mm` 单层牺牲桥接膜**，打印完成后直接用 **M3 螺丝尖端或 `Ø3.2 mm` 钻头**轻捅破膜即可装机。

---

## 三、工程三维可视化与剖面验收图（4K 2× 超采样抗锯齿 + SSAO 环境光遮蔽渲染）

1. **组合态总装与剖切透视图 (`3840×1560`)**：[1_stacked_assembly_3d.png](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/renders/1_stacked_assembly_3d.png)
2. **分离独立使用状态对照图 (`3600×1620`)**：[2_separated_standalone_3d.png](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/renders/2_separated_standalone_3d.png)
3. **9 件全爆炸装配清单图 (`3200×2200`)**：[3_exploded_bom_view.png](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/renders/3_exploded_bom_view.png)
4. **纵横剖面、盲沉槽与双风道图 (`3200×2160`)**：[4_sections_thermal_safety.png](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/renders/4_sections_thermal_safety.png)
5. **关键结构与工艺修复 4K 微距特写图 (`3200×2000`)**：[5_detail_closeups_4k.png](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/renders/5_detail_closeups_4k.png)

---

## 四、机器自动化验证与高压安规合规指标

详细数据见 [modular_enclosure_report.json](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/modular_enclosure_report.json) 与生成源码 [gen_modular_enclosure.py](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/gen_modular_enclosure.py)、[zbuffer_renderer.py](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/zbuffer_renderer.py)、[modular_enclosure.scad](file:///e:/OpenCode/多口快充模块pcb设计/enclosure_modular/modular_enclosure.scad)。

| 验证项目 | 标准 / 门槛 | 实测结果 | 状态 |
| :--- | :--- | :--- | :---: |
| **水密与单连通壳体** | 全 20 个 STL `open_edges=0, non_manifold=0, shells=1` | `20/20 watertight = True, single_shell = True` | **PASS** |
| **FDM 逐层无悬臂体检** | 10/10 零件打印朝向逐层 `all_fdm_zero_cantilever` | `all_fdm_zero_cantilever = True (0 悬臂)`，最大开窗桥宽 `≤ 4.4 mm` | **PASS** |
| **12 处沉头孔牺牲桥接膜** | 功率底壳(4) / 功率顶壳(4) / 快充顶罩(4) 膜层实心闭合 | `sacrificial_countersink_membranes_ok = True` (`0.20 mm`) | **PASS** |
| **上盖柱完整度 & 面板互锁** | 功率上盖四角柱 `>=98%` + 快充盖/面板 45° 零干涉 | `psu_pillars_100pct_intact = True, overlap = 0.0` | **PASS** |
| **功率板全器件 3D 碰撞** | 全板 247 器件（含 45mm 电容 & 四角加筋尼龙柱）+ `8010` 扇 `= 0` | `248/248 项检查失败 = 0` | **PASS** |
| **快充板全器件 3D 碰撞** | 全板 235 器件（20/12.5mm 电容）+ `6010` 扇 + 散热片 `= 0` | `238/238 项检查失败 = 0` | **PASS** |
| **模块间滑轨与结构干涉** | 功率板↔中层风道↔快充导轨无穿模 | `psu_duct_sample_overlaps = 0, duct_rails_sample_overlaps = 0` | **PASS** |
| **蜂窝网最小连接筋宽** | `8010 / 6010` 筋宽 `>= 1.50 mm` 且无细弱断点 | 最小筋 **`1.80 mm`**，开孔率 **`50.7% / 50.0%`**，`-0.7 mm` 腐蚀单连通 | **PASS** |
| **USB 面板文字完整度** | `C1..C4 / A1..A2` 与 USB 开口重叠 `= 0.0` | `overlap = 0.0 mm²`, 最小净距 **`0.36 mm`** | **PASS** |
| **中层静压进风总面积** | `> 8010` 有效进风截面（`~2,420 mm²`） | **`3,102.2 mm²`** | **PASS** |
| **底壳 `L601` 盲沉槽净空/底厚** | 空气隙 `>= 1.50 mm` 且实心底壁 `>= 1.50 mm` | 净空 **`1.50 mm`** / 底壁 **`1.50 mm`** | **PASS** |
| **底板初次级加强隔筋** | 沿 `X = 103.8..105.8` 隔筋与底层器件不冲突 | 距底层 `U502/U504` 留空 **`3.20 mm`** | **PASS** |
| **功率板散热百叶宽度** | 符合 IEC 62368-1 `< 4.0 mm` 防触指试验 | **`3.00 mm`** | **PASS** |

---

## 五、配套五金、风扇、线材清单与装机红线

### 5.1 必须配套采购的五金与电子辅件
- **功率板专配（含安规强制项）**：
  - **`M3×20 mm` 纯尼龙沉头螺丝 × 4 颗**：**【安规强制红线】** 从底壳沉头穿过 PCB 四角 `Ø3.2 mm` NPTH 孔直接攻入上盖四角 `Ø2.8 mm` 绝缘柱（也可先用 M3 丝锥轻攻预螺纹），兼作 PCB 固定与合盖紧固；**严禁使用金属螺丝**！
  - **防脱锁 & 压线夹五金**：`M3×4×4.5 mm` 滚花铜热熔螺母 × 5 颗（1 颗压入功率板顶盖 `(42.5, 94.5)` 联锁孔，4 颗压入 AC/DC 压线座底孔）+ **`M3×10 mm` 盘头（圆头）螺丝 × 4 颗**（外露压紧 AC/DC 线夹各 2 颗）。
  - **`8010` 12V DC 散热风扇 × 1 台（`80×80×10 mm`，`71.5×71.5 mm` 孔距）**：**【电流红线】** 额定电流 **严禁超过 `0.25 A`（`3 W`）**（防止过载拉垮 `PS601` 417 mA 辅源），接 `J701` 2P 2.54 mm 接口，**风向向下吹入功率板**；配 `M3×14 mm`（或 `M3×16 mm`）沉头螺丝 + 螺母 × 4 套。
  - **6 片 `C4697` 散热片绝缘套件（B9 未关闭项提醒）**：`Q201`（TO-247 绝缘片+绝缘粒）、`D201` 与 `Q401..Q404`（5× TO-220 绝缘片+绝缘粒）及 `RT201/RT301` 引脚 PTFE 套管，装壳前务必万用表复测管壳对散热片绝缘无短路。
  - **220 VAC 进线 & 31.5V/27A 输出线**：三芯国标电源线（`Ø7.5–9.5 mm` 焊 `J101`）；双股并联 `14 AWG` 或 `12 AWG` `200 °C` 硅胶线（红正黑负焊 `J401`，总长约 `22–26 cm`，线端配 `XT60H-F` 母头）。
- **快充板专配**：
  - `80×80×7 mm` 针状铝散热片 × 1 + `70×80×3.5 mm` 玻纤增强导热硅胶垫 × 1 + **`25×20 mm` 高温聚酰亚胺（Kapton）/ 麦拉绝缘片 1 小片**（方案 2：贴在散热片靠近 XT60 引脚的左侧边缘上方以隔绝 `J1401` 引脚）。
  - **`6010` 12V DC 风扇 × 1（`60×60×10 mm`，`50×50 mm` 孔距）**，配 PH2.0 2P 插头接 `J701`，向下吹风；配 `M3×14 mm`（或 `M3×16 mm`）沉头螺丝 + 螺母 × 4 套。
  - `M3×4×4.5` 热熔螺母 × 4 + **`M3×20 mm`（或 `M3×18 mm`）90° 标准沉头螺丝 × 4**（从导轨底面 `1.9 mm` 深锥形沉孔穿过导轨、快充板底壳、PCB 拧入上盖/面板热熔螺母，螺丝头完全埋入不顶滑槽，右侧面板同时通过 45° 互锁压紧上盖）。
- **整机防脱 & 脚垫**：
  - **`M3×20 mm` 手拧滚花螺丝 × 1**（在左后侧 `(42.5, 94.5)` 从快充板底壳联锁耳向下穿过中层风道耳直锁功率板顶盖螺母）。
  - `Ø10×4 mm` 硅胶脚垫 × 4（贴功率板底壳）；`Ø8×2 mm` 硅胶脚垫 × 4（贴快充板导轨底面）。
