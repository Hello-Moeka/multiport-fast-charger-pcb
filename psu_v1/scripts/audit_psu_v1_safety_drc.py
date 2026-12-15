#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PSU v1 独立安全规范、四层叠层纪律、防膨胀与真实 3D 零碰撞几何 DRC 审计脚本 (方案 A Gate 3 核心硬闸门)
作者：verifier & spec-drc-4l（独立验收规范，严禁放水）

核心审计闸门（基于 shapely + numpy 直接解析 EasyEDA Pro .epcb2）：
1. 板框、4 层叠层与防补丁线膨胀纪律：
   - 精确 150.0×100.0 mm（容差 ±0.05 mm）；
   - 严格 4 层（L1 Top / L15 Inner1 / L16 Inner2 / L2 Bottom 均存在有效铜皮，其中 L15 与 L16 有效铜皮面积各 > 500 mm²，其余闲置内层 L17..L46 严格为 0 铜皮）；
   - 防补丁线膨胀闸门：排除 CRDT 历史 `|||` 墓碑后的活跃记录体积 <= 6.0 MB（原始文件 <= 15.0 MB），活跃铜层 LINE/TRACK 段总数 <= 2500；
2. 四角 M3 孔精确坐标与四层全净空：(4.5,4.5)/(145.5,4.5)/(4.5,95.5)/(145.5,95.5) 偏差 <= 0.005 mm，
   {1, 2, 15, 16} 全部四层铜皮/走线/过孔及非安装孔器件净空 >= 4.000 mm；
3. 工艺纪律：Top = THT 插件（47 颗）、Bottom = SMD 贴片（186 颗，0 反面乱放，0 QFN/DFN/BGA/0402/0603）；
4. 全四层 {1, 2, 15, 16} IEC 62368-1 加强绝缘与初级高压净距（逐层及四层并集严格成立）：
   - 初级–次级电气间隙（Clearance）>= 6.400 mm（目标 >= 8.000 mm）；
   - 初级–次级沿面爬电（Creepage，绕过宽度 >=1.0 mm 有效机械铣槽）>= 8.000 mm；
   - 机械铣槽距全部四层铜箔 >= 0.40 mm，跨界器件下方必有有效铣槽；
   - 全四层 AC_L-AC_N >= 2.0 mm、PRI_HV-PGND >= 2.0 mm（含 L15/L16 内层平面与高压 THT 通孔焊环/钻孔无盲区核查！）、PRI-PE >= 2.5 mm、SEC-PE >= 1.5 mm；
5. 四层功率载流截面（power_net_min_widths）：allow_dual_layer=True 汇总 {1, 2, 15, 16} 各导通层最窄截面之和，PFC_SW / LLC_HB_SW 保持单层紧凑低电容主干；
6. 27A 大电流阻焊开窗裸铜及手工补焊紫铜条覆盖性核查；
7. 真实 3D 本体间距、3 颗 C81482 53 顶点 H 型双面中腹凹槽贴装、拓扑分区合理性与 3D STEP 防幽灵硬闸门：
   - HS1/HS2/HS3 封装必须统一为 SINK-TH_L60.5-W11.0-P56.60-D1.4，精确使用其 L48 53 顶点非凸 H 型多边形校验双面中腹凹槽贴装
     （HS1: -Y[BD101]/+Y[Q201]，HS2: -Y[Q301,Q302]/+Y[D201]，HS3: -Y[Q401,Q402]/+Y[Q403,Q404]）：
     -Y 槽器件 rot_dev == rot_hs、+Y 槽器件 rot_dev == (rot_hs+180)%360，距中心腹板 y=±0.90mm 间隙 ∈ [0.05, 0.85] mm（0 面积重叠），
     距两端翼齿 (|x|>=21.55 on -Y / |x|>=17.75 on +Y) 净距 >= 0.80 mm，双面 9 颗管塑封正前方 3.0 mm 锁螺丝无遮挡；
   - 联合提取 2D L48+L3 (含 POLY 与 FILL)、关键大器件物理下限及 3D Model Transform（含第 4~6 项内部 rz 旋转角！）：
     除 9 对贴装配对外任意两颗 Top THT 器件净间距 >= 0.80 mm，全板所有器件联合 2D+3D 包络距四条板边内缩 >= 1.20 mm（0 悬空出界）；
   - 拓扑分区合理性硬校验：dist(RT101,K101)<=28mm、dist(C101,BD101)<=32mm、C301..303 簇最大跨距<=32mm、dist(C201,C202)<=36mm；
   - 扫描全部活跃 COMPONENT (含关联 DEVICE.META.attributes)，严禁残留 WJ45C / CAP-TH_L25.5-W16.5 / B2B-XH-A / XH2.5-4A / HEATSINK-TH_L32.0 等幽灵 3D STEP 模型。

使用方式：
  python audit_psu_v1_safety_drc.py --epcb2 <PCB.epcb2> [--spec <safety_spec.json>] [--out <report.json>]
  python audit_psu_v1_safety_drc.py --self-test
