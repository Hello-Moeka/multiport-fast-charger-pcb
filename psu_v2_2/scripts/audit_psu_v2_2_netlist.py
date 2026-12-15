#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PSU v2 独立网表全量审计脚本 (Gate 2 核心自动化验收工具)
作者：verifier（独立验收官，严禁修改任何设计源文件）

核查范围：
1. 元件总数与位号唯一性（0 重复位号）；
2. 全网表 0 未命名网络（严禁 $1N... 等自动网络）；
3. 0 单端悬空网络（每个命名网络至少连接 2 个物理引脚）与非白名单悬空引脚告警；
4. 初级 / 次级 / PE 保护地安全隔离拓扑断言（严禁跨界直连，跨界器件仅限主变/辅助变/光耦/Y 电容）；
5. 核心芯片关键引脚连接与有极性器件（整流桥、SiC 二极管、电解/固态电容、光耦、LED）极性断言；
6. 失效安全拓扑核查：
   - 输出电压微调电位器（±5%, 30.0–33.0V）开路失效安全（绝不飙升超 35V）；
   - 独立硬件 OVP（34.5–35.0V 独立基准 + 第二路光耦锁死关断 LLC）；
   - NTC 温控风扇调速电路断线失效安全（NTC 开路自动 100% 满速）。

使用方式：
  python audit_psu_v2_1_netlist.py --netlist <netlist.json> [--spec <rules.json>] [--out <audit.json>]
  python audit_psu_v2_1_netlist.py --self-test
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

DEFAULT_NETLIST_PATH = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_2\project\psu_v2_2_schematic_netlist.json")
DEFAULT_OUT_PATH = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_2\project\psu_v2_2_netlist_audit.json")


# =============================================================================
# 区域/电压域默认命名正则（Gate 1 冻结后可通过 spec 覆盖或直接锁定到下方常量）
# =============================================================================
PRIMARY_NET_PATTERNS = [
    r"^AC_L", r"^AC_N", r"^L_IN", r"^N_IN", r"^EMI_", r"^MOV_", r"^NTC_INRUSH",
    r"^BR_", r"^RECT_", r"^HV_", r"^PFC_", r"^V_PFC", r"^BUS_400", r"^BUS_390", r"^VBUS_HV",
    r"^LLC_", r"^PRI_", r"^PGND$", r"^HV_GND$", r"^PRI_GND$", r"^GND_PRI$",
    r"^VCC_PRI", r"^VDD_VIPER$", r"^AUX_PRI", r"^AUX_DRAIN", r"^AUX_FB_PRI", r"^AUX_RCD", r"^AUX_VDD",
    r"^HS1_OTP_", r"^LNK_", r"^AC_AUX_",
    r"^RELAY_", r"^OCP_PRI", r"^OVP_PRI", r"^DIS_PRI", r"^NTC_PRI",
]
SECONDARY_NET_PATTERNS = [
    r"^VOUT", r"^OUT_31", r"^BUS_31", r"^SEC_", r"^SGND$", r"^GND_SEC$", r"^OUT_GND$", r"^GND$",
    r"^SR_", r"^AUX_SEC", r"^AUX_12V", r"^VCC_12V", r"^FAN_", r"^NTC_FAN", r"^NTC_SEC",
    r"^FB_", r"^COMP_SEC", r"^SS_RAMP", r"^OVP_", r"^OCP_", r"^VREF", r"^POT_", r"^TRIM_",
    r"^LED_", r"^PWR_OK", r"^FAULT", r"^OTP_SEC",
]
PE_NET_PATTERNS = [r"^PE$", r"^EARTH$", r"^CHASSIS_PE$", r"^GND_PE$"]

# 允许同时连接初级与次级（或 PE）的安规跨界器件位号前缀/显式列表
DEFAULT_ISOLATION_BARRIER_PREFIXES = ("T", "TR", "TX", "U_ISO", "OP", "PC", "OK", "CY", "YC", "PS")