"""

from __future__ import annotations

import argparse
import collections
import heapq
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import shapely
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import nearest_points, unary_union

MIL_TO_MM = 0.0254
POURED_TO_MM = 0.254  # EasyEDA Pro POURED 实体使用 10-mil 单位 (0.254 mm)

LAYER_TOP = 1
LAYER_BOT = 2
LAYER_TOP_SILK = 3
LAYER_BOT_SILK = 4
LAYER_TOP_MASK = 5
LAYER_BOT_MASK = 6
LAYER_OUTLINE = 11
LAYER_MULTI = 12
LAYER_INNER1 = 15
LAYER_INNER2 = 16
LAYER_HOLE = 47
LAYER_COMP_SHAPE = 48

REQUIRED_4L_COPPER_LAYERS = (LAYER_TOP, LAYER_INNER1, LAYER_INNER2, LAYER_BOT)
REQUIRED_4L_SET = set(REQUIRED_4L_COPPER_LAYERS)
INNER_COPPER_LAYERS = set(range(15, 47))
UNUSED_INNER_COPPER_LAYERS = set(range(17, 47))
ALL_COPPER_LAYERS = {LAYER_TOP, LAYER_BOT} | INNER_COPPER_LAYERS

LAYER_NAMES = {
    1: "L1_TOP",
    2: "L2_BOT",
    5: "L5_TOP_SOLDER_MASK",
    6: "L6_BOT_SOLDER_MASK",
    11: "L11_OUTLINE",
    12: "L12_MULTI",
    15: "L15_INNER1",
    16: "L16_INNER2",
    47: "L47_HOLE",
    48: "L48_COMP_SHAPE",
}


def layer_label(lay: int) -> str:
    return LAYER_NAMES.get(lay, f"L{lay}")


DEFAULT_EPCB2_GLOB = r"e:\OpenCode\多口快充模块pcb设计\psu_v1\project\*\pcb\*.epcb2"
DEFAULT_OUT_PATH = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v1\project\psu_v1_safety_drc_audit.json")

M3_TARGETS = [
    ("M3_BL", 4.5, 4.5),
    ("M3_BR", 145.5, 4.5),
    ("M3_TL", 4.5, 95.5),
    ("M3_TR", 145.5, 95.5),
]

# 关键大体积 Top THT 器件最小物理 3D 包络下限（单位 mm）
DEFAULT_MIN_3D_ENVELOPES_MM: dict[str, dict[str, Any]] = {
    "C201":  {"shape": "CIRC", "dia_mm": 25.4},
    "C202":  {"shape": "CIRC", "dia_mm": 25.4},
    "L201":  {"shape": "RECT", "long_mm": 33.0, "short_mm": 15.2},
    "L301":  {"shape": "RECT", "long_mm": 25.5, "short_mm": 18.2},
    "T301":  {"shape": "PQ3535", "core_along_row_mm": 35.0, "bobbin_across_row_mm": 32.5},
    "T601":  {"shape": "RECT", "long_mm": 20.0, "short_mm": 17.0},
    "LF101": {"shape": "RECT", "long_mm": 31.0, "short_mm": 26.0},
    "K101":  {"shape": "RECT", "long_mm": 29.0, "short_mm": 12.7},
    "HS1":   {"shape": "RECT", "long_mm": 60.5, "short_mm": 11.0},
    "HS2":   {"shape": "RECT", "long_mm": 60.5, "short_mm": 11.0},
    "HS3":   {"shape": "RECT", "long_mm": 60.5, "short_mm": 11.0},
}

DEFAULT_FORBIDDEN_3D_MODELS: list[dict[str, str]] = [
    {"uuid": "8bc32538218d42c1a3ed0d5747390509", "title_pat": "WJ45C", "reason": "J101 DNP 裸焊盘严禁挂 WJ45C 接线端子 3D 模型"},
    {"uuid": "9fc9197eff124f02a16a85da72d2769d", "title_pat": "WJ45C", "reason": "J401 DNP 裸焊盘严禁挂 WJ45C 接线端子 3D 模型"},
    {"uuid": "76ec8ab8fa98481c97913216602e5617", "title_pat": "CAP-TH_L25.5-W16.5", "reason": "C101 严禁挂 30mm 大轴向/大盒电容 3D 模型"},
    {"uuid": "da75ca3cbe1640e3a052cffb4264bc1f", "title_pat": "B2B-XH-A", "reason": "J701 必须为无护套排针 HDR-M-2.54_1x2，严禁 B2B-XH-A"},
    {"uuid": "c446e4e7b33e4b93abd060089da81fad", "title_pat": "XH2.5-4A", "reason": "J702 必须为无护套排针 HDR-TH_4P-P2.54-V-M_1，严禁 XH2.5-4A"},
    {"uuid": "5e580975b79f42708e09dbb117726012", "title_pat": "HEATSINK-TH_L32.0", "reason": "HS2/HS3 必须统一为 C81482 SINK-TH_L60.5-W11.0，严禁 HEATSINK-TH_L32.0"},
]

# 默认安全审计规格（方案 A 四层板 150.0×100.0×1.6 mm）
DEFAULT_SAFETY_SPEC: dict[str, Any] = {
    "board_width_mm": 150.0,
    "board_height_mm": 100.0,
    "board_tol_mm": 0.05,
    "required_copper_layers": [1, 15, 16, 2],
    "min_outer_copper_area_mm2": 100.0,
    "min_inner_copper_area_mm2": 500.0,
    # 防补丁线膨胀闸门（依据 #102 & #105：排除 CRDT `|||` 历史墓碑后的活跃记录 <= 6.0 MB，活跃铜层 LINE <= 2500）
    "max_active_epcb2_size_mb": 6.0,
    "max_raw_epcb2_size_mb": 15.0,
    "max_track_segments": 2500,
    "m3_targets": [[name, x, y] for name, x, y in M3_TARGETS],
    "m3_pos_tol_mm": 0.005,
    "m3_keepout_mm": 4.0,
    "m3_drill_range_mm": [2.9, 3.6],
    # 全四层 IEC 62368-1 加强绝缘与初级净距红线
    "pri_sec_clearance_min_mm": 6.4,
    "pri_sec_clearance_target_mm": 8.0,
    "pri_sec_creepage_min_mm": 8.0,
    "pri_sec_creepage_target_mm": 8.0,
    "min_effective_slot_width_mm": 1.0,
    "slot_to_copper_min_mm": 0.40,
    "ac_l_to_n_min_mm": 2.0,
    "pri_hv_to_pgnd_min_mm": 2.0,
    "pri_to_pe_min_mm": 2.5,
    "sec_to_pe_min_mm": 1.5,
    # 工艺纪律与固定元件总数硬校验（233 = 47 Top THT + 186 Bottom SMD；自测小用例中可置 None）
    "expected_total_components": 233,
    "expected_top_tht_count": 47,
    "expected_bot_smd_count": 186,
    "allowed_top_smd": [],
    "allowed_bot_tht": [],
    "mounting_hole_designators": ["H1", "H2", "H3", "H4", "MH1", "MH2", "MH3", "MH4"],
    "slot_required_components": ["T301", "T601", "U502", "U504", "U603", "CY301"],
    # 27A 大电流正/负母线网络名
    "high_current_vout_nets": [r"^VOUT_31V5$", r"^VOUT_31", r"^OUT_31", r"^VOUT_POS$"],
    "high_current_sgnd_nets": [r"^SGND$", r"^VOUT_RET_NEG$", r"^OUT_GND$", r"^GND_SEC$"],
    "min_solder_mask_open_area_mm2": 35.0,
    "min_solder_mask_open_width_mm": 2.0,
    "solder_mask_to_other_net_min_mm": 0.50,
    # 同封装固有近距引脚局部豁免领圈（仅针对同一封装内间距 <2.05mm 的引脚自身焊盘 0.25mm 边缘，绝不豁免内层铺铜！）
    "same_pkg_close_pad_collar_mm": 0.25,
    # 真实 3D 几何、C81482 53 顶点 H 型双面凹槽与拓扑分区硬闸门（依据 #109）
    "board_overhang_allowed": [],
    "board_edge_inset_min_mm": 1.20,
    "top_tht_min_3d_gap_mm": 0.80,
    "heatsink_expected_footprint": "SINK-TH_L60.5-W11.0-P56.60-D1.4",
    "heatsink_web_half_thick_mm": 0.90,
    "heatsink_neg_y_pocket_half_w_mm": 21.55,
    "heatsink_pos_y_pocket_half_w_mm": 17.75,
    "heatsink_web_gap_range_mm": [0.05, 0.85],
    "heatsink_wing_fin_min_gap_mm": 0.80,
    "heatsink_screw_channel_depth_mm": 3.00,
    "heatsink_dual_groove_bindings": {
        "HS1": {"neg_y": ["BD101"], "pos_y": ["Q201"]},
        "HS2": {"neg_y": ["Q301", "Q302"], "pos_y": ["D201"]},
        "HS3": {"neg_y": ["Q401", "Q402"], "pos_y": ["Q403", "Q404"]},
    },
    "topology_max_center_distances_mm": [
        {"pair": ["RT101", "K101"], "max_dist_mm": 28.0, "desc": "AC 浪涌 NTC RT101 必须紧邻并联继电器 K101"},
        {"pair": ["C101", "BD101"], "max_dist_mm": 32.0, "desc": "整流桥输出薄膜电容 C101 必须紧邻 BD101"},
        {"pair": ["C201", "C202"], "max_dist_mm": 36.0, "desc": "两颗 Ø25.4mm PFC 主电解 C201/C202 必须成对紧凑布置"},
    ],
    "topology_max_cluster_spans_mm": [
        {"cluster": ["C301", "C302", "C303"], "max_span_mm": 32.0, "desc": "三颗并联 LLC 谐振电容 C301..C303 必须紧凑并排成簇"},
    ],
    "min_3d_envelopes_mm": DEFAULT_MIN_3D_ENVELOPES_MM,
    "forbidden_3d_models": DEFAULT_FORBIDDEN_3D_MODELS,
    "dnp_bare_pad_designators": ["J101", "J401"],
    "required_3d_model_titles": {
        "J701": "HDR-M-2.54_1x2",
        "J702": "HDR-TH_4P-P2.54-V-M_1",
        "HS1": "SINK-TH_L60.5-W11.0",
        "HS2": "SINK-TH_L60.5-W11.0",
        "HS3": "SINK-TH_L60.5-W11.0",
    },
    # 手工焊接工艺友好性硬底线
    "tht_smd_pad_gap_hard_min_mm": 0.50,
    "tht_smd_pad_gap_target_mm": 1.00,
    "forbidden_hard_solder_pkgs": [r"QFN", r"DFN", r"BGA", r"LGA", r"WLCSP", r"0201", r"0402", r"0603"],
    # 四层功率网络载流最窄截面硬闸门
    "power_net_min_widths": {
        "AC_L_IN":       {"min_width_mm": 2.30, "allow_dual_layer": True,  "endpoints": [("J101", "F101")]},
        "AC_L_FUSED":    {"min_width_mm": 2.30, "allow_dual_layer": True,  "endpoints": [("F101", "LF101")]},
        "AC_L_FILT":     {"min_width_mm": 2.30, "allow_dual_layer": True,  "endpoints": [("LF101", "RT101"), ("LF101", "K101")]},
        "AC_L_NTC":      {"min_width_mm": 2.30, "allow_dual_layer": True,  "endpoints": [("K101", "BD101"), ("RT101", "BD101")]},
        "AC_N_IN":       {"min_width_mm": 2.30, "allow_dual_layer": True,  "endpoints": [("J101", "LF101")]},
        "AC_N_FILT":     {"min_width_mm": 2.30, "allow_dual_layer": True,  "endpoints": [("LF101", "BD101")]},
        "HV_RECT_POS":   {"min_width_mm": 2.30, "allow_dual_layer": True,  "endpoints": [("BD101", "L201")]},
        "HV_RECT_RET":   {"min_width_mm": 2.30, "allow_dual_layer": True,  "endpoints": [("BD101", ["R210", "R211", "R212"])]},
        "PFC_SW":        {"min_width_mm": 2.30, "allow_dual_layer": False, "endpoints": [("L201", "Q201"), ("L201", "D201")]},
        "V_PFC_400V":    {"min_width_mm": 1.80, "allow_dual_layer": True,  "endpoints": [("D201", ["C201", "C202"]), (["C201", "C202"], "Q301")]},
        "PGND":          {"min_width_mm": 2.60, "allow_dual_layer": True,  "endpoints": [("Q201", ["C201", "C202"]), ("Q302", ["C201", "C202"])]},
        "LLC_HB_SW":     {"min_width_mm": 2.25, "allow_dual_layer": False, "endpoints": [("Q301", "L301"), ("Q302", "L301")]},
        "LLC_RES_NODE":  {"min_width_mm": 2.25, "allow_dual_layer": True,  "endpoints": [("L301", "T301")]},
        "LLC_CR_RET":    {"min_width_mm": 2.25, "allow_dual_layer": True,  "endpoints": [("T301", ["C301", "C302", "C303"])]},
        "SR_DRAIN_A":    {"min_width_mm": 8.00, "allow_dual_layer": True,  "endpoints": [("T301", ["Q401", "Q402"], 8.00), ("T301", "Q401", 4.00), ("T301", "Q402", 4.00)]},
        "SR_DRAIN_B":    {"min_width_mm": 8.00, "allow_dual_layer": True,  "endpoints": [("T301", ["Q403", "Q404"], 8.00), ("T301", "Q403", 4.00), ("T301", "Q404", 4.00)]},
        "VOUT_31V5":     {"min_width_mm": 10.00, "allow_dual_layer": True, "endpoints": [("T301", ["C401", "C402", "C403", "C404", "C405"], 10.00), (["C401", "C402", "C403", "C404", "C405"], "J401", 10.00)]},
        "VOUT_RET_NEG":  {"min_width_mm": 6.00, "allow_dual_layer": True,  "endpoints": [("J401", ["R410", "R411"], 6.00), ("J401", "R410", 3.00), ("J401", "R411", 3.00)]},
        "SGND":          {"min_width_mm": 10.00, "allow_dual_layer": True, "endpoints": [(["Q401", "Q402", "Q403", "Q404"], ["C401", "C402", "C403", "C404", "C405"], 10.00), (["C401", "C402", "C403", "C404", "C405"], ["R410", "R411"], 6.00)]},
    },
    "component_body_overrides_mm": {},
    # 电压域正则（含 DRAIN_AUX 等反激高压开关节点）
    "domain_patterns": {
        "PE": [r"^PE$", r"^EARTH$", r"^CHASSIS_PE$", r"^GND_PE$"],
        "PRI_AC_L": [r"^AC_L", r"^L_IN", r"^EMI_L", r"^LINE_"],
        "PRI_AC_N": [r"^AC_N", r"^N_IN", r"^EMI_N", r"^NEUT_"],
        "PRI_HV_BUS": [
            r"^HV_RECT_POS", r"^HV_", r"^PFC_BUS", r"^PFC_SW", r"^PFC_DRAIN", r"^V_PFC",
            r"^BUS_400", r"^BUS_390", r"^VBUS_HV", r"^RECT_POS", r"^BR_POS",
            r"^LLC_SW", r"^LLC_HB", r"^LLC_RES", r"^LLC_CR", r"^LLC_PRI", r"^LLC_BOOT", r"^LLC_HVG",
            r"^AUX_DRAIN", r"^DRAIN_AUX", r"^DRAIN_PRI", r"^AUX_RCD", r"^RCD_PRI", r"^FLY_DRAIN", r"^PRI_SW", r"^PRI_HV",
        ],
        "PRI_GND": [
            r"^PGND$", r"^HV_GND$", r"^PRI_GND$", r"^GND_PRI$", r"^HV_RECT_RET", r"^RECT_NEG", r"^BR_NEG",
            r"^VCC_PRI", r"^AUX_PRI", r"^AUX_FB_PRI", r"^AUX_VDD", r"^RELAY_",
            r"^PRI_", r"^PFC_", r"^LLC_", r"^OVP_PRI", r"^OCP_PRI", r"^DIS_PRI", r"^NTC_PRI", r"^STBY",
        ],
        "SEC": [
            r"^VOUT", r"^OUT_31", r"^BUS_31", r"^SEC_", r"^SGND$", r"^GND_SEC$", r"^OUT_GND$", r"^GND$",
            r"^SR_", r"^AUX_SEC", r"^AUX_12V", r"^VCC_12V", r"^FAN_", r"^NTC_FAN", r"^NTC_SEC",
            r"^FB_", r"^COMP_SEC", r"^SS_RAMP", r"^OVP_", r"^OCP_", r"^VREF", r"^POT_", r"^TRIM_",
            r"^LED_", r"^PWR_OK", r"^FAULT", r"^OTP_SEC",
        ],
    },
}


# =============================================================================
# 几何基础与 EasyEDA Pro .epcb2 解析器
# =============================================================================
def tessellate_arc(x1: float, y1: float, x2: float, y2: float, sweep_deg: float, step_deg: float = 10.0) -> list[tuple[float, float]]:
    if abs(sweep_deg) < 1e-4 or math.hypot(x2 - x1, y2 - y1) < 1e-7:
        return [(x2, y2)]
    th = math.radians(sweep_deg)
    dx, dy = x2 - x1, y2 - y1
    d = math.hypot(dx, dy)
    sin_half = math.sin(th * 0.5)
    if abs(sin_half) < 1e-7:
        return [(x2, y2)]
    tan_half = math.tan(th * 0.5)
    h = 0.0 if abs(tan_half) > 1e7 else (d * 0.5) / tan_half
    cx = (x1 + x2) * 0.5 + h * (-dy / d)
    cy = (y1 + y2) * 0.5 + h * (dx / d)
    r = (d * 0.5) / abs(sin_half)
    a1 = math.atan2(y1 - cy, x1 - cx)
    n_seg = max(2, int(math.ceil(abs(sweep_deg) / step_deg)))
    pts = [
        (cx + r * math.cos(a1 + th * (k / n_seg)), cy + r * math.sin(a1 + th * (k / n_seg)))
        for k in range(1, n_seg)
    ]
    pts.append((x2, y2))
    return pts


def subpath_to_points(subpath: list[Any], scale: float) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    if not subpath:
        return pts
    if isinstance(subpath[0], str) and subpath[0].upper() == "CIRCLE" and len(subpath) >= 4:
        cx, cy, r = float(subpath[1]) * scale, float(subpath[2]) * scale, float(subpath[3]) * scale
        return [(cx + r * math.cos(2 * math.pi * k / 24), cy + r * math.sin(2 * math.pi * k / 24)) for k in range(25)]
    if isinstance(subpath[0], str) and subpath[0].upper() == "R" and len(subpath) >= 5:
        x, y, w, h = [float(v) * scale for v in subpath[1:5]]
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]

    i = 0
    n = len(subpath)
    while i < n:
        tok = subpath[i]
        if tok in ("L", "M", "Z", "z"):
            i += 1
        elif tok == "ARC":
            if i + 3 < n and pts:
                deg = float(subpath[i + 1])
                nx = float(subpath[i + 2]) * scale
                ny = float(subpath[i + 3]) * scale
                pts.extend(tessellate_arc(pts[-1][0], pts[-1][1], nx, ny, deg))
                i += 4
            else:
                i += 1
        elif isinstance(tok, (int, float)) and i + 1 < n and isinstance(subpath[i + 1], (int, float)):
            pts.append((float(tok) * scale, float(subpath[i + 1]) * scale))
            i += 2
        else:
            i += 1
    return pts


def build_even_odd_polygon(rings: list[list[tuple[float, float]]]) -> Polygon | MultiPolygon:
    valid_rings = [r for r in rings if len(r) >= 3]
    if not valid_rings:
        return Polygon()
    if len(valid_rings) == 1:
        return Polygon(valid_rings[0]).buffer(0)
    try:
        poly = Polygon(valid_rings[0], valid_rings[1:]).buffer(0)
        if not poly.is_empty:
            return poly
    except Exception:
        pass
    acc = Polygon()
    for r in valid_rings:
        rp = Polygon(r).buffer(0)
        if not rp.is_empty and rp.area > 1e-5:
            acc = acc.symmetric_difference(rp).buffer(0)
    return acc


def transform_local_pt(lx: float, ly: float, cx: float, cy: float, angle_deg: float, is_bottom: bool) -> tuple[float, float]:
    """EasyEDA Pro 局部坐标 -> PCB 世界坐标（CCW 逆时针旋转；底面先沿本地 X 轴镜像 ly=-ly 再逆时针转 angle_deg，与嘉立创 2D/3D 渲染 100% 一致）。"""
    if is_bottom:
        ly = -ly
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    return (cx + lx * c - ly * s, cy + lx * s + ly * c)


def world_to_top_local_pt(wx: float, wy: float, cx: float, cy: float, angle_deg: float) -> tuple[float, float]:
    """PCB 世界坐标 -> Top 器件 (is_bottom=False) 局部坐标 (transform_local_pt 的精确逆变换)。"""
    dx = wx - cx
    dy = wy - cy
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    return (dx * c + dy * s, -dx * s + dy * c)


def transform_geom_to_world(local_geom: Any, cx: float, cy: float, angle_deg: float, is_bottom: bool) -> Any:
    if local_geom is None or local_geom.is_empty:
        return Polygon()
    if hasattr(local_geom, "geoms"):
        parts = [transform_geom_to_world(g, cx, cy, angle_deg, is_bottom) for g in local_geom.geoms]
        non_empty = [p for p in parts if not p.is_empty]
        return unary_union(non_empty).buffer(0) if non_empty else Polygon()
    if isinstance(local_geom, Polygon):
        ext = [transform_local_pt(x, y, cx, cy, angle_deg, is_bottom) for x, y in local_geom.exterior.coords]
        holes = [
            [transform_local_pt(x, y, cx, cy, angle_deg, is_bottom) for x, y in ring.coords]
            for ring in local_geom.interiors
        ]
        return Polygon(ext, holes).buffer(0)
    if isinstance(local_geom, LineString):
        pts = [transform_local_pt(x, y, cx, cy, angle_deg, is_bottom) for x, y in local_geom.coords]
        return LineString(pts)
    return Polygon()


def transform_geom_to_top_local(world_geom: Any, cx: float, cy: float, angle_deg: float) -> Any:
    if world_geom is None or world_geom.is_empty:
        return Polygon()
    if hasattr(world_geom, "geoms"):
        parts = [transform_geom_to_top_local(g, cx, cy, angle_deg) for g in world_geom.geoms]
        non_empty = [p for p in parts if not p.is_empty]
        return unary_union(non_empty).buffer(0) if non_empty else Polygon()
    if isinstance(world_geom, Polygon):
        ext = [world_to_top_local_pt(x, y, cx, cy, angle_deg) for x, y in world_geom.exterior.coords]
        holes = [
            [world_to_top_local_pt(x, y, cx, cy, angle_deg) for x, y in ring.coords]
            for ring in world_geom.interiors
        ]
        return Polygon(ext, holes).buffer(0)
    return Polygon()


def make_pad_polygon(cx: float, cy: float, pad_def: dict[str, Any], total_angle_deg: float) -> Polygon:
    ptype = str(pad_def.get("padType", "RECT")).upper()
    w = float(pad_def.get("width", 40.0)) * MIL_TO_MM
    h = float(pad_def.get("height", w / MIL_TO_MM)) * MIL_TO_MM
    if w <= 1e-4:
        w = 0.2
    if h <= 1e-4:
        h = w
    if ptype in ("ELLIPSE", "CIRCLE") and abs(w - h) < 1e-3:
        return Point(cx, cy).buffer(w * 0.5, resolution=12)
    if ptype == "OVAL":
        if w >= h:
            r = h * 0.5
            seg_half = max(0.0, (w - h) * 0.5)
            pts_l = [(-seg_half, 0.0), (seg_half, 0.0)]
        else:
            r = w * 0.5
            seg_half = max(0.0, (h - w) * 0.5)
            pts_l = [(0.0, -seg_half), (0.0, seg_half)]
        rad = math.radians(total_angle_deg)
        c, s = math.cos(rad), math.sin(rad)
        pts_w = [(cx + px * c - py * s, cy + px * s + py * c) for px, py in pts_l]
        if seg_half < 1e-4:
            return Point(cx, cy).buffer(r, resolution=12)
        return LineString(pts_w).buffer(r, resolution=10)
    hw, hh = w * 0.5, h * 0.5
    corners = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    rad = math.radians(total_angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    poly_pts = [(cx + px * c - py * s, cy + px * s + py * c) for px, py in corners]
    return Polygon(poly_pts).buffer(0)


def parse_path_geometry(path_field: Any, scale: float, fill: bool, stroke_w_mm: float = 0.0) -> Any:
    """将 EasyEDA Pro 的 POLY/FILL path 转换为 Shapely 几何对象。"""
    if not path_field:
        return Polygon()
    subpaths = path_field if isinstance(path_field[0], list) else [path_field]
    if fill:
        rings = [subpath_to_points(sp, scale) for sp in subpaths]
        return build_even_odd_polygon(rings)
    geoms = []
    for sp in subpaths:
        pts = subpath_to_points(sp, scale)
        if len(pts) >= 2:
            ls = LineString(pts)
            geoms.append(ls.buffer(max(0.02, stroke_w_mm * 0.5), cap_style=1) if stroke_w_mm > 0 else ls)
    return unary_union(geoms) if geoms else Polygon()


def parse_epcb2_safety(path: Path) -> dict[str, Any]:
    """完整解析 EasyEDA Pro .epcb2（含 CRDT 活跃字节统计、四层铜皮、封装焊盘与 L48/L3 局部包络、3D 模型属性、阻焊开窗、板框与铣槽）。"""
    dec = json.JSONDecoder()
    raw_bytes = path.read_bytes()
    raw_file_bytes = len(raw_bytes)
    lines = raw_bytes.decode("utf-8").splitlines()

    docs: list[dict[str, Any]] = []
    cur = None
    tombstone_line_count = 0
    tombstone_bytes = 0
    non_tombstone_bytes = 0

    for ln in lines:
        if "||" not in ln:
            continue
        ln_bytes = len(ln.encode("utf-8")) + 1
        h_str, b_str = ln.split("||", 1)
        bs = b_str.strip()
        h = json.loads(h_str)
        if h.get("type") == "DOCHEAD":
            non_tombstone_bytes += ln_bytes
            if cur is not None:
                docs.append(cur)
            cur = {"head": dec.raw_decode(bs)[0], "head_bytes": ln_bytes, "recs": {}}
        elif cur is not None:
            rid = (h.get("type"), h.get("id"))
            if not bs or bs == "|":
                tombstone_line_count += 1
                tombstone_bytes += ln_bytes
                cur["recs"].pop(rid, None)
            else:
                non_tombstone_bytes += ln_bytes
                cur["recs"][rid] = (h, dec.raw_decode(bs)[0], ln_bytes)
    if cur is not None:
        docs.append(cur)

    active_records_bytes = sum(
        int(d.get("head_bytes", 0)) + sum(int(rec[2]) for rec in d["recs"].values())
        for d in docs
    )

    footprints: dict[str, dict[Any, Any]] = {}
    devices: dict[str, dict[Any, Any]] = {}
    pcb_doc = None
    for d in docs:
        dt = d["head"].get("docType")
        uid = d["head"].get("uuid")
        if dt == "FOOTPRINT":
            footprints[uid] = d["recs"]
        elif dt == "DEVICE":
            devices[uid] = d["recs"]
        elif dt == "PCB":
            pcb_doc = d["recs"]

    if pcb_doc is None:
        raise RuntimeError(f"未在 {path} 中找到 PCB DOCHEAD 记录")

    raw_comps: dict[str, dict[str, Any]] = {}
    attrs_by_parent: dict[str, dict[str, Any]] = collections.defaultdict(dict)
    live_attrs_by_parent: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    pad_nets: dict[tuple[str, str], str] = {}
    pad_nets_by_num: dict[tuple[str, str], str] = {}
    tracks: list[dict[str, Any]] = []
    total_active_line_records = 0
    vias: list[dict[str, Any]] = []
    loose_pads: list[dict[str, Any]] = []
    pours: dict[str, dict[str, Any]] = {}
    poureds: dict[str, dict[str, Any]] = {}
    solid_copper_regions: list[dict[str, Any]] = []
    outline_polys: list[Polygon] = []
    outline_lines: list[LineString] = []
    mask_openings: dict[int, list[Any]] = {LAYER_TOP_MASK: [], LAYER_BOT_MASK: []}
    raw_slots: list[dict[str, Any]] = []
    active_layers: dict[int, dict[str, Any]] = {}
    rules: dict[str, Any] = {}
    bot_silk_strings: list[str] = []
    bot_silk_prims = 0
    top_silk_strings: list[str] = []
    poured_spokes_count = 0
    poured_spoke_widths: list[float] = []

    for (t, rid), rec_tuple in pcb_doc.items():
        b = rec_tuple[1]
        if not isinstance(b, dict):
            continue
        if t == "LAYER" and "layerId" in b:
            active_layers[int(b["layerId"])] = b
        elif t == "COMPONENT":
            raw_comps[rid] = {
                "id": rid,
                "layer": int(b.get("layerId", 1)),
                "x_mm": float(b.get("x", 0.0)) * MIL_TO_MM,
                "y_mm": float(b.get("y", 0.0)) * MIL_TO_MM,
                "angle": float(b.get("angle", 0.0)),
                "raw": b,
            }
        elif t == "ATTR":
            pid = b.get("parentId")
            if pid:
                k = str(b.get("key", "") or "")
                v = b.get("value")
                attrs_by_parent[pid][k] = v
                live_attrs_by_parent[pid].append({"id": str(rid), "key": k, "value": "" if v is None else str(v)})
        elif t == "PAD_NET":
            try:
                parts = json.loads(rid)
                comp_id, pnum, fp_pid = str(parts[1]), str(parts[2]), str(parts[3])
                net_name = str(b.get("padNet", "") or "").strip()
                pad_nets[(comp_id, fp_pid)] = net_name
                pad_nets_by_num[(comp_id, pnum)] = net_name
            except Exception:
                pass
        elif t == "LINE":
            total_active_line_records += 1
            lay = int(b.get("layerId", 0))
            x1, y1 = float(b["startX"]) * MIL_TO_MM, float(b["startY"]) * MIL_TO_MM
            x2, y2 = float(b["endX"]) * MIL_TO_MM, float(b["endY"]) * MIL_TO_MM
            w = float(b.get("width", 0.0)) * MIL_TO_MM
            if lay in ALL_COPPER_LAYERS:
                tracks.append({
                    "id": rid,
                    "net": str(b.get("netName", "") or "").strip(),
                    "layer": lay,
                    "x1": x1, "y1": y1, "x2": x2, "y2": y2, "w": w,
                })
            elif lay == LAYER_OUTLINE:
                outline_lines.append(LineString([(x1, y1), (x2, y2)]))
            elif lay in (LAYER_TOP_MASK, LAYER_BOT_MASK):
                mask_openings[lay].append(LineString([(x1, y1), (x2, y2)]).buffer(max(0.05, w * 0.5)))
        elif t == "VIA":
            vias.append({
                "id": rid,
                "net": str(b.get("netName", "") or "").strip(),
                "x": float(b["centerX"]) * MIL_TO_MM,
                "y": float(b["centerY"]) * MIL_TO_MM,
                "drill": float(b["holeDiameter"]) * MIL_TO_MM,
                "dia": float(b["viaDiameter"]) * MIL_TO_MM,
            })
        elif t == "PAD":
            cx = float(b.get("centerX", 0.0)) * MIL_TO_MM
            cy = float(b.get("centerY", 0.0)) * MIL_TO_MM
            hole = b.get("hole") or {}
            htype = str(hole.get("holeType", b.get("holeShape", "ROUND"))).upper()
            hw = float(hole.get("width", b.get("holeDiameter", 0.0)) or 0.0) * MIL_TO_MM
            hh = float(hole.get("height", hw / MIL_TO_MM) or 0.0) * MIL_TO_MM
            plated = bool(b.get("plated", True))
            lay = int(b.get("layerId", 12))
            def_pad = b.get("defaultPad") or {"padType": "ELLIPSE", "width": hw / MIL_TO_MM + 20, "height": hh / MIL_TO_MM + 20}
            ang = float(b.get("padAngle", 0.0)) + float(b.get("relativeAngle", 0.0))
            geom = make_pad_polygon(cx, cy, def_pad, ang)
            lp = {
                "id": rid,
                "num": str(b.get("num", "")),
                "net": str(b.get("netName", "") or "").strip(),
                "layer": lay,
                "x_mm": cx,
                "y_mm": cy,
                "hole_type": htype,
                "hole_w_mm": hw,
                "hole_h_mm": hh,
                "plated": plated,
                "geom": geom,
            }
            loose_pads.append(lp)
            if (not plated) and htype == "SLOT" and min(hw, hh) >= 0.5 and max(hw, hh) >= 2.0:
                slot_g = make_pad_polygon(cx, cy, {"padType": "OVAL", "width": hw / MIL_TO_MM, "height": hh / MIL_TO_MM}, ang)
                raw_slots.append({"source": "NPTH_SLOT_PAD", "id": rid, "geom": slot_g, "width_mm": min(hw, hh), "length_mm": max(hw, hh)})
        elif t == "HOLE":
            cx = float(b.get("centerX", b.get("x", 0.0))) * MIL_TO_MM
            cy = float(b.get("centerY", b.get("y", 0.0))) * MIL_TO_MM
            dia = float(b.get("holeDiameter", b.get("diameter", 0.0))) * MIL_TO_MM
            loose_pads.append({
                "id": rid,
                "num": str(b.get("num", "HOLE")),
                "net": "",
                "layer": LAYER_HOLE,
                "x_mm": cx,
                "y_mm": cy,
                "hole_type": "ROUND",
                "hole_w_mm": dia,
                "hole_h_mm": dia,
                "plated": False,
                "geom": Point(cx, cy).buffer(max(0.1, dia * 0.5)),
            })
        elif t == "POUR":
            pours[rid] = b
        elif t == "POURED":
            try:
                pid = json.loads(rid)[1]
                poureds[pid] = b
            except Exception:
                pass
        elif t == "RULE":
            rules[rid] = b
        elif t == "STRING":
            lay = int(b.get("layerId", 0))
            txt = str(b.get("text", "") or "").strip()
            if lay == LAYER_BOT_SILK and txt:
                bot_silk_strings.append(txt)
            elif lay == LAYER_TOP_SILK and txt:
                top_silk_strings.append(txt)
        elif t in ("POLY", "FILL", "REGION"):
            lay = int(b.get("layerId", 0))
            if lay == LAYER_BOT_SILK:
                bot_silk_prims += 1
            if lay == LAYER_OUTLINE:
                pgeom = parse_path_geometry(b.get("path"), MIL_TO_MM, fill=True)
                if not pgeom.is_empty and pgeom.area > 0.1:
                    if isinstance(pgeom, Polygon):
                        outline_polys.append(pgeom)
                    elif isinstance(pgeom, MultiPolygon):
                        outline_polys.extend(list(pgeom.geoms))
                else:
                    ls = parse_path_geometry(b.get("path"), MIL_TO_MM, fill=False)
                    if not ls.is_empty:
                        outline_lines.append(ls)
            elif lay in (LAYER_TOP_MASK, LAYER_BOT_MASK):
                is_fill = (t in ("FILL", "REGION")) or (str(b.get("fillStyle", "")).upper() == "SOLID")
                w = float(b.get("width", 0.0)) * MIL_TO_MM
                mgeom = parse_path_geometry(b.get("path"), MIL_TO_MM, fill=is_fill, stroke_w_mm=w)
                if not mgeom.is_empty:
                    mask_openings[lay].append(mgeom)
            elif lay in ALL_COPPER_LAYERS:
                is_fill = (t in ("FILL", "REGION")) or (str(b.get("fillStyle", "")).upper() == "SOLID")
                w = float(b.get("width", 0.0)) * MIL_TO_MM
                cgeom = parse_path_geometry(b.get("path"), MIL_TO_MM, fill=is_fill, stroke_w_mm=w)
                if not cgeom.is_empty and cgeom.area > 1e-4:
                    solid_copper_regions.append({
                        "id": rid,
                        "type": t,
                        "net": str(b.get("netName", "") or "").strip(),
                        "layer": lay,
                        "geom": cgeom.buffer(0),
                    })
        elif t == "RECT":
            lay = int(b.get("layerId", 0))
            if lay in (LAYER_TOP_MASK, LAYER_BOT_MASK, LAYER_OUTLINE) or lay in ALL_COPPER_LAYERS:
                x1, y1 = float(b.get("dotX1", b.get("x", 0.0))) * MIL_TO_MM, float(b.get("dotY1", b.get("y", 0.0))) * MIL_TO_MM
                x2, y2 = float(b.get("dotX2", x1 / MIL_TO_MM + b.get("width", 0.0))) * MIL_TO_MM, float(b.get("dotY2", y1 / MIL_TO_MM + b.get("height", 0.0))) * MIL_TO_MM
                rbox = box(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
                if lay == LAYER_OUTLINE and rbox.area > 0.1:
                    outline_polys.append(rbox)
                elif lay in (LAYER_TOP_MASK, LAYER_BOT_MASK):
                    mask_openings[lay].append(rbox)
                elif lay in ALL_COPPER_LAYERS and rbox.area > 1e-4:
                    solid_copper_regions.append({
                        "id": rid,
                        "type": "RECT",
                        "net": str(b.get("netName", "") or "").strip(),
                        "layer": lay,
                        "geom": rbox,
                    })

    # 识别最外板框与 L11 内部机械铣槽
    board_poly = Polygon()
    if outline_polys:
        outline_polys.sort(key=lambda g: g.area, reverse=True)
        board_poly = outline_polys[0]
        for inner in outline_polys[1:]:
            if inner.within(board_poly.buffer(0.1)) and inner.area >= 0.5:
                mrr = inner.minimum_rotated_rectangle
                coords = list(mrr.exterior.coords)
                if len(coords) >= 4:
                    e1 = math.hypot(coords[1][0] - coords[0][0], coords[1][1] - coords[0][1])
                    e2 = math.hypot(coords[2][0] - coords[1][0], coords[2][1] - coords[1][1])
                    sw, sl = min(e1, e2), max(e1, e2)
                else:
                    bx0, by0, bx1, by1 = inner.bounds
                    sw, sl = min(bx1 - bx0, by1 - by0), max(bx1 - bx0, by1 - by0)
                raw_slots.append({"source": "OUTLINE_CUTOUT", "id": f"slot_{len(raw_slots)+1}", "geom": inner, "width_mm": sw, "length_mm": sl})
    elif outline_lines:
        u_lines = unary_union(outline_lines)
        bx0, by0, bx1, by1 = u_lines.bounds
        board_poly = box(bx0, by0, bx1, by1)

    # 解析 docType == "DEVICE" 子文档 META.attributes（供活跃 COMPONENT 通过 ATTR["Device"] 继承，组件级显式 ATTR 优先覆写）
    device_meta_attrs: dict[str, dict[str, str]] = {}
    for duid, drecs in devices.items():
        dattrs: dict[str, str] = {}
        for (dt_rec, _), d_tuple in drecs.items():
            db = d_tuple[1]
            if not isinstance(db, dict):
                continue
            if dt_rec == "META":
                if isinstance(db.get("attributes"), dict):
                    for ak, av in db["attributes"].items():
                        dattrs[str(ak)] = "" if av is None else str(av)
                if "title" in db and "DeviceName" not in dattrs:
                    dattrs.setdefault("DeviceMetaTitle", "" if db["title"] is None else str(db["title"]))
            elif dt_rec == "ATTR" and "key" in db:
                dattrs[str(db["key"])] = "" if db.get("value") is None else str(db.get("value"))
        device_meta_attrs[duid] = dattrs

    # 展开器件封装焊盘（四层通孔展开至 [1,15,16,2]）、局部 L48/L3 图元包络与合并 DEVICE+COMPONENT 3D 模型属性
    components: dict[str, dict[str, Any]] = {}
    for cid, c in raw_comps.items():
        comp_attrs = attrs_by_parent.get(cid, {})
        comp_live_attrs = live_attrs_by_parent.get(cid, [])
        dev_uid = str(comp_attrs.get("Device", "") or "").strip()
        inherited_dev_attrs = device_meta_attrs.get(dev_uid, {}) if dev_uid else {}
        # 组件级显式 ATTR 优先覆写 DEVICE.META.attributes（如组件级显式置 "3D Model": ""）
        attrs: dict[str, Any] = dict(inherited_dev_attrs)
        for ak, av in comp_attrs.items():
            attrs[ak] = av

        # 构造用于幽灵 3D 模型审计的有效属性列表：未被组件级 ATTR 显式覆写的 DEVICE 属性 + 全部组件级存活 ATTR
        overridden_keys = set(comp_attrs.keys())
        live_attrs: list[dict[str, Any]] = [
            {"id": f"DEVICE:{dev_uid}:{dk}", "key": dk, "value": dv, "source": "DEVICE"}
            for dk, dv in inherited_dev_attrs.items()
            if dk not in overridden_keys
        ] + [
            {**item, "source": "COMPONENT"}
            for item in comp_live_attrs
        ]
        des = str(attrs.get("Designator", "")).strip() or cid
        fp_uid = str(attrs.get("Footprint", "")).strip()
        is_bot = (c["layer"] == LAYER_BOT)
        fp_recs = footprints.get(fp_uid, {})
        fp_title = ""
        pads_world: list[dict[str, Any]] = []
        pads_local: list[dict[str, Any]] = []
        local_l48_geoms: list[Any] = []
        local_silk_geoms: list[Any] = []
        body_geoms: list[Any] = []
        silk_geoms: list[Any] = []
        has_tht_pad = False
        has_smd_pad = False

        for (ft, fid), fp_tuple in fp_recs.items():
            fb = fp_tuple[1]
            if not isinstance(fb, dict):
                continue
            if ft == "META":
                fp_title = str(fb.get("title", ""))
            elif ft == "PAD":
                pnum = str(fb.get("num", ""))
                lx = float(fb.get("centerX", 0.0)) * MIL_TO_MM
                ly = float(fb.get("centerY", 0.0)) * MIL_TO_MM
                wx, wy = transform_local_pt(lx, ly, c["x_mm"], c["y_mm"], c["angle"], is_bot)
                fp_lay = int(fb.get("layerId", 1))
                hole = fb.get("hole") or {}
                hw = float(hole.get("width", fb.get("holeDiameter", 0.0)) or 0.0) * MIL_TO_MM
                hh = float(hole.get("height", hw / MIL_TO_MM) or 0.0) * MIL_TO_MM
                plated = bool(fb.get("plated", True))
                is_tht = (fp_lay == LAYER_MULTI) or (hw > 0.01) or (hh > 0.01)
                if is_tht:
                    has_tht_pad = True
                    # 四层板中金属化通孔焊盘贯穿全部四个有效铜层 {1, 15, 16, 2}
                    w_layers = list(REQUIRED_4L_COPPER_LAYERS) if plated else [LAYER_TOP, LAYER_BOT]
                else:
                    has_smd_pad = True
                    w_layers = [LAYER_BOT if (is_bot ^ (fp_lay == LAYER_BOT)) else LAYER_TOP]

                pad_ang = float(fb.get("padAngle", 0.0))
                tot_ang = (-pad_ang + c["angle"]) if is_bot else (pad_ang + c["angle"])
                def_pad = fb.get("defaultPad") or {"padType": "RECT", "width": 40, "height": 40}
                pgeom = make_pad_polygon(wx, wy, def_pad, tot_ang)
                pgeom_local = make_pad_polygon(lx, ly, def_pad, pad_ang)
                net = pad_nets.get((cid, str(fid)), pad_nets_by_num.get((cid, pnum), ""))
                pads_world.append({
                    "num": pnum,
                    "net": net,
                    "x_mm": wx,
                    "y_mm": wy,
                    "lx_mm": lx,
                    "ly_mm": ly,
                    "is_tht": is_tht,
                    "plated": plated,
                    "hole_w_mm": hw,
                    "hole_h_mm": hh,
                    "layers": w_layers,
                    "geom": pgeom,
                })
                pads_local.append({"num": pnum, "net": net, "lx_mm": lx, "ly_mm": ly, "geom": pgeom_local})
            elif ft in ("POLY", "FILL", "REGION", "RECT", "LINE", "ARC", "CIRCLE", "ELLIPSE"):
                flay = int(fb.get("layerId", 0))
                if flay in (LAYER_COMP_SHAPE, LAYER_TOP_SILK, LAYER_BOT_SILK):
                    stroke_r = max(0.025, min(0.15, float(fb.get("width", 0.0) or 0.0) * MIL_TO_MM * 0.5))
                    local_prims: list[Any] = []
                    if ft == "RECT":
                        x1, y1 = float(fb.get("dotX1", fb.get("x", 0.0))) * MIL_TO_MM, float(fb.get("dotY1", fb.get("y", 0.0))) * MIL_TO_MM
                        x2, y2 = float(fb.get("dotX2", x1 / MIL_TO_MM + fb.get("width", 0.0))) * MIL_TO_MM, float(fb.get("dotY2", y1 / MIL_TO_MM + fb.get("height", 0.0))) * MIL_TO_MM
                        local_prims.append(box(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)))
                    elif ft == "LINE":
                        x1, y1 = float(fb.get("startX", 0.0)) * MIL_TO_MM, float(fb.get("startY", 0.0)) * MIL_TO_MM
                        x2, y2 = float(fb.get("endX", 0.0)) * MIL_TO_MM, float(fb.get("endY", 0.0)) * MIL_TO_MM
                        if math.hypot(x2 - x1, y2 - y1) > 1e-4:
                            local_prims.append(LineString([(x1, y1), (x2, y2)]).buffer(stroke_r))
                    elif ft == "ARC":
                        x1, y1 = float(fb.get("startX", 0.0)) * MIL_TO_MM, float(fb.get("startY", 0.0)) * MIL_TO_MM
                        x2, y2 = float(fb.get("endX", 0.0)) * MIL_TO_MM, float(fb.get("endY", 0.0)) * MIL_TO_MM
                        sw = float(fb.get("arcAngle", fb.get("sweepAngle", 0.0)))
                        pts_a = [(x1, y1)] + tessellate_arc(x1, y1, x2, y2, sw)
                        if len(pts_a) >= 2:
                            local_prims.append(LineString(pts_a).buffer(stroke_r))
                    elif ft in ("CIRCLE", "ELLIPSE"):
                        cx_l = float(fb.get("centerX", fb.get("cx", 0.0))) * MIL_TO_MM
                        cy_l = float(fb.get("centerY", fb.get("cy", 0.0))) * MIL_TO_MM
                        rx = float(fb.get("radius", fb.get("radiusX", 0.0))) * MIL_TO_MM
                        ry = float(fb.get("radiusY", rx / MIL_TO_MM)) * MIL_TO_MM
                        if rx > 0.02 and ry > 0.02:
                            pts_c = [
                                (cx_l + rx * math.cos(2 * math.pi * k / 28), cy_l + ry * math.sin(2 * math.pi * k / 28))
                                for k in range(29)
                            ]
                            local_prims.append(Polygon(pts_c).buffer(0))
                    else:
                        # POLY / FILL / REGION：完整支持实心多环 FILL 与闭合/开放 POLY 路径
                        pf = fb.get("path")
                        if pf:
                            is_fill_prim = (ft in ("FILL", "REGION")) or (str(fb.get("fillStyle", "")).upper() == "SOLID")
                            sps = pf if isinstance(pf[0], list) else [pf]
                            if is_fill_prim:
                                rings_l = [subpath_to_points(sp, MIL_TO_MM) for sp in sps]
                                pg = build_even_odd_polygon(rings_l)
                                if not pg.is_empty:
                                    local_prims.append(pg)
                            for sp in sps:
                                pts_p = subpath_to_points(sp, MIL_TO_MM)
                                if len(pts_p) >= 3:
                                    gp = Polygon(pts_p).buffer(0)
                                    if gp.is_empty or gp.area <= 1e-4:
                                        gp = LineString(pts_p).buffer(stroke_r)
                                    local_prims.append(gp)
                                elif len(pts_p) == 2:
                                    local_prims.append(LineString(pts_p).buffer(stroke_r))

                    for lg in local_prims:
                        if lg is None or lg.is_empty:
                            continue
                        wg = transform_geom_to_world(lg, c["x_mm"], c["y_mm"], c["angle"], is_bot)
                        if wg.is_empty:
                            continue
                        if flay == LAYER_COMP_SHAPE:
                            local_l48_geoms.append(lg)
                            body_geoms.append(wg)
                        else:
                            local_silk_geoms.append(lg)
                            silk_geoms.append(wg)

        silk_poly = unary_union(silk_geoms).convex_hull if silk_geoms else Polygon()
        if body_geoms:
            body_poly = unary_union(body_geoms).convex_hull
        elif silk_geoms:
            body_poly = silk_poly
        elif pads_world:
            body_poly = unary_union([p["geom"] for p in pads_world]).envelope
        else:
            body_poly = Point(c["x_mm"], c["y_mm"]).buffer(0.5)

        combined_real = [g for g in (body_geoms + silk_geoms) if not g.is_empty]
        real_outline_poly = unary_union(combined_real).convex_hull if combined_real else body_poly

        combined_local = [g for g in (local_l48_geoms + local_silk_geoms) if not g.is_empty]
        local_l48_nonconvex = unary_union([g for g in local_l48_geoms if not g.is_empty]).buffer(0) if local_l48_geoms else Polygon()
        if combined_local:
            local_envelope_poly = unary_union(combined_local).convex_hull
        elif pads_local:
            local_envelope_poly = unary_union([p["geom"] for p in pads_local]).convex_hull
        else:
            local_envelope_poly = Point(0.0, 0.0).buffer(0.5)

        mount_type = "THT" if has_tht_pad else ("SMD" if has_smd_pad else "MECH")
        components[des] = {
            "id": cid,
            "designator": des,
            "layer": c["layer"],
            "x_mm": c["x_mm"],
            "y_mm": c["y_mm"],
            "angle": c["angle"],
            "fp_uid": fp_uid,
            "fp_title": fp_title,
            "mount_type": mount_type,
            "pads": pads_world,
            "pads_local": pads_local,
            "attrs": dict(attrs),
            "live_attrs": live_attrs,
            "body_geom": body_poly,
            "silk_geom": silk_poly,
            "real_outline_geom": real_outline_poly,
            "local_envelope_geom": local_envelope_poly,
            "local_l48_nonconvex_geom": local_l48_nonconvex,
        }

    # 展开真实镂空 POURED 铜皮（覆盖全部有效铜层，并记录未重建铺铜）
    poured_polys: list[dict[str, Any]] = []
    unpoured_pours: list[dict[str, Any]] = []
    for pid, pinfo in pours.items():
        net = str(pinfo.get("netName", "") or "").strip()
        lay = int(pinfo.get("layerId", 0))
        if lay not in ALL_COPPER_LAYERS:
            continue
        if pid not in poureds:
            unpoured_pours.append({"pour_id": pid, "name": str(pinfo.get("name", pid)), "net": net, "layer": lay})
            continue
        fills = poureds[pid].get("pourFill", [])
        islands = []
        for item in fills:
            if item.get("fill", False):
                rings = [subpath_to_points(sp, POURED_TO_MM) for sp in item.get("path", [])]
                poly = build_even_odd_polygon(rings)
                if not poly.is_empty and poly.area > 1e-4:
                    islands.append(poly)
            else:
                sw = float(item.get("strokeWidth", 0.0)) * POURED_TO_MM
                if sw > 0.01:
                    poured_spokes_count += len(item.get("path", []))
                    poured_spoke_widths.append(round(sw, 3))
        if islands:
            poured_polys.append({
                "pour_id": pid,
                "name": str(pinfo.get("name", pid)),
                "net": net,
                "layer": lay,
                "geom": unary_union(islands).buffer(0),
            })
        else:
            unpoured_pours.append({"pour_id": pid, "name": str(pinfo.get("name", pid)), "net": net, "layer": lay})

    return {
        "board_poly": board_poly,
        "components": components,
        "tracks": tracks,
        "total_active_line_records": total_active_line_records,
        "vias": vias,
        "loose_pads": loose_pads,
        "pours": pours,
        "poured_polys": poured_polys,
        "unpoured_pours": unpoured_pours,
        "solid_copper_regions": solid_copper_regions,
        "mask_openings": mask_openings,
        "slots": raw_slots,
        "active_layers": active_layers,
        "rules": rules,
        "bot_silk_strings": bot_silk_strings,
        "bot_silk_prims": bot_silk_prims,
        "top_silk_strings": top_silk_strings,
        "poured_spokes_count": poured_spokes_count,
        "poured_spoke_widths_mm": sorted(set(poured_spoke_widths)),
        "file_stats": {
            "raw_file_bytes": raw_file_bytes,
            "non_tombstone_bytes": non_tombstone_bytes,
            "active_records_bytes": active_records_bytes,
            "tombstone_line_count": tombstone_line_count,
            "tombstone_bytes": tombstone_bytes,
        },
    }


# =============================================================================
# 栅格测地线爬电距离求解器（严格绕过机械铣槽与板外区域）
# =============================================================================
def rasterize_geom(geom: Any, xmin: float, ymin: float, step: float, nx: int, ny: int) -> np.ndarray:
    mask = np.zeros((ny, nx), dtype=bool)
    if geom is None or geom.is_empty:
        return mask
    geoms = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
    from shapely import contains_xy, intersects_xy

    for g in geoms:
        if g.is_empty:
            continue
        gx0, gy0, gx1, gy1 = g.bounds
        ix0 = max(0, int(math.floor((gx0 - xmin) / step)) - 1)
        ix1 = min(nx - 1, int(math.ceil((gx1 - xmin) / step)) + 1)
        iy0 = max(0, int(math.floor((gy0 - ymin) / step)) - 1)
        iy1 = min(ny - 1, int(math.ceil((gy1 - ymin) / step)) + 1)
        if ix1 < ix0 or iy1 < iy0:
            continue
        xs = xmin + (np.arange(ix0, ix1 + 1) + 0.5) * step
        ys = ymin + (np.arange(iy0, iy1 + 1) + 0.5) * step
        XX, YY = np.meshgrid(xs, ys)
        sub = contains_xy(g, XX, YY)
        if not np.any(sub):
            sub = intersects_xy(g.buffer(step * 0.5), XX, YY)
        mask[iy0:iy1 + 1, ix0:ix1 + 1] |= sub
    return mask


def compute_creepage_geodesic(
    board_poly: Polygon,
    src_geom: Any,
    dst_geom: Any,
    effective_slots: list[Polygon],
    step_mm: float = 0.25,
) -> dict[str, Any]:
    if src_geom is None or src_geom.is_empty or dst_geom is None or dst_geom.is_empty:
        return {"creepage_mm": None, "note": "缺少初级或次级铜箔几何"}

    euclid = float(src_geom.distance(dst_geom))
    p1, p2 = nearest_points(src_geom, dst_geom)
    direct_line = LineString([p1, p2])
    slot_union = unary_union(effective_slots).buffer(0) if effective_slots else Polygon()
    if slot_union.is_empty or (not direct_line.intersects(slot_union) and direct_line.within(board_poly.buffer(0.05))):
        return {
            "creepage_mm": round(euclid, 3),
            "clearance_direct_mm": round(euclid, 3),
            "method": "direct_unobstructed",
            "endpoints_mm": [[round(p1.x, 2), round(p1.y, 2)], [round(p2.x, 2), round(p2.y, 2)]],
        }

    bx0, by0, bx1, by1 = board_poly.bounds
    nx = int(math.ceil((bx1 - bx0) / step_mm))
    ny = int(math.ceil((by1 - by0) / step_mm))

    walkable = rasterize_geom(board_poly, bx0, by0, step_mm, nx, ny)
    if not slot_union.is_empty:
        slot_mask = rasterize_geom(slot_union, bx0, by0, step_mm, nx, ny)
        walkable &= ~slot_mask

    src_mask = rasterize_geom(src_geom, bx0, by0, step_mm, nx, ny) & walkable
    dst_mask = rasterize_geom(dst_geom, bx0, by0, step_mm, nx, ny) & walkable
    if not np.any(src_mask) or not np.any(dst_mask):
        return {
            "creepage_mm": round(euclid, 3),
            "clearance_direct_mm": round(euclid, 3),
            "method": "fallback_euclid_empty_mask",
            "endpoints_mm": [[round(p1.x, 2), round(p1.y, 2)], [round(p2.x, 2), round(p2.y, 2)]],
        }

    dist = np.full((ny, nx), np.inf, dtype=np.float64)
    pq: list[tuple[float, int, int]] = []
    sy_idx, sx_idx = np.nonzero(src_mask)
    for y_i, x_i in zip(sy_idx.tolist(), sx_idx.tolist()):
        dist[y_i, x_i] = 0.0
        heapq.heappush(pq, (0.0, y_i, x_i))

    diag = step_mm * math.sqrt(2.0)
    nbrs = [
        (-1, 0, step_mm), (1, 0, step_mm), (0, -1, step_mm), (0, 1, step_mm),
        (-1, -1, diag), (-1, 1, diag), (1, -1, diag), (1, 1, diag),
    ]

    hit_dist = None
    hit_xy = None
    while pq:
        d_cur, cy, cx = heapq.heappop(pq)
        if d_cur > dist[cy, cx] + 1e-9:
            continue
        if dst_mask[cy, cx]:
            hit_dist = d_cur
            hit_xy = (round(bx0 + (cx + 0.5) * step_mm, 2), round(by0 + (cy + 0.5) * step_mm, 2))
            break
        for dy, dx, cost in nbrs:
            ny_i, nx_i = cy + dy, cx + dx
            if 0 <= ny_i < ny and 0 <= nx_i < nx and walkable[ny_i, nx_i]:
                if dy != 0 and dx != 0:
                    if not (walkable[cy + dy, cx] or walkable[cy, cx + dx]):
                        continue
                nd = d_cur + cost
                if nd < dist[ny_i, nx_i]:
                    dist[ny_i, nx_i] = nd
                    heapq.heappush(pq, (nd, ny_i, nx_i))

    if hit_dist is None:
        return {
            "creepage_mm": 999.0,
            "clearance_direct_mm": round(euclid, 3),
            "method": "geodesic_fully_separated_by_slot",
            "endpoints_mm": [[round(p1.x, 2), round(p1.y, 2)], [round(p2.x, 2), round(p2.y, 2)]],
        }
    creep = max(euclid, hit_dist)
    return {
        "creepage_mm": round(creep, 3),
        "clearance_direct_mm": round(euclid, 3),
        "method": f"geodesic_grid_{step_mm}mm",
        "hit_dst_mm": list(hit_xy) if hit_xy else None,
        "direct_endpoints_mm": [[round(p1.x, 2), round(p1.y, 2)], [round(p2.x, 2), round(p2.y, 2)]],
    }


def classify_safety_domain(net: str, spec: dict[str, Any]) -> str:
    if not net:
        return "UNCONNECTED"
    u = net.upper()
    dom_pats = spec["domain_patterns"]
    for dom in ("PE", "PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS", "PRI_GND", "SEC"):
        for pat in dom_pats.get(dom, []):
            if re.search(pat, u):
                return dom
    return "UNKNOWN"


def _dinic_maxflow_int(
    n: int,
    s: int,
    t: int,
    head: list[int],
    to: list[int],
    cap: list[int],
    nxt: list[int],
    flow_limit: int,
) -> int:
    """纯 Python 整数容量 Dinic 最大流/最小割求解器（BFS 分层 + 当前弧 + 死路剪枝 + max_w 流量早停）。"""
    flow = 0
    while flow < flow_limit:
        level = [-1] * n
        level[s] = 0
        q = collections.deque([s])
        while q:
            u = q.popleft()
            lu1 = level[u] + 1
            e = head[u]
            while e != -1:
                v = to[e]
                if cap[e] > 0 and level[v] < 0:
                    level[v] = lu1
                    if v == t:
                        q.clear()
                        break
                    q.append(v)
                e = nxt[e]
        if level[t] < 0:
            break
        cur = head[:]

        def dfs(u: int, pushed: int) -> int:
            if u == t or pushed == 0:
                return pushed
            total = 0
            e = cur[u]
            lu1 = level[u] + 1
            while e != -1:
                cur[u] = e
                v = to[e]
                ce = cap[e]
                if level[v] == lu1 and ce > 0:
                    tr = dfs(v, pushed if pushed < ce else ce)
                    if tr > 0:
                        cap[e] -= tr
                        cap[e ^ 1] += tr
                        total += tr
                        pushed -= tr
                        if pushed == 0:
                            break
                e = nxt[e]
            if total == 0:
                level[u] = -1
            return total

        p = dfs(s, flow_limit - flow)
        if p == 0:
            break
        flow += p
    return flow


def measure_layer_bottleneck_width(cu_geom: Any, src_geom: Any, dst_geom: Any, max_w: float = 20.0) -> float:
    """
    真实二维平面各向同性最大流/最小割有效载流截面测宽器 (Planar Isotropic Min-Cut / Max-Flow Width, mm)：
    - 严禁填洞作弊：100% 原样保留 cu_geom 中所有过孔反焊盘针孔、异网走线割缝与挖空；
    - 自适应粗栅格 h_coarse (<=500mm² 用 0.25mm，整板大平面按 sqrt(cu_area/2500) 锁定活跃节点 <=2600) + 细颈回退栅格；
    - 采用 Pell 整数化 Boykov-Kolmogorov 8 邻域各向同性欧氏割长权重 (14/34 ≈ sqrt(2)-1, 10/34 ≈ 1-1/sqrt(2), 14+2*10=34)
      及自由边界半格反射，最终乘 0.96 保守角度折减系数并截断至 max_w。
    """
    if cu_geom is None or cu_geom.is_empty or src_geom.is_empty or dst_geom.is_empty:
        return 0.0

    s_probe = src_geom.buffer(0.12)
    d_probe = dst_geom.buffer(0.12)
    parts = list(cu_geom.geoms) if hasattr(cu_geom, "geoms") else [cu_geom]
    conn_parts = [p for p in parts if p.intersects(s_probe) and p.intersects(d_probe)]
    if not conn_parts:
        return 0.0

    conn_cu = unary_union(conn_parts)
    if float(src_geom.distance(dst_geom)) < 0.25 or s_probe.intersects(d_probe):
        b = conn_cu.bounds
        return round(min(max_w, max(0.0, min(b[2] - b[0], b[3] - b[1]))), 3)

    bx0, by0, bx1, by1 = conn_cu.bounds
    bbox_area = max(1.0, (bx1 - bx0) * (by1 - by0))
    cu_area = max(1.0, float(conn_cu.area))
    h_coarse = 0.25 if cu_area <= 500.0 else max(0.25, min(1.65, math.sqrt(cu_area / 2500.0)))
    fine_h = 0.06 if bbox_area <= 85.0 else (0.12 if bbox_area <= 345.0 else None)
    cand_hs = (h_coarse, fine_h) if fine_h is not None else (h_coarse,)

    for h in cand_hs:
        if h < 0.20 and bbox_area / (h * h) > 24000:
            continue
        s_grid_probe = src_geom.buffer(max(0.12, 0.55 * h))
        d_grid_probe = dst_geom.buffer(max(0.12, 0.55 * h))
        xs = np.arange(bx0 + 0.5 * h, bx1 + 1e-9, h)
        ys = np.arange(by0 + 0.5 * h, by1 + 1e-9, h)
        if len(xs) == 0 or len(ys) == 0:
            continue
        gx, gy = np.meshgrid(xs, ys)
        in_cu = shapely.contains_xy(conn_cu, gx, gy)
        if not np.any(in_cu):
            continue
        in_s = in_cu & shapely.contains_xy(s_grid_probe, gx, gy)
        in_t = in_cu & shapely.contains_xy(d_grid_probe, gx, gy)
        if not np.any(in_s) or not np.any(in_t):
            continue
        if np.any(in_s & in_t):
            b = conn_cu.bounds
            return round(min(max_w, max(0.0, min(b[2] - b[0], b[3] - b[1]))), 3)

        ny, nx = in_cu.shape
        idx_l = [[-1] * nx for _ in range(ny)]
        s_node, t_node = 0, 1
        nid = 2
        ys_idx, xs_idx = np.nonzero(in_cu)
        in_s_l = in_s.tolist()
        in_t_l = in_t.tolist()
        coords = list(zip(ys_idx.tolist(), xs_idx.tolist()))
        for r, c in coords:
            if in_s_l[r][c]:
                idx_l[r][c] = s_node
            elif in_t_l[r][c]:
                idx_l[r][c] = t_node
            else:
                idx_l[r][c] = nid
                nid += 1

        head = [-1] * nid
        to: list[int] = []
        cap: list[int] = []
        nxt: list[int] = []

        for r, c in coords:
            u = idx_l[r][c]
            if c + 1 < nx:
                v = idx_l[r][c + 1]
                if v >= 0 and u != v:
                    w_e = 14
                    if r == 0 or (idx_l[r - 1][c] < 0 and idx_l[r - 1][c + 1] < 0):
                        w_e += 10
                    if r == ny - 1 or (idx_l[r + 1][c] < 0 and idx_l[r + 1][c + 1] < 0):
                        w_e += 10
                    to.append(v); cap.append(w_e); nxt.append(head[u]); head[u] = len(to) - 1
                    to.append(u); cap.append(w_e); nxt.append(head[v]); head[v] = len(to) - 1
            if r + 1 < ny:
                v = idx_l[r + 1][c]
                if v >= 0 and u != v:
                    w_e = 14
                    if c == 0 or (idx_l[r][c - 1] < 0 and idx_l[r + 1][c - 1] < 0):
                        w_e += 10
                    if c == nx - 1 or (idx_l[r][c + 1] < 0 and idx_l[r + 1][c + 1] < 0):
                        w_e += 10
                    to.append(v); cap.append(w_e); nxt.append(head[u]); head[u] = len(to) - 1
                    to.append(u); cap.append(w_e); nxt.append(head[v]); head[v] = len(to) - 1
                if c + 1 < nx:
                    vd = idx_l[r + 1][c + 1]
                    if vd >= 0 and u != vd:
                        w_d = 17 if (idx_l[r + 1][c] < 0 or idx_l[r][c + 1] < 0) else 10
                        to.append(vd); cap.append(w_d); nxt.append(head[u]); head[u] = len(to) - 1
                        to.append(u); cap.append(w_d); nxt.append(head[vd]); head[vd] = len(to) - 1
                if c - 1 >= 0:
                    vd2 = idx_l[r + 1][c - 1]
                    if vd2 >= 0 and u != vd2:
                        w_d = 17 if (idx_l[r + 1][c] < 0 or idx_l[r][c - 1] < 0) else 10
                        to.append(vd2); cap.append(w_d); nxt.append(head[u]); head[u] = len(to) - 1
                        to.append(u); cap.append(w_d); nxt.append(head[vd2]); head[vd2] = len(to) - 1

        if nid + 200 > sys.getrecursionlimit():
            sys.setrecursionlimit(max(4000, nid + 500))
        flow_limit = int(math.ceil((max_w / 0.96) * 34.0 / h)) + 34
        flow_int = _dinic_maxflow_int(nid, s_node, t_node, head, to, cap, nxt, flow_limit)
        raw_cut = (flow_int / 34.0) * h
        if raw_cut > 1e-6:
            if h >= 0.20 and fine_h is not None and raw_cut * 0.96 < 0.80 and bbox_area / (fine_h * fine_h) <= 24000:
                continue
            return round(min(max_w, raw_cut * 0.96), 3)
    return 0.0


def match_any_pattern(text: str, patterns: list[str]) -> bool:
    u = text.upper()
    return any(re.search(pat, u) for pat in patterns)


def parse_3d_model_transform_local_poly(c: dict[str, Any], lcx: float, lcy: float) -> Polygon:
    """
    解析 EasyEDA Pro `3D Model Transform` (sizeX_mil, sizeY_mil, sizeZ_mil, ...)：
    当器件绑定有非空 `3D Model` 且前两项 > 0 时，sizeX_mil * 0.0254 与 sizeY_mil * 0.0254
    即为封装局部坐标系 (X_local, Y_local) 下的 3D 投影长宽，再随器件在 PCB 上的 rotation 旋转与 2D L48/L3 求并集。
    """
    attrs = c.get("attrs") or {}
    model_uid = str(attrs.get("3D Model", "") or "").strip()
    tf_str = str(attrs.get("3D Model Transform", "") or "").strip()
    if not tf_str:
        return Polygon()
    # 若显式清空了 3D Model (如 J101/J401 DNP 裸焊盘)，忽略残留 Transform
    if "3D Model" in attrs and not model_uid:
        return Polygon()
    try:
        vals = [float(x.strip()) for x in tf_str.split(",") if x.strip()]
    except Exception:
        return Polygon()
    if len(vals) < 2:
        return Polygon()
    w_mm = abs(vals[0]) * MIL_TO_MM
    h_mm = abs(vals[1]) * MIL_TO_MM
    if w_mm < 0.2 or h_mm < 0.2 or w_mm > 160.0 or h_mm > 160.0:
        return Polygon()
    hw, hh = w_mm * 0.5, h_mm * 0.5
    return box(lcx - hw, lcy - hh, lcx + hw, lcy + hh)


def build_c81482_nonconvex_local_poly(c: dict[str, Any], spec: dict[str, Any]) -> Polygon:
    """提取 C81482 真实 53 顶点 L48 非凸 H 型截面多边形（若合成自测未带 53 顶点 L48，则回退解析 H 型凹槽真值截面）。"""
    web_hy = float(spec.get("heatsink_web_half_thick_mm", 0.90))
    neg_hx = float(spec.get("heatsink_neg_y_pocket_half_w_mm", 21.55))
    pos_hx = float(spec.get("heatsink_pos_y_pocket_half_w_mm", 17.75))
    analytic_h = (
        box(-30.275, -5.52, 30.275, 5.52)
        .difference(box(-neg_hx, -5.60, neg_hx, -web_hy))
        .difference(box(-pos_hx, web_hy, pos_hx, 5.60))
        .buffer(0)
    )
    raw_nc = c.get("local_l48_nonconvex_geom")
    if raw_nc is not None and not raw_nc.is_empty:
        bx0, by0, bx1, by1 = raw_nc.bounds
        bw, bh = bx1 - bx0, by1 - by0
        if bw >= 59.0 and bh >= 10.0 and raw_nc.area < 0.88 * (bw * bh):
            return raw_nc
    return analytic_h


def build_comp_2d_and_3d_envelopes_world(c: dict[str, Any], spec: dict[str, Any]) -> tuple[Polygon, Polygon]:
    """
    返回 (pkg_2d_floor_world, combined_2d_3d_world)：
    - pkg_2d_floor_world: L48+L3 局部包络 + 关键大器件最小物理包络下限（保留功率管不对称 +Y 金属散热背精确位置）；
    - combined_2d_3d_world: pkg_2d_floor_world 与 `3D Model Transform` (含内部 rz 旋转角) 的联合外包络，用于板边内缩 >=1.20mm 与非配对器件 >=0.80mm 净距核查。
    """
    des = c["designator"]
    overrides = spec.get("component_body_overrides_mm", {})
    if des in overrides:
        w, h = overrides[des]
        p_ov = make_pad_polygon(c["x_mm"], c["y_mm"], {"padType": "RECT", "width": w / MIL_TO_MM, "height": h / MIL_TO_MM}, c["angle"])
        return p_ov, p_ov

    is_bot = (c["layer"] == LAYER_BOT)
    # 对 HS1..HS3 (C81482 H 型双面中腹凹槽散热器) 严格保持 53 顶点非凸 Polygon，不套实心矩形凸包外框
    if des in spec.get("heatsink_dual_groove_bindings", {}):
        hs_nc_local = build_c81482_nonconvex_local_poly(c, spec)
        hs_nc_world = transform_geom_to_world(hs_nc_local, c["x_mm"], c["y_mm"], c["angle"], is_bot)
        if not hs_nc_world.is_empty:
            return hs_nc_world, hs_nc_world

    local_env = c.get("local_envelope_geom")
    if local_env is None or local_env.is_empty:
        base_world = c.get("real_outline_geom") or c["body_geom"]
        local_env = transform_geom_to_top_local(base_world, c["x_mm"], c["y_mm"], c["angle"]) if not is_bot else base_world

    lx0, ly0, lx1, ly1 = local_env.bounds
    lcx, lcy = 0.5 * (lx0 + lx1), 0.5 * (ly0 + ly1)
    lw, lh = lx1 - lx0, ly1 - ly0

    min_envs = spec.get("min_3d_envelopes_mm", {})
    if des in min_envs:
        rule = min_envs[des]
        shape = str(rule.get("shape", "RECT")).upper()
        floor_local = Polygon()
        if shape == "CIRC":
            r = float(rule["dia_mm"]) * 0.5
            floor_local = Point(lcx, lcy).buffer(r, resolution=32)
        elif shape == "PQ3535":
            across_min = float(rule.get("bobbin_across_row_mm", 32.5))
            along_min = float(rule.get("core_along_row_mm", 35.0))
            pri_lxs, sec_lxs, pri_lys, sec_lys = [], [], [], []
            for p in c.get("pads", []):
                dom = classify_safety_domain(p.get("net", ""), spec)
                plx = p.get("lx_mm")
                ply = p.get("ly_mm")
                if plx is None or ply is None:
                    plx, ply = world_to_top_local_pt(p["x_mm"], p["y_mm"], c["x_mm"], c["y_mm"], c["angle"])
                if dom == "SEC":
                    sec_lxs.append(plx)
                    sec_lys.append(ply)
                elif dom.startswith("PRI_"):
                    pri_lxs.append(plx)
                    pri_lys.append(ply)
            if pri_lxs and sec_lxs:
                dx_dom = abs(sum(pri_lxs) / len(pri_lxs) - sum(sec_lxs) / len(sec_lxs))
                dy_dom = abs(sum(pri_lys) / len(pri_lys) - sum(sec_lys) / len(sec_lys))
                x_is_across = (dx_dom >= dy_dom)
            else:
                x_is_across = True
            req_lx = across_min if x_is_across else along_min
            req_ly = along_min if x_is_across else across_min
            if lw < req_lx - 0.02 or lh < req_ly - 0.02:
                ew, eh = max(lw, req_lx) * 0.5, max(lh, req_ly) * 0.5
                floor_local = box(lcx - ew, lcy - eh, lcx + ew, lcy + eh)
        else:
            long_min = float(rule["long_mm"])
            short_min = float(rule["short_mm"])
            req_lx, req_ly = (long_min, short_min) if lw >= lh else (short_min, long_min)
            if lw < req_lx - 0.02 or lh < req_ly - 0.02:
                ew, eh = max(lw, req_lx) * 0.5, max(lh, req_ly) * 0.5
                floor_local = box(lcx - ew, lcy - eh, lcx + ew, lcy + eh)

        if not floor_local.is_empty:
            local_env = unary_union([local_env, floor_local]).convex_hull

    pkg_world = transform_geom_to_world(local_env, c["x_mm"], c["y_mm"], c["angle"], is_bot)
    if pkg_world.is_empty:
        pkg_world = c.get("real_outline_geom") or c["body_geom"]

    tf_local = parse_3d_model_transform_local_poly(c, lcx, lcy)
    if not tf_local.is_empty:
        comb_local = unary_union([local_env, tf_local]).convex_hull
        comb_world = transform_geom_to_world(comb_local, c["x_mm"], c["y_mm"], c["angle"], is_bot)
        if not comb_world.is_empty:
            return pkg_world, comb_world
    return pkg_world, pkg_world


# =============================================================================
# 主审计引擎
# =============================================================================
def run_safety_drc_audit(parsed: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    board_poly: Polygon = parsed["board_poly"]
    components: dict[str, dict[str, Any]] = parsed["components"]
    tracks: list[dict[str, Any]] = parsed["tracks"]
    vias: list[dict[str, Any]] = parsed["vias"]
    loose_pads: list[dict[str, Any]] = parsed["loose_pads"]
    poured_polys: list[dict[str, Any]] = parsed["poured_polys"]
    unpoured_pours: list[dict[str, Any]] = parsed.get("unpoured_pours", [])
    solid_copper_regions: list[dict[str, Any]] = parsed.get("solid_copper_regions", [])
    mask_openings: dict[int, list[Any]] = parsed["mask_openings"]
    slots: list[dict[str, Any]] = parsed["slots"]
    req_cu_layers: list[int] = [int(x) for x in spec.get("required_copper_layers", [1, 15, 16, 2])]
    req_cu_set = set(req_cu_layers)

    failures: list[str] = []

    def check(cond: bool, msg: str) -> None:
        if not cond:
            failures.append(msg)

    # 预先为所有器件计算 (2D物理包络, 2D+3D Model Transform 联合包络)
    comp_pkg_envs: dict[str, Polygon] = {}
    comp_3d_envs: dict[str, Polygon] = {}
    for des, c in components.items():
        pkg_w, comb_w = build_comp_2d_and_3d_envelopes_world(c, spec)
        comp_pkg_envs[des] = pkg_w
        comp_3d_envs[des] = comb_w

    # -------------------------------------------------------------------------
    # 1. 板框 150.0×100.0 mm、四层叠层纪律与防补丁线膨胀硬闸门
    # -------------------------------------------------------------------------
    if board_poly.is_empty:
        bx0 = by0 = bx1 = by1 = 0.0
        bw = bh = 0.0
    else:
        bx0, by0, bx1, by1 = board_poly.bounds
        bw, bh = bx1 - bx0, by1 - by0

    outline_ok = (
        not board_poly.is_empty
        and abs(bw - float(spec["board_width_mm"])) <= float(spec["board_tol_mm"])
        and abs(bh - float(spec["board_height_mm"])) <= float(spec["board_tol_mm"])
    )
    check(outline_ok, f"板框尺寸违规：实测 {bw:.3f}×{bh:.3f} mm，要求精确 {spec['board_width_mm']}×{spec['board_height_mm']} mm")

    # 逐层真实有效铺铜+走线面积（不含通孔焊盘/过孔，防止空内层靠 THT 焊环蒙混过关）
    layer_intrinsic_cu_geoms: dict[int, list[Any]] = collections.defaultdict(list)
    for tr in tracks:
        if math.hypot(tr["x2"] - tr["x1"], tr["y2"] - tr["y1"]) >= 1e-4:
            layer_intrinsic_cu_geoms[tr["layer"]].append(
                LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])]).buffer(max(0.02, tr["w"] * 0.5), cap_style=1)
            )
    for pp in poured_polys:
        layer_intrinsic_cu_geoms[pp["layer"]].append(pp["geom"])
    for sr in solid_copper_regions:
        layer_intrinsic_cu_geoms[sr["layer"]].append(sr["geom"])

    layer_copper_areas_mm2: dict[str, float] = {}
    for lay in sorted(req_cu_set | {l for l, gs in layer_intrinsic_cu_geoms.items() if gs}):
        gs = layer_intrinsic_cu_geoms.get(lay, [])
        area = round(float(unary_union(gs).buffer(0).area), 2) if gs else 0.0
        layer_copper_areas_mm2[layer_label(lay)] = area

    min_outer_area = float(spec.get("min_outer_copper_area_mm2", 100.0))
    min_inner_area = float(spec.get("min_inner_copper_area_mm2", 500.0))
    unused_inner_tracks = [t for t in tracks if t["layer"] in UNUSED_INNER_COPPER_LAYERS]
    unused_inner_pours = [p for p in poured_polys if p["layer"] in UNUSED_INNER_COPPER_LAYERS]
    unused_inner_regions = [r for r in solid_copper_regions if r["layer"] in UNUSED_INNER_COPPER_LAYERS]
    active_unpoured = [u for u in unpoured_pours if u["layer"] in req_cu_set]

    outer_cu_ok = (
        layer_copper_areas_mm2.get(layer_label(LAYER_TOP), 0.0) >= min_outer_area
        and layer_copper_areas_mm2.get(layer_label(LAYER_BOT), 0.0) >= min_outer_area
    )
    inner_cu_ok = (
        layer_copper_areas_mm2.get(layer_label(LAYER_INNER1), 0.0) > min_inner_area
        and layer_copper_areas_mm2.get(layer_label(LAYER_INNER2), 0.0) > min_inner_area
    )
    unused_inner_zero_ok = (len(unused_inner_tracks) == 0 and len(unused_inner_pours) == 0 and len(unused_inner_regions) == 0)
    four_layer_ok = outer_cu_ok and inner_cu_ok and unused_inner_zero_ok and (len(active_unpoured) == 0)

    check(outer_cu_ok, f"外层 L1/L2 有效铜皮不足（要求 >= {min_outer_area} mm²）: {layer_copper_areas_mm2}")
    check(inner_cu_ok, f"四层板内层 L15(Inner1)/L16(Inner2) 有效铜皮面积不足（各要求 > {min_inner_area} mm²）: {layer_copper_areas_mm2}")
    check(unused_inner_zero_ok, f"闲置内层 L17..L46 存在残留铜皮：走线={len(unused_inner_tracks)}, 铺铜={len(unused_inner_pours)}, 铜块={len(unused_inner_regions)}")
    check(len(active_unpoured) == 0, f"发现 {len(active_unpoured)} 块未重建 (unpoured) 铜皮区域，请调用 rebuildAllCopperRegions(): {active_unpoured[:5]}")

    # 防补丁线膨胀闸门（排除 CRDT `|||` 历史墓碑后的活跃记录 <= 6.0 MB，活跃铜层 LINE <= 2500）
    fstats = parsed.get("file_stats", {})
    raw_file_mb = round(float(fstats.get("raw_file_bytes", 0)) / (1024.0 * 1024.0), 3)
    non_tombstone_mb = round(float(fstats.get("non_tombstone_bytes", 0)) / (1024.0 * 1024.0), 3)
    active_records_mb = round(float(fstats.get("active_records_bytes", 0)) / (1024.0 * 1024.0), 3)
    max_active_mb = float(spec.get("max_active_epcb2_size_mb", 6.0))
    max_raw_mb = float(spec.get("max_raw_epcb2_size_mb", 15.0))
    max_tracks = int(spec.get("max_track_segments", 2500))
    copper_track_cnt = len(tracks)
    anti_bloat_ok = (
        active_records_mb <= max_active_mb
        and raw_file_mb <= max_raw_mb
        and copper_track_cnt <= max_tracks
    )
    check(
        active_records_mb <= max_active_mb and raw_file_mb <= max_raw_mb,
        f".epcb2 体积超标：活跃非墓碑记录={active_records_mb:.3f} MB (上限 {max_active_mb} MB)，原始文件={raw_file_mb:.3f} MB (上限 {max_raw_mb} MB)",
    )
    check(
        copper_track_cnt <= max_tracks,
        f"活跃铜层 LINE/TRACK 段总数膨胀违规：{copper_track_cnt} 段 > 上限 {max_tracks} 段（严禁热焊盘跨接短线污染！）",
    )

    # -------------------------------------------------------------------------
    # 2. 四角 M3 安装孔精确坐标 & {1, 2, 15, 16} 全四层铜皮/器件 >= 4.0 mm 净空
    # -------------------------------------------------------------------------
    m3_targets = [(str(it[0]), float(it[1]), float(it[2])) for it in spec.get("m3_targets", M3_TARGETS)]
    d_lo, d_hi = spec["m3_drill_range_mm"]
    mh_des_set = set(spec.get("mounting_hole_designators", []))
    candidate_m3: list[dict[str, Any]] = []
    for lp in loose_pads:
        if d_lo <= lp["hole_w_mm"] <= d_hi:
            candidate_m3.append({"x": lp["x_mm"], "y": lp["y_mm"], "drill": lp["hole_w_mm"], "src": f"PAD:{lp['num']}"})
    for des, c in components.items():
        if des in mh_des_set or any(d_lo <= p["hole_w_mm"] <= d_hi for p in c["pads"] if len(c["pads"]) == 1):
            for p in c["pads"]:
                if d_lo <= p["hole_w_mm"] <= d_hi:
                    candidate_m3.append({"x": p["x_mm"], "y": p["y_mm"], "drill": p["hole_w_mm"], "src": f"COMP:{des}"})

    m3_matches = []
    m3_pos_ok = True
    pos_tol = float(spec["m3_pos_tol_mm"])
    for mname, tx, ty in m3_targets:
        best = min(candidate_m3, key=lambda h: math.hypot(h["x"] - tx, h["y"] - ty), default=None)
        if best is None or math.hypot(best["x"] - tx, best["y"] - ty) > 2.0:
            m3_pos_ok = False
            m3_matches.append({"name": mname, "target": [tx, ty], "found": None, "dx_mm": None, "dy_mm": None, "pass": False})
        else:
            dx = round(best["x"] - tx, 4)
            dy = round(best["y"] - ty, 4)
            ok = abs(dx) <= pos_tol and abs(dy) <= pos_tol
            if not ok:
                m3_pos_ok = False
            m3_matches.append({
                "name": mname, "target": [tx, ty], "found": [round(best["x"], 4), round(best["y"], 4)],
                "drill_mm": round(best["drill"], 3), "dx_mm": dx, "dy_mm": dy, "src": best["src"], "pass": ok,
            })
    check(m3_pos_ok, f"四角 M3 孔位置偏差超过 {pos_tol} mm 或缺失: {m3_matches}")

    m3_keepout_lim = float(spec["m3_keepout_mm"])
    m3_viols = []
    min_m3_clr = 999.0
    for mname, tx, ty in m3_targets:
        mpt = Point(tx, ty)
        for tr in tracks:
            if tr["layer"] not in req_cu_set:
                continue
            d = LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])]).distance(mpt) - tr["w"] * 0.5
            min_m3_clr = min(min_m3_clr, d)
            if d < m3_keepout_lim - 1e-3:
                m3_viols.append({"hole": mname, "type": "TRACK", "net": tr["net"], "layer": layer_label(tr["layer"]), "dist_mm": round(d, 3)})
        for v in vias:
            d = math.hypot(v["x"] - tx, v["y"] - ty) - v["dia"] * 0.5
            min_m3_clr = min(min_m3_clr, d)
            if d < m3_keepout_lim - 1e-3:
                m3_viols.append({"hole": mname, "type": "VIA", "net": v["net"], "dist_mm": round(d, 3)})
        for pp in poured_polys:
            if pp["layer"] not in req_cu_set:
                continue
            d = float(pp["geom"].distance(mpt))
            min_m3_clr = min(min_m3_clr, d)
            if d < m3_keepout_lim - 1e-3:
                m3_viols.append({"hole": mname, "type": "POURED", "net": pp["net"], "layer": layer_label(pp["layer"]), "dist_mm": round(d, 3)})
        for sr in solid_copper_regions:
            if sr["layer"] not in req_cu_set:
                continue
            d = float(sr["geom"].distance(mpt))
            min_m3_clr = min(min_m3_clr, d)
            if d < m3_keepout_lim - 1e-3:
                m3_viols.append({"hole": mname, "type": "REGION", "net": sr["net"], "layer": layer_label(sr["layer"]), "dist_mm": round(d, 3)})
        for lp in loose_pads:
            if math.hypot(lp["x_mm"] - tx, lp["y_mm"] - ty) <= 0.6 and d_lo <= lp["hole_w_mm"] <= d_hi:
                continue
            if not lp["plated"] and not lp["net"]:
                continue
            d = float(lp["geom"].distance(mpt))
            min_m3_clr = min(min_m3_clr, d)
            if d < m3_keepout_lim - 1e-3:
                m3_viols.append({"hole": mname, "type": "LOOSE_PAD", "net": lp["net"], "dist_mm": round(d, 3)})
        for des, c in components.items():
            if des in mh_des_set or (len(c["pads"]) == 1 and d_lo <= c["pads"][0]["hole_w_mm"] <= d_hi):
                continue
            d_body = float(comp_3d_envs[des].distance(mpt))
            min_m3_clr = min(min_m3_clr, d_body)
            if d_body < m3_keepout_lim - 1e-3:
                m3_viols.append({"hole": mname, "type": "COMP_3D_BODY", "comp": des, "dist_mm": round(d_body, 3)})
            for p in c["pads"]:
                d_pad = float(p["geom"].distance(mpt))
                min_m3_clr = min(min_m3_clr, d_pad)
                if d_pad < m3_keepout_lim - 1e-3:
                    m3_viols.append({"hole": mname, "type": "COMP_PAD", "comp": f"{des}.{p['num']}", "dist_mm": round(d_pad, 3)})
    check(len(m3_viols) == 0, f"四角 M3 四层净空 < {m3_keepout_lim} mm 违规 {len(m3_viols)} 处（最小 {min_m3_clr:.3f} mm）: {m3_viols[:8]}")

    # -------------------------------------------------------------------------
    # 3. 工艺纪律：Top = THT 插件，Bottom = SMD 贴片
    # -------------------------------------------------------------------------
    allowed_top_smd = set(spec.get("allowed_top_smd", []))
    allowed_bot_tht = set(spec.get("allowed_bot_tht", []))
    tht_on_bot = []
    smd_on_top = []
    tht_top_cnt = 0
    smd_bot_cnt = 0
    smd_pkg_dist = collections.Counter()

    for des, c in sorted(components.items()):
        if des in mh_des_set:
            continue
        mtype = c["mount_type"]
        lay = c["layer"]
        if mtype == "THT":
            if lay == LAYER_TOP:
                tht_top_cnt += 1
            elif des not in allowed_bot_tht:
                tht_on_bot.append({"des": des, "fp": c["fp_title"], "xy_mm": [round(c["x_mm"], 2), round(c["y_mm"], 2)]})
        elif mtype == "SMD":
            smd_pkg_dist[c["fp_title"] or "UNKNOWN"] += 1
            if lay == LAYER_BOT:
                smd_bot_cnt += 1
            elif des not in allowed_top_smd:
                smd_on_top.append({"des": des, "fp": c["fp_title"], "xy_mm": [round(c["x_mm"], 2), round(c["y_mm"], 2)]})

    non_mh_total = sum(1 for des in components if des not in mh_des_set)
    exp_tot = spec.get("expected_total_components")
    exp_top = spec.get("expected_top_tht_count")
    exp_bot = spec.get("expected_bot_smd_count")
    cnt_tot_ok = (exp_tot is None) or (non_mh_total == int(exp_tot))
    cnt_top_ok = (exp_top is None) or (tht_top_cnt == int(exp_top))
    cnt_bot_ok = (exp_bot is None) or (smd_bot_cnt == int(exp_bot))
    counts_ok = cnt_tot_ok and cnt_top_ok and cnt_bot_ok

    assembly_ok = (len(tht_on_bot) == 0 and len(smd_on_top) == 0 and counts_ok)
    check(
        len(tht_on_bot) == 0 and len(smd_on_top) == 0,
        f"违反单面插装/贴片工艺纪律：Bottom 误放 THT={len(tht_on_bot)} 颗，Top 误放 SMD={len(smd_on_top)} 颗",
    )
    check(
        counts_ok,
        f"器件数量不符（防空板/漏件硬闸门）：实测总计={non_mh_total} (Top THT={tht_top_cnt}, Bot SMD={smd_bot_cnt})，"
        f"要求总计={exp_tot} (Top THT={exp_top}, Bot SMD={exp_bot})",
    )

    # -------------------------------------------------------------------------
    # 4. 构造 {1, 15, 16, 2} 全四层分层全铜几何（按网络 & 电压域分组）
    # -------------------------------------------------------------------------
    copper_by_layer_net: dict[tuple[int, str], list[Any]] = collections.defaultdict(list)
    plane_only_by_layer_net: dict[tuple[int, str], list[Any]] = collections.defaultdict(list)

    for tr in tracks:
        if tr["layer"] not in req_cu_set or not tr["net"]:
            continue
        if math.hypot(tr["x2"] - tr["x1"], tr["y2"] - tr["y1"]) < 1e-4:
            continue
        g = LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])]).buffer(max(0.02, tr["w"] * 0.5), cap_style=1)
        copper_by_layer_net[(tr["layer"], tr["net"])].append(g)

    for v in vias:
        if not v["net"]:
            continue
        vg = Point(v["x"], v["y"]).buffer(max(0.05, v["dia"] * 0.5), resolution=12)
        for lay in req_cu_layers:
            copper_by_layer_net[(lay, v["net"])].append(vg)

    for pp in poured_polys:
        if pp["layer"] in req_cu_set and pp["net"]:
            copper_by_layer_net[(pp["layer"], pp["net"])].append(pp["geom"])
            plane_only_by_layer_net[(pp["layer"], pp["net"])].append(pp["geom"])

    for sr in solid_copper_regions:
        if sr["layer"] in req_cu_set and sr["net"]:
            copper_by_layer_net[(sr["layer"], sr["net"])].append(sr["geom"])
            plane_only_by_layer_net[(sr["layer"], sr["net"])].append(sr["geom"])

    for c in components.values():
        for p in c["pads"]:
            if not p["net"]:
                continue
            p_lays = list(req_cu_layers) if (p.get("is_tht") and p.get("plated", True)) else p["layers"]
            for lay in p_lays:
                if lay in req_cu_set:
                    copper_by_layer_net[(lay, p["net"])].append(p["geom"])

    for lp in loose_pads:
        if not lp["net"]:
            continue
        lays = list(req_cu_layers) if lp["layer"] == LAYER_MULTI else [lp["layer"]]
        for lay in lays:
            if lay in req_cu_set:
                copper_by_layer_net[(lay, lp["net"])].append(lp["geom"])

    merged_cu: dict[tuple[int, str], Any] = {
        k: unary_union(gl).buffer(0) for k, gl in copper_by_layer_net.items() if gl
    }
    merged_planes: dict[tuple[int, str], Any] = {
        k: unary_union(gl).buffer(0) for k, gl in plane_only_by_layer_net.items() if gl
    }

    domain_cu: dict[tuple[int, str], list[Any]] = collections.defaultdict(list)
    net_domains: dict[str, str] = {}
    for (lay, net), geom in merged_cu.items():
        dom = classify_safety_domain(net, spec)
        net_domains[net] = dom
        domain_cu[(lay, dom)].append(geom)

    def get_dom_geom(lay: int, doms: tuple[str, ...]) -> Any:
        gl = []
        for d in doms:
            gl.extend(domain_cu.get((lay, d), []))
        return unary_union(gl).buffer(0) if gl else Polygon()

    def get_dom_geom_all4(doms: tuple[str, ...]) -> Any:
        gl = []
        for lay in req_cu_layers:
            for d in doms:
                gl.extend(domain_cu.get((lay, d), []))
        return unary_union(gl).buffer(0) if gl else Polygon()

    # -------------------------------------------------------------------------
    # 5. 全四层机械铣槽核查 & IEC 62368-1 加强绝缘（间隙 >= 6.4 mm, 爬电 >= 8.0 mm）
    # -------------------------------------------------------------------------
    min_slot_w = float(spec["min_effective_slot_width_mm"])
    effective_slots = [s["geom"] for s in slots if s["width_mm"] >= min_slot_w - 1e-3]
    all_cu_union = {
        lay: unary_union([g for (l, _), g in merged_cu.items() if l == lay]).buffer(0)
        for lay in req_cu_layers
    }

    slot_cu_viols = []
    slot_cu_lim = float(spec["slot_to_copper_min_mm"])
    for s in slots:
        for lay in req_cu_layers:
            cu = all_cu_union[lay]
            if not cu.is_empty:
                d = float(s["geom"].distance(cu))
                if d < slot_cu_lim - 1e-3:
                    slot_cu_viols.append({"slot": s["id"], "layer": layer_label(lay), "dist_mm": round(d, 3)})
    check(len(slot_cu_viols) == 0, f"机械铣槽距四层铜箔过近 (<{slot_cu_lim} mm): {slot_cu_viols}")

    slot_req_comps = spec.get("slot_required_components", [])
    comp_slot_audit = {}
    slot_union_eff = unary_union(effective_slots).buffer(0) if effective_slots else Polygon()
    for des in slot_req_comps:
        if des not in components:
            comp_slot_audit[des] = {"present": False, "has_effective_slot": False, "pass": False}
            check(False, f"要求跨界铣槽的器件 {des} 未在 PCB 中找到")
        else:
            c_zone = comp_3d_envs[des].buffer(1.0)
            has_slot = (not slot_union_eff.is_empty) and c_zone.intersects(slot_union_eff)
            comp_slot_audit[des] = {"present": True, "has_effective_slot": has_slot, "pass": has_slot}
            check(has_slot, f"安规跨界器件 {des} 下方缺少有效机械铣槽（槽宽 >= {min_slot_w} mm）")

    # 初级-次级 Clearance & Creepage（{1, 15, 16, 2} 四层逐层 + 四层总投影并集 ALL_4L_UNION 严格核查）
    pri_doms = ("PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS", "PRI_GND")
    pri_sec_audit: dict[str, Any] = {}
    clr_lim = float(spec["pri_sec_clearance_min_mm"])
    crp_lim = float(spec["pri_sec_creepage_min_mm"])

    layer_targets: list[tuple[str, Any, Any]] = [
        (layer_label(lay), get_dom_geom(lay, pri_doms), get_dom_geom(lay, ("SEC",)))
        for lay in req_cu_layers
    ]
    layer_targets.append(("ALL_4L_UNION", get_dom_geom_all4(pri_doms), get_dom_geom_all4(("SEC",))))

    for lname, g_pri, g_sec in layer_targets:
        if g_pri.is_empty or g_sec.is_empty:
            pri_sec_audit[lname] = {"clearance_mm": None, "creepage_mm": None, "pass": False, "note": "初级或次级铜皮为空"}
            check(False, f"{lname} 缺少初级或次级铜皮，无法完成四层加强绝缘核查")
            continue
        clr = float(g_pri.distance(g_sec))
        p_a, p_b = nearest_points(g_pri, g_sec)
        crp_res = compute_creepage_geodesic(board_poly, g_pri, g_sec, effective_slots, step_mm=0.25)
        crp = crp_res["creepage_mm"]
        ok = (clr >= clr_lim - 1e-3) and (crp is not None and crp >= crp_lim - 1e-3)
        pri_sec_audit[lname] = {
            "clearance_mm": round(clr, 3),
            "clearance_limit_mm": clr_lim,
            "clearance_target_mm": spec.get("pri_sec_clearance_target_mm", 8.0),
            "clearance_endpoints_mm": [[round(p_a.x, 2), round(p_a.y, 2)], [round(p_b.x, 2), round(p_b.y, 2)]],
            "creepage_mm": crp,
            "creepage_limit_mm": crp_lim,
            "creepage_target_mm": spec["pri_sec_creepage_target_mm"],
            "creepage_detail": crp_res,
            "pass": ok,
        }
        check(clr >= clr_lim - 1e-3, f"IEC 62368-1 {lname} 初次级电气间隙不足：{clr:.3f} mm < {clr_lim} mm @ {pri_sec_audit[lname]['clearance_endpoints_mm']}")
        check(crp is not None and crp >= crp_lim - 1e-3, f"IEC 62368-1 {lname} 初次级沿面爬电不足：{crp} mm < {crp_lim} mm")

    # -------------------------------------------------------------------------
    # 5B. 全四层初级高压净距 & 内层 L15/L16 平面与高压 THT 通孔反焊盘挖空无盲区核查
    # -------------------------------------------------------------------------
    hv_pair_checks = [
        ("PRI_AC_L_to_PRI_AC_N", ("PRI_AC_L",), ("PRI_AC_N",), float(spec["ac_l_to_n_min_mm"]), False),
        ("PRI_HV_BUS_to_PRI_GND", ("PRI_HV_BUS",), ("PRI_GND",), float(spec["pri_hv_to_pgnd_min_mm"]), True),
        ("PRI_ALL_to_PE", pri_doms, ("PE",), float(spec["pri_to_pe_min_mm"]), False),
        ("SEC_to_PE", ("SEC",), ("PE",), float(spec["sec_to_pe_min_mm"]), False),
    ]

    # 仅对同一封装内部自身引脚间距原本 < 2.05 mm 的特定焊盘施加 0.25 mm 局部焊盘领圈（绝不用器件大外框屏蔽 C201/T301 等区域！）
    pad_collar_r = float(spec.get("same_pkg_close_pad_collar_mm", 0.25))
    close_pkg_pad_geoms = []
    for c in components.values():
        hv_pads = [p for p in c["pads"] if classify_safety_domain(p["net"], spec) == "PRI_HV_BUS"]
        gnd_pads = [p for p in c["pads"] if classify_safety_domain(p["net"], spec) == "PRI_GND"]
        if not hv_pads or not gnd_pads:
            continue
        for hp in hv_pads:
            for gp in gnd_pads:
                if float(hp["geom"].distance(gp["geom"])) < 2.05:
                    close_pkg_pad_geoms.append(hp["geom"].buffer(pad_collar_r))
                    close_pkg_pad_geoms.append(gp["geom"].buffer(pad_collar_r))
    pkg_pin_collar = unary_union(close_pkg_pad_geoms).buffer(0) if close_pkg_pad_geoms else Polygon()

    hv_spacing_audit: dict[str, Any] = {}
    for label, d1, d2, lim_mm, exempt_same_pkg in hv_pair_checks:
        worst_d = 999.0
        worst_info = None
        for lay in req_cu_layers:
            g1 = get_dom_geom(lay, d1)
            g2 = get_dom_geom(lay, d2)
            if exempt_same_pkg and not pkg_pin_collar.is_empty:
                g1 = g1.difference(pkg_pin_collar)
                g2 = g2.difference(pkg_pin_collar)
            if g1.is_empty or g2.is_empty:
                continue
            d = float(g1.distance(g2))
            if d < worst_d:
                worst_d = d
                pa, pb = nearest_points(g1, g2)
                worst_info = {"layer": layer_label(lay), "at_mm": [[round(pa.x, 2), round(pa.y, 2)], [round(pb.x, 2), round(pb.y, 2)]]}
        if worst_d > 900.0:
            hv_spacing_audit[label] = {"min_gap_mm": None, "limit_mm": lim_mm, "pass": True, "note": "对应网络域未同时存在"}
        else:
            ok = worst_d >= lim_mm - 1e-3
            hv_spacing_audit[label] = {"min_gap_mm": round(worst_d, 3), "limit_mm": lim_mm, "worst": worst_info, "pass": ok}
            check(ok, f"四层高压净距违规 {label}: 最小 {worst_d:.3f} mm < {lim_mm} mm @ {worst_info}")

    # 内层 L15/L16 铺铜平面 vs 异域高压 THT 通孔焊环/过孔 0 豁免反焊盘核查（防止内层 PGND 平面紧贴 Q302/C201/Q201/T301 高压孔环）
    inner_antipad_viols: list[dict[str, Any]] = []
    min_inner_hv_tht_gap = 999.0
    hv_dom_set = {"PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS"}
    tht_and_via_targets: list[tuple[str, str, str, Any]] = []
    for des, c in components.items():
        for p in c["pads"]:
            if p.get("is_tht") and p.get("net"):
                tht_and_via_targets.append((f"{des}.{p['num']}", p["net"], classify_safety_domain(p["net"], spec), p["geom"]))
    for v in vias:
        if v["net"]:
            vg = Point(v["x"], v["y"]).buffer(max(0.05, v["dia"] * 0.5), resolution=12)
            tht_and_via_targets.append((f"VIA@{v['x']:.1f},{v['y']:.1f}", v["net"], classify_safety_domain(v["net"], spec), vg))

    for (lay, pnet), pgeom in merged_planes.items():
        if lay not in (LAYER_INNER1, LAYER_INNER2) or pgeom.is_empty:
            continue
        pdom = classify_safety_domain(pnet, spec)
        for t_id, t_net, t_dom, t_geom in tht_and_via_targets:
            if t_net == pnet or t_dom in ("UNCONNECTED", "UNKNOWN"):
                continue
            req_anti = None
            if (pdom == "PRI_GND" and t_dom in hv_dom_set) or (pdom in hv_dom_set and t_dom == "PRI_GND"):
                req_anti = float(spec["pri_hv_to_pgnd_min_mm"])
            elif (pdom in pri_doms and t_dom == "PE") or (pdom == "PE" and t_dom in pri_doms):
                req_anti = float(spec["pri_to_pe_min_mm"])
            elif (pdom in pri_doms and t_dom == "SEC") or (pdom == "SEC" and t_dom in pri_doms):
                req_anti = float(spec["pri_sec_clearance_min_mm"])
            elif (pdom == "PRI_AC_L" and t_dom == "PRI_AC_N") or (pdom == "PRI_AC_N" and t_dom == "PRI_AC_L"):
                req_anti = float(spec["ac_l_to_n_min_mm"])
            if req_anti is not None:
                d_anti = float(pgeom.distance(t_geom))
                min_inner_hv_tht_gap = min(min_inner_hv_tht_gap, d_anti)
                if d_anti < req_anti - 1e-3:
                    inner_antipad_viols.append({
                        "layer": layer_label(lay),
                        "plane_net": pnet,
                        "target": t_id,
                        "target_net": t_net,
                        "gap_mm": round(d_anti, 3),
                        "req_mm": req_anti,
                    })
    inner_antipad_viols.sort(key=lambda x: x["gap_mm"])
    check(
        len(inner_antipad_viols) == 0,
        f"内层 L15/L16 铜平面距高压/异域 THT 通孔焊环反焊盘挖空不足 {len(inner_antipad_viols)} 处: {inner_antipad_viols[:8]}",
    )

    # -------------------------------------------------------------------------
    # 6. 27A 大电流阻焊开窗裸铜与手工补焊铜条/粗铜线焊盘核查
    # -------------------------------------------------------------------------
    mask_union = {
        LAYER_TOP: unary_union(mask_openings[LAYER_TOP_MASK]).buffer(0) if mask_openings[LAYER_TOP_MASK] else Polygon(),
        LAYER_BOT: unary_union(mask_openings[LAYER_BOT_MASK]).buffer(0) if mask_openings[LAYER_BOT_MASK] else Polygon(),
    }

    hc_audit: dict[str, Any] = {}
    min_open_area = float(spec["min_solder_mask_open_area_mm2"])
    min_open_w = float(spec["min_solder_mask_open_width_mm"])
    mask_other_lim = float(spec["solder_mask_to_other_net_min_mm"])

    for rail_name, pats in [
        ("VOUT_27A_POS", spec["high_current_vout_nets"]),
        ("SGND_27A_RET", spec["high_current_sgnd_nets"]),
    ]:
        matched_nets = sorted({net for (_, net) in merged_cu.keys() if match_any_pattern(net, pats)})
        total_cu_area = 0.0
        total_open_area = 0.0
        max_strip_width = 0.0
        bridge_risks = []
        per_layer_stats = {}

        for lay in (LAYER_TOP, LAYER_BOT):
            rail_cu_list = [merged_cu[(lay, n)] for n in matched_nets if (lay, n) in merged_cu]
            if not rail_cu_list:
                continue
            rail_cu = unary_union(rail_cu_list).buffer(0)
            total_cu_area += float(rail_cu.area)
            exposed = rail_cu.intersection(mask_union[lay]).buffer(0) if not mask_union[lay].is_empty else Polygon()
            exp_area = float(exposed.area)
            total_open_area += exp_area
            strip_w = 0.0
            if not exposed.is_empty:
                sub_polys = list(exposed.geoms) if hasattr(exposed, "geoms") else [exposed]
                for sp in sub_polys:
                    if sp.area < 0.5:
                        continue
                    mrr = sp.minimum_rotated_rectangle
                    cs = list(mrr.exterior.coords)
                    if len(cs) >= 4:
                        w_est = min(
                            math.hypot(cs[1][0] - cs[0][0], cs[1][1] - cs[0][1]),
                            math.hypot(cs[2][0] - cs[1][0], cs[2][1] - cs[1][1]),
                        )
                        strip_w = max(strip_w, w_est)
                other_cu = unary_union([g for (l, n), g in merged_cu.items() if l == lay and n not in matched_nets]).buffer(0)
                if not other_cu.is_empty:
                    d_other = float(exposed.distance(other_cu))
                    if d_other < mask_other_lim - 1e-3:
                        bridge_risks.append({"layer": layer_label(lay), "dist_to_other_net_mm": round(d_other, 3)})
            max_strip_width = max(max_strip_width, strip_w)
            per_layer_stats[layer_label(lay)] = {
                "copper_area_mm2": round(float(rail_cu.area), 2),
                "exposed_bare_copper_mm2": round(exp_area, 2),
                "max_exposed_strip_width_mm": round(strip_w, 2),
            }

        ok = (
            len(matched_nets) > 0
            and total_open_area >= min_open_area - 1e-3
            and max_strip_width >= min_open_w - 1e-3
            and len(bridge_risks) == 0
        )
        hc_audit[rail_name] = {
            "matched_nets": matched_nets,
            "total_copper_area_mm2": round(total_cu_area, 2),
            "total_exposed_bare_copper_mm2": round(total_open_area, 2),
            "min_required_exposed_area_mm2": min_open_area,
            "max_exposed_strip_width_mm": round(max_strip_width, 2),
            "min_required_strip_width_mm": min_open_w,
            "solder_bridge_risks": bridge_risks,
            "per_layer": per_layer_stats,
            "pass": ok,
        }
        check(ok, f"27A 大电流补焊核查失败 ({rail_name}): 裸铜开窗面积={total_open_area:.2f} mm² (要求>={min_open_area}), 宽度={max_strip_width:.2f} mm (要求>={min_open_w}), 连锡风险={bridge_risks}")

    # -------------------------------------------------------------------------
    # 7. C81482 真实 53 顶点 H 型双面中腹凹槽贴装校验（腹板 y=±0.90 间隙、翼齿净距 >=0.80mm、双面锁螺丝通道）
    # -------------------------------------------------------------------------
    hs_dual_bindings: dict[str, dict[str, list[str]]] = spec.get("heatsink_dual_groove_bindings", {})
    exp_hs_fp = str(spec.get("heatsink_expected_footprint", "SINK-TH_L60.5-W11.0-P56.60-D1.4"))
    web_hy = float(spec.get("heatsink_web_half_thick_mm", 0.90))
    neg_pocket_hx = float(spec.get("heatsink_neg_y_pocket_half_w_mm", 21.55))
    pos_pocket_hx = float(spec.get("heatsink_pos_y_pocket_half_w_mm", 17.75))
    gap_min, gap_max = [float(v) for v in spec.get("heatsink_web_gap_range_mm", [0.05, 0.85])]
    wing_min_gap = float(spec.get("heatsink_wing_fin_min_gap_mm", 0.80))
    screw_depth = float(spec.get("heatsink_screw_channel_depth_mm", 3.00))

    allowed_hs_mount_pairs = {
        frozenset({hs_des, dev_des})
        for hs_des, sides in hs_dual_bindings.items()
        for dev_list in sides.values()
        for dev_des in dev_list
    }

    top_comps = [c for c in components.values() if c["layer"] == LAYER_TOP and c["designator"] not in mh_des_set]
    bot_comps = [c for c in components.values() if c["layer"] == LAYER_BOT and c["designator"] not in mh_des_set]

    heatsink_3d_audit: dict[str, Any] = {}
    heatsink_3d_viols: list[str] = []

    neg_wing_fins_local = unary_union([box(-30.275, -5.52, -neg_pocket_hx, -web_hy), box(neg_pocket_hx, -5.52, 30.275, -web_hy)])
    pos_wing_fins_local = unary_union([box(-30.275, web_hy, -pos_pocket_hx, 5.52), box(pos_pocket_hx, web_hy, 30.275, 5.52)])

    for hs_des, side_cfg in hs_dual_bindings.items():
        if hs_des not in components:
            msg = f"缺少 H 型双面散热器 {hs_des}"
            heatsink_3d_viols.append(msg)
            heatsink_3d_audit[hs_des] = {"present": False, "pass": False, "error": msg}
            continue
        hs_c = components[hs_des]
        hs_fp = hs_c["fp_title"] or ""
        fp_ok = (hs_fp == exp_hs_fp)
        if not fp_ok:
            heatsink_3d_viols.append(f"{hs_des} 封装错误：实测 '{hs_fp}'，必须统一为 '{exp_hs_fp}'")

        hs_nc_local = build_c81482_nonconvex_local_poly(hs_c, spec)
        hs_nc_world = transform_geom_to_world(hs_nc_local, hs_c["x_mm"], hs_c["y_mm"], hs_c["angle"], False)

        dev_audits = {}
        for slot_side, bound_devs in [("neg_y", side_cfg.get("neg_y", [])), ("pos_y", side_cfg.get("pos_y", []))]:
            is_neg_slot = (slot_side == "neg_y")
            slot_lbl = "-Y" if is_neg_slot else "+Y"
            exp_rot = (hs_c["angle"] % 360.0) if is_neg_slot else ((hs_c["angle"] + 180.0) % 360.0)
            wing_local = neg_wing_fins_local if is_neg_slot else pos_wing_fins_local

            for d_des in bound_devs:
                if d_des not in components:
                    heatsink_3d_viols.append(f"{hs_des} ({slot_lbl}槽) 绑定功率管 {d_des} 未在 PCB 中找到")
                    dev_audits[d_des] = {"slot": slot_lbl, "present": False, "pass": False}
                    continue
                dc = components[d_des]
                d_pkg_w = comp_pkg_envs[d_des]
                ang_diff = abs(((dc["angle"] - exp_rot + 180.0) % 360.0) - 180.0)
                rot_ok = (ang_diff <= 0.5)

                ov_nc = float(d_pkg_w.intersection(hs_nc_world).area)
                zero_ov_ok = (ov_nc <= 1e-4)
                poly_gap = float(hs_nc_world.distance(d_pkg_w))

                d_in_hs = transform_geom_to_top_local(d_pkg_w, hs_c["x_mm"], hs_c["y_mm"], hs_c["angle"])
                dlx0, dly0, dlx1, dly1 = d_in_hs.bounds
                if is_neg_slot:
                    side_ok = (dly1 <= -web_hy - 0.02)
                    web_gap = float(-web_hy - dly1)
                    sx0 = dlx0 + 0.10 if (dlx1 - dlx0) > 0.4 else dlx0
                    sx1 = dlx1 - 0.10 if (dlx1 - dlx0) > 0.4 else dlx1
                    screw_local = box(sx0, dly0 - screw_depth, sx1, dly0 - 0.02)
                else:
                    side_ok = (dly0 >= web_hy + 0.02)
                    web_gap = float(dly0 - web_hy)
                    sx0 = dlx0 + 0.10 if (dlx1 - dlx0) > 0.4 else dlx0
                    sx1 = dlx1 - 0.10 if (dlx1 - dlx0) > 0.4 else dlx1
                    screw_local = box(sx0, dly1 + 0.02, sx1, dly1 + screw_depth)

                wing_gap = float(d_in_hs.distance(wing_local))
                wing_ok = (wing_gap >= wing_min_gap - 1e-3)
                gap_ok = (gap_min - 1e-3 <= web_gap <= gap_max + 1e-3) and (gap_min - 1e-3 <= poly_gap <= gap_max + 1e-3)

                screw_world = transform_geom_to_world(screw_local, hs_c["x_mm"], hs_c["y_mm"], hs_c["angle"], False)
                screw_blockers = []
                for oc in top_comps:
                    odes = oc["designator"]
                    if odes in (hs_des, d_des):
                        continue
                    sov = float(screw_world.intersection(comp_3d_envs[odes]).area)
                    if sov > 1e-4:
                        screw_blockers.append({"comp": odes, "overlap_mm2": round(sov, 4)})
                screw_ok = (len(screw_blockers) == 0)

                d_ok = rot_ok and zero_ov_ok and side_ok and wing_ok and gap_ok and screw_ok
                if not rot_ok:
                    heatsink_3d_viols.append(f"{d_des} ({hs_des} {slot_lbl}槽) 旋转角 {dc['angle']}° 错误，要求 {exp_rot}° 以使金属背面正对中心腹板")
                if not side_ok or not wing_ok:
                    heatsink_3d_viols.append(
                        f"{d_des} ({hs_des} {slot_lbl}槽) 翼齿干涉或槽位越界：距两端翼齿={wing_gap:.3f}mm (要求>={wing_min_gap}mm), "
                        f"local_bounds={[round(dlx0,2), round(dly0,2), round(dlx1,2), round(dly1,2)]}"
                    )
                if not zero_ov_ok or not gap_ok:
                    heatsink_3d_viols.append(
                        f"{d_des} 与 {hs_des} ({slot_lbl}槽 y={'-0.90' if is_neg_slot else '+0.90'}mm) 中心腹板间隙违规："
                        f"web_gap={web_gap:.3f}mm (53顶点距={poly_gap:.3f}mm, 重叠={ov_nc:.4f}mm²)，要求 [{gap_min}, {gap_max}]mm 且 0 重叠"
                    )
                if not screw_ok:
                    heatsink_3d_viols.append(f"{d_des} ({hs_des} {slot_lbl}槽) 塑封正前方 {screw_depth}mm 锁螺丝通道被遮挡: {screw_blockers}")

                dev_audits[d_des] = {
                    "slot": slot_lbl,
                    "rot_deg": dc["angle"],
                    "expected_rot_deg": exp_rot,
                    "rot_match": rot_ok,
                    "in_correct_groove_side": side_ok,
                    "wing_fin_gap_mm": round(wing_gap, 3),
                    "wing_fin_ok": wing_ok,
                    "overlap_53pt_hs_mm2": round(ov_nc, 4),
                    "web_normal_gap_mm": round(web_gap, 3),
                    "nonconvex_poly_gap_mm": round(poly_gap, 3),
                    "screw_channel_blockers": screw_blockers,
                    "pass": d_ok,
                }

        hs_ok = fp_ok and all(v.get("pass", False) for v in dev_audits.values())
        heatsink_3d_audit[hs_des] = {
            "fp_title": hs_fp,
            "rot_deg": hs_c["angle"],
            "xy_mm": [round(hs_c["x_mm"], 2), round(hs_c["y_mm"], 2)],
            "nonconvex_poly_area_mm2": round(float(hs_nc_local.area), 2),
            "bound_devices": dev_audits,
            "pass": hs_ok,
        }

    check(len(heatsink_3d_viols) == 0, f"C81482 53顶点 H型双面凹槽 3D 贴装校验失败 ({len(heatsink_3d_viols)} 项): {heatsink_3d_viols[:8]}")

    # -------------------------------------------------------------------------
    # 7B. 拓扑分区合理性硬校验（防止跨区飞跳：RT101-K101、C101-BD101、C201-C202、C301..C303）
    # -------------------------------------------------------------------------
    topo_viols: list[dict[str, Any]] = []
    topo_audit_items: list[dict[str, Any]] = []

    for rule in spec.get("topology_max_center_distances_mm", []):
        a_des, b_des = rule["pair"][0], rule["pair"][1]
        lim_d = float(rule["max_dist_mm"])
        if a_des in components and b_des in components:
            ca, cb = components[a_des], components[b_des]
            d_ab = round(math.hypot(ca["x_mm"] - cb["x_mm"], ca["y_mm"] - cb["y_mm"]), 3)
            ok_t = (d_ab <= lim_d + 1e-3)
            rec_t = {"type": "PAIR_DIST", "target": f"{a_des}<->{b_des}", "dist_mm": d_ab, "max_allowed_mm": lim_d, "desc": rule.get("desc", ""), "pass": ok_t}
            topo_audit_items.append(rec_t)
            if not ok_t:
                topo_viols.append(rec_t)

    for rule in spec.get("topology_max_cluster_spans_mm", []):
        c_list = [d for d in rule["cluster"] if d in components]
        lim_s = float(rule["max_span_mm"])
        if len(c_list) >= 2:
            max_s = 0.0
            worst_pair = ""
            for i in range(len(c_list)):
                for j in range(i + 1, len(c_list)):
                    ca, cb = components[c_list[i]], components[c_list[j]]
                    dij = math.hypot(ca["x_mm"] - cb["x_mm"], ca["y_mm"] - cb["y_mm"])
                    if dij > max_s:
                        max_s = dij
                        worst_pair = f"{c_list[i]}<->{c_list[j]}"
            max_s = round(max_s, 3)
            ok_c = (max_s <= lim_s + 1e-3)
            rec_c = {"type": "CLUSTER_SPAN", "target": "+".join(c_list), "worst_pair": worst_pair, "max_span_mm": max_s, "max_allowed_mm": lim_s, "desc": rule.get("desc", ""), "pass": ok_c}
            topo_audit_items.append(rec_c)
            if not ok_c:
                topo_viols.append(rec_c)

    check(len(topo_viols) == 0, f"拓扑分区飞跳违规 ({len(topo_viols)} 项): {topo_viols}")

    # -------------------------------------------------------------------------
    # 8. 全局 Top THT 真实 3D 包络净间距 (>= 0.80 mm)、Bottom 零碰撞与板框内缩 (>= 1.20 mm)
    # -------------------------------------------------------------------------
    overhang_allowed = set(spec.get("board_overhang_allowed", []))
    min_top_3d_gap_lim = float(spec.get("top_tht_min_3d_gap_mm", 0.80))
    inset_lim = float(spec.get("board_edge_inset_min_mm", 1.20))

    top_3d_spacing_viols = []
    min_non_paired_top_gap = 999.0
    bot_collisions = []
    board_inset_viols = []
    min_board_inset = 999.0

    # 板框内缩 >= 0.30 mm & 0 悬空出界（全板 Top + Bottom 所有器件）
    for side_name, clist in [("TOP", top_comps), ("BOT", bot_comps)]:
        for c in clist:
            des = c["designator"]
            env = comp_3d_envs[des]
            if not board_poly.is_empty and des not in overhang_allowed:
                out_area = float(env.difference(board_poly).area)
                if out_area > 1e-4 or not env.within(board_poly.buffer(1e-3)):
                    min_board_inset = min(min_board_inset, -out_area)
                    board_inset_viols.append({
                        "comp": des,
                        "side": side_name,
                        "outside_area_mm2": round(out_area, 3),
                        "edge_inset_mm": round(-max(0.01, out_area), 3),
                        "bounds_mm": [round(v, 2) for v in env.bounds],
                    })
                else:
                    inset_d = float(env.distance(board_poly.exterior))
                    min_board_inset = min(min_board_inset, inset_d)
                    if inset_d < inset_lim - 1e-3:
                        board_inset_viols.append({
                            "comp": des,
                            "side": side_name,
                            "outside_area_mm2": 0.0,
                            "edge_inset_mm": round(inset_d, 3),
                            "req_inset_mm": inset_lim,
                            "bounds_mm": [round(v, 2) for v in env.bounds],
                        })

    # Top THT 非贴装配对任意两颗真实 3D 包络净间距 >= 0.80 mm
    for i in range(len(top_comps)):
        d1 = top_comps[i]["designator"]
        g1 = comp_3d_envs[d1]
        for j in range(i + 1, len(top_comps)):
            d2 = top_comps[j]["designator"]
            if frozenset({d1, d2}) in allowed_hs_mount_pairs:
                continue
            g2 = comp_3d_envs[d2]
            gap = float(g1.distance(g2))
            min_non_paired_top_gap = min(min_non_paired_top_gap, gap)
            if gap < min_top_3d_gap_lim - 1e-3:
                ov = float(g1.intersection(g2).area) if gap <= 1e-6 else 0.0
                top_3d_spacing_viols.append({
                    "comp1": d1,
                    "comp2": d2,
                    "gap_mm": round(gap, 3),
                    "req_gap_mm": min_top_3d_gap_lim,
                    "overlap_mm2": round(ov, 3),
                })
    top_3d_spacing_viols.sort(key=lambda x: (x["gap_mm"], -x["overlap_mm2"]))

    # Bottom SMD 本体零重叠
    for i in range(len(bot_comps)):
        d1 = bot_comps[i]["designator"]
        g1 = bot_comps[i]["body_geom"]
        for j in range(i + 1, len(bot_comps)):
            d2 = bot_comps[j]["designator"]
            g2 = bot_comps[j]["body_geom"]
            if g1.intersects(g2):
                ov = float(g1.intersection(g2).area)
                if ov > 0.05:
                    bot_collisions.append({"side": "BOT", "comp1": d1, "comp2": d2, "overlap_mm2": round(ov, 3)})

    # Top THT 焊盘孔与 Bottom SMD 本体干涉
    tht_bot_smd_conflicts = []
    tht_pad_zones = [
        (c["designator"], p["num"], p["geom"].buffer(0.30))
        for c in top_comps
        for p in c["pads"]
        if p["is_tht"]
    ]
    for bc in bot_comps:
        bg = bc["body_geom"]
        for tdes, tpnum, tzone in tht_pad_zones:
            if bg.intersects(tzone):
                ov = float(bg.intersection(tzone).area)
                if ov > 0.02:
                    tht_bot_smd_conflicts.append({"bot_smd": bc["designator"], "top_tht_pad": f"{tdes}.{tpnum}", "overlap_mm2": round(ov, 3)})

    check(len(top_3d_spacing_viols) == 0, f"Top THT 真实 3D 包络间距 < {min_top_3d_gap_lim} mm 违规 {len(top_3d_spacing_viols)} 对（最小 {min_non_paired_top_gap:.3f} mm）: {top_3d_spacing_viols[:10]}")
    check(len(bot_collisions) == 0, f"Bottom SMD 器件本体碰撞 {len(bot_collisions)} 处: {bot_collisions[:10]}")
    check(len(tht_bot_smd_conflicts) == 0, f"Bottom SMD 与 Top THT 焊脚干涉 {len(tht_bot_smd_conflicts)} 处: {tht_bot_smd_conflicts[:10]}")
    check(len(board_inset_viols) == 0, f"器件悬空出界或距板框内缩 < {inset_lim} mm 违规 {len(board_inset_viols)} 颗: {board_inset_viols[:10]}")

    # -------------------------------------------------------------------------
    # 9. 3D STEP 模型防幽灵校验（扫描全部活跃 COMPONENT 的全部存活 ATTR 记录）
    # -------------------------------------------------------------------------
    forbid_models = spec.get("forbidden_3d_models", DEFAULT_FORBIDDEN_3D_MODELS)
    ghost_3d_viols: list[dict[str, Any]] = []
    checked_attr_keys = {
        "3D Model", "3D Model Title", "3D Model Transform",
        "DeviceName", "FootprintName", "Value", "Manufacturer Part", "LCSC Part Name",
    }

    for des, c in sorted(components.items()):
        live_list = c.get("live_attrs") or [{"id": k, "key": k, "value": str(v)} for k, v in c.get("attrs", {}).items() if v is not None]
        for item in live_list:
            ak = str(item.get("key", ""))
            av = str(item.get("value", "") or "").strip()
            if not av:
                continue
            if ak in checked_attr_keys or "3D" in ak.upper() or "MODEL" in ak.upper():
                av_u = av.upper()
                for rule in forbid_models:
                    fu = str(rule.get("uuid", "")).strip().upper()
                    ft = str(rule.get("title_pat", "")).strip().upper()
                    if (fu and fu in av_u) or (ft and ft in av_u):
                        ghost_3d_viols.append({
                            "comp": des,
                            "attr_key": ak,
                            "attr_value": av,
                            "reason": rule.get("reason", "禁止残留的错误幽灵 3D 模型"),
                        })

    # DNP 裸焊盘 J101 / J401 严禁挂载任何非空 3D Model
    for dnp_des in spec.get("dnp_bare_pad_designators", ["J101", "J401"]):
        if dnp_des in components:
            ca = components[dnp_des].get("attrs", {})
            m_uid = str(ca.get("3D Model", "") or "").strip()
            m_tit = str(ca.get("3D Model Title", "") or "").strip()
            if m_uid or m_tit:
                ghost_3d_viols.append({
                    "comp": dnp_des,
                    "attr_key": "3D Model / 3D Model Title",
                    "attr_value": f"{m_uid} | {m_tit}",
                    "reason": f"{dnp_des} 为 DNP 直焊导线裸焊盘，必须清空 3D Model 与 3D Model Title",
                })

    # 关键排针与散热器正向模型/封装标题一致性校验
    for r_des, exp_sub in spec.get("required_3d_model_titles", {}).items():
        if r_des in components:
            rc = components[r_des]
            ca = rc.get("attrs", {})
            m_tit = str(ca.get("3D Model Title", "") or "").strip()
            f_tit = str(rc.get("fp_title", "") or "").strip()
            # 若存在 3D Model Title 属性则必须匹配 exp_sub；否则封装名必须匹配 exp_sub
            if m_tit:
                if exp_sub.upper() not in m_tit.upper():
                    ghost_3d_viols.append({
                        "comp": r_des,
                        "attr_key": "3D Model Title",
                        "attr_value": m_tit,
                        "reason": f"{r_des} 的 3D Model Title 必须包含 '{exp_sub}'",
                    })
            elif exp_sub.upper() not in f_tit.upper():
                ghost_3d_viols.append({
                    "comp": r_des,
                    "attr_key": "fp_title",
                    "attr_value": f_tit,
                    "reason": f"{r_des} 的封装/3D 模型必须匹配 '{exp_sub}'",
                })

    check(len(ghost_3d_viols) == 0, f"发现 {len(ghost_3d_viols)} 处错误遗留/幽灵 3D STEP 模型属性: {ghost_3d_viols[:10]}")

    # -------------------------------------------------------------------------
    # 10. 手工焊接工艺友好性专项核查
    # -------------------------------------------------------------------------
    forbid_pkg_pats = spec.get("forbidden_hard_solder_pkgs", [])
    hard_solder_pkgs = []
    fine_pitch_ics = []
    for des, c in sorted(components.items()):
        if des in mh_des_set:
            continue
        fpt = c["fp_title"] or ""
        if any(re.search(pat, fpt, re.IGNORECASE) for pat in forbid_pkg_pats):
            hard_solder_pkgs.append({"des": des, "fp": fpt})
        if c["mount_type"] == "SMD" and len(c["pads"]) >= 4:
            min_pitch = 999.0
            ps = c["pads"]
            for i in range(len(ps)):
                for j in range(i + 1, len(ps)):
                    d = math.hypot(ps[i]["x_mm"] - ps[j]["x_mm"], ps[i]["y_mm"] - ps[j]["y_mm"])
                    if d > 0.05:
                        min_pitch = min(min_pitch, d)
            if min_pitch < 1.20:
                fine_pitch_ics.append({"des": des, "fp": fpt, "min_pitch_mm": round(min_pitch, 3)})

    tht_pads_raw = [
        (c["designator"], p["num"], p["geom"])
        for c in top_comps
        for p in c["pads"]
        if p["is_tht"]
    ]
    hard_min_gap = float(spec.get("tht_smd_pad_gap_hard_min_mm", 0.50))
    target_gap = float(spec.get("tht_smd_pad_gap_target_mm", 1.00))
    min_tht_smd_pad_gap = 999.0
    tht_smd_lt_hard = []
    tht_smd_lt_target = []
    for bc in bot_comps:
        if not bc["pads"]:
            continue
        smd_pad_union = unary_union([p["geom"] for p in bc["pads"]]).buffer(0)
        sx0, sy0, sx1, sy1 = smd_pad_union.bounds
        for tdes, tpnum, tgeom in tht_pads_raw:
            tx0, ty0, tx1, ty1 = tgeom.bounds
            if sx1 + target_gap + 0.1 < tx0 or sx0 - target_gap - 0.1 > tx1 or sy1 + target_gap + 0.1 < ty0 or sy0 - target_gap - 0.1 > ty1:
                continue
            d_gap = float(smd_pad_union.distance(tgeom))
            min_tht_smd_pad_gap = min(min_tht_smd_pad_gap, d_gap)
            if d_gap < hard_min_gap - 1e-3:
                tht_smd_lt_hard.append({"bot_smd": bc["designator"], "top_tht_pad": f"{tdes}.{tpnum}", "gap_mm": round(d_gap, 3)})
            elif d_gap < target_gap - 1e-3:
                tht_smd_lt_target.append({"bot_smd": bc["designator"], "top_tht_pad": f"{tdes}.{tpnum}", "gap_mm": round(d_gap, 3)})

    tht_smd_lt_hard.sort(key=lambda x: x["gap_mm"])
    tht_smd_lt_target.sort(key=lambda x: x["gap_mm"])

    rules_raw = parsed.get("rules", {})
    rule_cu = rules_raw.get('["RULE","COPPER","copperRegion"]', {}).get("ruleContext", {})
    mul_pad_rules = [
        {"layerId": it.get("layerId"), "connType": it.get("connType"), "spoWidth_mm": round(float(it.get("spoWidth", 0)) * MIL_TO_MM, 3)}
        for it in rule_cu.get("mulPad", {}).get("content", [])
    ]
    bot_silk_txts = parsed.get("bot_silk_strings", [])
    has_busbar_silk = any(("BUSBAR" in s.upper() or "COPPER" in s.upper() or "27A" in s.upper() or "铜" in s) for s in bot_silk_txts)

    hand_solder_ok = (len(hard_solder_pkgs) == 0 and len(fine_pitch_ics) == 0 and len(tht_smd_lt_hard) == 0)
    check(len(hard_solder_pkgs) == 0, f"违反手工焊接友好规范：存在难焊封装 {hard_solder_pkgs[:10]}")
    check(len(fine_pitch_ics) == 0, f"违反手工焊接友好规范：存在 <1.20mm 细间距贴片 IC {fine_pitch_ics[:10]}")
    check(len(tht_smd_lt_hard) == 0, f"Bottom SMD 焊盘与 Top THT 焊环净空 < {hard_min_gap} mm 硬底线违规 {len(tht_smd_lt_hard)} 处: {tht_smd_lt_hard[:10]}")

    # -------------------------------------------------------------------------
    # 11. 直焊导线大孔焊盘专项核查（J101 Ø2.2/4.8~5.0mm ×3, J401 Ø3.0/5.6~6.0mm ×4）
    # -------------------------------------------------------------------------
    wire_pads_audit: dict[str, Any] = {}
    for jdes, exp_cnt, exp_drill, pad_min_d, pad_max_d, min_diff_net_gap, min_same_net_gap in [
        ("J101", 3, 2.2, 4.5, 5.3, 3.5, 3.5),
        ("J401", 4, 3.0, 5.4, 6.3, 1.5, 0.5),
    ]:
        if jdes not in components:
            continue
        jpads = [p for p in components[jdes]["pads"] if p["is_tht"]]
        drills = [round(p["hole_w_mm"], 3) for p in jpads]
        pad_dias = [round(max(p["geom"].bounds[2] - p["geom"].bounds[0], p["geom"].bounds[3] - p["geom"].bounds[1]), 3) for p in jpads]
        min_diff_gap = 999.0
        min_same_gap = 999.0
        for i in range(len(jpads)):
            for j in range(i + 1, len(jpads)):
                g = float(jpads[i]["geom"].distance(jpads[j]["geom"]))
                if jpads[i]["net"] == jpads[j]["net"] and jpads[i]["net"]:
                    min_same_gap = min(min_same_gap, g)
                else:
                    min_diff_gap = min(min_diff_gap, g)
        drill_ok = (len(jpads) == exp_cnt) and all(abs(d - exp_drill) <= 0.15 for d in drills)
        dia_ok = (len(jpads) == exp_cnt) and all(pad_min_d <= d <= pad_max_d for d in pad_dias)
        diff_ok = (min_diff_gap >= min_diff_net_gap - 1e-3) if min_diff_gap < 900 else False
        same_ok = (min_same_gap >= min_same_net_gap - 1e-3) if min_same_gap < 900 else True
        j_ok = drill_ok and dia_ok and diff_ok and same_ok
        wire_pads_audit[jdes] = {
            "pad_count": len(jpads),
            "expected_count": exp_cnt,
            "drills_mm": drills,
            "expected_drill_mm": exp_drill,
            "pad_diameters_mm": pad_dias,
            "min_diff_net_edge_gap_mm": round(min_diff_gap, 3) if min_diff_gap < 900 else None,
            "min_req_diff_net_gap_mm": min_diff_net_gap,
            "min_same_net_edge_gap_mm": round(min_same_gap, 3) if min_same_gap < 900 else None,
            "min_req_same_net_gap_mm": min_same_net_gap,
            "pass": j_ok,
        }
        check(j_ok, f"直焊大孔焊盘 {jdes} 规格不符: {wire_pads_audit[jdes]}")

    # -------------------------------------------------------------------------
    # 12. 四层逐功率网络最窄截面载流宽度硬闸门（汇总 {1, 2, 15, 16} 各导通层最小瓶颈宽度之和）
    # -------------------------------------------------------------------------
    pwr_width_spec = spec.get("power_net_min_widths", {})
    ampacity_audit: dict[str, Any] = {}
    ampacity_viols: list[dict[str, Any]] = []

    vias_by_net: dict[str, list[Any]] = collections.defaultdict(list)
    for v in vias:
        if v["net"]:
            vias_by_net[v["net"]].append(Point(v["x"], v["y"]).buffer(max(0.05, v["dia"] * 0.5), resolution=10))

    def comp_net_layer_anchor(des_or_list: Any, net: str, lay: int) -> Any:
        des_list = [des_or_list] if isinstance(des_or_list, str) else list(des_or_list)
        direct_gs = []
        smd_bot_gs = []
        for des in des_list:
            c = components.get(des)
            if not c:
                continue
            for p in c["pads"]:
                if p["net"] != net:
                    continue
                p_lays = list(req_cu_layers) if (p.get("is_tht") and p.get("plated", True)) else p["layers"]
                if lay in p_lays:
                    direct_gs.append(p["geom"])
                elif LAYER_BOT in p_lays:
                    smd_bot_gs.append(p["geom"])
        if direct_gs:
            return unary_union(direct_gs).buffer(0)
        # 对 Bottom 单面 SMD 检流电阻 (R210..212 / R410..411)，若其焊盘附近 <=3.5mm 有同网缝合过孔与 L2 铜皮连通，允许过孔阵作为跨层汇流锚点
        if smd_bot_gs and vias_by_net.get(net):
            smd_u = unary_union(smd_bot_gs).buffer(0)
            cu_b = merged_cu.get((LAYER_BOT, net), Polygon())
            near_zone = smd_u.buffer(3.5)
            linked_vias = []
            if not cu_b.is_empty:
                b_parts = list(cu_b.geoms) if hasattr(cu_b, "geoms") else [cu_b]
                conn_islands = [bp for bp in b_parts if bp.intersects(smd_u.buffer(0.08))]
                conn_u = unary_union(conn_islands).buffer(0) if conn_islands else Polygon()
                if not conn_u.is_empty:
                    linked_vias = [vg for vg in vias_by_net[net] if vg.intersects(near_zone) and vg.intersects(conn_u)]
            if linked_vias:
                return unary_union(linked_vias).buffer(0)
        return Polygon()

    for net_name, cfg in pwr_width_spec.items():
        has_net = any((lay, net_name) in merged_cu for lay in req_cu_layers)
        if not has_net:
            continue
        default_req_w = float(cfg["min_width_mm"])
        allow_dual = bool(cfg.get("allow_dual_layer", True))

        pair_results = []
        worst_eff_w = 999.0
        for ep in cfg.get("endpoints", []):
            src_spec, dst_spec = ep[0], ep[1]
            req_w = float(ep[2]) if len(ep) >= 3 else default_req_w
            src_names = [src_spec] if isinstance(src_spec, str) else list(src_spec)
            dst_names = [dst_spec] if isinstance(dst_spec, str) else list(dst_spec)
            if not any(d in components for d in src_names) or not any(d in components for d in dst_names):
                continue

            per_lay_w: dict[int, float] = {}
            for lay in req_cu_layers:
                cu_l = merged_cu.get((lay, net_name), Polygon())
                s_l = comp_net_layer_anchor(src_names, net_name, lay)
                d_l = comp_net_layer_anchor(dst_names, net_name, lay)
                per_lay_w[lay] = (
                    measure_layer_bottleneck_width(cu_l, s_l, d_l, max_w=max(28.0, req_w + 8.0))
                    if (not cu_l.is_empty and not s_l.is_empty and not d_l.is_empty)
                    else 0.0
                )

            w_sum_4l = round(sum(per_lay_w.values()), 3)
            w_max_1l = round(max(per_lay_w.values(), default=0.0), 3)
            w_eff = w_sum_4l if allow_dual else w_max_1l
            w_1oz_weighted = round(
                per_lay_w.get(LAYER_TOP, 0.0)
                + per_lay_w.get(LAYER_BOT, 0.0)
                + 0.5 * (per_lay_w.get(LAYER_INNER1, 0.0) + per_lay_w.get(LAYER_INNER2, 0.0)),
                3,
            )
            worst_eff_w = min(worst_eff_w, w_eff)
            ok_pair = w_eff >= req_w - 0.04
            pair_lbl = f"{'+'.join(src_names)}->{'+'.join(dst_names)}"
            rec = {
                "pair": pair_lbl,
                "w_top_mm": per_lay_w.get(LAYER_TOP, 0.0),
                "w_inner1_mm": per_lay_w.get(LAYER_INNER1, 0.0),
                "w_inner2_mm": per_lay_w.get(LAYER_INNER2, 0.0),
                "w_bot_mm": per_lay_w.get(LAYER_BOT, 0.0),
                "w_eff_sum_mm": w_eff,
                "w_1oz_weighted_mm": w_1oz_weighted,
                "req_min_mm": req_w,
                "pass": ok_pair,
            }
            pair_results.append(rec)
            if not ok_pair:
                ampacity_viols.append({"net": net_name, **rec})

        net_trks = [t for t in tracks if t["net"] == net_name and t["layer"] in req_cu_set]
        min_raw_trk_w = round(min((t["w"] for t in net_trks), default=0.0), 3) if net_trks else None
        net_ok = (len(pair_results) == 0) or all(p["pass"] for p in pair_results)
        ampacity_audit[net_name] = {
            "req_min_width_mm": default_req_w,
            "allow_dual_layer": allow_dual,
            "worst_eff_width_mm": round(worst_eff_w, 3) if worst_eff_w < 900 else None,
            "min_raw_track_width_mm": min_raw_trk_w,
            "pairs": pair_results,
            "pass": net_ok,
        }
        if not net_ok:
            check(False, f"四层功率网络载流最窄截面不足 {net_name}: 实测最窄 {worst_eff_w:.3f} mm < 要求 ({[p for p in pair_results if not p['pass']]})")

    checks_pass = {
        "board_outline_150x100": outline_ok,
        "strict_4_layer_stackup": four_layer_ok,
        "epcb2_anti_bloat_gate": anti_bloat_ok,
        "m3_four_corners_exact": m3_pos_ok,
        "m3_keepout_ge_4.0mm_all_4_layers": len(m3_viols) == 0,
        "assembly_top_tht_bot_smd": assembly_ok,
        "slots_copper_clearance_all_4_layers": len(slot_cu_viols) == 0,
        "barrier_components_have_slots": all(v["pass"] for v in comp_slot_audit.values()),
        "iec62368_pri_sec_4layer_reinforced": all(v["pass"] for v in pri_sec_audit.values()),
        "hv_primary_pe_4layer_clearances": all(v["pass"] for v in hv_spacing_audit.values()) and len(inner_antipad_viols) == 0,
        "high_current_27a_solder_mask_open": all(v["pass"] for v in hc_audit.values()),
        "h_groove_dual_sided_heatsinks_3d": len(heatsink_3d_viols) == 0,
        "topology_partition_sanity": len(topo_viols) == 0,
        "top_tht_3d_spacing_ge_0.80mm": len(top_3d_spacing_viols) == 0,
        "board_edge_inset_ge_1.20mm_zero_overhang": len(board_inset_viols) == 0,
        "zero_bot_and_tht_pad_collisions": len(bot_collisions) == 0 and len(tht_bot_smd_conflicts) == 0,
        "clean_3d_step_models": len(ghost_3d_viols) == 0,
        "hand_solderability_friendly": hand_solder_ok,
        "wire_solder_pads_j101_j401": all(v["pass"] for v in wire_pads_audit.values()),
        "power_net_ampacity_width_4layer": len(ampacity_viols) == 0,
    }

    return {
        "overall_pass": all(checks_pass.values()) and len(failures) == 0,
        "checks_pass": checks_pass,
        "board_and_stackup": {
            "bounds_mm": [round(bx0, 3), round(by0, 3), round(bx1, 3), round(by1, 3)],
            "width_mm": round(bw, 3),
            "height_mm": round(bh, 3),
            "required_copper_layers": req_cu_layers,
            "layer_copper_areas_mm2": layer_copper_areas_mm2,
            "unused_inner_tracks": len(unused_inner_tracks),
            "unused_inner_pours": len(unused_inner_pours),
            "unpoured_pours_count": len(active_unpoured),
            "anti_bloat": {
                "raw_file_size_mb": raw_file_mb,
                "non_tombstone_size_mb": non_tombstone_mb,
                "active_records_size_mb": active_records_mb,
                "max_active_size_mb": max_active_mb,
                "tombstone_line_count": fstats.get("tombstone_line_count", 0),
                "active_copper_track_segments": copper_track_cnt,
                "max_track_segments": max_tracks,
                "total_active_pcb_line_records": parsed.get("total_active_line_records", copper_track_cnt),
                "pass": anti_bloat_ok,
            },
        },
        "m3_holes": {
            "matches": m3_matches,
            "min_clearance_mm": round(min_m3_clr, 3) if min_m3_clr < 900 else None,
            "keepout_violations_count": len(m3_viols),
            "keepout_violations_sample": m3_viols[:15],
        },
        "assembly_discipline": {
            "total_components": non_mh_total,
            "expected_total_components": exp_tot,
            "top_tht_count": tht_top_cnt,
            "expected_top_tht_count": exp_top,
            "bot_smd_count": smd_bot_cnt,
            "expected_bot_smd_count": exp_bot,
            "tht_on_bot_violations": tht_on_bot,
            "smd_on_top_violations": smd_on_top,
            "bot_smd_footprints": dict(smd_pkg_dist),
        },
        "milling_slots": {
            "total_slots": len(slots),
            "effective_slots_ge_1mm": len(effective_slots),
            "slots_detail": [
                {"id": s["id"], "source": s["source"], "width_mm": round(s["width_mm"], 2), "length_mm": round(s["length_mm"], 2)}
                for s in slots
            ],
            "slot_copper_violations": slot_cu_viols,
            "barrier_comp_slots": comp_slot_audit,
        },
        "iec62368_pri_sec": pri_sec_audit,
        "hv_primary_pe_clearances": {
            **hv_spacing_audit,
            "inner_plane_hv_tht_antipad": {
                "min_gap_mm": round(min_inner_hv_tht_gap, 3) if min_inner_hv_tht_gap < 900 else None,
                "violations_count": len(inner_antipad_viols),
                "violations_sample": inner_antipad_viols[:15],
                "pass": len(inner_antipad_viols) == 0,
            },
        },
        "high_current_27a_bus": hc_audit,
        "heatsinks_3d": {
            "expected_footprint": exp_hs_fp,
            "mounting_mode": "H_GROOVE_DUAL_SIDED_53PT_NONCONVEX",
            "per_heatsink": heatsink_3d_audit,
            "violations": heatsink_3d_viols,
            "pass": len(heatsink_3d_viols) == 0,
        },
        "topology_partition_sanity": {
            "checks": topo_audit_items,
            "violations": topo_viols,
            "pass": len(topo_viols) == 0,
        },
        "collisions_and_3d_spacing": {
            "min_non_paired_top_tht_3d_gap_mm": round(min_non_paired_top_gap, 3) if min_non_paired_top_gap < 900 else None,
            "req_top_tht_3d_gap_mm": min_top_3d_gap_lim,
            "top_tht_3d_spacing_violations": top_3d_spacing_viols[:25],
            "top_tht_3d_spacing_violations_count": len(top_3d_spacing_viols),
            "min_board_edge_inset_mm": round(min_board_inset, 3) if min_board_inset < 900 else None,
            "req_board_edge_inset_mm": inset_lim,
            "board_edge_inset_violations": board_inset_viols[:25],
            "bot_smd_collisions": bot_collisions,
            "tht_bot_smd_conflicts": tht_bot_smd_conflicts,
        },
        "step_3d_model_hygiene": {
            "violations_count": len(ghost_3d_viols),
            "violations": ghost_3d_viols,
            "pass": len(ghost_3d_viols) == 0,
        },
        "hand_solderability": {
            "forbidden_hard_solder_pkgs": hard_solder_pkgs,
            "fine_pitch_ics_lt_1.2mm": fine_pitch_ics,
            "min_tht_smd_pad_gap_mm": round(min_tht_smd_pad_gap, 3) if min_tht_smd_pad_gap < 900 else None,
            "tht_smd_pad_gap_lt_0.5mm_hard_viols": tht_smd_lt_hard,
            "tht_smd_pad_gap_0.5_to_1.0mm_notice": tht_smd_lt_target[:25],
            "tht_smd_pad_gap_0.5_to_1.0mm_count": len(tht_smd_lt_target),
            "thermal_relief_mulpad_rules": mul_pad_rules,
            "poured_spokes_count": parsed.get("poured_spokes_count", 0),
            "poured_spoke_widths_mm": parsed.get("poured_spoke_widths_mm", []),
            "bot_silk_strings_count": len(bot_silk_txts),
            "bot_silk_strings_sample": bot_silk_txts[:20],
            "has_busbar_silk_annotation": has_busbar_silk,
            "pass": hand_solder_ok,
        },
        "wire_solder_pads": wire_pads_audit,
        "power_net_ampacity_width": {
            "violations_count": len(ampacity_viols),
            "violations": ampacity_viols,
            "per_net": ampacity_audit,
            "pass": len(ampacity_viols) == 0,
        },
        "failures": failures,
    }


# =============================================================================
# 内置自测（全量覆盖 150×100 四层板、M3、四层加强绝缘、内层反焊盘、单面散热器 3D 朝向、0.80mm 包络、防膨胀与幽灵 3D 模型）
# =============================================================================
def _make_synth_top_comp(
    des: str,
    x: float,
    y: float,
    ang: float,
    fp_title: str,
    local_box: tuple[float, float, float, float],
    pads_spec: list[tuple[Any, ...]],
    attrs: dict[str, str] | None = None,
) -> dict[str, Any]:
    local_poly = box(*local_box)
    world_poly = transform_geom_to_world(local_poly, x, y, ang, False)
    pads_w = []
    pads_l = []
    for pspec in pads_spec:
        pnum, net, lx, ly, pdia = pspec[0], pspec[1], pspec[2], pspec[3], pspec[4]
        drill = float(pspec[5]) if len(pspec) >= 6 else round(pdia * 0.55, 2)
        wx, wy = transform_local_pt(lx, ly, x, y, ang, False)
        pads_w.append({
            "num": pnum,
            "net": net,
            "x_mm": wx,
            "y_mm": wy,
            "lx_mm": lx,
            "ly_mm": ly,
            "is_tht": True,
            "plated": True,
            "hole_w_mm": drill,
            "hole_h_mm": drill,
            "layers": list(REQUIRED_4L_COPPER_LAYERS),
            "geom": Point(wx, wy).buffer(pdia * 0.5, resolution=12),
        })
        pads_l.append({"num": pnum, "net": net, "lx_mm": lx, "ly_mm": ly, "geom": Point(lx, ly).buffer(pdia * 0.5, resolution=12)})
    at = dict(attrs or {})
    return {
        "id": f"c_{des}",
        "designator": des,
        "layer": LAYER_TOP,
        "x_mm": x,
        "y_mm": y,
        "angle": ang,
        "fp_uid": f"fp_{des}",
        "fp_title": fp_title,
        "mount_type": "THT",
        "pads": pads_w,
        "pads_local": pads_l,
        "attrs": at,
        "live_attrs": [{"id": f"a_{des}_{k}", "key": k, "value": v} for k, v in at.items()],
        "body_geom": world_poly,
        "silk_geom": world_poly,
        "real_outline_geom": world_poly,
        "local_envelope_geom": local_poly,
    }


def run_self_test() -> int:
    import copy

    board = box(0.0, 0.0, 150.0, 100.0)

    # 1. 四角 M3 孔 (4.5,4.5), (145.5,4.5), (4.5,95.5), (145.5,95.5)
    loose_pads = []
    for name, mx, my in M3_TARGETS:
        loose_pads.append({
            "id": name, "num": name, "net": "", "layer": LAYER_MULTI,
            "x_mm": mx, "y_mm": my, "hole_type": "ROUND",
            "hole_w_mm": 3.2, "hole_h_mm": 3.2, "plated": False,
            "geom": Point(mx, my).buffer(1.6),
        })

    # 2. 跨界铣槽 (X = 107.0 mm, 宽 2.0 mm)
    slot_poly = box(106.0, 42.0, 108.0, 80.0)
    slots = [{"source": "OUTLINE_CUTOUT", "id": "slot_t301", "geom": slot_poly, "width_mm": 2.0, "length_mm": 38.0}]

    hs_fp = "SINK-TH_L60.5-W11.0-P56.60-D1.4"
    hs_box = (-30.275, -5.52, 30.275, 5.52)  # H 型双面凹槽外包络：中心腹板 y∈[-0.90,+0.90]，-Y槽 [-21.55,+21.55]，+Y槽 [-17.75,+17.75]
    to220_box = (-5.10, -1.60, 5.10, 2.90)   # rot=0: 金属散热背 y=+2.90 (+Y), 塑封正面 y=-1.60 (-Y)
    to247_box = (-7.95, -2.10, 7.95, 3.00)
    gbj_box = (-15.20, -1.80, 15.20, 2.80)

    components: dict[str, dict[str, Any]] = {
        # HS1 (rot=0°, y=85.5, 腹板 y∈[84.60,86.40]): -Y槽 BD101 (rot=0°, 金属背 y=84.25, gap=0.35mm), +Y槽 Q201 (rot=180°, 金属背 y=86.75, gap=0.35mm)
        "HS1": _make_synth_top_comp("HS1", 53.0, 85.5, 0.0, hs_fp, hs_box, [("1", "PGND", -28.3, 0.0, 2.6), ("2", "PGND", 28.3, 0.0, 2.6)], {"3D Model Title": hs_fp}),
        "BD101": _make_synth_top_comp("BD101", 48.5, 81.45, 0.0, "DIO-BG-TH_GBJ", gbj_box, [("1", "HV_RECT_POS", -11.25, 0.0, 2.6), ("4", "HV_RECT_RET", 11.25, 0.0, 2.6)]),
        "Q201": _make_synth_top_comp("Q201", 60.5, 89.75, 180.0, "PG-TO247-3", to247_box, [("2", "PFC_SW", 0.0, 0.0, 2.6), ("3", "PGND", 5.45, 0.0, 2.6)]),
        # HS2 (rot=180°, y=14.5, -Y槽朝北 y_web=15.40, +Y槽朝南 y_web=13.60): -Y槽 Q301+Q302 (rot=180°), +Y槽 D201 (rot=0°)
        "HS2": _make_synth_top_comp("HS2", 58.5, 14.5, 180.0, hs_fp, hs_box, [("1", "PGND", -28.3, 0.0, 2.6), ("2", "PGND", 28.3, 0.0, 2.6)], {"3D Model Title": hs_fp}),
        "Q301": _make_synth_top_comp("Q301", 47.0, 18.65, 180.0, "TO-220F-3", to220_box, [("2", "V_PFC_400V", 0.0, 0.0, 1.8), ("3", "LLC_HB_SW", 2.54, 0.0, 1.8)]),
        "Q302": _make_synth_top_comp("Q302", 70.0, 18.65, 180.0, "TO-220F-3", to220_box, [("2", "LLC_HB_SW", 0.0, 0.0, 1.8), ("3", "PGND", 2.54, 0.0, 1.8)]),
        "D201": _make_synth_top_comp("D201", 58.5, 10.35, 0.0, "TO-220-2L", to220_box, [("1", "PFC_SW", -2.54, 0.0, 2.2), ("2", "V_PFC_400V", 2.54, 0.0, 2.2)]),
        # HS3 (rot=270°, x=135.5, y=62.0, -Y槽朝西 x_web=134.60, +Y槽朝东 x_web=136.40): -Y槽 Q401+Q402 (rot=270°), +Y槽 Q403+Q404 (rot=90°)
        "HS3": _make_synth_top_comp("HS3", 135.5, 62.0, 270.0, hs_fp, hs_box, [("1", "SGND", -28.3, 0.0, 2.6), ("2", "SGND", 28.3, 0.0, 2.6)], {"3D Model Title": hs_fp}),
        "Q401": _make_synth_top_comp("Q401", 131.35, 74.5, 270.0, "TO-220-3L", to220_box, [("2", "SR_DRAIN_A", 0.0, 0.0, 1.8), ("3", "SGND", 2.54, 0.0, 1.8)]),
        "Q402": _make_synth_top_comp("Q402", 131.35, 57.5, 270.0, "TO-220-3L", to220_box, [("2", "SR_DRAIN_A", 0.0, 0.0, 1.8), ("3", "SGND", 2.54, 0.0, 1.8)]),
        "Q403": _make_synth_top_comp("Q403", 139.65, 66.5, 90.0, "TO-220-3L", to220_box, [("2", "SR_DRAIN_B", 0.0, 0.0, 1.8), ("3", "SGND", 2.54, 0.0, 1.8)]),
        "Q404": _make_synth_top_comp("Q404", 139.65, 50.8, 90.0, "TO-220-3L", to220_box, [("2", "SR_DRAIN_B", 0.0, 0.0, 1.8), ("3", "SGND", 2.54, 0.0, 1.8)]),
        # 拓扑分区合理性校验器件：K101+RT101 (<=28mm), C101+BD101 (<=32mm), C201+C202 (<=36mm), C301..C303 (簇跨距<=32mm)
        "K101": _make_synth_top_comp("K101", 25.0, 27.5, 0.0, "RELAY-HF115F", (-14.5, -6.35, 14.5, 6.35), [("1", "AC_L_FUSED", -10.0, 0.0, 2.2), ("2", "AC_L_NTC", 10.0, 0.0, 2.2)]),
        "RT101": _make_synth_top_comp("RT101", 18.0, 11.0, 0.0, "NTC-MF72-D15", (-8.75, -3.5, 8.75, 3.5), [("1", "AC_L_FUSED", -3.75, 0.0, 2.0), ("2", "AC_L_NTC", 3.75, 0.0, 2.0)]),
        "C101": _make_synth_top_comp("C101", 32.0, 71.0, 0.0, "CAP-CBB-P10", (-6.5, -3.0, 6.5, 3.0), [("1", "HV_RECT_POS", -5.0, 0.0, 1.8), ("2", "HV_RECT_RET", 5.0, 0.0, 1.8)]),
        "C201": _make_synth_top_comp("C201", 56.5, 36.5, 0.0, "CAP-D25.4-P10", (-12.7, -12.7, 12.7, 12.7), [("1", "V_PFC_400V", -5.0, 0.0, 2.2), ("2", "PGND", 5.0, 0.0, 2.2)]),
        "C202": _make_synth_top_comp("C202", 56.5, 62.8, 0.0, "CAP-D25.4-P10", (-12.7, -12.7, 12.7, 12.7), [("1", "V_PFC_400V", -5.0, 0.0, 2.2), ("2", "PGND", 5.0, 0.0, 2.2)]),
        "C301": _make_synth_top_comp("C301", 75.0, 33.5, 90.0, "CAP-KP-P15", (-9.1, -3.85, 9.1, 3.85), [("1", "LLC_RES_NODE", -7.5, 0.0, 1.8), ("2", "PGND", 7.5, 0.0, 1.8)]),
        "C302": _make_synth_top_comp("C302", 83.8, 33.5, 90.0, "CAP-KP-P15", (-9.1, -3.85, 9.1, 3.85), [("1", "LLC_RES_NODE", -7.5, 0.0, 1.8), ("2", "PGND", 7.5, 0.0, 1.8)]),
        "C303": _make_synth_top_comp("C303", 92.6, 33.5, 90.0, "CAP-KP-P15", (-9.1, -3.85, 9.1, 3.85), [("1", "LLC_RES_NODE", -7.5, 0.0, 1.8), ("2", "PGND", 7.5, 0.0, 1.8)]),
        # RV501 (3296W): 2D 丝印较窄，但 3D Model Transform 局部 X=374mil(9.50mm) × Y=189mil(4.80mm)，rot=90° 后沿 Y 高 9.50mm
        "RV501": _make_synth_top_comp(
            "RV501", 118.0, 88.0, 90.0, "POT-3296W", (-2.4, -2.4, 2.4, 2.4),
            [("1", "VOUT_31V5", -2.54, 0.0, 1.5), ("2", "SGND", 2.54, 0.0, 1.5)],
            {"3D Model": "valid_3296w_uuid", "3D Model Title": "3296W", "3D Model Transform": "374,189,394,90,0,0,0,0,0"},
        ),
        # 跨界主变 T301 + 关键接口 J101/J401/J701/J702 (全部满足板边内缩 >= 1.20 mm)
        "T301": _make_synth_top_comp("T301", 107.0, 62.0, 0.0, "PQ3535-6+6", (-16.25, -17.5, 16.25, 17.5), [
            ("1", "LLC_RES_NODE", -13.75, -5.0, 2.2), ("6", "PGND", -13.75, 5.0, 2.2),
            ("9", "VOUT_31V5", 13.75, -5.0, 2.4), ("12", "SR_DRAIN_A", 13.75, 5.0, 2.4),
        ]),
        "J101": _make_synth_top_comp("J101", 5.2, 52.0, 90.0, "WirePad-3P", (-11.0, -2.5, 11.0, 2.5), [
            ("1", "PE", -8.4, 0.0, 4.8, 2.2), ("2", "AC_L_IN", 0.0, 0.0, 4.8, 2.2), ("3", "AC_N_IN", 8.4, 0.0, 4.8, 2.2),
        ], {"3D Model": "", "3D Model Title": ""}),
        "J401": _make_synth_top_comp("J401", 125.5, 5.5, 0.0, "WirePad-4P", (-12.8, -2.9, 12.8, 2.9), [
            ("1", "VOUT_31V5", -9.9, 0.0, 5.6, 3.0), ("2", "VOUT_31V5", -3.7, 0.0, 5.6, 3.0),
            ("3", "VOUT_RET_NEG", 3.7, 0.0, 5.6, 3.0), ("4", "VOUT_RET_NEG", 9.9, 0.0, 5.6, 3.0),
        ], {"3D Model": "", "3D Model Title": ""}),
        "J701": _make_synth_top_comp("J701", 126.0, 95.5, 0.0, "HDR-M-2.54_1x2", (-2.54, -1.27, 2.54, 1.27), [
            ("1", "FAN_OUT_PWM_LIN", -1.27, 0.0, 1.7), ("2", "SGND", 1.27, 0.0, 1.7),
        ], {"3D Model Title": "HDR-M-2.54_1x2"}),
        "J702": _make_synth_top_comp("J702", 114.0, 95.5, 0.0, "HDR-TH_4P-P2.54-V-M_1", (-5.08, -1.27, 5.08, 1.27), [
            ("1", "LED_PWROK_ANODE", -3.81, 0.0, 1.7), ("2", "SGND", -1.27, 0.0, 1.7),
            ("3", "LED_FAULT_ANODE", 1.27, 0.0, 1.7), ("4", "SGND", 3.81, 0.0, 1.7),
        ], {"3D Model Title": "HDR-TH_4P-P2.54-V-M_1"}),
        "R501": {
            "id": "c_r501", "designator": "R501", "layer": LAYER_BOT, "x_mm": 122.0, "y_mm": 20.0, "angle": 0.0,
            "fp_uid": "fp_0805", "fp_title": "R0805", "mount_type": "SMD",
            "attrs": {}, "live_attrs": [],
            "body_geom": box(120.5, 19.0, 123.5, 21.0), "silk_geom": box(120.5, 19.0, 123.5, 21.0),
            "real_outline_geom": box(120.5, 19.0, 123.5, 21.0), "local_envelope_geom": box(-1.5, -1.0, 1.5, 1.0),
            "pads": [
                {"num": "1", "net": "VOUT_31V5", "x_mm": 121.0, "y_mm": 20.0, "is_tht": False, "plated": False, "hole_w_mm": 0.0, "hole_h_mm": 0.0, "layers": [2], "geom": box(120.6, 19.3, 121.4, 20.7)},
                {"num": "2", "net": "SGND", "x_mm": 123.0, "y_mm": 20.0, "is_tht": False, "plated": False, "hole_w_mm": 0.0, "hole_h_mm": 0.0, "layers": [2], "geom": box(122.6, 19.3, 123.4, 20.7)},
            ],
        },
    }

    # 构造 L15 Inner1 PGND 平面（主动挖空所有高压/PE THT 焊环 2.6 mm，且避开四角 M3 >= 5 mm，停在 X <= 102.0 mm）
    hv_cutouts = []
    for c in components.values():
        for p in c["pads"]:
            if p.get("is_tht") and p["net"] and p["net"] != "PGND":
                hv_cutouts.append(p["geom"].buffer(2.6))
    hv_cut_u = unary_union(hv_cutouts)
    l15_pgnd_geom = box(10.5, 10.0, 102.0, 90.0).difference(hv_cut_u).buffer(0)
    l15_sgnd_geom = box(112.0, 10.0, 140.0, 90.0)
    l16_vpfc_geom = box(12.0, 42.0, 42.0, 66.0)  # 720 mm² > 500 mm² 且避开 J101.1 PE (>=4.4mm) 与异域 THT 焊盘
    l16_vout_geom = box(112.0, 12.0, 130.0, 88.0)
    outer_pgnd_geom = box(50.0, 35.0, 90.0, 45.0).difference(hv_cut_u).buffer(0)

    poured_polys = [
        {"pour_id": "p_top_pgnd", "name": "TOP_PGND", "net": "PGND", "layer": LAYER_TOP, "geom": outer_pgnd_geom},
        {"pour_id": "p_top_vout", "name": "TOP_VOUT", "net": "VOUT_31V5", "layer": LAYER_TOP, "geom": box(113.0, 30.0, 129.0, 56.0)},
        {"pour_id": "p_top_sgnd", "name": "TOP_SGND", "net": "SGND", "layer": LAYER_TOP, "geom": box(113.0, 12.0, 129.0, 22.0)},
        {"pour_id": "p_bot_pgnd", "name": "BOT_PGND", "net": "PGND", "layer": LAYER_BOT, "geom": outer_pgnd_geom},
        {"pour_id": "p_bot_vout", "name": "BOT_VOUT", "net": "VOUT_31V5", "layer": LAYER_BOT, "geom": box(113.0, 30.0, 129.0, 52.0)},
        {"pour_id": "p_bot_sgnd", "name": "BOT_SGND", "net": "SGND", "layer": LAYER_BOT, "geom": box(113.0, 12.0, 129.0, 22.0)},
        {"pour_id": "p_in1_pgnd", "name": "IN1_PGND", "net": "PGND", "layer": LAYER_INNER1, "geom": l15_pgnd_geom},
        {"pour_id": "p_in1_sgnd", "name": "IN1_SGND", "net": "SGND", "layer": LAYER_INNER1, "geom": l15_sgnd_geom},
        {"pour_id": "p_in2_vpfc", "name": "IN2_VPFC", "net": "V_PFC_400V", "layer": LAYER_INNER2, "geom": l16_vpfc_geom},
        {"pour_id": "p_in2_vout", "name": "IN2_VOUT", "net": "VOUT_31V5", "layer": LAYER_INNER2, "geom": l16_vout_geom},
    ]
    mask_openings = {
        LAYER_TOP_MASK: [box(115.0, 32.0, 127.0, 40.0), box(115.0, 14.0, 127.0, 20.0)],
        LAYER_BOT_MASK: [],
    }

    parsed_good = {
        "board_poly": board,
        "components": components,
        "tracks": [],
        "total_active_line_records": 4,
        "vias": [],
        "loose_pads": loose_pads,
        "pours": {},
        "poured_polys": poured_polys,
        "unpoured_pours": [],
        "solid_copper_regions": [],
        "mask_openings": mask_openings,
        "slots": slots,
        "active_layers": {},
        "file_stats": {
            "raw_file_bytes": int(8.8 * 1024 * 1024),       # 含 4.7 MB CRDT 历史墓碑
            "non_tombstone_bytes": int(4.1 * 1024 * 1024),  # 活跃记录 4.1 MB <= 6.0 MB
            "active_records_bytes": int(4.1 * 1024 * 1024),
            "tombstone_line_count": 7200,
            "tombstone_bytes": int(4.7 * 1024 * 1024),
        },
    }
    spec = json.loads(json.dumps(DEFAULT_SAFETY_SPEC))
    spec["slot_required_components"] = ["T301"]
    spec["power_net_min_widths"] = {}
    spec["expected_total_components"] = None
    spec["expected_top_tht_count"] = None
    spec["expected_bot_smd_count"] = None

    # 0) 验证默认 233/47/186 数量硬闸门可拦截缺件/空板，且 parse_epcb2_safety 正确合并 DEVICE.META.attributes！
    res_missing_cnt = run_safety_drc_audit(parsed_good, json.loads(json.dumps(DEFAULT_SAFETY_SPEC)))
    assert not res_missing_cnt["checks_pass"]["assembly_top_tht_bot_smd"], "未检出元件总数不足 233 颗的缺件板！"

    import tempfile
    with tempfile.TemporaryDirectory() as td:
        tmp_epcb = Path(td) / "PCB2.epcb2"
        epcb_lines = [
            '{"type":"DOCHEAD","id":"d_fp"}||{"docType":"FOOTPRINT","uuid":"fp_j701"}',
            '{"type":"META","id":"META"}||{"title":"HDR-TH_2P-P2.54-V-M-1"}',
            '{"type":"PAD","id":"p1"}||{"num":"1","layerId":12,"centerX":-50,"centerY":0,"plated":true,"hole":{"holeType":"ROUND","width":40,"height":40},"defaultPad":{"padType":"ELLIPSE","width":68,"height":68}}',
            '{"type":"DOCHEAD","id":"d_dev_j701"}||{"docType":"DEVICE","uuid":"dev_j701"}',
            '{"type":"META","id":"META"}||{"title":"C124375","attributes":{"3D Model":"79b2e9f2d70a4d68a1b7098f27c6d4c5","3D Model Title":"HDR-M-2.54_1x2_1","Supplier Part":"C124375"}}',
            '{"type":"DOCHEAD","id":"d_dev_j101"}||{"docType":"DEVICE","uuid":"dev_j101"}',
            '{"type":"META","id":"META"}||{"title":"J101_OLD","attributes":{"3D Model":"8bc32538218d42c1a3ed0d5747390509","3D Model Title":"WJ45C-A-9.5-03P"}}',
            '{"type":"DOCHEAD","id":"d_pcb"}||{"docType":"PCB","uuid":"pcb_main"}',
            '{"type":"COMPONENT","id":"c_j701"}||{"layerId":1,"x":5000,"y":3000,"angle":0}',
            '{"type":"ATTR","id":"a1"}||{"parentId":"c_j701","key":"Designator","value":"J701"}',
            '{"type":"ATTR","id":"a2"}||{"parentId":"c_j701","key":"Footprint","value":"fp_j701"}',
            '{"type":"ATTR","id":"a3"}||{"parentId":"c_j701","key":"Device","value":"dev_j701"}',
            '{"type":"COMPONENT","id":"c_j101"}||{"layerId":1,"x":200,"y":2000,"angle":0}',
            '{"type":"ATTR","id":"a4"}||{"parentId":"c_j101","key":"Designator","value":"J101"}',
            '{"type":"ATTR","id":"a5"}||{"parentId":"c_j101","key":"Footprint","value":"fp_j701"}',
            '{"type":"ATTR","id":"a6"}||{"parentId":"c_j101","key":"Device","value":"dev_j101"}',
        ]
        tmp_epcb.write_text("\n".join(epcb_lines) + "\n", encoding="utf-8")
        p_dev_test = parse_epcb2_safety(tmp_epcb)
        assert p_dev_test["components"]["J701"]["attrs"].get("3D Model Title") == "HDR-M-2.54_1x2_1", "未从 DEVICE.META.attributes 解析 J701 3D Model Title！"
        r_dev_ghost = run_safety_drc_audit(p_dev_test, spec)
        j701_errs = [v for v in r_dev_ghost["step_3d_model_hygiene"]["violations"] if v["comp"] == "J701"]
        j101_errs = [v for v in r_dev_ghost["step_3d_model_hygiene"]["violations"] if v["comp"] == "J101"]
        assert len(j701_errs) == 0, f"误杀合法 DEVICE 3D Model Title 的 J701: {j701_errs}"
        assert len(j101_errs) > 0, "未检出 DEVICE.META.attributes 中残留的 WJ45C 幽灵模型！"

    # 1) 正向全通过测试
    res_good = run_safety_drc_audit(parsed_good, spec)
    assert res_good["overall_pass"], f"四层板正向自测意外失败: {res_good['failures']}"
    assert res_good["iec62368_pri_sec"]["ALL_4L_UNION"]["clearance_mm"] >= 9.0
    assert res_good["iec62368_pri_sec"]["L15_INNER1"]["creepage_mm"] >= 9.0

    # 2) 负向测试 A：内层 L15 PGND 未对高压 THT 孔环挖空 >=2.0mm -> 必须精准拦截！
    parsed_bad_antipad = copy.deepcopy(parsed_good)
    for pp in parsed_bad_antipad["poured_polys"]:
        if pp["pour_id"] == "p_in1_pgnd":
            # 仅挖空 0.4mm (< 2.0mm 红线)，模拟内层平面高压击穿隐患
            small_cuts = [p["geom"].buffer(0.4) for c in components.values() for p in c["pads"] if p.get("is_tht") and p["net"] != "PGND"]
            pp["geom"] = box(10.0, 10.0, 102.0, 90.0).difference(unary_union(small_cuts)).buffer(0)
    res_bad_anti = run_safety_drc_audit(parsed_bad_antipad, spec)
    assert not res_bad_anti["overall_pass"] and not res_bad_anti["checks_pass"]["hv_primary_pe_4layer_clearances"], "未检出内层 PGND 平面高压 THT 反焊盘不足！"

    # 3) 负向测试 B：H 型双面凹槽违规（+Y 槽功率管未翻转 180° 或 X 向越界撞上两端翼齿） -> 必须精准拦截！
    parsed_bad_hs = copy.deepcopy(parsed_good)
    parsed_bad_hs["components"]["Q201"] = _make_synth_top_comp(
        "Q201", 72.5, 89.75, 0.0, "PG-TO247-3", to247_box, [("2", "PFC_SW", 0.0, 0.0, 2.6), ("3", "PGND", 5.45, 0.0, 2.6)]
    )
    res_bad_hs = run_safety_drc_audit(parsed_bad_hs, spec)
    assert not res_bad_hs["overall_pass"] and not res_bad_hs["checks_pass"]["h_groove_dual_sided_heatsinks_3d"], "未检出 C81482 H型双面凹槽翼齿干涉/旋转角违规！"

    # 3B) 负向测试 B2：3D Model Transform 真实包络探出板边 (RV501 放在 y=96.25, rot=90° 探至 y=101.0mm) & 拓扑分区飞跳 -> 必须精准拦截！
    parsed_bad_3d_topo = copy.deepcopy(parsed_good)
    parsed_bad_3d_topo["components"]["RV501"] = _make_synth_top_comp(
        "RV501", 132.5, 96.25, 90.0, "POT-3296W", (-2.4, -2.4, 2.4, 2.4),
        [("1", "VOUT_31V5", -2.54, 0.0, 1.5), ("2", "SGND", 2.54, 0.0, 1.5)],
        {"3D Model": "valid_3296w_uuid", "3D Model Title": "3296W", "3D Model Transform": "374,189,394,90,0,0,0,0,0"},
    )
    parsed_bad_3d_topo["components"]["RT101"]["x_mm"] = 92.75
    parsed_bad_3d_topo["components"]["RT101"]["y_mm"] = 15.0
    res_bad_3d_topo = run_safety_drc_audit(parsed_bad_3d_topo, spec)
    assert not res_bad_3d_topo["checks_pass"]["board_edge_inset_ge_1.20mm_zero_overhang"], "未检出 RV501 3D Model Transform 探出北板边 (<1.20mm 内缩)！"
    assert not res_bad_3d_topo["checks_pass"]["topology_partition_sanity"], "未检出 RT101 远离 K101 的拓扑分区飞跳！"

    # 4) 负向测试 C：幽灵 3D STEP 模型 (J101 残留 WJ45C UUID) 与 7400 条补丁线膨胀 -> 必须精准拦截！
    parsed_bad_ghost = copy.deepcopy(parsed_good)
    parsed_bad_ghost["components"]["J101"]["live_attrs"].append({
        "id": "a_ghost", "key": "3D Model", "value": "8bc32538218d42c1a3ed0d5747390509"
    })
    parsed_bad_ghost["tracks"] = [
        {"id": f"t_{k}", "net": "PGND", "layer": LAYER_TOP, "x1": 50.0, "y1": 50.0, "x2": 50.2, "y2": 50.0, "w": 0.25}
        for k in range(2600)
    ]
    res_bad_ghost = run_safety_drc_audit(parsed_bad_ghost, spec)
    assert not res_bad_ghost["checks_pass"]["clean_3d_step_models"], "未检出 J101 残留幽灵 3D 模型 UUID！"
    assert not res_bad_ghost["checks_pass"]["epcb2_anti_bloat_gate"], "未检出 >2500 段补丁短线膨胀！"

    # 5) 二维平面各向同性最大流/最小割测宽器 5+2 组全场景校验（严禁填洞作弊！）
    s_pad = Point(10.0, 10.0).buffer(1.0)
    d_pad = Point(30.0, 10.0).buffer(1.0)
    cu_wide = unary_union([s_pad, d_pad, LineString([(10.0, 10.0), (30.0, 10.0)]).buffer(1.5, cap_style=1)]).buffer(0)
    cu_neck = unary_union([
        s_pad, d_pad,
        LineString([(10.0, 10.0), (18.0, 10.0)]).buffer(1.5, cap_style=1),
        LineString([(18.0, 10.0), (22.0, 10.0)]).buffer(0.11, cap_style=1),
        LineString([(22.0, 10.0), (30.0, 10.0)]).buffer(1.5, cap_style=1),
    ]).buffer(0)
    w_wide = measure_layer_bottleneck_width(cu_wide, s_pad, d_pad, max_w=10.0)
    w_neck = measure_layer_bottleneck_width(cu_neck, s_pad, d_pad, max_w=10.0)
    assert 2.75 <= w_wide <= 3.10, f"3.0mm 直铜带测宽异常: {w_wide}"
    assert 0.17 <= w_neck <= 0.28, f"0.22mm 细线颈缩测宽异常: {w_neck}"

    # 5A: 0°/90° 直条 (4.0mm -> 0.96*4.0 ≈ 3.84mm) 与 45° 斜条 (4.0mm -> ~3.90mm)
    w_str_0 = measure_layer_bottleneck_width(box(0.0, 0.0, 24.0, 4.0), box(0.0, 0.0, 1.5, 4.0), box(22.5, 0.0, 24.0, 4.0), max_w=20.0)
    w_str_90 = measure_layer_bottleneck_width(box(0.0, 0.0, 4.0, 24.0), box(0.0, 0.0, 4.0, 1.5), box(0.0, 22.5, 4.0, 24.0), max_w=20.0)
    strip_45 = LineString([(0.0, 0.0), (20.0, 20.0)]).buffer(2.0, cap_style=2)
    w_str_45 = measure_layer_bottleneck_width(
        strip_45, Point(1.0, 1.0).buffer(2.2).intersection(strip_45), Point(19.0, 19.0).buffer(2.2).intersection(strip_45), max_w=20.0
    )
    assert 3.70 <= w_str_0 <= 4.05 and 3.70 <= w_str_90 <= 4.05, f"0°/90° 4.0mm 直条各向同性测宽异常: {w_str_0}, {w_str_90}"
    assert 3.65 <= w_str_45 <= 4.15, f"45° 4.0mm 斜条各向同性测宽异常: {w_str_45}"

    # 5B: 16.0 mm 平面穿单颗/双颗 Ø0.92 mm 过孔反焊盘针孔（诚实扣减针孔直径，消除单球腐蚀假阳性！）
    plane_16 = box(0.0, 0.0, 30.0, 16.0)
    sp_16, dp_16 = box(0.0, 0.0, 1.5, 16.0), box(28.5, 0.0, 30.0, 16.0)
    w_1pin = measure_layer_bottleneck_width(plane_16.difference(Point(15.0, 8.0).buffer(0.46)), sp_16, dp_16, max_w=25.0)
    w_2pin = measure_layer_bottleneck_width(
        plane_16.difference(unary_union([Point(15.0, 5.0).buffer(0.46), Point(15.0, 11.0).buffer(0.46)])), sp_16, dp_16, max_w=25.0
    )
    assert 13.80 <= w_1pin <= 15.20, f"16mm 平面单针孔 (Ø0.92mm) 最小割测宽异常: {w_1pin}"
    assert 12.90 <= w_2pin <= 14.30, f"16mm 平面双针孔 (2×Ø0.92mm) 最小割测宽异常: {w_2pin}"

    # 5C: 密集过孔拉链 & 异网走线割缝至 1.5 mm 细颈 -> 必须诚实检出窄截面 (< 10.0 mm / < 2.3 mm FAIL)！
    zip_vias = unary_union([Point(15.0, float(yv)).buffer(0.85) for yv in np.linspace(1.0, 15.0, 7)])
    w_zipper = measure_layer_bottleneck_width(plane_16.difference(zip_vias), sp_16, dp_16, max_w=25.0)
    w_slit15 = measure_layer_bottleneck_width(plane_16.difference(box(14.5, 1.5, 15.5, 16.5)), sp_16, dp_16, max_w=25.0)
    assert 3.50 <= w_zipper <= 4.80, f"密集过孔拉链未诚实扣减全排孔洞: {w_zipper}"
    assert 1.30 <= w_slit15 <= 1.60, f"异网割缝 1.5mm 细颈最小割测宽异常: {w_slit15}"

    # 5D: 900 mm² 大包围盒铜皮仅靠 <0.80mm 细颈连通时的极速回归校验 (单次必须 < 0.20s，杜绝细栅格节点爆炸！)
    import time as _time
    t_perf0 = _time.perf_counter()
    big_900 = unary_union([box(0.0, 0.0, 12.0, 30.0), box(18.0, 0.0, 30.0, 30.0), box(11.5, 14.7, 18.5, 15.3)]).buffer(0)
    w_big_thin = measure_layer_bottleneck_width(big_900, box(0.0, 0.0, 2.0, 30.0), box(28.0, 0.0, 30.0, 30.0), max_w=20.0)
    dt_big_ms = (_time.perf_counter() - t_perf0) * 1000.0
    assert w_big_thin < 1.0 and dt_big_ms < 250.0, f"900mm² 大铜皮细颈测宽性能或结果异常: w={w_big_thin}mm, dt={dt_big_ms:.1f}ms"

    # 5E: 100×70 mm = 7000 mm² 整板级大平面 (L15 PGND 规模) 自适应 h_coarse 极速校验 (单次必须 < 80 ms！)
    plane_7000 = box(0.0, 0.0, 100.0, 70.0).difference(Point(50.0, 35.0).buffer(0.46))
    sp_7000, dp_7000 = Point(5.0, 35.0).buffer(2.5), Point(95.0, 35.0).buffer(2.5)
    # 预热一次避免首次导入开销干扰计时
    _ = measure_layer_bottleneck_width(plane_7000, sp_7000, dp_7000, max_w=20.0)
    t_p7k = _time.perf_counter()
    w_7000 = measure_layer_bottleneck_width(plane_7000, sp_7000, dp_7000, max_w=20.0)
    dt_7000_ms = (_time.perf_counter() - t_p7k) * 1000.0
    assert w_7000 >= 12.0 and dt_7000_ms < 80.0, f"7000mm² 整板大平面测宽性能或结果异常: w={w_7000}mm, dt={dt_7000_ms:.1f}ms (要求 < 80ms)"

    print(
        f"[SELF-TEST PASS] audit_psu_v1_safety_drc.py (方案A 150x100 四层板 + C81482 53顶点H型双面凹槽 + 各向同性最小割测宽) 自测全部通过！\n"
        f"  - 四层加强绝缘 ALL_4L_UNION: Clearance={res_good['iec62368_pri_sec']['ALL_4L_UNION']['clearance_mm']} mm (>=6.4), "
        f"Creepage={res_good['iec62368_pri_sec']['ALL_4L_UNION']['creepage_mm']} mm (>=8.0)\n"
        f"  - 内层面积: {res_good['board_and_stackup']['layer_copper_areas_mm2']} | 活跃体积={res_good['board_and_stackup']['anti_bloat']['active_records_size_mb']} MB (含墓碑原始 8.8 MB 兼容通过)\n"
        f"  - H型双面凹槽&拓扑&3D内缩: 最小板边内缩={res_good['collisions_and_3d_spacing']['min_board_edge_inset_mm']} mm (>=1.20) | 拓扑校验={len(res_good['topology_partition_sanity']['checks'])}项全PASS\n"
        f"  - 各向同性最小割测宽(9组): 0°/90°(4mm)={w_str_0}/{w_str_90}mm | 45°(4mm)={w_str_45}mm | 16mm单孔/双孔={w_1pin}/{w_2pin}mm | 密集拉链孔={w_zipper}mm | 1.5mm细颈={w_slit15}mm | 7000mm²大平面={w_7000}mm({dt_7000_ms:.1f}ms)\n"
        f"  - 负向拦截全命中: 内层反焊盘不足=FAIL | H槽翼齿干涉/未翻转180°=FAIL | 3D Transform探出北边(<1.2mm)=FAIL | 拓扑飞跳=FAIL | 幽灵3D模型&2600段补丁线=FAIL"
    )
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="PSU v1 方案 A 四层板独立安规、防膨胀与真实 3D 零碰撞 DRC 审计脚本")
    ap.add_argument("--epcb2", type=Path, default=None, help="目标 .epcb2 路径")
    ap.add_argument("--spec", type=Path, default=None, help="可选：外部安全规则锁定 JSON")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT_PATH, help="输出审计 JSON 路径")
    ap.add_argument("--self-test", action="store_true", help="运行内置四层/绕槽爬电/单面散热器3D/防幽灵模型自测")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()

    epcb_path = args.epcb2
    if epcb_path is None:
        all_cands = list(Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v1\project").glob("**/pcb/*.epcb2"))
        valid_cands = [p for p in all_cands if p.is_file() and p.stat().st_size >= 1024]
        valid_cands.sort(key=lambda p: (0 if p.name.upper() == "PCB2.EPCB2" else 1, -p.stat().st_size, str(p)))
        if not valid_cands:
            print(f"[ERROR] 未找到非空 (>=1024 B) psu_v1/project/**/pcb/*.epcb2（扫描到 {[str(p) for p in all_cands]}），请用 --epcb2 显式指定")
            return 2
        epcb_path = valid_cands[0]
    if not epcb_path.exists():
        print(f"[ERROR] .epcb2 文件不存在: {epcb_path}")
        return 2

    spec = json.loads(json.dumps(DEFAULT_SAFETY_SPEC))
    if args.spec and args.spec.exists():
        spec.update(json.loads(args.spec.read_text(encoding="utf-8")))

    parsed = parse_epcb2_safety(epcb_path)
    report = run_safety_drc_audit(parsed, spec)
    report["source_epcb2"] = str(epcb_path)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== PSU v1 方案 A (150×100 四层板 + 100% 真实 3D 零碰撞) 独立安规与几何 DRC 审计报告 ===")
    print(f"目标文件: {epcb_path}")
    print(f"总判定: {'PASS' if report['overall_pass'] else 'FAIL'}")
    for ck, ok in report["checks_pass"].items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {ck}")
    bs = report["board_and_stackup"]
    ab = bs["anti_bloat"]
    print(
        f"板框与叠层: {bs['width_mm']}×{bs['height_mm']} mm | 四层铜面积={bs['layer_copper_areas_mm2']} | "
        f"活跃体积={ab['active_records_size_mb']} MB (原始={ab['raw_file_size_mb']} MB) | 活跃铜走线段={ab['active_copper_track_segments']}"
    )
    ad = report["assembly_discipline"]
    print(f"工艺纪律: 总器件={ad['total_components']} (Top THT={ad['top_tht_count']}, Bot SMD={ad['bot_smd_count']}, 违规={len(ad['tht_on_bot_violations']) + len(ad['smd_on_top_violations'])})")
    c3d = report["collisions_and_3d_spacing"]
    print(
        f"真实 3D 几何与拓扑: Top THT 最小非配对净距={c3d['min_non_paired_top_tht_3d_gap_mm']} mm (>=0.80) | "
        f"板边最小内缩={c3d['min_board_edge_inset_mm']} mm (>=1.20) | H槽双面违规={len(report['heatsinks_3d']['violations'])} | "
        f"拓扑飞跳违规={len(report['topology_partition_sanity']['violations'])} | 幽灵 3D 模型违规={report['step_3d_model_hygiene']['violations_count']}"
    )
    for ln, v in report["iec62368_pri_sec"].items():
        print(f"IEC 62368-1 ({ln}): 间隙={v.get('clearance_mm')} mm (>=6.4), 爬电={v.get('creepage_mm')} mm (>=8.0), pass={v.get('pass')}")
    if report["failures"]:
        print(f"\n发现 {len(report['failures'])} 项 FAIL：")
        for idx, f in enumerate(report["failures"], 1):
            print(f"  {idx}. {f}")
    print(f"详细报告已写入: {args.out}")
    return 0 if report["overall_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