# v2.2 冻结锁定规则表（覆盖全部 7×P0 + 6×P1 + 5×P2 整改）
LOCKED_SPEC_TEMPLATE: dict[str, Any] = {
    "spec_locked": True,
    "expected_component_count": 247,  # psu_v2_2 冻结总器件数 (P1=43 + P2=49 + P3=89 + P4=66 = 247)
    "required_nets": [
        "PE",
        "AC_L_IN", "AC_L_FUSED", "AC_N_IN", "AC_AUX_FUSED", "AC_AUX_LIM",
        "HV_RECT_POS", "HV_RECT_RET", "PFC_SW", "V_PFC_400V", "PGND", "VCC_PRI_15V",
        "LNK_BP", "LNK_FB_PRI", "LNK_FB_SUP", "LNK_SW_NODE", "HS1_OTP_DIV",
        "LLC_HB_SW", "LLC_HVG", "LLC_LVG", "LLC_BOOT", "LLC_DIS_LAT",
        "LLC_RFMIN", "LLC_STBY", "LLC_FB_OPTO", "LLC_ISEN_SENSE", "LLC_ISEN",
        "SR_DRAIN_A", "SR_DRAIN_B", "SR_GATE_A", "SR_GATE_B",
        "VOUT_31V5", "VOUT_RET_NEG", "SGND", "AUX_SEC_12V",
        "FB_REF_NODE", "OCP_VREF_2V5", "OCP_COMP_RC", "OVP_SENSE_NODE", "OTP_SEC_CMP_OUT", "OTP_SEC_OUT",
        "FAN_NTC_NODE", "FAN_SCH_TH", "FAN_OPEN_TH", "FAN_BUCK_EN", "FAN_BUCK_FB", "FAN_BUCK_SW",
        "FAN_FAILSAFE_PULL", "FAN_FB_PULL", "FAN_OUT_PWM_LIN",
    ],
    "allowed_single_pin_nets": [],
    "forbidden_designators": [
        "ZD401", "ZD402", "R403", "R404", "C203", "R317", "R309", "R306",
        "T601", "U602", "U603", "D603", "C613", "C614", "R615", "R605", "R606", "R607", "R608",
        "Q701", "Q702", "R707", "R712", "C703",
    ],
    "allowed_nc_pins": {
        "U301": ["13"],  # L6599ADTR Pin 13 严格 NC 高压爬电隔离脚
        "T301": ["2", "3", "4", "8", "11"],
    },
    "pri_sec_barrier_designators": [
        "T301", "PS601", "U502", "U504", "CY301",
    ],
    "pri_pe_barrier_designators": [
        "J101", "CY101", "CY102",
    ],
    "isolation_barrier_designators": [
        "T301", "PS601", "U502", "U504", "CY301", "CY101", "CY102", "J101",
    ],
    # Gate 2 深度电路拓扑硬断言（v2.1 升级版）
    "deep_circuit_assertions": {
        "enabled": True,
        "lnk305_buck": {
            "ic_des": "U601", "ind_des": "L601", "fw_des": "D601", "fb_diode_des": "D602",
            "sw_net": "LNK_SW_NODE", "out_net": "VCC_PRI_15V", "fb_net": "LNK_FB_PRI", "sup_net": "LNK_FB_SUP",
        },
        "sec_otp_limiter": {
            "opamp_des": "U505", "out_pin": "7", "res_des": "R523", "diode_des": "D503",
            "cmp_net": "OTP_SEC_CMP_OUT", "lim_net": "OTP_SEC_OUT",
        },
        "l6599_stby_pullup": {"ic_des": "U301", "stby_pin": "5", "forbidden_only_gnd": "PGND"},
        "ovp_dis_pulldown_min_ohm": {"dis_net": "LLC_DIS_LAT", "gnd_net": "PGND", "min_ohm": 500.0},
        "ocp_inverting_sense": {"opamp_des": "U505", "in_neg_pin": "2", "shunt_net": "VOUT_RET_NEG"},
    },
    # 核心芯片、有极性器件与 v2.1 全部整改料号硬断言
    "pin_assertions": {
        "F101": {"lcsc": "C529795", "pins": {"1": "AC_L_IN", "2": "AC_L_FUSED"}},
        "RV101": {"lcsc": "C8852", "pins": {"1": "AC_L_FUSED", "2": "AC_N_IN"}},
        "C201": {"lcsc": "C3724881", "pins": {"1": "V_PFC_400V", "2": "PGND"}},
        "C202": {"lcsc": "C3724881", "pins": {"1": "V_PFC_400V", "2": "PGND"}},
        "C211": {"lcsc": "C696256", "pins": {"1": "V_PFC_400V", "2": "PGND"}},
        "C204": {"lcsc": "C15850", "pins": {"1": "VCC_PRI_15V", "2": "PGND"}},
        "C306": {"lcsc": "C15850", "pins": {"1": "VCC_PRI_15V", "2": "PGND"}},
        "C415": {"lcsc": "C15850", "pins": {"1": "AUX_SEC_12V", "2": "SGND"}},
        "C607": {"lcsc": "C15850", "pins": {"1": "AUX_SEC_12V", "2": "SGND"}},
        "C705": {"lcsc": "C2858382", "pins": {"1": "FAN_OUT_PWM_LIN", "2": "SGND"}},
        "C706": {"lcsc": "C15850", "pins": {"1": "FAN_OUT_PWM_LIN", "2": "SGND"}},
        "C704": {"lcsc": "C12891", "pins": {"1": "AUX_SEC_12V", "2": "SGND"}},
        "D202": {"lcsc": "C2848130", "pins": {"1": "V_PFC_400V", "2": "HV_RECT_POS"}},
        "BD101": {"lcsc": "C2984755", "pins": {"1": "HV_RECT_POS", "4": "HV_RECT_RET"}},
        "HS1A": {"lcsc": "C4697", "pins": {"1": "PGND"}},
        "HS1B": {"lcsc": "C4697", "pins": {"1": "PGND"}},
        "HS2A": {"lcsc": "C4697", "pins": {"1": "PGND"}},
        "HS2B": {"lcsc": "C4697", "pins": {"1": "PGND"}},
        "HS3A": {"lcsc": "C4697", "pins": {"1": "SGND"}},
        "HS3B": {"lcsc": "C4697", "pins": {"1": "SGND"}},
        "R210": {"lcsc": "C2985728", "pins": {"1": "HV_RECT_RET", "2": "PGND"}},
        "R211": {"lcsc": "C2985728", "pins": {"1": "HV_RECT_RET", "2": "PGND"}},
        "R212": {"lcsc": "C2985728", "pins": {"1": "HV_RECT_RET", "2": "PGND"}},
        "RT201": {"lcsc": "C13424", "pins": {"1": "VCC_PRI_15V", "2": "HS1_OTP_DIV"}},
        "R213": {"lcsc": "C17394", "pins": {"1": "HS1_OTP_DIV", "2": "PGND"}},
        "D204": {"lcsc": "C81598", "pins": {"1": "LLC_DIS_LAT", "2": "HS1_OTP_DIV"}},
        "U201": {"lcsc": "C88567", "pins": {"1": "PGND", "7": "VCC_PRI_15V", "8": "PFC_GATE"}},
        "Q201": {"lcsc": "C502878", "pins": {"2": "PFC_SW", "3": "PGND"}},
        "D201": {"lcsc": "C19723878", "pins": {"2": "PFC_SW", "1": "V_PFC_400V"}},
        "U301": {
            "lcsc": "C2969779",
            "pins": {
                "4": "LLC_RFMIN",
                "5": "LLC_STBY",
                "6": "LLC_ISEN",
                "8": "LLC_DIS_LAT",
                "10": "PGND",
                "11": "LLC_LVG",
                "12": "VCC_PRI_15V",
                "13": "",
                "14": "LLC_HB_SW",
                "15": "LLC_HVG",
                "16": "LLC_BOOT",
            },
        },
        "R305": {"lcsc": "C17448", "pins": {"1": "LLC_RFMIN", "2": "PGND"}},
        "R306A": {"lcsc": "C17530", "pins": {"1": "LLC_RFMIN", "2": "LLC_STBY"}},
        "R306B": {"lcsc": "C17604", "pins": {"1": "LLC_STBY", "2": "LLC_FB_OPTO"}},
        "C310": {"lcsc": "C94121", "pins": {"1": "LLC_STBY", "2": "PGND"}},
        "R316": {"lcsc": "C17774", "pins": {"1": "LLC_ISEN_SENSE", "2": "PGND"}},
        "R319": {"lcsc": "C17408", "pins": {"1": "LLC_ISEN_SENSE", "2": "LLC_ISEN"}},
        "C312": {"lcsc": "C94121", "pins": {"1": "LLC_ISEN", "2": "PGND"}},
        "ZD301": {"lcsc": "C42441812", "pins": {"2": "LLC_ISEN", "1": "PGND"}},
        "RT301": {"lcsc": "C13424", "pins": {"1": "VCC_PRI_15V", "2": "PRI_OTP_DIV"}},
        "R318": {"lcsc": "C17394", "pins": {"1": "PRI_OTP_DIV", "2": "PGND"}},
        "R315": {"lcsc": "C17414", "pins": {"1": "LLC_DIS_LAT", "2": "PGND"}},
        "Q301": {"lcsc": "C502881", "pins": {"2": "V_PFC_400V", "3": "LLC_HB_SW"}},
        "Q302": {"lcsc": "C502881", "pins": {"2": "LLC_HB_SW", "3": "PGND"}},
        "U401": {
            "lcsc": "C5365715",
            "pins": {
                "1": "SR_GATE_B",
                "2": "SGND",
                "3": "SR_DRAIN_B",
                "4": "SGND",
                "5": "SGND",
                "6": "SR_DRAIN_A",
                "7": "AUX_SEC_12V",
                "8": "SR_GATE_A",
            },
        },
        "R401": {"lcsc": "C47019", "pins": {"1": "SR_DRAIN_A", "2": "SR_SNUB_A"}},
        "R402": {"lcsc": "C47019", "pins": {"1": "SR_DRAIN_B", "2": "SR_SNUB_B"}},
        "C412": {"lcsc": "C9189", "pins": {"1": "SR_SNUB_A", "2": "SGND"}},
        "C413": {"lcsc": "C9189", "pins": {"1": "SR_SNUB_B", "2": "SGND"}},
        "C416": {"lcsc": "C46550451", "pins": {"1": "VOUT_31V5", "2": "SGND"}},
        "R412": {"lcsc": "C17414", "pins": {"1": "SR_GATE_B", "2": "SGND"}},
        "Q401": {"lcsc": "C341726", "pins": {"2": "SR_DRAIN_A", "3": "SGND"}},
        "Q402": {"lcsc": "C341726", "pins": {"2": "SR_DRAIN_A", "3": "SGND"}},
        "Q403": {"lcsc": "C341726", "pins": {"2": "SR_DRAIN_B", "3": "SGND"}},
        "Q404": {"lcsc": "C341726", "pins": {"2": "SR_DRAIN_B", "3": "SGND"}},
        "U501": {"lcsc": "C181103", "pins": {"1": "FB_REF_NODE", "2": "FB_COMP", "3": "SGND"}},
        "U503": {"lcsc": "C181103", "pins": {"1": "OVP_SENSE_NODE", "2": "OVP_K_SEC", "3": "SGND"}},
        "RV501": {"lcsc": "C118963", "pins": {"1": "TRIM_POT_TOP", "2": "SGND", "3": "SGND"}},
        "U505": {
            "lcsc": "C5372649",
            "pins": {
                "1": "OCP_OUT_SEC", "2": "OCP_IN_NEG", "3": "OCP_IN_POS", "4": "SGND",
                "5": "OCP_VREF_2V5", "6": "OTP_SEC_NODE", "7": "OTP_SEC_CMP_OUT", "8": "AUX_SEC_12V",
            },
        },
        "U506": {"lcsc": "C181103", "pins": {"1": "OCP_VREF_2V5", "2": "OCP_VREF_2V5", "3": "SGND"}},
        "R524": {"lcsc": "C17526", "pins": {"1": "AUX_SEC_12V", "2": "OCP_VREF_2V5"}},
        "R525": {"lcsc": "C17414", "pins": {"1": "OCP_OUT_SEC", "2": "OCP_COMP_RC"}},
        "C509": {"lcsc": "C83170", "pins": {"1": "OCP_IN_NEG", "2": "OCP_COMP_RC"}},
        "R523": {"lcsc": "C17673", "pins": {"1": "OTP_SEC_CMP_OUT", "2": "OTP_SEC_OUT"}},
        "D503": {"lcsc": "C81598", "pins": {"1": "FAULT_TRIG_B", "2": "OTP_SEC_OUT"}},
        "U601": {"lcsc": "C567590", "pins": {"1": "LNK_BP", "2": "LNK_FB_PRI", "4": "V_PFC_400V", "5": "LNK_SW_NODE", "6": "LNK_SW_NODE", "7": "LNK_SW_NODE", "8": "LNK_SW_NODE"}},
        "L601": {"lcsc": "C2998766", "pins": {"1": "LNK_SW_NODE", "2": "VCC_PRI_15V"}},
        "D601": {"lcsc": "C7428234", "pins": {"1": "LNK_SW_NODE", "2": "PGND"}},
        "D602": {"lcsc": "C7428234", "pins": {"1": "LNK_FB_SUP", "2": "VCC_PRI_15V"}},
        "R602": {"lcsc": "C17506", "pins": {"1": "LNK_FB_SUP", "2": "LNK_FB_PRI"}},
        "R603": {"lcsc": "C17520", "pins": {"1": "LNK_FB_PRI", "2": "LNK_SW_NODE"}},
        "R604": {"lcsc": "C17604", "pins": {"1": "VCC_PRI_15V", "2": "PGND"}},
        "C605": {"lcsc": "C15850", "pins": {"1": "LNK_FB_SUP", "2": "LNK_SW_NODE"}},
        "C603": {"lcsc": "C49678", "pins": {"1": "LNK_BP", "2": "LNK_SW_NODE"}},
        "PS601": {"lcsc": "C911412", "pins": {"1": "AC_N_IN", "2": "AC_AUX_LIM", "4": "SGND", "5": "AUX_SEC_12V"}},
        "F601": {"lcsc": "C354900", "pins": {"1": "AC_L_FUSED", "2": "AC_AUX_FUSED"}},
        "R601": {"lcsc": "C479307", "pins": {"1": "AC_AUX_FUSED", "2": "AC_AUX_LIM"}},
        "TVS601": {"lcsc": "C357961", "pins": {"1": "AUX_SEC_12V", "2": "SGND"}},
        "R610": {"lcsc": "C17633", "pins": {"1": "VCC_PRI_15V", "2": "RELAY_RC_DLY"}},
        "C610": {"lcsc": "C15850", "pins": {"1": "RELAY_RC_DLY", "2": "PGND"}},
        "R611": {"lcsc": "C17414", "pins": {"1": "RELAY_RC_DLY", "2": "RELAY_Q601_B"}},
        "R612": {"lcsc": "C17957", "pins": {"1": "VCC_PRI_15V", "2": "RELAY_COIL_POS"}},
        "R613": {"lcsc": "C17957", "pins": {"1": "VCC_PRI_15V", "2": "RELAY_COIL_POS"}},
        "R614": {"lcsc": "C17713", "pins": {"1": "RELAY_Q601_B", "2": "PGND"}},
        "Q601": {"lcsc": "C8545", "pins": {"1": "RELAY_Q601_B", "2": "PGND", "3": "RELAY_COIL_DRV"}},
        "R701": {"lcsc": "C17414", "pins": {"1": "AUX_SEC_12V", "2": "FAN_NTC_NODE"}},
        "RT701": {"lcsc": "C479760", "pins": {"1": "FAN_NTC_NODE", "2": "SGND"}},
        "R703": {"lcsc": "C17560", "pins": {"1": "AUX_SEC_12V", "2": "FAN_SCH_TH"}},
        "R704": {"lcsc": "C17414", "pins": {"1": "FAN_SCH_TH", "2": "SGND"}},
        "R702": {"lcsc": "C17673", "pins": {"1": "AUX_SEC_12V", "2": "FAN_OPEN_TH"}},
        "R717": {"lcsc": "C17414", "pins": {"1": "FAN_OPEN_TH", "2": "SGND"}},
        "R705": {"lcsc": "C17414", "pins": {"1": "FAN_NTC_NODE", "2": "FAN_SCH_POS"}},
        "R706": {"lcsc": "C17629", "pins": {"1": "FAN_SCH_POS", "2": "FAN_SCH_OUT"}},
        "R711": {"lcsc": "C17414", "pins": {"1": "FAN_SCH_OUT", "2": "FAN_BUCK_EN"}},
        "R708": {"lcsc": "C17414", "pins": {"1": "FAN_OPEN_OUT", "2": "FAN_Q703_B"}},
        "Q703": {"lcsc": "C20526", "pins": {"1": "FAN_Q703_B", "2": "SGND", "3": "FAN_FAILSAFE_PULL"}},
        "D702": {"lcsc": "C8598", "pins": {"1": "FAN_FAILSAFE_PULL", "2": "FAN_BUCK_EN"}},
        "D703": {"lcsc": "C8598", "pins": {"1": "FAN_FAILSAFE_PULL", "2": "FAN_FB_PULL"}},
        "R716": {"lcsc": "C17520", "pins": {"1": "FAN_FB_PULL", "2": "FAN_BUCK_FB"}},
        "R715": {"lcsc": "C17621", "pins": {"1": "FAN_NTC_NODE", "2": "FAN_BUCK_FB"}},
        "R710": {"lcsc": "C17414", "pins": {"1": "FAN_BUCK_FB", "2": "SGND"}},
        "R709": {"lcsc": "C149504", "pins": {"1": "FAN_BUCK_FB", "2": "FAN_OUT_PWM_LIN"}},
        "C707": {"lcsc": "C107146", "pins": {"1": "FAN_BUCK_FB", "2": "FAN_OUT_PWM_LIN"}},
        "U701": {"lcsc": "C7950", "pins": {"1": "FAN_SCH_OUT", "2": "FAN_SCH_TH", "3": "FAN_SCH_POS", "4": "SGND", "5": "FAN_NTC_NODE", "6": "FAN_OPEN_TH", "7": "FAN_OPEN_OUT", "8": "AUX_SEC_12V"}},
        "U702": {"lcsc": "C74192", "pins": {"1": "AUX_SEC_12V", "2": "FAN_BUCK_SW", "3": "FAN_BUCK_FB", "4": "FAN_BUCK_EN", "5": "SGND", "6": "SGND", "7": "SGND", "8": "SGND"}},
        "L701": {"lcsc": "C36414", "pins": {"1": "FAN_BUCK_SW", "2": "FAN_OUT_PWM_LIN"}},
        "D701": {"lcsc": "C8678", "pins": {"1": "FAN_BUCK_SW", "2": "SGND"}},
        "LED702": {"lcsc": "C84256", "pins": {"1": "FAULT_LATCH_SEC", "2": "LED_FAULT_ANODE"}},
    },
    # 必选功率与安规件关键网络集合核查
    "component_net_sets": {
        "J101": {"must_connect_nets": ["PE", "AC_L_IN", "AC_N_IN"]},
        "F101": {"must_connect_nets": ["AC_L_IN", "AC_L_FUSED"]},
        "CY101": {"must_connect_nets": ["PE"]},
        "CY102": {"must_connect_nets": ["PE"]},
        "CY301": {"must_connect_nets": ["PGND", "SGND"]},
        "C201": {"must_connect_nets": ["V_PFC_400V", "PGND"]},
        "C202": {"must_connect_nets": ["V_PFC_400V", "PGND"]},
        "C401": {"must_connect_nets": ["VOUT_31V5", "SGND"]},
        "C402": {"must_connect_nets": ["VOUT_31V5", "SGND"]},
        "C403": {"must_connect_nets": ["VOUT_31V5", "SGND"]},
        "C404": {"must_connect_nets": ["VOUT_31V5", "SGND"]},
        "C405": {"must_connect_nets": ["VOUT_31V5", "SGND"]},
        "R410": {"must_connect_nets": ["VOUT_RET_NEG", "SGND"]},
        "R411": {"must_connect_nets": ["VOUT_RET_NEG", "SGND"]},
        "J401": {"must_connect_nets": ["VOUT_31V5", "VOUT_RET_NEG"]},
        "J701": {"must_connect_nets": ["FAN_OUT_PWM_LIN", "SGND"]},
    },
    # 电位器失效安全配置（Gate 1 锁定值：R501=27.4k, R502=2.55k, R503=18.2k, RV501=100k）
    "vout_trim_failsafe": {
        "enabled": True,
        "pot_designator": "RV501",
        "wiper_pin": "2",
        "end_pins": ["1", "3"],
        "vref_volts": 2.495,
        "vout_net": "VOUT_31V5",
        "sgnd_net": "SGND",
        "ref_net": "FB_REF_NODE",
        "max_open_vout_volts": 35.0,
        "divider_resistors": [
            {"des": "R501", "ohm": 27400.0},
            {"des": "R502", "ohm": 2550.0},
            {"des": "R503", "ohm": 18200.0},
        ],
        "pot_max_ohm": 100000.0,
    },
    # 独立硬件 OVP 配置（U503 独立基准 + U504 第二路光耦 -> U301 Pin 8 DIS）
    "independent_ovp": {
        "enabled": True,
        "ovp_optocoupler_des": "U504",
        "fb_optocoupler_des": "U502",
        "ovp_ref_des": "U503",
        "fb_ref_des": "U501",
        "llc_shutdown_net": "LLC_DIS_LAT",
        "llc_ic_des": "U301",
    },
    # 低边 NTC 风扇断线失效安全配置（R701 10k 上拉至 AUX_SEC_12V -> FAN_NTC_NODE -> RT701 接 SGND）
    "fan_ntc_failsafe": {
        "enabled": True,
        "ntc_designator": "RT701",
        "ntc_sense_net": "FAN_NTC_NODE",
        "pull_resistor_des": "R701",
        "ntc_pulled_to_rail_on_open": "AUX_SEC_12V",  # 低边 NTC 开路时被 R701 上拉至 >8.16V -> U701B+Q703+D702/D703 解耦强制满速 10.88V
        "expected_open_state": "FULL_SPEED_100PCT",
    },
}


def classify_net_domain(net: str) -> str:
    if not net:
        return "NC"
    u = net.upper()
    for pat in PE_NET_PATTERNS:
        if re.search(pat, u):
            return "PE"
    for pat in PRIMARY_NET_PATTERNS:
        if re.search(pat, u):
            return "PRIMARY"
    for pat in SECONDARY_NET_PATTERNS:
        if re.search(pat, u):
            return "SECONDARY"
    return "UNKNOWN"


def is_barrier_component(des: str, c_obj: dict[str, Any], explicit_barriers: set[str]) -> bool:
    if des in explicit_barriers:
        return True
    u = des.upper()
    if any(u.startswith(p) for p in DEFAULT_ISOLATION_BARRIER_PREFIXES):
        return True
    props = c_obj.get("props", {})
    text = " ".join(str(props.get(k, "")) for k in ("Name", "Manufacturer Part", "DeviceName", "LCSC Part Name", "Description")).upper()
    keywords = ("OPTO", "PC817", "EL817", "LTV-817", "TLP", "PQ3535", "TRANSFORMER", "Y1", "Y2", "SAFETY", "ISOLAT")
    return any(kw in text for kw in keywords)


def parse_ohms(val_str: str) -> float | None:
    """从阻值字符串（如 '10k', '4.7kΩ', '100R', '1.2M'）解析欧姆数。"""
    if not val_str:
        return None
    s = val_str.strip().replace("Ω", "").replace("ohm", "").replace("OHM", "").replace(" ", "")
    m = re.match(r"^([0-9]+(?:\.[0-9]+)?)([rRkKmM]?)$", s)
    if not m:
        m2 = re.match(r"^([0-9]+)([rRkKmM])([0-9]+)$", s)
        if not m2:
            return None
        num = float(f"{m2.group(1)}.{m2.group(3)}")
        unit = m2.group(2).upper()
    else:
        num = float(m.group(1))
        unit = m.group(2).upper()
    mult = {"": 1.0, "R": 1.0, "K": 1e3, "M": 1e6}.get(unit, 1.0)
    return num * mult


def solve_divider_vout(
    vout_net: str,
    sgnd_net: str,
    ref_net: str,
    vref: float,
    resistors: list[tuple[str, str, float]],
) -> float | None:
    """
    求解线性电阻分压网络在满足 V(ref_net) = vref（且 V(sgnd_net)=0）时所需的 V(vout_net)。
    利用线性叠加：令 V(vout)=1, V(sgnd)=0 求节点电压转移比 k = V(ref)/V(vout)，则 Vout = vref / k。
    """
    nodes = sorted({n for a, b, _ in resistors for n in (a, b) if n})
    if vout_net not in nodes or sgnd_net not in nodes or ref_net not in nodes:
        return None
    unknown = [n for n in nodes if n not in (vout_net, sgnd_net)]
    if ref_net not in unknown:
        return None
    idx = {n: i for i, n in enumerate(unknown)}
    m = len(unknown)
    # 高斯消元（不依赖外部库也可运行）
    A = [[0.0] * m for _ in range(m)]
    b_vec = [0.0] * m
    for u, v, r in resistors:
        if r <= 0 or math.isinf(r):
            continue
        g = 1.0 / r
        if u in idx:
            A[idx[u]][idx[u]] += g
            if v in idx:
                A[idx[u]][idx[v]] -= g
            elif v == vout_net:
                b_vec[idx[u]] += g * 1.0
        if v in idx:
            A[idx[v]][idx[v]] += g
            if u in idx:
                A[idx[v]][idx[u]] -= g
            elif u == vout_net:
                b_vec[idx[v]] += g * 1.0

    # 高斯消元解 A x = b_vec
    for col in range(m):
        piv = max(range(col, m), key=lambda r_i: abs(A[r_i][col]))
        if abs(A[piv][col]) < 1e-18:
            return None
        A[col], A[piv] = A[piv], A[col]
        b_vec[col], b_vec[piv] = b_vec[piv], b_vec[col]
        div = A[col][col]
        for j in range(col, m):
            A[col][j] /= div
        b_vec[col] /= div
        for r_i in range(m):
            if r_i != col and abs(A[r_i][col]) > 1e-18:
                fac = A[r_i][col]
                for j in range(col, m):
                    A[r_i][j] -= fac * A[col][j]
                b_vec[r_i] -= fac * b_vec[col]

    k = b_vec[idx[ref_net]]
    if k <= 1e-9:
        return float("inf")
    return vref / k


def run_netlist_audit(netlist: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    comps_raw = netlist.get("components", {})
    by_des: dict[str, dict[str, Any]] = {}
    dup_designators: list[str] = []

    for cid, c in comps_raw.items():
        des = str(c.get("props", {}).get("Designator", "")).strip()
        if not des:
            dup_designators.append(f"<EMPTY_DESIGNATOR:{cid}>")
            continue
        if des in by_des:
            dup_designators.append(des)
        by_des[des] = c

    failures: list[str] = []
    warnings: list[str] = []

    def check(cond: bool, msg: str) -> None:
        if not cond:
            failures.append(msg)

    # 1. 位号唯一性与元件数量 & 禁止残留废弃位号核查
    check(len(dup_designators) == 0, f"发现重复或空位号: {dup_designators}")
    forbid_present = [d for d in spec.get("forbidden_designators", []) if d in by_des]
    check(len(forbid_present) == 0, f"发现应已删除的废弃器件残留: {forbid_present}")
    exp_cnt = spec.get("expected_component_count")
    if exp_cnt is not None:
        check(len(by_des) == exp_cnt, f"器件总数不符：期望 {exp_cnt}，实测 {len(by_des)}")
    else:
        check(len(by_des) > 0, "网表器件数为 0")

    # 2. 遍历所有引脚，检查未命名 $ 网络、单端网络、非白名单悬空引脚
    unnamed_nets: list[dict[str, str]] = []
    net_pins: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
    unlisted_nc_pins: list[dict[str, str]] = []
    allowed_nc = spec.get("allowed_nc_pins", {})

    for des, c in sorted(by_des.items()):
        pmap = c.get("pinInfoMap", {})
        for pnum, pinfo in sorted(pmap.items(), key=lambda kv: str(kv[0])):
            net = str(pinfo.get("net", "") or "").strip()
            if not net:
                if str(pnum) not in {str(x) for x in allowed_nc.get(des, [])}:
                    unlisted_nc_pins.append({"des": des, "pin": str(pnum), "name": str(pinfo.get("name", ""))})
                continue
            if net.startswith("$"):
                unnamed_nets.append({"des": des, "pin": str(pnum), "net": net})
            net_pins[net].append((des, str(pnum)))

    check(len(unnamed_nets) == 0, f"存在 {len(unnamed_nets)} 处未命名 '$' 网络: {unnamed_nets[:10]}")

    allowed_single = set(spec.get("allowed_single_pin_nets", []))
    single_pin_nets = [
        {"net": n, "pin": f"{plist[0][0]}.{plist[0][1]}"}
        for n, plist in sorted(net_pins.items())
        if len(plist) < 2 and n not in allowed_single
    ]
    check(len(single_pin_nets) == 0, f"存在 {len(single_pin_nets)} 条单端悬空网络（pin_count<2）: {single_pin_nets[:12]}")

    if unlisted_nc_pins:
        if spec.get("spec_locked", False):
            check(False, f"存在 {len(unlisted_nc_pins)} 处未列入白名单的悬空引脚: {unlisted_nc_pins[:12]}")
        else:
            warnings.append(f"存在 {len(unlisted_nc_pins)} 处悬空引脚（待 Gate 1 白名单核对）: {unlisted_nc_pins[:8]}")

    # 3. 必选关键网络检查
    missing_req_nets = [n for n in spec.get("required_nets", []) if n not in net_pins]
    check(len(missing_req_nets) == 0, f"缺少必选关键网络: {missing_req_nets}")

    # 4. 初/次级/PE 跨界隔离拓扑核查（严格分离“初次级跨界”与“初级-PE跨界”白名单）
    explicit_barriers = set(spec.get("isolation_barrier_designators", []))
    pri_sec_barriers = set(spec.get("pri_sec_barrier_designators", []))
    pri_pe_barriers = set(spec.get("pri_pe_barrier_designators", []))
    illegal_crossings: list[dict[str, Any]] = []
    barrier_components_found: list[dict[str, Any]] = []
    for des, c in sorted(by_des.items()):
        domains = set()
        dom_nets = collections.defaultdict(list)
        for pnum, pinfo in c.get("pinInfoMap", {}).items():
            net = str(pinfo.get("net", "") or "").strip()
            if not net:
                continue
            dom = classify_net_domain(net)
            if dom in ("PRIMARY", "SECONDARY", "PE"):
                domains.add(dom)
                dom_nets[dom].append(f"{pnum}:{net}")
        crosses_pri_sec = ("PRIMARY" in domains and "SECONDARY" in domains)
        crosses_pri_pe = ("PRIMARY" in domains and "PE" in domains)
        crosses_sec_pe = ("SECONDARY" in domains and "PE" in domains)
        if crosses_pri_sec or crosses_pri_pe or crosses_sec_pe:
            rec = {"des": des, "domains": sorted(domains), "pins": dict(dom_nets)}
            allowed = False
            if crosses_pri_sec and not crosses_pri_pe and not crosses_sec_pe:
                allowed = (des in pri_sec_barriers) if pri_sec_barriers else is_barrier_component(des, c, explicit_barriers)
            elif crosses_pri_pe and not crosses_pri_sec and not crosses_sec_pe:
                allowed = (des in pri_pe_barriers) if pri_pe_barriers else is_barrier_component(des, c, explicit_barriers)
            if allowed:
                barrier_components_found.append(rec)
            else:
                illegal_crossings.append(rec)

    check(
        len(illegal_crossings) == 0,
        f"严重安规违规：发现 {len(illegal_crossings)} 颗非安规隔离器件跨接初级与次级/PE: {illegal_crossings}",
    )

    # 5. 核心器件引脚与极性断言
    pin_assertion_errors: list[str] = []
    for des, rule in spec.get("pin_assertions", {}).items():
        if des not in by_des:
            pin_assertion_errors.append(f"缺少器件 {des}")
            continue
        c = by_des[des]
        exp_lcsc = rule.get("lcsc")
        if exp_lcsc:
            got_lcsc = str(c.get("props", {}).get("Supplier Part", "")).strip()
            if got_lcsc != exp_lcsc:
                pin_assertion_errors.append(f"{des} LCSC 编号不符：期望 {exp_lcsc}，实测 {got_lcsc}")
        pmap = c.get("pinInfoMap", {})
        for pnum, exp_net in rule.get("pins", {}).items():
            got_net = str(pmap.get(str(pnum), {}).get("net", "") or "").strip()
            if got_net != exp_net:
                pin_assertion_errors.append(f"{des}.{pnum} 网络不符：期望 '{exp_net}'，实测 '{got_net}'")

    for des, rule in spec.get("component_net_sets", {}).items():
        if des not in by_des:
            pin_assertion_errors.append(f"缺少器件 {des}")
            continue
        pmap = by_des[des].get("pinInfoMap", {})
        got_nets = {str(v.get("net", "") or "").strip() for v in pmap.values() if v.get("net")}
        for rn in rule.get("must_connect_nets", []):
            if rn not in got_nets:
                pin_assertion_errors.append(f"{des} 未连接必选网络 '{rn}'（当前连接: {sorted(got_nets)}）")

    check(len(pin_assertion_errors) == 0, f"核心引脚/极性断言失败 ({len(pin_assertion_errors)} 项): {pin_assertion_errors[:12]}")

    # 6. 电位器微调（30.0–33.0V）失效安全拓扑核查
    trim_cfg = spec.get("vout_trim_failsafe", {})
    trim_audit: dict[str, Any] = {"enabled": bool(trim_cfg.get("enabled", False)), "pass": True}
    if trim_cfg.get("enabled", False):
        pot_des = trim_cfg["pot_designator"]
        if pot_des not in by_des:
            trim_audit["pass"] = False
            check(False, f"电位器失效安全检查失败：网表中未找到电位器 {pot_des}")
        else:
            pmap = by_des[pot_des].get("pinInfoMap", {})
            w_net = str(pmap.get(str(trim_cfg.get("wiper_pin", "2")), {}).get("net", "")).strip()
            e1_pin, e2_pin = [str(x) for x in trim_cfg.get("end_pins", ["1", "3"])]
            e1_net = str(pmap.get(e1_pin, {}).get("net", "")).strip()
            e2_net = str(pmap.get(e2_pin, {}).get("net", "")).strip()
            wiper_tied = (w_net != "" and (w_net == e1_net or w_net == e2_net))
            trim_audit.update({
                "pot_des": pot_des,
                "wiper_net": w_net,
                "end_nets": [e1_net, e2_net],
                "wiper_tied_rheostat": wiper_tied,
            })

            # 收集固定分压电阻网络，分别模拟电位器最小(0Ω)、最大(R_pot)、开路(∞Ω) 三种工况
            fixed_res: list[tuple[str, str, float]] = []
            for ritem in trim_cfg.get("divider_resistors", []):
                rdes = ritem["des"]
                rohm = float(ritem["ohm"])
                if rdes in by_des:
                    rpm = by_des[rdes].get("pinInfoMap", {})
                    pkeys = sorted(rpm.keys())
                    if len(pkeys) >= 2:
                        n1 = str(rpm[pkeys[0]].get("net", "")).strip()
                        n2 = str(rpm[pkeys[1]].get("net", "")).strip()
                        fixed_res.append((n1, n2, rohm))

            vout_net = trim_cfg["vout_net"]
            sgnd_net = trim_cfg["sgnd_net"]
            ref_net = trim_cfg["ref_net"]
            vref = float(trim_cfg.get("vref_volts", 2.5))
            pot_max = float(trim_cfg.get("pot_max_ohm") or 10000.0)
            max_open_lim = float(trim_cfg.get("max_open_vout_volts", 35.0))

            # 电位器开路：仅固定电阻在网中（动臂脱开）
            v_open = solve_divider_vout(vout_net, sgnd_net, ref_net, vref, fixed_res)
            # 电位器最小/最大阻值（以变阻器接法 e1 <-> e2 计算）
            v_pot_min = solve_divider_vout(vout_net, sgnd_net, ref_net, vref, fixed_res + [(e1_net, e2_net, 1e-3)])
            v_pot_max = solve_divider_vout(vout_net, sgnd_net, ref_net, vref, fixed_res + [(e1_net, e2_net, pot_max)])

            v_open_ok = (v_open is not None) and (not math.isinf(v_open)) and (v_open <= max_open_lim)
            trim_audit.update({
                "vout_pot_min_V": round(v_pot_min, 3) if v_pot_min and not math.isinf(v_pot_min) else str(v_pot_min),
                "vout_pot_max_V": round(v_pot_max, 3) if v_pot_max and not math.isinf(v_pot_max) else str(v_pot_max),
                "vout_pot_open_V": round(v_open, 3) if v_open and not math.isinf(v_open) else str(v_open),
                "max_open_limit_V": max_open_lim,
                "open_failsafe_ok": v_open_ok,
                "pass": v_open_ok and wiper_tied,
            })
            check(wiper_tied, f"电位器 {pot_des} 未采用动臂短接一端变阻器接法（wiper={w_net}, ends={e1_net}/{e2_net}），存在接触不良风险")
            check(v_open_ok, f"电位器 {pot_des} 开路失效安全失败：开路输出电压 V_open={v_open} V > 红线 {max_open_lim} V")

    # 7. 独立硬件 OVP 核查（独立基准 + 第二路光耦，禁止与主反馈共用）
    ovp_cfg = spec.get("independent_ovp", {})
    ovp_audit: dict[str, Any] = {"enabled": bool(ovp_cfg.get("enabled", False)), "pass": True}
    if ovp_cfg.get("enabled", False):
        ovp_op = ovp_cfg["ovp_optocoupler_des"]
        fb_op = ovp_cfg["fb_optocoupler_des"]
        ovp_ref = ovp_cfg["ovp_ref_des"]
        fb_ref = ovp_cfg["fb_ref_des"]
        sd_net = ovp_cfg["llc_shutdown_net"]
        llc_ic = ovp_cfg["llc_ic_des"]

        op_distinct = (ovp_op != fb_op) and (ovp_op in by_des) and (fb_op in by_des)
        ref_distinct = (ovp_ref != fb_ref) and (ovp_ref in by_des) and (fb_ref in by_des)
        op_nets = {str(p.get("net", "")).strip() for p in by_des.get(ovp_op, {}).get("pinInfoMap", {}).values()}
        llc_nets = {str(p.get("net", "")).strip() for p in by_des.get(llc_ic, {}).get("pinInfoMap", {}).values()}
        sd_linked = (sd_net in op_nets) and (sd_net in llc_nets)

        ovp_audit.update({
            "ovp_op_distinct_from_fb": op_distinct,
            "ovp_ref_distinct_from_fb": ref_distinct,
            "shutdown_net_linked_to_llc": sd_linked,
            "pass": op_distinct and ref_distinct and sd_linked,
        })
        check(op_distinct, f"独立 OVP 光耦 ({ovp_op}) 与主稳压光耦 ({fb_op}) 未独立存在")
        check(ref_distinct, f"独立 OVP 基准 ({ovp_ref}) 与主稳压基准 ({fb_ref}) 未独立存在")
        check(sd_linked, f"独立 OVP 光耦 ({ovp_op}) 未通过关断网 '{sd_net}' 连接到 LLC 控制器 ({llc_ic})")

    # 8. NTC 风扇调速断线失效安全核查
    ntc_cfg = spec.get("fan_ntc_failsafe", {})
    ntc_audit: dict[str, Any] = {"enabled": bool(ntc_cfg.get("enabled", False)), "pass": True}
    if ntc_cfg.get("enabled", False):
        ntc_des = ntc_cfg["ntc_designator"]
        sense_net = ntc_cfg["ntc_sense_net"]
        pull_des = ntc_cfg["pull_resistor_des"]
        exp_rail = ntc_cfg["ntc_pulled_to_rail_on_open"]

        ntc_ok = ntc_des in by_des and pull_des in by_des
        pull_to_rail_ok = False
        if ntc_ok:
            ntc_nets = {str(p.get("net", "")).strip() for p in by_des[ntc_des].get("pinInfoMap", {}).values()}
            pull_nets = {str(p.get("net", "")).strip() for p in by_des[pull_des].get("pinInfoMap", {}).values()}
            pull_to_rail_ok = (sense_net in ntc_nets) and (sense_net in pull_nets) and (exp_rail in pull_nets)
        ntc_audit.update({
            "ntc_des": ntc_des,
            "pull_resistor_des": pull_des,
            "sense_net": sense_net,
            "open_pull_rail": exp_rail,
            "pass": ntc_ok and pull_to_rail_ok,
        })
        check(ntc_ok and pull_to_rail_ok, f"风扇 NTC ({ntc_des}) 断线失效安全拓扑校验失败：未确认 {pull_des} 在开路时将 '{sense_net}' 拉向 '{exp_rail}'")

    # 9. Gate 2 深度电路拓扑硬断言（反激负反馈极性 / L6599 STBY 不拉死 / OVP DIS 下拉不过小 / OCP 反相采样）
    deep_cfg = spec.get("deep_circuit_assertions", {})
    deep_audit: dict[str, Any] = {"enabled": bool(deep_cfg.get("enabled", False)), "checks": {}, "pass": True}
    if deep_cfg.get("enabled", False):
        # 9a. v2.1 LNK305DN 高边 Buck 闭环核查 + 次级 OTP 限流电阻核查
        lc = deep_cfg.get("lnk305_buck")
        if lc and lc["ic_des"] in by_des:
            pm = by_des[lc["ic_des"]].get("pinInfoMap", {})
            ind_pm = by_des.get(lc["ind_des"], {}).get("pinInfoMap", {})
            fw_pm = by_des.get(lc["fw_des"], {}).get("pinInfoMap", {})
            fbd_pm = by_des.get(lc["fb_diode_des"], {}).get("pinInfoMap", {})
            ok = (
                pm.get("2", {}).get("net") == lc["fb_net"]
                and pm.get("5", {}).get("net") == lc["sw_net"]
                and ind_pm.get("1", {}).get("net") == lc["sw_net"]
                and ind_pm.get("2", {}).get("net") == lc["out_net"]
                and fw_pm.get("1", {}).get("net") == lc["sw_net"]
                and fw_pm.get("2", {}).get("net") == "PGND"
                and fbd_pm.get("1", {}).get("net") == lc["sup_net"]
                and fbd_pm.get("2", {}).get("net") == lc["out_net"]
            )
            deep_audit["checks"]["lnk305_buck"] = {"pass": ok}
            if not ok:
                deep_audit["pass"] = False
                check(False, "【致命】LNK305DN 高边 Buck 拓扑引脚连接异常")

        oc2 = deep_cfg.get("sec_otp_limiter")
        if oc2 and oc2["opamp_des"] in by_des:
            op_net = by_des[oc2["opamp_des"]].get("pinInfoMap", {}).get(oc2["out_pin"], {}).get("net")
            r_pm = by_des.get(oc2["res_des"], {}).get("pinInfoMap", {})
            d_pm = by_des.get(oc2["diode_des"], {}).get("pinInfoMap", {})
            ok = (
                op_net == oc2["cmp_net"]
                and r_pm.get("1", {}).get("net") == oc2["cmp_net"]
                and r_pm.get("2", {}).get("net") == oc2["lim_net"]
                and d_pm.get("2", {}).get("net") == oc2["lim_net"]
            )
            deep_audit["checks"]["sec_otp_limiter"] = {"pass": ok}
            if not ok:
                deep_audit["pass"] = False
                check(False, "【致命】次级 OTP 运放输出限流电阻串联拓扑核查失败")

        # 9b. L6599AD STBY 脚禁止仅下拉到 PGND（<1.24V 永久待机无法开机）
        sc = deep_cfg.get("l6599_stby_pullup")
        if sc and sc["ic_des"] in by_des:
            stby_net = str(by_des[sc["ic_des"]].get("pinInfoMap", {}).get(str(sc["stby_pin"]), {}).get("net", "")).strip()
            # 检查连接到 stby_net 的电阻是否全部另一端都是 PGND
            other_ends = []
            for d, c in by_des.items():
                if not d.upper().startswith("R"):
                    continue
                nets_d = [str(p.get("net", "")).strip() for p in c.get("pinInfoMap", {}).values()]
                if stby_net in nets_d:
                    other_ends.extend([n for n in nets_d if n and n != stby_net])
            has_non_gnd_bias = any(n != sc["forbidden_only_gnd"] for n in other_ends)
            deep_audit["checks"]["l6599_stby_pullup"] = {"stby_net": stby_net, "resistor_other_ends": other_ends, "pass": has_non_gnd_bias}
            if not has_non_gnd_bias:
                deep_audit["pass"] = False
                check(False, f"【致命】{sc['ic_des']} Pin {sc['stby_pin']}(STBY={stby_net}) 仅接下拉至 {sc['forbidden_only_gnd']}，无上拉偏置(<1.24V 永久待机无法启振)")

        # 9c. OVP DIS_LAT 对地并联下拉阻值检查（不可 < 500Ω，否则 EL1018 最小 CTR=50% 推不到 1.85V）
        oc = deep_cfg.get("ovp_dis_pulldown_min_ohm")
        if oc:
            dis_net, gnd_net, min_ohm = oc["dis_net"], oc["gnd_net"], float(oc["min_ohm"])
            g_sum = 0.0
            found_rs = []
            for d, c in by_des.items():
                if not d.upper().startswith("R") or d.upper().startswith(("RT", "RV")):
                    continue
                nets_d = {str(p.get("net", "")).strip() for p in c.get("pinInfoMap", {}).values()}
                if dis_net in nets_d and gnd_net in nets_d:
                    props = c.get("props", {})
                    val_str = str(props.get("Value") or props.get("Resistance") or props.get("Name") or "")
                    ohm = parse_ohms(val_str)
                    if ohm is None:
                        # 从 LCSC Part Name 中提取阻值，如 "120Ω" / "2.2kΩ"
                        m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([kKmM]?)\s*Ω", str(props.get("LCSC Part Name", "")))
                        if m:
                            ohm = float(m.group(1)) * {"": 1.0, "K": 1e3, "M": 1e6}[m.group(2).upper()]
                    if ohm and ohm > 0:
                        g_sum += 1.0 / ohm
                        found_rs.append({"des": d, "ohm": ohm})
            r_eq = (1.0 / g_sum) if g_sum > 0 else float("inf")
            ok = r_eq >= min_ohm
            deep_audit["checks"]["ovp_dis_pulldown_min_ohm"] = {"dis_net": dis_net, "pulldown_resistors": found_rs, "r_eq_ohm": round(r_eq, 1) if not math.isinf(r_eq) else None, "min_ohm": min_ohm, "pass": ok}
            if not ok:
                deep_audit["pass"] = False
                check(False, f"【致命】{dis_net} 对 {gnd_net} 直接下拉等效电阻仅 {r_eq:.1f} Ω (< {min_ohm} Ω)，EL1018 光耦在最小 CTR=50% 下无法将 Pin 8(DIS) 推至 1.85V 锁死！")

        # 9d. OCP 运放反相采样极性检查（VOUT_RET_NEG 为正压降，须送 1IN- 反相端，过流时 1OUT 拉低 FB_COMP）
        icfg = deep_cfg.get("ocp_inverting_sense")
        if icfg and icfg["opamp_des"] in by_des:
            in_neg_net = str(by_des[icfg["opamp_des"]].get("pinInfoMap", {}).get(str(icfg["in_neg_pin"]), {}).get("net", "")).strip()
            shunt_net = icfg["shunt_net"]
            linked_to_in_neg = (in_neg_net == shunt_net)
            if not linked_to_in_neg:
                for d, c in by_des.items():
                    if not d.upper().startswith("R"):
                        continue
                    nets_d = {str(p.get("net", "")).strip() for p in c.get("pinInfoMap", {}).values()}
                    if in_neg_net in nets_d and shunt_net in nets_d:
                        linked_to_in_neg = True
                        break
            deep_audit["checks"]["ocp_inverting_sense"] = {"in_neg_net": in_neg_net, "shunt_net": shunt_net, "pass": linked_to_in_neg}
            if not linked_to_in_neg:
                deep_audit["pass"] = False
                check(False, f"【致命】{icfg['opamp_des']} OCP 检流极性接反：{shunt_net}（正压降）未接入反相端 Pin {icfg['in_neg_pin']}({in_neg_net})，过流时无法拉低反馈")

        # 9e. 磁件料号核查（T301 严禁填立创料号；L201/L301 标为淘宝现货）
        mag_clean = {}
        for mdes in ("T301",):
            if mdes in by_des:
                sp = str(by_des[mdes].get("props", {}).get("Supplier Part", "")).strip()
                mag_clean[mdes] = sp
                if sp:
                    deep_audit["pass"] = False
                    check(False, f"【BOM 污染】定制磁件 {mdes} 的 Supplier Part 必须为空，当前误填为 '{sp}'")
        deep_audit["checks"]["custom_magnetics_clean_lcsc"] = {"supplier_parts": mag_clean, "pass": all(v == "" for v in mag_clean.values())}

    overall_pass = len(failures) == 0
    return {
        "overall_pass": overall_pass,
        "spec_locked": bool(spec.get("spec_locked", False)),
        "summary": {
            "total_components": len(by_des),
            "total_named_nets": len(net_pins),
            "duplicate_designators": len(dup_designators),
            "unnamed_dollar_nets": len(unnamed_nets),
            "single_pin_nets": len(single_pin_nets),
            "unlisted_nc_pins": len(unlisted_nc_pins),
            "isolation_barrier_components": len(barrier_components_found),
            "illegal_isolation_crossings": len(illegal_crossings),
            "pin_assertion_errors": len(pin_assertion_errors),
            "failures_count": len(failures),
            "warnings_count": len(warnings),
        },
        "barrier_components": barrier_components_found,
        "illegal_isolation_crossings": illegal_crossings,
        "unnamed_nets": unnamed_nets,
        "single_pin_nets": single_pin_nets,
        "unlisted_nc_pins": unlisted_nc_pins,
        "vout_trim_failsafe": trim_audit,
        "independent_ovp": ovp_audit,
        "fan_ntc_failsafe": ntc_audit,
        "deep_circuit_assertions": deep_audit,
        "failures": failures,
        "warnings": warnings,
    }


def run_self_test() -> int:
    """内置合成网表自测，验证正常用例 PASS 与各类故障用例精准捕获 FAIL。"""
    good_nl = {
        "components": {
            "c1": {"props": {"Designator": "T1", "Name": "PQ3535"}, "pinInfoMap": {"1": {"net": "PFC_BUS"}, "2": {"net": "LLC_PRI_SW"}, "3": {"net": "VOUT_31V5"}, "4": {"net": "SGND"}}},
            "c2": {"props": {"Designator": "U1", "Name": "L6599AD"}, "pinInfoMap": {"1": {"net": "PFC_BUS"}, "2": {"net": "LLC_PRI_SW"}, "3": {"net": "OVP_PRI_SD"}, "4": {"net": "PGND"}}},
            "c3": {"props": {"Designator": "OP1", "Name": "PC817"}, "pinInfoMap": {"1": {"net": "VOUT_31V5"}, "2": {"net": "FB_K"}, "3": {"net": "PGND"}, "4": {"net": "PRI_FB"}}},
            "c4": {"props": {"Designator": "OP2", "Name": "PC817"}, "pinInfoMap": {"1": {"net": "VOUT_31V5"}, "2": {"net": "OVP_K"}, "3": {"net": "PGND"}, "4": {"net": "OVP_PRI_SD"}}},
            "c5": {"props": {"Designator": "U2", "Name": "TL431"}, "pinInfoMap": {"1": {"net": "FB_REF"}, "2": {"net": "SGND"}, "3": {"net": "FB_K"}}},
            "c6": {"props": {"Designator": "U3", "Name": "TL431"}, "pinInfoMap": {"1": {"net": "OVP_REF"}, "2": {"net": "SGND"}, "3": {"net": "OVP_K"}}},
            # 失效安全分压：上拉固定 R_top=100k，下拉由 R_bot_fixed=8.2k 与 (R_pot_series=10k + RV1 0..10k) 并联？
            # 或更经典安全接法：R_top=110k 并联 (R_trim_hi + RV1)？若电位器在**上分压并联支路**：
            # R_bot=9.1k 固定；R_top_fixed=100k 固定，且 (R_s=100k + RV1 0..100k) 与 R_bot 并联？
            # 不！若把 (R_s + RV1) 与 R_top 并联：开路时 R_top_eq 变大 -> Vout 变高（危险！）。
            # 正确失效安全接法：将电位器接在**下分压并联支路**（或上分压串联支路）！
            # 例如：R_top = 110k；下分压 = R_bot_fixed(10k) // (R_s(100k) + RV1(0..100k))：
            # 当 RV1 开路时，R_bot_eq = 10k，Vout = 2.5*(1 + 110/10) = 30.0V（下拉至安全下限！）；
            # 当 RV1 = 0Ω 时，R_bot_eq = 10k//100k = 9.091k，Vout = 2.5*(1 + 110/9.091) = 32.75V！
            # 当 RV1 = 100kΩ 时，R_bot_eq = 10k//200k = 9.524k，Vout = 2.5*(1 + 110/9.524) = 31.375V！
            "c7": {"props": {"Designator": "R1", "Name": "110k"}, "pinInfoMap": {"1": {"net": "VOUT_31V5"}, "2": {"net": "FB_REF"}}},
            "c8": {"props": {"Designator": "R2", "Name": "10k"}, "pinInfoMap": {"1": {"net": "FB_REF"}, "2": {"net": "SGND"}}},
            "c9": {"props": {"Designator": "R3", "Name": "100k"}, "pinInfoMap": {"1": {"net": "FB_REF"}, "2": {"net": "TRIM_MID"}}},
            "c10": {"props": {"Designator": "RV1", "Name": "100k_POT"}, "pinInfoMap": {"1": {"net": "TRIM_MID"}, "2": {"net": "SGND"}, "3": {"net": "SGND"}}},
            "c11": {"props": {"Designator": "R4", "Name": "10k"}, "pinInfoMap": {"1": {"net": "PRI_FB"}, "2": {"net": "PGND"}}},
            "c12": {"props": {"Designator": "R5", "Name": "10k"}, "pinInfoMap": {"1": {"net": "VOUT_31V5"}, "2": {"net": "OVP_REF"}}},
            # 风扇 NTC 断线失效安全：NTC 接下拉至 SGND，R_pull 上拉至 AUX_12V；断线时 FAN_NTC_SENSE 被拉高至 AUX_12V -> 满速
            "c13": {"props": {"Designator": "RT1", "Name": "NTC_10K"}, "pinInfoMap": {"1": {"net": "FAN_NTC_SENSE"}, "2": {"net": "SGND"}}},
            "c14": {"props": {"Designator": "R6", "Name": "10k"}, "pinInfoMap": {"1": {"net": "AUX_12V"}, "2": {"net": "FAN_NTC_SENSE"}}},
            "c15": {"props": {"Designator": "J_FAN", "Name": "FAN"}, "pinInfoMap": {"1": {"net": "AUX_12V"}, "2": {"net": "SGND"}}},
        }
    }
    spec = {
        "spec_locked": True,
        "expected_component_count": 15,
        "required_nets": [],
        "allowed_single_pin_nets": [],
        "allowed_nc_pins": {},
        "isolation_barrier_designators": ["T1", "OP1", "OP2"],
        "pin_assertions": {},
        "component_net_sets": {},
        "vout_trim_failsafe": {
            "enabled": True,
            "pot_designator": "RV1",
            "wiper_pin": "2",
            "end_pins": ["1", "3"],
            "vref_volts": 2.5,
            "vout_net": "VOUT_31V5",
            "sgnd_net": "SGND",
            "ref_net": "FB_REF",
            "max_open_vout_volts": 35.0,
            "divider_resistors": [
                {"des": "R1", "ohm": 110000.0},
                {"des": "R2", "ohm": 10000.0},
                {"des": "R3", "ohm": 100000.0},
            ],
            "pot_max_ohm": 100000.0,
        },
        "independent_ovp": {
            "enabled": True,
            "ovp_optocoupler_des": "OP2",
            "fb_optocoupler_des": "OP1",
            "ovp_ref_des": "U3",
            "fb_ref_des": "U2",
            "llc_shutdown_net": "OVP_PRI_SD",
            "llc_ic_des": "U1",
        },
        "fan_ntc_failsafe": {
            "enabled": True,
            "ntc_designator": "RT1",
            "ntc_sense_net": "FAN_NTC_SENSE",
            "pull_resistor_des": "R6",
            "ntc_pulled_to_rail_on_open": "AUX_12V",
        },
    }

    r_good = run_netlist_audit(good_nl, spec)
    assert r_good["overall_pass"], f"Self-test good case failed: {r_good['failures']}"
    assert abs(r_good["vout_trim_failsafe"]["vout_pot_open_V"] - 30.0) < 0.01

    # 故障用例：把电位器放错位置（串联在下拉支路，开路时 Vout -> inf）+ 未命名网 + 非安规跨界
    bad_nl = json.loads(json.dumps(good_nl))
    del bad_nl["components"]["c8"]  # 删掉固定下拉 R2，使电位器开路直接失去下拉！
    bad_nl["components"]["c16"] = {
        "props": {"Designator": "R_BAD", "Name": "0R"},
        "pinInfoMap": {"1": {"net": "PFC_BUS"}, "2": {"net": "VOUT_31V5"}},
    }
    bad_nl["components"]["c17"] = {
        "props": {"Designator": "R_UNNAMED", "Name": "1k"},
        "pinInfoMap": {"1": {"net": "$1N999"}, "2": {"net": "SGND"}},
    }
    spec_bad = json.loads(json.dumps(spec))
    spec_bad["expected_component_count"] = None
    r_bad = run_netlist_audit(bad_nl, spec_bad)
    assert not r_bad["overall_pass"], "Self-test bad case unexpectedly passed!"
    assert r_bad["summary"]["unnamed_dollar_nets"] == 1
    assert r_bad["summary"]["single_pin_nets"] == 1
    assert r_bad["summary"]["illegal_isolation_crossings"] == 1
    assert not r_bad["vout_trim_failsafe"]["open_failsafe_ok"]

    print("[SELF-TEST PASS] audit_psu_v2_1_netlist.py 自测全部通过（正向+负向故障注入校验 100% 命中）")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="PSU v2 独立网表审计脚本")
    ap.add_argument("--netlist", type=Path, default=DEFAULT_NETLIST_PATH, help="输入网表 JSON 路径")
    ap.add_argument("--spec", type=Path, default=None, help="可选：外部规则锁定 JSON 路径")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT_PATH, help="输出 JSON 审计报告路径")
    ap.add_argument("--self-test", action="store_true", help="运行内置正/反向自测")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()

    if not args.netlist.exists():
        print(f"[ERROR] 未找到网表文件: {args.netlist}")
        return 2

    netlist = json.loads(args.netlist.read_text(encoding="utf-8"))
    spec = json.loads(json.dumps(LOCKED_SPEC_TEMPLATE))
    if args.spec and args.spec.exists():
        spec.update(json.loads(args.spec.read_text(encoding="utf-8")))

    report = run_netlist_audit(netlist, spec)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    s = report["summary"]
    print("=== PSU v2 独立网表审计报告 (Gate 2) ===")
    print(f"总判定: {'PASS' if report['overall_pass'] else 'FAIL'} (规则锁定={report['spec_locked']})")
    print(f"器件总数={s['total_components']} | 命名网络={s['total_named_nets']} | 重复位号={s['duplicate_designators']}")
    print(f"未命名 $ 网={s['unnamed_dollar_nets']} | 单端悬空网={s['single_pin_nets']} | 非白名单悬空脚={s['unlisted_nc_pins']}")
    print(f"安规跨界器件={s['isolation_barrier_components']} | 非法跨界={s['illegal_isolation_crossings']} | 引脚断言错误={s['pin_assertion_errors']}")
    if report["vout_trim_failsafe"]["enabled"]:
        print(f"电位器失效安全: {report['vout_trim_failsafe']}")
    if report["independent_ovp"]["enabled"]:
        print(f"独立硬件 OVP: {report['independent_ovp']}")
    if report["fan_ntc_failsafe"]["enabled"]:
        print(f"风扇 NTC 断线失效安全: {report['fan_ntc_failsafe']}")
    if report["failures"]:
        print(f"\n发现 {len(report['failures'])} 项 FAIL：")
        for idx, f in enumerate(report["failures"], 1):
            print(f"  {idx}. {f}")
    if report["warnings"]:
        print(f"\n发现 {len(report['warnings'])} 项 WARNING：")
        for idx, w in enumerate(report["warnings"], 1):
            print(f"  {idx}. {w}")
    print(f"审计报告已写入: {args.out}")
    return 0 if report["overall_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
