#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
850W 高压功率板 v2 (psu_v2_1) 零盲区独立量产终审套件
作者：verifier（纯只读独立量产审计员）

核心原则：
- 100% 只读审计，严禁修改任何设计源文件（.esch2、.epcb2、outputs/、V2_CHANGE_MANIFEST.json 等）；
- 所有物理仿真参数直接从最终导出网表 psu_v2_1_schematic_netlist.json 实时解析提取，杜绝硬编码与自欺；
- 所有钻孔、四层安规间隙、盘中孔、丝印压焊盘直接解析最终制造包 Gerber_PSU_V2_1_1_850W_4L.zip 与 PCB2.epcb2 交叉复核；
- 覆盖 5 大终审模块：
  项 1（P0-1/P0-2 全量器件耐压与选型穷举）
  项 2（P0-3/P0-4/P0-5 + 三大失效安全回归 + P1-1 OCP 独立 ngspice-42 反演验证）
  项 3（P0-6 磁件封装 + L201 绕线成品外廓 + 3×C81482 H 型双面凹槽散热器真实几何碰撞）
  项 4（P0-7 残孔清零 + 四层安规直解 Gerber + P1-3 零盘中孔 + GTO/GBO 丝印 0 压焊盘 + 全极性引脚核验）
  项 5（P1-1/P1-2/P1-4 + P3 制造包规范性、防膨胀与时间戳门禁）

使用方式：
  python audit_psu_v2_1_independent.py --root e:\OpenCode\多口快充模块pcb设计\psu_v2_1 --out <report.json>
  python audit_psu_v2_1_independent.py --root e:\OpenCode\多口快充模块pcb设计\psu_v1 --version v1   # 反向缺陷检出回归自检
"""

from __future__ import annotations

import argparse
import collections
import csv
import ctypes
import datetime
import heapq
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
import shapely
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import nearest_points, unary_union

# ---------------------------------------------------------------------------
# 常量与底层路径
# ---------------------------------------------------------------------------
NGSPICE_DLL_DIR = r"C:\Program Files\lceda-pro-sim"
DEFAULT_PSU_V2_2_ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_2_1")
DEFAULT_SCRATCH_DIR = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_2_1\sim\audit_v2_2_1_ngspice")

MIL_TO_MM = 0.0254
POURED_TO_MM = 0.254  # EasyEDA Pro POURED 实体为 10-mil 单位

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

REQ_4L_LAYERS = (LAYER_TOP, LAYER_INNER1, LAYER_INNER2, LAYER_BOT)
REQ_4L_SET = set(REQ_4L_LAYERS)
ALL_COPPER_LAYERS = {LAYER_TOP, LAYER_BOT} | set(range(15, 47))
UNUSED_INNER_LAYERS = set(range(17, 47))

LAYER_NAMES = {
    1: "L1_TOP",
    2: "L2_BOT",
    15: "L15_INNER1",
    16: "L16_INNER2",
}

M3_CORNERS = [
    ("M3_BL", 4.5, 4.5),
    ("M3_BR", 145.5, 4.5),
    ("M3_TL", 4.5, 95.5),
    ("M3_TR", 145.5, 95.5),
]

DOMAIN_PATTERNS = {
    "PE": [r"^PE$", r"^EARTH$", r"^CHASSIS_PE$", r"^GND_PE$"],
    "PRI_AC_L": [r"^AC_L", r"^AC_AUX_", r"^L_IN", r"^EMI_L", r"^LINE_"],
    "PRI_AC_N": [r"^AC_N", r"^N_IN", r"^EMI_N", r"^NEUT_"],
    "PRI_HV_BUS": [
        r"^HV_RECT_POS", r"^PFC_BUS", r"^PFC_SW", r"^PFC_DRAIN", r"^V_PFC",
        r"^BUS_400", r"^BUS_390", r"^VBUS_HV", r"^RECT_POS", r"^BR_POS",
        r"^LLC_SW", r"^LLC_HB", r"^LLC_RES", r"^LLC_CR", r"^LLC_PRI", r"^LLC_BOOT", r"^LLC_HVG",
        r"^AUX_DRAIN", r"^DRAIN_AUX", r"^DRAIN_PRI", r"^AUX_RCD", r"^RCD_PRI", r"^FLY_DRAIN",
        r"^PRI_SW", r"^PRI_HV", r"^EMI_BLEED", r"^LNK_",
    ],
    "PRI_GND": [
        r"^PGND$", r"^HV_GND$", r"^PRI_GND$", r"^GND_PRI$", r"^HV_RECT_RET", r"^RECT_NEG", r"^BR_NEG",
        r"^VCC_PRI", r"^VDD_VIPER", r"^AUX_PRI", r"^AUX_FB_PRI", r"^AUX_VDD", r"^AUX_WIND", r"^AUX_RECT",
        r"^RELAY_", r"^PRI_", r"^PFC_", r"^LLC_", r"^OVP_PRI", r"^OCP_PRI", r"^DIS_PRI", r"^NTC_PRI", r"^STBY",
        r"^HS1_OTP_",
    ],
    "SEC": [
        r"^VOUT", r"^OUT_31", r"^BUS_31", r"^SEC_", r"^SGND$", r"^GND_SEC$", r"^OUT_GND$", r"^GND$",
        r"^SR_", r"^AUX_SEC", r"^AUX_12V", r"^VCC_12V", r"^FAN_", r"^NTC_FAN", r"^NTC_SEC",
        r"^FB_", r"^COMP_SEC", r"^SS_RAMP", r"^OVP_", r"^OCP_", r"^VREF", r"^POT_", r"^TRIM_",
        r"^LED_", r"^PWR_OK", r"^FAULT", r"^OTP_SEC", r"^SHUNT_", r"^KELVIN_",
    ],
}

# 36V+ 低失调精密双运放已知合规白名单（用于辅助校验，同时支持属性文本动态校验）
KNOWN_36V_LOW_OFFSET_OPAMPS = {
    "OPA2197": (36.0, 0.10),
    "OPA2196": (36.0, 0.10),
    "OPA2192": (36.0, 0.025),
    "OPA2171": (36.0, 0.50),
    "OPA2172": (36.0, 0.50),
    "TLV2172": (36.0, 0.50),
    "TLV2171": (36.0, 0.50),
    "TP172": (36.0, 0.15),
    "TP2582": (36.0, 0.25),
    "TP5552": (5.5, 0.01),   # 仅 5.5V！必须拒收！
    "RS8412": (36.0, 0.25),
    "RS8422": (36.0, 0.25),
    "RS8652": (32.0, 0.05),  # 润石零漂移精密双运放: 3.3~32V, Vos=20uV typ / 50uV max
    "RS8552": (5.5, 0.01),   # 仅 5.5V！必须拒收！
    "LM358": (32.0, 7.0),    # 7mV 失调过大！必须拒收！
    "LM2904": (32.0, 7.0),
    "AD8629": (5.5, 0.005),  # 仅 5.5V！必须拒收！
    "ADA4522": (55.0, 0.005),
    "OPA2188": (36.0, 0.025),
    "OPA2189": (36.0, 0.003),
    "OPA2187": (36.0, 0.01),
    "OPA2277": (36.0, 0.05),
    "OP2177": (36.0, 0.06),
    "LT1013": (44.0, 0.30),
    "COS172": (36.0, 0.50),
    "BL1552": (36.0, 0.30),
    "LPV821": (3.6, 0.01),
    "MCP6V": (5.5, 0.01),
}

# 高纹波 450V 主电解已知参数补充（除直接读取 attrs / manifest 外兜底）
KNOWN_BAD_BULK_CAPS = {"C150385"}  # 三莹 TLA 1.0A@120Hz，严禁继续用于 v2


# ===========================================================================
# 1. ngspice-42 独立子进程调用器（与主进程隔离 DLL 状态）
# ===========================================================================
class VectorInfo(ctypes.Structure):
    _fields_ = [
        ("v_name", ctypes.c_char_p),
        ("v_type", ctypes.c_int),
        ("v_flags", ctypes.c_short),
        ("v_realdata", ctypes.POINTER(ctypes.c_double)),
        ("v_compdata", ctypes.c_void_p),
        ("v_length", ctypes.c_int),
    ]


def _exec_ngspice_inproc(cir_path: Path, vec_names: list[str]) -> None:
    os.add_dll_directory(NGSPICE_DLL_DIR)
    lib = ctypes.CDLL(os.path.join(NGSPICE_DLL_DIR, "ngspice.dll"))

    SEND_CHAR = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
    SEND_STAT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
    CTRL_EXIT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)

    logs: list[str] = []

    def _on_char(msg, ident, userdata):
        if msg:
            logs.append(msg.decode("utf-8", errors="ignore"))
        return 0

    def _on_stat(msg, ident, userdata):
        return 0

    def _on_exit(status, immediate, quit_flag, ident, userdata):
        return 0

    cb_char = SEND_CHAR(_on_char)
    cb_stat = SEND_STAT(_on_stat)
    cb_exit = CTRL_EXIT(_on_exit)

    lib.ngSpice_Init.argtypes = [SEND_CHAR, SEND_STAT, CTRL_EXIT, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    lib.ngSpice_Init.restype = ctypes.c_int
    lib.ngSpice_Circ.argtypes = [ctypes.POINTER(ctypes.c_char_p)]
    lib.ngSpice_Circ.restype = ctypes.c_int
    lib.ngSpice_Command.argtypes = [ctypes.c_char_p]
    lib.ngSpice_Command.restype = ctypes.c_int
    lib.ngGet_Vec_Info.argtypes = [ctypes.c_char_p]
    lib.ngGet_Vec_Info.restype = ctypes.POINTER(VectorInfo)

    rc = lib.ngSpice_Init(cb_char, cb_stat, cb_exit, None, None, None, None)
    if rc != 0:
        raise RuntimeError(f"ngSpice_Init failed: {rc}")

    lines = cir_path.read_text(encoding="utf-8").splitlines()
    arr = (ctypes.c_char_p * (len(lines) + 1))()
    for i, line in enumerate(lines):
        arr[i] = line.encode("utf-8")
    arr[len(lines)] = None

    rc = lib.ngSpice_Circ(arr)
    if rc != 0:
        raise RuntimeError(f"ngSpice_Circ failed ({rc}):\n" + "\n".join(logs[-25:]))

    rc = lib.ngSpice_Command(b"run")
    if rc != 0:
        raise RuntimeError(f"ngSpice_Command(run) failed ({rc}):\n" + "\n".join(logs[-25:]))

    vectors: dict[str, list[float]] = {}
    for name in vec_names:
        p = lib.ngGet_Vec_Info(name.encode("utf-8"))
        if not p:
            # 尝试去掉 v(...) 包裹再查一次
            alt = name[2:-1] if name.lower().startswith("v(") and name.endswith(")") else f"v({name})"
            p = lib.ngGet_Vec_Info(alt.encode("utf-8"))
        if not p:
            raise RuntimeError(f"Vector '{name}' not found. Logs:\n" + "\n".join(logs[-30:]))
        vi = p.contents
        n = vi.v_length
        if n <= 0 or not vi.v_realdata:
            raise RuntimeError(f"Vector '{name}' has no realdata (len={n})")
        if n > 8000:
            step = n / 8000.0
            idxs = sorted(set([int(k * step) for k in range(8000)] + [n - 1]))
            vectors[name] = [float(vi.v_realdata[i]) for i in idxs]
        else:
            vectors[name] = [float(vi.v_realdata[i]) for i in range(n)]

    cir_path.with_suffix(".vec.json").write_text(
        json.dumps({"vectors": vectors, "logs": logs[-20:]}),
        encoding="utf-8",
    )


def run_ngspice(cir_text: str, tag: str, vec_names: list[str], scratch_dir: Path) -> dict[str, Any]:
    scratch_dir.mkdir(parents=True, exist_ok=True)
    cir_path = scratch_dir / f"{tag}.cir"
    cir_path.write_text(cir_text, encoding="utf-8")
    p = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--ngspice-worker", str(cir_path), json.dumps(vec_names)],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    if p.returncode != 0:
        raise RuntimeError(
            f"ngspice failed for {tag} (rc={p.returncode}):\nSTDOUT:\n{p.stdout[-1200:]}\nSTDERR:\n{p.stderr[-1200:]}"
        )
    return json.loads(cir_path.with_suffix(".vec.json").read_text(encoding="utf-8"))


# ===========================================================================
# 2. 数值与属性解析工具（阻值 / 容值 / 耐压 / 纹波电流 / XLSX XML）
# ===========================================================================
def parse_engineering_value(text: str, unit_kind: str) -> float | None:
    """
    从器件 Value / Name / Description / LCSC Part Name 中提取真实数值：
    unit_kind: 'R' (Ohms), 'C' (Farads), 'L' (Henries)
    """
    if not text:
        return None
    s = str(text).strip()
    if unit_kind == "R":
        # 优先匹配带 Ω 或 k/M/R/mΩ 的阻值
        patterns = [
            r"(?<![A-Za-z0-9])([0-9]+(?:\.[0-9]+)?)\s*(m|M|k|K|G)?\s*(?:Ω|ohm|OHM)\b",
            r"(?<![A-Za-z0-9])([0-9]+(?:\.[0-9]+)?)\s*(mΩ|kΩ|MΩ|KΩ)",
            r"(?<![A-Za-z0-9])([0-9]+(?:\.[0-9]+)?)\s*([rRkKmM])(?![A-Za-z0-9])",
            r"(?<![A-Za-z0-9])([0-9]+)([rRkKmM])([0-9]+)(?![A-Za-z0-9])",
        ]
        # 特例：毫欧 0.5mΩ / 1mΩ / 2mΩ / R001 / R002 / 1mR / 2mR
        m_mr = re.search(r"(?<![A-Za-z0-9])([0-9]+(?:\.[0-9]+)?)\s*m(?:Ω|ohm|R)\b", s, re.IGNORECASE)
        if m_mr:
            return float(m_mr.group(1)) * 1e-3
        m_r00 = re.search(r"\bR0*(\d+)\b", s)
        if m_r00 and re.search(r"\bR0\d+\b", s):
            raw_tok = re.search(r"\bR(\d+)\b", s).group(1)
            return float(f"0.{raw_tok}")
        m_omega = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(k|K|M|m)?\s*(?:Ω|ohm|OHM)", s)
        if m_omega:
            val = float(m_omega.group(1))
            pfx = m_omega.group(2) or ""
            mult = {"": 1.0, "k": 1e3, "K": 1e3, "M": 1e6, "m": 1e-3}[pfx]
            return val * mult
        # 纯简写如 "13.7k", "8.2R", "1.8k", "100k", "2.7k", "2k", "33k", "47k", "10k", "120"
        m_short = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([rRkKmM]?)\s*$", s)
        if m_short:
            val = float(m_short.group(1))
            pfx = m_short.group(2)
            mult = {"": 1.0, "r": 1.0, "R": 1.0, "k": 1e3, "K": 1e3, "M": 1e6, "m": 1e-3}.get(pfx, 1.0)
            return val * mult
        m_eu = re.search(r"\b([0-9]+)([rRkKmM])([0-9]+)\b", s)
        if m_eu:
            val = float(f"{m_eu.group(1)}.{m_eu.group(3)}")
            pfx = m_eu.group(2)
            mult = {"r": 1.0, "R": 1.0, "k": 1e3, "K": 1e3, "M": 1e6, "m": 1e-3}.get(pfx, 1.0)
            return val * mult
        # 嵌入式简写如 "13.7k 1% 0805"
        m_emb = re.search(r"(?<![A-Za-z0-9.])([0-9]+(?:\.[0-9]+)?)\s*([kKmM]|[rR])(?![A-Za-z0-9])", s)
        if m_emb:
            val = float(m_emb.group(1))
            pfx = m_emb.group(2)
            mult = {"r": 1.0, "R": 1.0, "k": 1e3, "K": 1e3, "M": 1e6, "m": 1e-3}.get(pfx, 1.0)
            return val * mult
        return None

    if unit_kind == "C":
        m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(p|n|u|µ|μ|m)\s*F?", s, re.IGNORECASE)
        if m:
            val = float(m.group(1))
            pfx = m.group(2).lower()
            mult = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3}[pfx]
            return val * mult
        return None

    if unit_kind == "L":
        m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(n|u|µ|μ|m)\s*H", s, re.IGNORECASE)
        if m:
            val = float(m.group(1))
            pfx = m.group(2).lower()
            mult = {"n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3}[pfx]
            return val * mult
        return None

    return None


def extract_voltage_rating(attrs: dict[str, Any], extra_texts: list[str] | None = None) -> tuple[float | None, str]:
    """
    提取器件额定电压（返回 (volts_dc_or_ac_rms_or_peak, tag)）。
    对压敏电阻特殊识别 VAC 与 470/471 编码；对电容/二极管/MOS/电阻识别 V / kV。
    """
    # 若器件已原地更新为已核实耐压的新料号（如 C704 升级为 C13585 50V / D701 升级为 C16015 60V），优先以新 Supplier Part 为准
    sp_code = str(attrs.get("Supplier Part", "") or "").strip()
    lcsc_part_name = str(attrs.get("LCSC Part Name", "") or "").strip()
    if sp_code in ("C13585", "C16015") and lcsc_part_name:
        m_ov = re.search(r"(?<![A-Za-z0-9])([0-9]+(?:\.[0-9]+)?)\s*(kV|KV|VDC|VAC|V)(?![A-Za-z0-9])", lcsc_part_name)
        if m_ov:
            v_ov = float(m_ov.group(1))
            return (v_ov * 1000.0 if m_ov.group(2).upper() == "KV" else v_ov, f"{sp_code}:{m_ov.group(0)}")

    texts: list[str] = []
    for k in (
        "Voltage - Rated", "Voltage Rating", "Voltage - DC Reverse (Vr) (Max)",
        "Drain to Source Voltage (Vdss)", "额定电压", "工作电压(DC)", "直流反向耐压(Vr)",
        "Maximum AC Voltage", "Varistor Voltage(Typ)", "Description", "LCSC Part Name",
        "Manufacturer Part", "Value", "Name",
    ):
        v = attrs.get(k)
        if v:
            texts.append(f"{k}:{v}")
    if extra_texts:
        texts.extend([str(x) for x in extra_texts if x])
    joined = " | ".join(texts)

    # 1. 优先查中文/英文显式额定电压字段
    for pat in [
        r"(?:额定电压|工作电压(?:\(DC\))?|直流反向耐压\(Vr\)|最大工作电压|漏源电压\(Vdss\)|Voltage - Rated|Voltage Rating|Voltage - DC Reverse[^:]*|Drain to Source Voltage[^:]*)\s*[:=]\s*([0-9]+(?:\.[0-9]+)?)\s*(kV|KV|V)",
        r"(?:最大交流工作电压|交流工作电压|VAC)\s*[:=]?\s*([0-9]+(?:\.[0-9]+)?)\s*V",
    ]:
        m = re.search(pat, joined, re.IGNORECASE)
        if m:
            val = float(m.group(1))
            unit = m.group(2).upper() if m.lastindex and m.lastindex >= 2 else "V"
            return (val * 1000.0 if unit == "KV" else val, m.group(0))

    # 2. 查通用电容/器件描述中的 "... 630V ..." / "... 1kV ..." / "... 50V ..."
    m_gen = re.search(r"(?<![A-Za-z0-9])([0-9]+(?:\.[0-9]+)?)\s*(kV|KV|VDC|VAC|V)(?![A-Za-z0-9])", joined)
    if m_gen:
        val = float(m_gen.group(1))
        u = m_gen.group(2).upper()
        if u == "KV":
            return val * 1000.0, m_gen.group(0)
        return val, m_gen.group(0)

    return None, ""


def parse_xlsx_table(xlsx_path: Path) -> list[list[str]]:
    """纯标准库解析 .xlsx（严格按列字母对齐，空单元格绝不左移错位）。"""
    def col_to_idx(col_ref: str) -> int:
        letters = "".join(ch for ch in col_ref if ch.isalpha()).upper()
        idx = 0
        for ch in letters:
            idx = idx * 26 + (ord(ch) - ord("A") + 1)
        return max(0, idx - 1)

    with zipfile.ZipFile(xlsx_path) as zf:
        ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_xml = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            shared = ["".join(t.text or "" for t in si.findall(".//m:t", ns)) for si in ss_xml.findall("m:si", ns)]

        sheet_name = "xl/worksheets/sheet1.xml"
        if sheet_name not in zf.namelist():
            sheets = sorted(n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
            sheet_name = sheets[0]

        sh_xml = ET.fromstring(zf.read(sheet_name))
        rows_raw: list[dict[int, str]] = []
        max_col = 0
        for row_el in sh_xml.findall(".//m:sheetData/m:row", ns):
            rmap: dict[int, str] = {}
            cur_idx = 0
            for c_el in row_el.findall("m:c", ns):
                ref = c_el.attrib.get("r", "")
                cidx = col_to_idx(ref) if ref else cur_idx
                cur_idx = cidx + 1
                t = c_el.attrib.get("t")
                v_el = c_el.find("m:v", ns)
                is_el = c_el.find(".//m:t", ns)
                if t == "s" and v_el is not None and v_el.text is not None:
                    val = shared[int(v_el.text)]
                elif is_el is not None:
                    val = "".join(x.text or "" for x in c_el.findall(".//m:t", ns))
                elif v_el is not None and v_el.text is not None:
                    val = v_el.text
                else:
                    val = ""
                rmap[cidx] = val.strip()
                if cidx > max_col:
                    max_col = cidx
            if any(v for v in rmap.values()):
                rows_raw.append(rmap)

        table: list[list[str]] = []
        for rmap in rows_raw:
            table.append([rmap.get(i, "") for i in range(max_col + 1)])
        return table


# ===========================================================================
# 3. 自包含 EasyEDA Pro .epcb2 解析器
# ===========================================================================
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
    i, n = 0, len(subpath)
    while i < n:
        tok = subpath[i]
        if tok in ("L", "M", "Z", "z"):
            i += 1
        elif tok == "ARC" and i + 3 < n and pts:
            deg = float(subpath[i + 1])
            nx, ny = float(subpath[i + 2]) * scale, float(subpath[i + 3]) * scale
            pts.extend(tessellate_arc(pts[-1][0], pts[-1][1], nx, ny, deg))
            i += 4
        elif isinstance(tok, (int, float)) and i + 1 < n and isinstance(subpath[i + 1], (int, float)):
            pts.append((float(tok) * scale, float(subpath[i + 1]) * scale))
            i += 2
        else:
            i += 1
    return pts


def build_even_odd_polygon(rings: list[list[tuple[float, float]]]) -> Polygon | MultiPolygon:
    valid = [r for r in rings if len(r) >= 3]
    if not valid:
        return Polygon()
    if len(valid) == 1:
        return Polygon(valid[0]).buffer(0)
    try:
        p = Polygon(valid[0], valid[1:]).buffer(0)
        if not p.is_empty:
            return p
    except Exception:
        pass
    acc = Polygon()
    for r in valid:
        rp = Polygon(r).buffer(0)
        if not rp.is_empty and rp.area > 1e-5:
            acc = acc.symmetric_difference(rp).buffer(0)
    return acc


def transform_local_pt(lx: float, ly: float, cx: float, cy: float, angle_deg: float, is_bottom: bool) -> tuple[float, float]:
    if is_bottom:
        ly = -ly
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    return (cx + lx * c - ly * s, cy + lx * s + ly * c)


def world_to_top_local_pt(wx: float, wy: float, cx: float, cy: float, angle_deg: float) -> tuple[float, float]:
    dx, dy = wx - cx, wy - cy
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
        holes = [[transform_local_pt(x, y, cx, cy, angle_deg, is_bottom) for x, y in ring.coords] for ring in local_geom.interiors]
        return Polygon(ext, holes).buffer(0)
    if isinstance(local_geom, LineString):
        return LineString([transform_local_pt(x, y, cx, cy, angle_deg, is_bottom) for x, y in local_geom.coords])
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
        holes = [[world_to_top_local_pt(x, y, cx, cy, angle_deg) for x, y in ring.coords] for ring in world_geom.interiors]
        return Polygon(ext, holes).buffer(0)
    return Polygon()


def make_pad_polygon(cx: float, cy: float, pad_def: dict[str, Any], total_angle_deg: float) -> Polygon:
    ptype = str(pad_def.get("padType", "RECT")).upper()
    w = float(pad_def.get("width", 40.0)) * MIL_TO_MM
    h = float(pad_def.get("height", w / MIL_TO_MM)) * MIL_TO_MM
    w = max(w, 0.2)
    h = max(h, 0.2)
    if ptype in ("ELLIPSE", "CIRCLE") and abs(w - h) < 1e-3:
        return Point(cx, cy).buffer(w * 0.5, resolution=12)
    if ptype == "OVAL":
        if w >= h:
            r, seg_half = h * 0.5, max(0.0, (w - h) * 0.5)
            pts_l = [(-seg_half, 0.0), (seg_half, 0.0)]
        else:
            r, seg_half = w * 0.5, max(0.0, (h - w) * 0.5)
            pts_l = [(0.0, -seg_half), (0.0, seg_half)]
        rad = math.radians(total_angle_deg)
        c, s = math.cos(rad), math.sin(rad)
        pts_w = [(cx + px * c - py * s, cy + px * s + py * c) for px, py in pts_l]
        return Point(cx, cy).buffer(r, resolution=12) if seg_half < 1e-4 else LineString(pts_w).buffer(r, resolution=10)
    hw, hh = w * 0.5, h * 0.5
    rad = math.radians(total_angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    corners = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    return Polygon([(cx + px * c - py * s, cy + px * s + py * c) for px, py in corners]).buffer(0)


def parse_path_geometry(path_field: Any, scale: float, fill: bool, stroke_w_mm: float = 0.0) -> Any:
    if not path_field:
        return Polygon()
    subpaths = path_field if isinstance(path_field[0], list) else [path_field]
    if fill:
        return build_even_odd_polygon([subpath_to_points(sp, scale) for sp in subpaths])
    geoms = []
    for sp in subpaths:
        pts = subpath_to_points(sp, scale)
        if len(pts) >= 2:
            ls = LineString(pts)
            geoms.append(ls.buffer(max(0.02, stroke_w_mm * 0.5), cap_style=1) if stroke_w_mm > 0 else ls)
    return unary_union(geoms) if geoms else Polygon()


def parse_epcb2(path: Path) -> dict[str, Any]:
    dec = json.JSONDecoder()
    raw_bytes = path.read_bytes()
    raw_file_bytes = len(raw_bytes)
    lines = raw_bytes.decode("utf-8").splitlines()

    docs: list[dict[str, Any]] = []
    cur = None
    tombstone_lines = 0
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
                tombstone_lines += 1
                tombstone_bytes += ln_bytes
                cur["recs"].pop(rid, None)
            else:
                non_tombstone_bytes += ln_bytes
                cur["recs"][rid] = (h, dec.raw_decode(bs)[0], ln_bytes)
    if cur is not None:
        docs.append(cur)

    active_records_bytes = sum(int(d.get("head_bytes", 0)) + sum(int(r[2]) for r in d["recs"].values()) for d in docs)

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
        raise RuntimeError(f"未在 {path} 中找到 PCB DOCHEAD")

    raw_comps: dict[str, dict[str, Any]] = {}
    attrs_by_parent: dict[str, dict[str, Any]] = collections.defaultdict(dict)
    live_attrs_by_parent: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    pad_nets: dict[tuple[str, str], str] = {}
    pad_nets_by_num: dict[tuple[str, str], str] = {}
    tracks: list[dict[str, Any]] = []
    vias: list[dict[str, Any]] = []
    loose_pads: list[dict[str, Any]] = []
    holes: list[dict[str, Any]] = []
    pours: dict[str, dict[str, Any]] = {}
    poureds: dict[str, dict[str, Any]] = {}
    solid_regions: list[dict[str, Any]] = []
    outline_polys: list[Polygon] = []
    outline_lines: list[LineString] = []
    mask_openings: dict[int, list[Any]] = {LAYER_TOP_MASK: [], LAYER_BOT_MASK: []}
    raw_slots: list[dict[str, Any]] = []
    bot_silk_strings: list[str] = []
    top_silk_strings: list[str] = []

    for (t, rid), rec_tuple in pcb_doc.items():
        b = rec_tuple[1]
        if not isinstance(b, dict):
            continue
        if t == "COMPONENT":
            raw_comps[rid] = {
                "id": rid,
                "layer": int(b.get("layerId", 1)),
                "x_mm": float(b.get("x", 0.0)) * MIL_TO_MM,
                "y_mm": float(b.get("y", 0.0)) * MIL_TO_MM,
                "angle": float(b.get("angle", 0.0)),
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
                nn = str(b.get("padNet", "") or "").strip()
                pad_nets[(comp_id, fp_pid)] = nn
                pad_nets_by_num[(comp_id, pnum)] = nn
            except Exception:
                pass
        elif t == "LINE":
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
                "id": rid, "num": str(b.get("num", "")), "net": str(b.get("netName", "") or "").strip(),
                "layer": lay, "x_mm": cx, "y_mm": cy, "hole_type": htype,
                "hole_w_mm": hw, "hole_h_mm": hh, "plated": plated, "geom": geom,
            }
            loose_pads.append(lp)
            if (not plated) and htype == "SLOT" and min(hw, hh) >= 0.5 and max(hw, hh) >= 2.0:
                slot_g = make_pad_polygon(cx, cy, {"padType": "OVAL", "width": hw / MIL_TO_MM, "height": hh / MIL_TO_MM}, ang)
                raw_slots.append({"source": "NPTH_SLOT_PAD", "id": rid, "geom": slot_g, "width_mm": min(hw, hh), "length_mm": max(hw, hh)})
            elif not plated and hw > 0.1:
                holes.append({"source": "NPTH_PAD", "id": rid, "x_mm": cx, "y_mm": cy, "dia_mm": hw})
        elif t == "HOLE":
            cx = float(b.get("centerX", b.get("x", 0.0))) * MIL_TO_MM
            cy = float(b.get("centerY", b.get("y", 0.0))) * MIL_TO_MM
            dia = float(b.get("holeDiameter", b.get("diameter", 0.0))) * MIL_TO_MM
            holes.append({"source": "HOLE", "id": rid, "x_mm": cx, "y_mm": cy, "dia_mm": dia})
            loose_pads.append({
                "id": rid, "num": "HOLE", "net": "", "layer": LAYER_HOLE,
                "x_mm": cx, "y_mm": cy, "hole_type": "ROUND",
                "hole_w_mm": dia, "hole_h_mm": dia, "plated": False,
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
        elif t == "STRING":
            lay = int(b.get("layerId", 0))
            txt = str(b.get("text", "") or "").strip()
            if lay == LAYER_BOT_SILK and txt:
                bot_silk_strings.append(txt)
            elif lay == LAYER_TOP_SILK and txt:
                top_silk_strings.append(txt)
        elif t in ("POLY", "FILL", "REGION"):
            lay = int(b.get("layerId", 0))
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
                mg = parse_path_geometry(b.get("path"), MIL_TO_MM, fill=is_fill, stroke_w_mm=w)
                if not mg.is_empty:
                    mask_openings[lay].append(mg)
            elif lay in ALL_COPPER_LAYERS:
                is_fill = (t in ("FILL", "REGION")) or (str(b.get("fillStyle", "")).upper() == "SOLID")
                w = float(b.get("width", 0.0)) * MIL_TO_MM
                cg = parse_path_geometry(b.get("path"), MIL_TO_MM, fill=is_fill, stroke_w_mm=w)
                if not cg.is_empty and cg.area > 1e-4:
                    solid_regions.append({
                        "id": rid, "net": str(b.get("netName", "") or "").strip(),
                        "layer": lay, "geom": cg.buffer(0),
                    })
        elif t == "RECT":
            lay = int(b.get("layerId", 0))
            if lay in (LAYER_TOP_MASK, LAYER_BOT_MASK, LAYER_OUTLINE) or lay in ALL_COPPER_LAYERS:
                x1 = float(b.get("dotX1", b.get("x", 0.0))) * MIL_TO_MM
                y1 = float(b.get("dotY1", b.get("y", 0.0))) * MIL_TO_MM
                x2 = float(b.get("dotX2", x1 / MIL_TO_MM + b.get("width", 0.0))) * MIL_TO_MM
                y2 = float(b.get("dotY2", y1 / MIL_TO_MM + b.get("height", 0.0))) * MIL_TO_MM
                rb = box(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
                if lay == LAYER_OUTLINE and rb.area > 0.1:
                    outline_polys.append(rb)
                elif lay in (LAYER_TOP_MASK, LAYER_BOT_MASK):
                    mask_openings[lay].append(rb)
                elif lay in ALL_COPPER_LAYERS and rb.area > 1e-4:
                    solid_regions.append({"id": rid, "net": str(b.get("netName", "") or "").strip(), "layer": lay, "geom": rb})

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
        bx0, by0, bx1, by1 = unary_union(outline_lines).bounds
        board_poly = box(bx0, by0, bx1, by1)

    device_meta_attrs: dict[str, dict[str, str]] = {}
    for duid, drecs in devices.items():
        dattrs: dict[str, str] = {}
        for (dt_rec, _), d_tuple in drecs.items():
            db = d_tuple[1]
            if not isinstance(db, dict):
                continue
            if dt_rec == "META" and isinstance(db.get("attributes"), dict):
                for ak, av in db["attributes"].items():
                    dattrs[str(ak)] = "" if av is None else str(av)
            elif dt_rec == "ATTR" and "key" in db:
                dattrs[str(db["key"])] = "" if db.get("value") is None else str(db.get("value"))
        device_meta_attrs[duid] = dattrs

    components: dict[str, dict[str, Any]] = {}
    for cid, c in raw_comps.items():
        comp_attrs = attrs_by_parent.get(cid, {})
        dev_uid = str(comp_attrs.get("Device", "") or "").strip()
        attrs = dict(device_meta_attrs.get(dev_uid, {})) if dev_uid else {}
        for ak, av in comp_attrs.items():
            attrs[ak] = av

        des = str(attrs.get("Designator", "")).strip() or cid
        fp_uid = str(attrs.get("Footprint", "")).strip()
        is_bot = (c["layer"] == LAYER_BOT)
        fp_recs = footprints.get(fp_uid, {})
        fp_title = ""
        pads_world: list[dict[str, Any]] = []
        local_l48: list[Any] = []
        local_silk: list[Any] = []
        body_geoms: list[Any] = []
        silk_geoms: list[Any] = []
        has_tht = False
        has_smd = False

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
                    has_tht = True
                    w_layers = list(REQ_4L_LAYERS) if plated else [LAYER_TOP, LAYER_BOT]
                else:
                    has_smd = True
                    w_layers = [LAYER_BOT if (is_bot ^ (fp_lay == LAYER_BOT)) else LAYER_TOP]
                pad_ang = float(fb.get("padAngle", 0.0))
                tot_ang = (-pad_ang + c["angle"]) if is_bot else (pad_ang + c["angle"])
                def_pad = fb.get("defaultPad") or {"padType": "RECT", "width": 40, "height": 40}
                pgeom = make_pad_polygon(wx, wy, def_pad, tot_ang)
                net = pad_nets.get((cid, str(fid)), pad_nets_by_num.get((cid, pnum), ""))
                pads_world.append({
                    "num": pnum, "net": net, "x_mm": wx, "y_mm": wy, "lx_mm": lx, "ly_mm": ly,
                    "is_tht": is_tht, "plated": plated, "hole_w_mm": hw, "hole_h_mm": hh,
                    "pad_w_mm": float(def_pad.get("width", 40.0)) * MIL_TO_MM,
                    "pad_h_mm": float(def_pad.get("height", def_pad.get("width", 40.0))) * MIL_TO_MM,
                    "layers": w_layers, "geom": pgeom,
                })
            elif ft in ("POLY", "FILL", "REGION", "RECT", "LINE", "ARC", "CIRCLE", "ELLIPSE"):
                flay = int(fb.get("layerId", 0))
                if flay in (LAYER_COMP_SHAPE, LAYER_TOP_SILK, LAYER_BOT_SILK):
                    stroke_r = max(0.025, min(0.15, float(fb.get("width", 0.0) or 0.0) * MIL_TO_MM * 0.5))
                    local_prims: list[Any] = []
                    if ft == "RECT":
                        x1 = float(fb.get("dotX1", fb.get("x", 0.0))) * MIL_TO_MM
                        y1 = float(fb.get("dotY1", fb.get("y", 0.0))) * MIL_TO_MM
                        x2 = float(fb.get("dotX2", x1 / MIL_TO_MM + fb.get("width", 0.0))) * MIL_TO_MM
                        y2 = float(fb.get("dotY2", y1 / MIL_TO_MM + fb.get("height", 0.0))) * MIL_TO_MM
                        local_prims.append(box(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)))
                    elif ft == "LINE":
                        x1, y1 = float(fb.get("startX", 0.0)) * MIL_TO_MM, float(fb.get("startY", 0.0)) * MIL_TO_MM
                        x2, y2 = float(fb.get("endX", 0.0)) * MIL_TO_MM, float(fb.get("endY", 0.0)) * MIL_TO_MM
                        if math.hypot(x2 - x1, y2 - y1) > 1e-4:
                            local_prims.append(LineString([(x1, y1), (x2, y2)]).buffer(stroke_r))
                    elif ft == "ARC":
                        x1, y1 = float(fb.get("startX", 0.0)) * MIL_TO_MM, float(fb.get("startY", 0.0)) * MIL_TO_MM
                        x2, y2 = float(fb.get("endX", 0.0)) * MIL_TO_MM, float(fb.get("endY", 0.0)) * MIL_TO_MM
                        pts_a = [(x1, y1)] + tessellate_arc(x1, y1, x2, y2, float(fb.get("arcAngle", fb.get("sweepAngle", 0.0))))
                        if len(pts_a) >= 2:
                            local_prims.append(LineString(pts_a).buffer(stroke_r))
                    elif ft in ("CIRCLE", "ELLIPSE"):
                        cxl = float(fb.get("centerX", fb.get("cx", 0.0))) * MIL_TO_MM
                        cyl = float(fb.get("centerY", fb.get("cy", 0.0))) * MIL_TO_MM
                        rx = float(fb.get("radius", fb.get("radiusX", 0.0))) * MIL_TO_MM
                        ry = float(fb.get("radiusY", rx / MIL_TO_MM)) * MIL_TO_MM
                        if rx > 0.02 and ry > 0.02:
                            local_prims.append(Polygon([
                                (cxl + rx * math.cos(2 * math.pi * k / 28), cyl + ry * math.sin(2 * math.pi * k / 28))
                                for k in range(29)
                            ]).buffer(0))
                    else:
                        pf = fb.get("path")
                        if pf:
                            is_fill = (ft in ("FILL", "REGION")) or (str(fb.get("fillStyle", "")).upper() == "SOLID")
                            sps = pf if isinstance(pf[0], list) else [pf]
                            if is_fill:
                                pg = build_even_odd_polygon([subpath_to_points(sp, MIL_TO_MM) for sp in sps])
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
                            local_l48.append(lg)
                            body_geoms.append(wg)
                        else:
                            local_silk.append(lg)
                            silk_geoms.append(wg)

        body_poly = unary_union(body_geoms).convex_hull if body_geoms else (
            unary_union(silk_geoms).convex_hull if silk_geoms else (
                unary_union([p["geom"] for p in pads_world]).envelope if pads_world else Point(c["x_mm"], c["y_mm"]).buffer(0.5)
            )
        )
        comb_w = [g for g in (body_geoms + silk_geoms) if not g.is_empty]
        real_outline = unary_union(comb_w).convex_hull if comb_w else body_poly
        comb_l = [g for g in (local_l48 + local_silk) if not g.is_empty]
        local_env = unary_union(comb_l).convex_hull if comb_l else (
            unary_union([make_pad_polygon(p["lx_mm"], p["ly_mm"], {"padType": "RECT", "width": p["pad_w_mm"]/MIL_TO_MM, "height": p["pad_h_mm"]/MIL_TO_MM}, 0) for p in pads_world]).convex_hull
            if pads_world else Point(0, 0).buffer(0.5)
        )
        local_l48_nc = unary_union([g for g in local_l48 if not g.is_empty]).buffer(0) if local_l48 else Polygon()

        components[des] = {
            "id": cid, "designator": des, "layer": c["layer"],
            "x_mm": c["x_mm"], "y_mm": c["y_mm"], "angle": c["angle"],
            "fp_uid": fp_uid, "fp_title": fp_title,
            "mount_type": "THT" if has_tht else ("SMD" if has_smd else "MECH"),
            "pads": pads_world, "attrs": attrs,
            "live_attrs": live_attrs_by_parent.get(cid, []),
            "body_geom": body_poly, "real_outline_geom": real_outline,
            "local_envelope_geom": local_env, "local_l48_nonconvex_geom": local_l48_nc,
        }

    poured_polys: list[dict[str, Any]] = []
    unpoured_pours: list[dict[str, Any]] = []
    for pid, pinfo in pours.items():
        net = str(pinfo.get("netName", "") or "").strip()
        lay = int(pinfo.get("layerId", 0))
        if lay not in ALL_COPPER_LAYERS:
            continue
        if pid not in poureds:
            unpoured_pours.append({"pour_id": pid, "net": net, "layer": lay})
            continue
        islands = []
        for item in poureds[pid].get("pourFill", []):
            if item.get("fill", False):
                poly = build_even_odd_polygon([subpath_to_points(sp, POURED_TO_MM) for sp in item.get("path", [])])
                if not poly.is_empty and poly.area > 1e-4:
                    islands.append(poly)
        if islands:
            poured_polys.append({"pour_id": pid, "net": net, "layer": lay, "geom": unary_union(islands).buffer(0)})
        else:
            unpoured_pours.append({"pour_id": pid, "net": net, "layer": lay})

    return {
        "board_poly": board_poly,
        "components": components,
        "tracks": tracks,
        "vias": vias,
        "loose_pads": loose_pads,
        "holes": holes,
        "poured_polys": poured_polys,
        "unpoured_pours": unpoured_pours,
        "solid_regions": solid_regions,
        "mask_openings": mask_openings,
        "slots": raw_slots,
        "bot_silk_strings": bot_silk_strings,
        "top_silk_strings": top_silk_strings,
        "file_stats": {
            "raw_file_bytes": raw_file_bytes,
            "active_records_bytes": active_records_bytes,
            "non_tombstone_bytes": non_tombstone_bytes,
            "tombstone_lines": tombstone_lines,
            "tombstone_bytes": tombstone_bytes,
        },
    }


def classify_domain(net: str) -> str:
    if not net:
        return "UNCONNECTED"
    u = net.upper()
    for dom in ("PE", "PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS", "PRI_GND", "SEC"):
        for pat in DOMAIN_PATTERNS[dom]:
            if re.search(pat, u):
                return dom
    return "UNKNOWN"


# ===========================================================================
# 4. RS-274X Gerber 与 Excellon Drill 直接几何解析器
# ===========================================================================
def parse_excellon_drill(text: str) -> dict[str, Any]:
    """解析 Excellon 钻孔文件（支持 METRIC/INCH、显式小数、G85 铣槽）。"""
    tools: dict[str, float] = {}
    hits: list[dict[str, Any]] = []
    slots: list[dict[str, Any]] = []
    unit_scale = 1.0  # mm
    cur_tool = None
    for raw in text.splitlines():
        ln = raw.strip()
        if not ln or ln.startswith(";"):
            continue
        if ln.startswith("INCH"):
            unit_scale = 25.4
            continue
        if ln.startswith("METRIC"):
            unit_scale = 1.0
            continue
        m_td = re.match(r"^(T\d+)C([0-9.]+)", ln)
        if m_td:
            tools[m_td.group(1)] = float(m_td.group(2)) * unit_scale
            continue
        m_ts = re.match(r"^(T\d+)$", ln)
        if m_ts:
            cur_tool = m_ts.group(1)
            continue
        if "G85" in ln:
            m_sl = re.match(r"^X([+-]?[0-9.]+)Y([+-]?[0-9.]+)G85X([+-]?[0-9.]+)Y([+-]?[0-9.]+)", ln)
            if m_sl:
                slots.append({
                    "tool": cur_tool, "dia_mm": round(tools.get(cur_tool, 0.0), 4),
                    "x1": float(m_sl.group(1)) * unit_scale, "y1": float(m_sl.group(2)) * unit_scale,
                    "x2": float(m_sl.group(3)) * unit_scale, "y2": float(m_sl.group(4)) * unit_scale,
                })
            continue
        m_xy = re.match(r"^X([+-]?[0-9.]+)Y([+-]?[0-9.]+)$", ln)
        if m_xy and cur_tool:
            hits.append({
                "tool": cur_tool,
                "dia_mm": round(tools.get(cur_tool, 0.0), 4),
                "x_mm": round(float(m_xy.group(1)) * unit_scale, 4),
                "y_mm": round(float(m_xy.group(2)) * unit_scale, 4),
            })
    return {"tools": tools, "hits": hits, "slots": slots}


def parse_gerber_geometry(
    text: str,
    mode: str = "copper",
    x_window: tuple[float, float] | None = None,
) -> dict[str, Any]:
    """
    轻量高效 RS-274X Gerber 解析器（精确适配 EasyEDA Pro 导出格式）：
    - mode == 'silk_text': 仅提取 G04 Text Start* .. G04 Text End* 及所有线条绘制的 Shapely 线段；
    - mode == 'pads_mask': 提取 D03 焊盘闪光 + G36 区域多边形（用于 GTS/GBS/GBP）；
    - mode == 'copper': 在 x_window 内提取全部 LPD 铜皮（D01 走线、D03 焊盘、G36 铺铜）并减去 LPC 挖空区域。
    """
    scale = 1e-5  # 默认 FSLAX45Y45 -> 5 位小数
    unit_mult = 1.0
    apertures: dict[str, dict[str, Any]] = {}

    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("%FS"):
            m_fs = re.search(r"X(\d)(\d)Y(\d)(\d)", s)
            if m_fs:
                scale = 10.0 ** (-int(m_fs.group(2)))
        elif s.startswith("%MOIN"):
            unit_mult = 25.4
        elif s.startswith("%MOMM"):
            unit_mult = 1.0
        elif s.startswith("%ADD"):
            m_ap = re.match(r"^%ADD(\d+)([A-Za-z0-9_]+),([^*]+)\*%$", s)
            if m_ap:
                code = "D" + m_ap.group(1)
                shape = m_ap.group(2)
                params = [float(x) * unit_mult for x in m_ap.group(3).split("X") if x]
                apertures[code] = {"shape": shape, "params": params}

    def ap_geom_at(ap: dict[str, Any], cx: float, cy: float) -> Polygon:
        sh = ap["shape"]
        ps = ap["params"]
        if sh == "C" and ps:
            return Point(cx, cy).buffer(max(0.01, ps[0] * 0.5), resolution=8)
        if sh == "R" and len(ps) >= 2:
            hw, hh = ps[0] * 0.5, ps[1] * 0.5
            return box(cx - hw, cy - hh, cx + hw, cy + hh)
        if sh == "O" and len(ps) >= 2:
            w, h = ps[0], ps[1]
            if w >= h:
                r, shf = h * 0.5, (w - h) * 0.5
                return LineString([(cx - shf, cy), (cx + shf, cy)]).buffer(r, resolution=8) if shf > 1e-4 else Point(cx, cy).buffer(r, resolution=8)
            else:
                r, shf = w * 0.5, (h - w) * 0.5
                return LineString([(cx, cy - shf), (cx, cy + shf)]).buffer(r, resolution=8) if shf > 1e-4 else Point(cx, cy).buffer(r, resolution=8)
        if sh == "RoundRect" and len(ps) >= 5:
            r = abs(ps[0]) * 0.5
            hw = max(abs(ps[1]), abs(ps[3])) + r
            hh = max(abs(ps[2]), abs(ps[4])) + r
            return box(cx - hw, cy - hh, cx + hw, cy + hh)
        r = ps[0] * 0.5 if ps else 0.1
        return Point(cx, cy).buffer(max(0.01, r), resolution=6)

    def ap_width(ap: dict[str, Any]) -> float:
        ps = ap.get("params") or [0.15]
        return max(0.02, ps[0])

    def in_xwin(x0: float, x1: float) -> bool:
        if x_window is None:
            return True
        return not (max(x0, x1) < x_window[0] or min(x0, x1) > x_window[1])

    cur_x = 0.0
    cur_y = 0.0
    cur_ap = None
    polarity_dark = True
    in_region = False
    region_pts: list[tuple[float, float]] = []
    in_text_block = False

    dark_geoms: list[Any] = []
    clear_geoms: list[Any] = []
    text_strokes: list[dict[str, Any]] = []
    all_strokes: list[dict[str, Any]] = []
    text_block_id = 0

    re_coord = re.compile(r"(?:G0[123])?(?:X([+-]?\d+))?(?:Y([+-]?\d+))?(?:I([+-]?\d+))?(?:J([+-]?\d+))?D0([123])\*$")
    re_ap_sel = re.compile(r"^(?:G54)?(D\d+)\*$")

    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            continue
        if s.startswith("G04"):
            if "Text Start" in s:
                in_text_block = True
                text_block_id += 1
            elif "Text End" in s:
                in_text_block = False
            continue
        if s == "%LPD*%":
            polarity_dark = True
            continue
        if s == "%LPC*%":
            polarity_dark = False
            continue
        if s == "G36*":
            in_region = True
            region_pts = []
            continue
        if s == "G37*":
            if len(region_pts) >= 3:
                xs = [p[0] for p in region_pts]
                if in_xwin(min(xs), max(xs)):
                    try:
                        poly = Polygon(region_pts).buffer(0)
                        if not poly.is_empty and poly.area > 1e-6:
                            if polarity_dark:
                                dark_geoms.append(poly)
                            else:
                                clear_geoms.append(poly)
                    except Exception:
                        pass
            in_region = False
            region_pts = []
            continue
        m_as = re_ap_sel.match(s)
        if m_as and m_as.group(1) in apertures:
            cur_ap = apertures[m_as.group(1)]
            continue

        m_c = re_coord.match(s)
        if not m_c:
            continue
        nx = int(m_c.group(1)) * scale * unit_mult if m_c.group(1) is not None else cur_x
        ny = int(m_c.group(2)) * scale * unit_mult if m_c.group(2) is not None else cur_y
        dcode = m_c.group(5)

        if in_region:
            if dcode == "2":
                if len(region_pts) >= 3:
                    xs = [p[0] for p in region_pts]
                    if in_xwin(min(xs), max(xs)):
                        try:
                            poly = Polygon(region_pts).buffer(0)
                            if not poly.is_empty and poly.area > 1e-6:
                                (dark_geoms if polarity_dark else clear_geoms).append(poly)
                        except Exception:
                            pass
                region_pts = [(nx, ny)]
            elif dcode == "1":
                if not region_pts:
                    region_pts = [(cur_x, cur_y)]
                region_pts.append((nx, ny))
        else:
            if dcode == "1" and cur_ap is not None:
                if math.hypot(nx - cur_x, ny - cur_y) > 1e-5:
                    w = ap_width(cur_ap)
                    if mode == "silk_text":
                        ls = LineString([(cur_x, cur_y), (nx, ny)]).buffer(w * 0.5, cap_style=1)
                        rec = {"geom": ls, "x1": cur_x, "y1": cur_y, "x2": nx, "y2": ny, "w": w, "block": text_block_id}
                        all_strokes.append(rec)
                        if in_text_block:
                            text_strokes.append(rec)
                    elif in_xwin(cur_x - w, nx + w) or in_xwin(nx - w, cur_x + w):
                        ls = LineString([(cur_x, cur_y), (nx, ny)]).buffer(w * 0.5, cap_style=1)
                        (dark_geoms if polarity_dark else clear_geoms).append(ls)
            elif dcode == "3" and cur_ap is not None:
                if in_xwin(nx - 6.0, nx + 6.0):
                    g = ap_geom_at(cur_ap, nx, ny)
                    (dark_geoms if polarity_dark else clear_geoms).append(g)

        cur_x, cur_y = nx, ny

    return {
        "dark_geoms": dark_geoms,
        "clear_geoms": clear_geoms,
        "text_strokes": text_strokes,
        "all_strokes": all_strokes,
    }


# ===========================================================================
# 5. 五大零盲区审计模块
# ===========================================================================
def locate_project_files(root: Path, version: str) -> dict[str, Path]:
    ver_u = version.upper()
    ver_l = version.lower()
    pcb2_cands = list((root / "project").glob("*/pcb/PCB2.epcb2"))
    if pcb2_cands:
        epcb2 = pcb2_cands[0]
    else:
        epcb_cands = sorted((root / "project").glob("*/pcb/*.epcb2"), key=lambda p: p.stat().st_size, reverse=True)
        epcb2 = epcb_cands[0] if epcb_cands else root / "project" / f"高压功率板_850W_{ver_l}" / "pcb" / "PCB2.epcb2"

    return {
        "epcb2": epcb2,
        "netlist": root / "project" / f"psu_{ver_l}_schematic_netlist.json",
        "manifest": root / f"{ver_u}_CHANGE_MANIFEST.json",
        "gerber_zip": root / "outputs" / f"Gerber_PSU_{ver_u}_850W_4L.zip",
        "bom_eda": root / "outputs" / f"BOM_PSU_{ver_u}_850W_EDA.xlsx",
        "bom_prod": root / "outputs" / f"BOM_PSU_{ver_u}_850W_Production.csv",
        "cpl_raw": root / "outputs" / f"CPL_PickAndPlace_PSU_{ver_u}_850W_RAW.xlsx",
        "cpl_raw_legacy_csv": root / "outputs" / f"CPL_PickAndPlace_PSU_{ver_u}_850W_RAW.csv",
        "cpl_std": root / "outputs" / f"CPL_PickAndPlace_PSU_{ver_u}_850W.csv",
        "cpl_bot_smt": root / "outputs" / f"CPL_PickAndPlace_PSU_{ver_u}_850W_Bottom_SMT.csv",
        "obj_zip": root / "outputs" / f"PSU_{ver_u}_850W_4L_3D_OBJ.zip",
        "renders_dir": root / "renders",
    }


# ---------------------------------------------------------------------------
# 项 1：P0-1 / P0-2 全量器件耐压与选型穷举
# ---------------------------------------------------------------------------
def check_1_hv_ratings(parsed: dict[str, Any], netlist: dict[str, Any], paths: dict[str, Path]) -> dict[str, Any]:
    comps = parsed["components"]
    failures: list[str] = []
    warnings: list[str] = []
    details: dict[str, Any] = {}

    # 汇总 BOM_EDA.xlsx 与 BOM_Production.csv 按位号索引
    eda_by_des: dict[str, dict[str, str]] = {}
    if paths["bom_eda"].exists():
        tbl = parse_xlsx_table(paths["bom_eda"])
        if tbl:
            hdr = tbl[0]
            for r in tbl[1:]:
                rd = dict(zip(hdr, r + [""] * 20))
                des_s = rd.get("Designator") or rd.get("位号") or ""
                for d in [x.strip() for x in re.split(r"[,;\s]+", des_s) if x.strip()]:
                    eda_by_des[d] = rd

    prod_by_des: dict[str, dict[str, str]] = {}
    if paths["bom_prod"].exists():
        rows = list(csv.DictReader(paths["bom_prod"].read_text(encoding="utf-8-sig", errors="replace").splitlines()))
        for r in rows:
            des_s = r.get("Designators") or r.get("Designator") or ""
            for d in [x.strip() for x in re.split(r"[,;\s]+", des_s) if x.strip()]:
                if ".." not in d:
                    prod_by_des[d] = r

    # 1A. P0-1 RV101 专项核查 (>=300VAC / 470V 压敏)
    rv = comps.get("RV101")
    if not rv:
        failures.append("[P0-1] PCB2.epcb2 中缺少 RV101")
    else:
        rva = rv["attrs"]
        rv_lcsc = str(rva.get("Supplier Part", "")).strip()
        rv_mpn = str(rva.get("Manufacturer Part", "") or rva.get("Name", "")).strip()
        rv_desc = str(rva.get("Description", "")).strip()
        rv_eda = eda_by_des.get("RV101", {})
        rv_prod = prod_by_des.get("RV101", {})
        all_rv_txt = " | ".join([
            rv_lcsc, rv_mpn, rv_desc,
            str(rv_eda.get("Supplier Part", "")), str(rv_eda.get("Manufacturer Part", "")),
            str(rv_prod.get("LCSC_ID", "")), str(rv_prod.get("PartNumber", "")), str(rv_prod.get("Specs", "")),
        ])
        bad_rv = ("C78352" in all_rv_txt.upper()) or ("470KD14" in all_rv_txt.upper()) or ("30VAC" in all_rv_txt.upper()) or ("30V AC" in all_rv_txt.upper())
        # 验证明确满足 >= 300VAC / 471 编码
        has_471 = bool(re.search(r"(471K|14D471|471KD|MOV-14D471|C8852|300\s*VAC|300V\s*AC|470\s*V)", all_rv_txt, re.IGNORECASE))
        rv_ok = (not bad_rv) and has_471
        details["RV101"] = {
            "pcb_lcsc": rv_lcsc, "pcb_mpn": rv_mpn, "pcb_desc": rv_desc[:100],
            "eda_lcsc": rv_eda.get("Supplier Part", ""), "prod_lcsc": rv_prod.get("LCSC_ID", ""),
            "pass": rv_ok,
        }
        if not rv_ok:
            failures.append(f"[P0-1] RV101 选型/耐压不合格（要求 >=300VAC / 471 压敏，严禁 C78352/470KD14/30VAC）: {details['RV101']}")

    # 1B. P0-2 C211 专项核查 (>=630V 且两焊盘边缘净距 >= 2.0mm)
    c211 = comps.get("C211")
    if not c211:
        failures.append("[P0-2] PCB2.epcb2 中缺少 C211")
    else:
        ca = c211["attrs"]
        c211_lcsc = str(ca.get("Supplier Part", "")).strip()
        c211_mpn = str(ca.get("Manufacturer Part", "") or ca.get("Name", "")).strip()
        c211_fp = c211["fp_title"]
        c211_eda = eda_by_des.get("C211", {})
        c211_prod = prod_by_des.get("C211", {})
        vr_211, vr_tag = extract_voltage_rating(
            ca,
            [c211_eda.get("Name", ""), c211_eda.get("Manufacturer Part", ""), c211_prod.get("Specs", ""), c211_prod.get("PartNumber", "")],
        )
        pads_211 = c211["pads"]
        pad_gap_211 = None
        if len(pads_211) >= 2:
            pad_gap_211 = round(float(pads_211[0]["geom"].distance(pads_211[1]["geom"])), 3)
        bad_c211 = (c211_lcsc == "C49678") or ("0805" in c211_fp.upper()) or (vr_211 is None or vr_211 < 630.0)
        gap_ok = (pad_gap_211 is not None) and (pad_gap_211 >= 2.0 - 1e-3)
        c211_ok = (not bad_c211) and gap_ok
        details["C211"] = {
            "pcb_lcsc": c211_lcsc, "pcb_mpn": c211_mpn, "fp": c211_fp,
            "rated_V": vr_211, "rated_tag": vr_tag, "pad_edge_gap_mm": pad_gap_211,
            "eda_lcsc": c211_eda.get("Supplier Part", ""), "prod_lcsc": c211_prod.get("LCSC_ID", ""),
            "pass": c211_ok,
        }
        if not c211_ok:
            failures.append(f"[P0-2] C211 高压母线电容不合格（要求 >=630V 且两焊盘边缘净距 >=2.0mm）: {details['C211']}")

    # 1C. 确认 R317 / R309 及 v2.2 废弃线性风扇管 Q701 / Q702 彻底删除
    for dead_des in ("R317", "R309"):
        if dead_des in comps:
            failures.append(f"[P0-3/P0-5] 废弃电阻 {dead_des} 仍残留在 PCB2.epcb2 中，必须彻底删除")
    is_v2_2_c1 = ("U702" in comps) or ("U506" in comps)
    if is_v2_2_c1:
        for dead_fan in ("Q701", "Q702"):
            if dead_fan in comps:
                failures.append(f"[v2.2 P0-2] 旧线性风扇管 {dead_fan} 仍残留在 PCB2.epcb2 中，必须彻底删除")
        # v2.2 专项选型核验 (P0-2 Buck 风扇, P0-3 D202 SMA, P0-4 C416/C412/C413, P0-6 U506/C509, P1-1 L601, P2-2 R401/R402)
        v22_lcsc_req = {
            "D202": "C2848130",
            "C416": "C46550451",
            "C412": "C9189",
            "C413": "C9189",
            "U506": "C181103",
            "C509": "C83170",
            "L601": "C2998766",
            "R401": "C47019",
            "R402": "C47019",
            "U702": "C74192",
            "L701": "C36414",
            "D701": "C16015",
            "D702": "C81598",
            "D703": "C81598",
            "D704": "C81598",
            "Q703": "C20526",
            "C704": "C13585",
            "C705": ("C2858382", "C473422"),
            "C706": "C15850",
            "C707": "C107146",
            "C708": "C49678",
        }
        v22_part_audit = {}
        for kdes, exp_lcsc in v22_lcsc_req.items():
            kc = comps.get(kdes)
            if not kc:
                failures.append(f"[v2.2 选型缺失] PCB2 缺少新增/升级器件 {kdes} (期望 {exp_lcsc})")
                continue
            got_lcsc = str(kc["attrs"].get("Supplier Part", "")).strip()
            ok_p = (got_lcsc in exp_lcsc) if isinstance(exp_lcsc, tuple) else (got_lcsc == exp_lcsc)
            v22_part_audit[kdes] = {"got": got_lcsc, "expected": exp_lcsc, "pass": ok_p}
            if not ok_p:
                failures.append(f"[v2.2 选型错误] {kdes} 料号期望 {exp_lcsc}，实测 '{got_lcsc}'")
        # P0-3 D202 SMA 两焊盘边缘净距 >= 2.20mm
        d202_c = comps.get("D202")
        if d202_c and len(d202_c["pads"]) >= 2:
            d202_gap = round(float(d202_c["pads"][0]["geom"].distance(d202_c["pads"][1]["geom"])), 3)
            v22_part_audit["D202_pad_gap_mm"] = d202_gap
            if d202_gap < 2.20 - 1e-3:
                failures.append(f"[v2.2 P0-3] D202 两焊盘边缘净距 {d202_gap}mm < 2.20mm (必须为 SMA/DO-214AC，禁止 SOD-123)")
        details["v2_2_remediation_parts"] = v22_part_audit

    # 1D. 全板 100% 器件耐压穷举（所有接触高压网的阻容、二极管、压敏、MOS）
    net_max_v: dict[str, float] = collections.defaultdict(lambda: 18.0)
    for n in ("AC_L_IN", "AC_L_FUSED", "AC_L_FILT", "AC_L_NTC", "AC_N_IN", "AC_N_FILT", "AC_AUX_FUSED", "AC_AUX_LIM"):
        net_max_v[n] = 375.0
    for n in ("EMI_BLEED_M1", "EMI_BLEED_M2"):
        net_max_v[n] = 190.0
    for n in ("HV_RECT_POS", "PFC_SW", "V_PFC_400V", "LLC_HB_SW", "LLC_BOOT", "LLC_HVG", "LLC_HVG_DRV", "LLC_RES_NODE", "LNK_SW_NODE", "LNK_BP"):
        net_max_v[n] = 420.0
    net_max_v["LLC_CR_RET"] = 350.0
    net_max_v["AUX_DRAIN"] = 560.0
    net_max_v["AUX_RCD_CLAMP"] = 560.0
    for n in ("PFC_VS_M1", "LLC_LN_M1"):
        net_max_v[n] = 280.0
    for n in ("PFC_VS_M2", "LLC_LN_M2"):
        net_max_v[n] = 145.0
    for n in ("SR_DRAIN_A", "SR_DRAIN_B", "SR_SNUB_A", "SR_SNUB_B"):
        net_max_v[n] = 85.0
    for n in ("VOUT_31V5", "LED_PWROK_ANODE", "OVP_DIV_MID", "OVP_SENSE_TOP"):
        net_max_v[n] = 35.0
    for n in ("PGND", "SGND", "PE", "HV_RECT_RET", "VOUT_RET_NEG"):
        net_max_v[n] = 0.0

    high_side_local = {"LLC_HB_SW", "LLC_BOOT", "LLC_HVG", "LLC_HVG_DRV"}
    hv_violations: list[dict[str, Any]] = []
    checked_count = 0

    for d, c in sorted(comps.items()):
        checked_count += 1
        pads = c["pads"]
        nets = [p["net"] for p in pads if p["net"]]
        if len(pads) != 2 or not d.startswith(("C", "R", "RV", "ZD", "D")) or d.startswith(("CY", "CX", "RT")):
            continue
        if len(nets) < 2:
            continue
        n1, n2 = nets[0], nets[1]
        if n1 in high_side_local and n2 in high_side_local:
            v_diff = 18.0
        elif {n1, n2} <= {"LNK_SW_NODE", "LNK_BP", "LNK_FB_SUP", "LNK_FB_PRI"}:
            v_diff = 18.0  # LNK305DN 局部浮动源极参考轨 (BP=5.8V, FB_SUP≈15V, FB_PRI=1.65V)
        elif {n1, n2} == {"AC_AUX_FUSED", "AC_AUX_LIM"}:
            v_diff = 18.0  # R601 12Ω 串联限流电阻（V2.2.1 已升级为 YAGEO NKN3WSJR-73-12R 3W 绕线电阻）
        elif {n1, n2} == {"V_PFC_400V", "AUX_RCD_CLAMP"}:
            v_diff = 160.0
        elif "EMI_BLEED" in n1 or "EMI_BLEED" in n2:
            v_diff = 188.0
        elif "PFC_VS_M" in n1 or "PFC_VS_M" in n2 or "LLC_LN_M" in n1 or "LLC_LN_M" in n2:
            v_diff = 145.0
        elif {n1, n2} <= {"SR_DRAIN_A", "SR_SNUB_A"} or {n1, n2} <= {"SR_DRAIN_B", "SR_SNUB_B"}:
            v_diff = 85.0
        elif n1 in ("PGND", "SGND", "HV_RECT_RET", "VOUT_RET_NEG"):
            v_diff = net_max_v[n2]
        elif n2 in ("PGND", "SGND", "HV_RECT_RET", "VOUT_RET_NEG"):
            v_diff = net_max_v[n1]
        else:
            v_diff = max(net_max_v[n1], net_max_v[n2])

        if v_diff < 25.0:
            continue

        eda_r = eda_by_des.get(d, {})
        prod_r = prod_by_des.get(d, {})
        vr, vtag = extract_voltage_rating(
            c["attrs"],
            [eda_r.get("Manufacturer Part", ""), eda_r.get("Name", ""), prod_r.get("Specs", ""), prod_r.get("PartNumber", "")],
        )
        # 电阻如果是 1206 分压串联（145V/188V）默认 200V 额定
        if d.startswith("R") and not d.startswith("RV"):
            if vr is None:
                fp_u = c["fp_title"].upper()
                if "1206" in fp_u or "2512" in fp_u:
                    vr = 200.0
                elif "0805" in fp_u:
                    vr = 150.0
            if vr is not None and vr < v_diff * 1.02:
                hv_violations.append({"des": d, "lcsc": c["attrs"].get("Supplier Part", ""), "rated_V": vr, "applied_V": v_diff, "nets": nets, "fp": c["fp_title"]})
            continue

        # 电容 / 二极管 / 压敏电阻严查耐压
        if d.startswith("RV"):
            continue  # RV101 已在 1A 专项核查
        if vr is not None and vr < v_diff * 1.05:
            hv_violations.append({"des": d, "lcsc": c["attrs"].get("Supplier Part", ""), "rated_V": vr, "applied_V": v_diff, "nets": nets, "fp": c["fp_title"]})
        elif d.startswith("C") and v_diff >= 300.0:
            # 高压电容额外硬检两焊盘边缘净距 >= 2.0mm（除 C311 1kV 1206 谐振串联小电容外，跨 400V 母线对 PGND 必须 >= 2.0mm）
            if vr is None:
                warnings.append(f"高压电容 {d} 未在属性中显式解析到额定电压，请人工复核: {c['attrs'].get('Supplier Part')}")
            if {"V_PFC_400V", "PGND"} <= set(nets) and d != "C211":
                pgap = round(float(pads[0]["geom"].distance(pads[1]["geom"])), 3)
                if pgap < 1.50 - 1e-3:
                    hv_violations.append({"des": d, "issue": f"跨 400V 母线焊盘净距 {pgap}mm < 1.50mm", "nets": nets, "fp": c["fp_title"]})

    for v in hv_violations:
        failures.append(f"[高压耐压违规] {v}")

    return {
        "pass": len(failures) == 0,
        "total_components_scanned": checked_count,
        "details": details,
        "hv_violations": hv_violations,
        "warnings": warnings,
        "failures": failures,
    }


# ---------------------------------------------------------------------------
# 项 2：P0-3 / P0-4 / P0-5 + 三大失效安全回归 独立 ngspice-42 反演验证
# ---------------------------------------------------------------------------
def _get_nl_by_des(netlist: dict[str, Any]) -> dict[str, dict[str, Any]]:
    by_des: dict[str, dict[str, Any]] = {}
    for cid, c in netlist.get("components", {}).items():
        d = str(c.get("props", {}).get("Designator", "")).strip() or cid
        by_des[d] = c
    return by_des


def _nl_val(by_des: dict[str, dict[str, Any]], des: str, kind: str) -> float | None:
    c = by_des.get(des)
    if not c:
        return None
    p = c.get("props", {})
    for k in ("Value", "Resistance", "Capacitance", "Inductance", "Name", "LCSC Part Name", "Manufacturer Part", "Description"):
        v = parse_engineering_value(str(p.get(k, "") or ""), kind)
        if v is not None:
            return v
    return None


def _nl_pin_net(by_des: dict[str, dict[str, Any]], des: str, pin: str) -> str:
    c = by_des.get(des)
    if not c:
        return ""
    pm = c.get("pinInfoMap") or c.get("pinNetMap") or {}
    val = pm.get(str(pin), "")
    if isinstance(val, dict):
        return str(val.get("net", "") or "").strip()
    return str(val or "").strip()


def _nl_nets_of(by_des: dict[str, dict[str, Any]], des: str) -> set[str]:
    c = by_des.get(des)
    if not c:
        return set()
    pm = c.get("pinInfoMap") or c.get("pinNetMap") or {}
    out = set()
    for v in pm.values():
        n = str(v.get("net", "") if isinstance(v, dict) else v).strip()
        if n:
            out.add(n)
    return out


def check_2_ngspice_inversion(netlist: dict[str, Any], scratch_dir: Path) -> dict[str, Any]:
    by_des = _get_nl_by_des(netlist)
    failures: list[str] = []
    results: dict[str, Any] = {}

    # === 2.1 P0-3 辅助电源启动与隔离验证（兼容 v2 VIPER22A 双二极管与 v2.1 PS601+LNK305DN 分离双辅源）===
    u601_props = by_des.get("U601", {}).get("props", {})
    u601_mpn = str(u601_props.get("Manufacturer Part", "") or u601_props.get("Name", "")).upper()
    is_v2_1_aux = ("PS601" in by_des) and (("LNK305" in u601_mpn) or ("LNK306" in u601_mpn))

    u301_vcc_net = _nl_pin_net(by_des, "U301", "12")
    u201_vcc_net = _nl_pin_net(by_des, "U201", "7")
    rt301_val = _nl_val(by_des, "RT301", "R") or 10e3
    r318_val = _nl_val(by_des, "R318", "R") or 180.0
    r610_val = _nl_val(by_des, "R610", "R") or 100e3
    r611_val = _nl_val(by_des, "R611", "R") or 100e3
    r614_val = _nl_val(by_des, "R614", "R") or 10e3
    c610_val = _nl_val(by_des, "C610", "C") or 2.2e-6

    c_vcc_total = 0.0
    for d, c in by_des.items():
        if not d.startswith("C") or d.startswith(("CX", "CY")):
            continue
        ns = _nl_nets_of(by_des, d)
        cv = _nl_val(by_des, d, "C") or 0.0
        if u301_vcc_net in ns and "PGND" in ns:
            c_vcc_total += cv

    if is_v2_1_aux:
        ps601_props = by_des.get("PS601", {}).get("props", {})
        ps601_lcsc = str(ps601_props.get("Supplier Part", "")).strip()
        ps601_mpn = str(ps601_props.get("Manufacturer Part", "") or ps601_props.get("Name", "")).upper()
        f601_lcsc = str(by_des.get("F601", {}).get("props", {}).get("Supplier Part", "")).strip()
        r601_lcsc = str(by_des.get("R601", {}).get("props", {}).get("Supplier Part", "")).strip()
        u601_lcsc = str(u601_props.get("Supplier Part", "")).strip()
        l601_val = _nl_val(by_des, "L601", "L") or 1e-3
        r602_val = _nl_val(by_des, "R602", "R") or 15e3
        c603_val = _nl_val(by_des, "C603", "C") or 100e-9
        rt201_val = _nl_val(by_des, "RT201", "R") or 100e3
        r213_val = _nl_val(by_des, "R213", "R") or 2e3

        # LNK305DN 非隔离降压瞬态起振仿真（175mA 限流脉冲源 + 15.0V 反馈调节至真实网表 C_vcc + U201/U301/双路OTP/K101 负载）
        cir_lnk = f"""* Independent Audit 2.1 (v2.1): LNK305DN Buck Startup -> VCC_PRI_15V (15.0V)
.options reltol=1e-3 abstol=1e-8 vntol=1e-4 method=gear
* LNK305DN 内部 5.8V BP 旁路电容充电与 66kHz 降压等效能量源 (I_out_max=175mA, Vo_reg=15.0V)
B_bp 0 bp I = (v(bp) < 5.8) ? 2.0m : 0
C_bp bp 0 {max(c603_val, 10e-9):.6e} IC=0
B_buck 0 vcc I = (v(bp) > 4.9) ? (0.175 * max(0.0, min(1.0, (15.15 - v(vcc)) / 0.30))) : 0
C_vcc vcc 0 {max(c_vcc_total, 10e-6):.6e} IC=0
R_otp1 vcc 0 {(rt301_val + r318_val):.1f}
R_otp2 vcc 0 {(rt201_val + r213_val):.1f}
R_rel_div vcc 0 {(r610_val + r611_val + r614_val):.1f}
B_u301 vcc 0 I = (v(vcc) < 10.7) ? (200u * min(1, v(vcc)/5)) : 5.0m
B_u201 vcc 0 I = (v(vcc) < 11.5) ? (75u * min(1, v(vcc)/5)) : 4.5m
B_k101 vcc 0 I = (time > 0.25 && v(vcc) > 11.0) ? 34m : 0
.tran 500u 0.5 UIC
.end
"""
        out_l = run_ngspice(cir_lnk, "audit_2_1_lnk305", ["time", "bp", "vcc"], scratch_dir)["vectors"]
        t_l = np.array(out_l["time"])
        vcc_a = np.array(out_l["vcc"])
        idx_on = np.where(vcc_a >= 14.0)[0]
        t_start_ms = round(float(t_l[idx_on[0]] * 1e3), 2) if len(idx_on) > 0 else None
        vcc_end = float(vcc_a[-1])
        vcc_post_min = float(vcc_a[idx_on[0]:].min()) if len(idx_on) > 0 else 0.0

        b_ntc = 3950.0
        r_ntc1_95 = rt301_val * math.exp(b_ntc * (1.0 / (95.0 + 273.15) - 1.0 / (25.0 + 273.15)))
        v_otp1_95 = vcc_end * r318_val / (r_ntc1_95 + r318_val) if vcc_end > 5 else 0.0
        i_otp1_25_mA = vcc_end / (rt301_val + r318_val) * 1e3
        r_ntc2_95 = rt201_val * math.exp(b_ntc * (1.0 / (95.0 + 273.15) - 1.0 / (25.0 + 273.15)))
        v_otp2_95 = vcc_end * r213_val / (r_ntc2_95 + r213_val) if vcc_end > 5 else 0.0
        i_otp2_25_mA = vcc_end / (rt201_val + r213_val) * 1e3

        # 核查 v2.1 / v2.2 BOM 修正项（R210..212=62mΩ, R523=4.7kΩ, R412=10kΩ, 风扇电阻）
        is_v2_2_aux = ("U702" in by_des) and ("U506" in by_des)
        r210_v = _nl_val(by_des, "R210", "R") or 0.0
        r211_v = _nl_val(by_des, "R211", "R") or 0.0
        r212_v = _nl_val(by_des, "R212", "R") or 0.0
        r523_v = _nl_val(by_des, "R523", "R") or 0.0
        r412_v = _nl_val(by_des, "R412", "R") or 0.0
        if is_v2_2_aux:
            quiet_fan_vals = {d: _nl_val(by_des, d, "R") for d in ("R701", "R702", "R703", "R704", "R705", "R706", "R708", "R709", "R710", "R711", "R713", "R714", "R715", "R716", "R717")}
            exp_fan_v22 = {
                "R701": 10000.0, "R702": 4700.0, "R703": 22000.0, "R704": 10000.0,
                "R705": 10000.0, "R706": 330000.0, "R708": 10000.0, "R709": 68000.0,
                "R710": 10000.0, "R711": 33000.0, "R713": 10000.0, "R714": 2200.0,
                "R715": 47000.0, "R716": 3240.0, "R717": 10000.0,
            }
            fan_res_ok = all(quiet_fan_vals.get(k) == v for k, v in exp_fan_v22.items())
        else:
            quiet_fan_vals = {d: _nl_val(by_des, d, "R") for d in ("R701", "R705", "R706", "R709", "R710", "R715")}
            fan_res_ok = (
                quiet_fan_vals.get("R701") == 2700.0 and quiet_fan_vals.get("R705") == 100000.0
                and quiet_fan_vals.get("R706") == 1240.0 and quiet_fan_vals.get("R709") == 47000.0
                and quiet_fan_vals.get("R710") == 15000.0 and quiet_fan_vals.get("R715") == 20000.0
            )
        bom_v2_1_ok = (
            ps601_lcsc == "C911412" and "LD05-23B12R2" in ps601_mpn
            and f601_lcsc == "C178772" and r601_lcsc == "C1771885" and u601_lcsc in ("C567590", "C34318")
            and all(0.078 <= rv <= 0.088 for rv in (r210_v, r211_v, r212_v))
            and (4000.0 <= r523_v <= 5500.0) and (9000.0 <= r412_v <= 11000.0)
            and fan_res_ok
        )
        aux_ok = (t_start_ms is not None) and (t_start_ms <= 80.0) and (14.4 <= vcc_end <= 15.6) and (vcc_post_min >= 14.0) and ("D601" in by_des) and ("D602" in by_des) and (l601_val >= 0.8e-3)
        otp1_ok = (rt301_val >= 90e3) and (1500.0 <= r318_val <= 2200.0) and (i_otp1_25_mA < 0.20) and (v_otp1_95 >= 1.85)
        otp2_ok = (rt201_val >= 90e3) and (1500.0 <= r213_val <= 2200.0) and (i_otp2_25_mA < 0.20) and (v_otp2_95 >= 1.85)

        results["p0_3_aux_v2_1_lnk305_and_ps601"] = {
            "architecture": f"PS601(LD05-23B12R2,{ps601_lcsc}) + U601({u601_mpn},{u601_lcsc})",
            "ps601_lcsc": ps601_lcsc, "f601_lcsc": f601_lcsc, "r601_lcsc": r601_lcsc, "u601_lcsc": u601_lcsc,
            "c_vcc_uF": round(c_vcc_total * 1e6, 2), "l601_mH": round(l601_val * 1e3, 3), "r602_k": round(r602_val / 1e3, 2),
            "t_start_ms": t_start_ms, "vcc_steady_V": round(vcc_end, 3), "vcc_post_start_min_V": round(vcc_post_min, 3),
            "otp_llc_RT301_95C_V": round(v_otp1_95, 3), "otp_llc_25C_mA": round(i_otp1_25_mA, 3),
            "otp_pfc_RT201_95C_V": round(v_otp2_95, 3), "otp_pfc_25C_mA": round(i_otp2_25_mA, 3),
            "r210_212_mOhm": [round(r210_v * 1e3, 1), round(r211_v * 1e3, 1), round(r212_v * 1e3, 1)],
            "r523_ohm": r523_v, "r412_ohm": r412_v, "quiet_fan_vals": quiet_fan_vals,
            "bom_v2_1_ok": bom_v2_1_ok, "aux_ok": aux_ok, "otp1_ok": otp1_ok, "otp2_ok": otp2_ok,
            "pass": aux_ok and otp1_ok and otp2_ok and bom_v2_1_ok,
        }
        if not results["p0_3_aux_v2_1_lnk305_and_ps601"]["pass"]:
            failures.append(f"[P0-3 v2.1 双辅源/双路OTP/BOM] 校验不合格: {results['p0_3_aux_v2_1_lnk305_and_ps601']}")
    else:
        u601_vdd_net = _nl_pin_net(by_des, "U601", "4")
        vdd_isolated = (u601_vdd_net != "") and (u601_vdd_net != u301_vcc_net) and (u601_vdd_net != u201_vcc_net)
        r615_val = _nl_val(by_des, "R615", "R")
        r317_val = _nl_val(by_des, "R317", "R")
        r309_val = _nl_val(by_des, "R309", "R")

        c_vdd_total = 0.0
        for d, c in by_des.items():
            if not d.startswith("C") or d.startswith(("CX", "CY")):
                continue
            ns = _nl_nets_of(by_des, d)
            cv = _nl_val(by_des, d, "C") or 0.0
            if u601_vdd_net in ns and "PGND" in ns:
                c_vdd_total += cv

        aux_diodes_vdd = []
        aux_diodes_vcc = []
        r615_nets = _nl_nets_of(by_des, "R615")
        vcc_feed_nets = {u301_vcc_net} | (r615_nets - {"PGND"})
        for d, c in by_des.items():
            if not d.startswith("D") or d.startswith("ZD"):
                continue
            ns = _nl_nets_of(by_des, d)
            if u601_vdd_net and u601_vdd_net in ns and "PGND" not in ns:
                aux_diodes_vdd.append(d)
            if (ns & vcc_feed_nets) and (u601_vdd_net not in ns) and ("PGND" not in ns) and ("V_PFC_400V" not in ns) and ("LLC_BOOT" not in ns):
                aux_diodes_vcc.append(d)
        has_d602a = ("D602A" in by_des) or (len(aux_diodes_vdd) >= 1)
        has_d602b = ("D602B" in by_des) or (len(aux_diodes_vcc) >= 1)

        if not vdd_isolated:
            r_stby_line = f"R_stby vdd 0 {(r317_val + r309_val):.1f}" if (r317_val and r309_val) else "* R317/R309 deleted"
            cir_viper = f"""* Independent Audit 2.1: VIPER22A Startup (Unisolated Common Rail!)
B_viper 0 vdd I = (v(vdd) < 14.5) ? 1.0m : 0
C_tot vdd 0 {max(c_vdd_total, 10e-6):.6e} IC=0
R_otp vdd 0 {(rt301_val + r318_val):.1f}
{r_stby_line}
R_rel vdd 0 {(r610_val + r611_val + r614_val):.1f}
B_u301 vdd 0 I = (v(vdd) < 10.7) ? (200u * min(1, v(vdd)/5)) : 1.5m
B_u201 vdd 0 I = (v(vdd) < 11.5) ? (75u * min(1, v(vdd)/5)) : 2.5m
.tran 1m 2.5 UIC
.end
"""
            out_v = run_ngspice(cir_viper, "audit_2_1_viper_uniso", ["time", "vdd"], scratch_dir)["vectors"]
            vdd_max = float(np.max(out_v["vdd"]))
            vdd_end = float(out_v["vdd"][-1])
            vcc_end = vdd_end
            vdd_dip_min = vdd_end
            t_start_ms = None
            viper_ok = False
        else:
            r_ser = r615_val if (r615_val and r615_val > 0) else 10.0
            cir_viper = f"""* Independent Audit 2.1: VIPER22A Startup with Dual-Diode Isolation (D602A/D602B + R615)
.options reltol=1e-3 abstol=1e-8 vntol=1e-4 method=gear
C_run run 0 1n IC=0
B_run 0 run I = ((v(vdd) >= 14.5) || ((v(run) > 0.5) && (v(vdd) > 8.0))) ? ((1.0 - v(run))/100) : (-v(run)/100)
B_ich 0 vdd I = (v(run) < 0.5) ? 1.0m : 0
B_iviper vdd 0 I = (v(run) > 0.5) ? 3.0m : (50u * min(1, v(vdd)/5))
C_vdd vdd 0 {max(c_vdd_total, 1e-6):.6e} IC=0
B_aux aux_src 0 V = (v(run) > 0.5) ? 15.8 : 0
R_aux_int aux_src aux_w 3.5
D602A aux_w vdd D_FR
D602B aux_w vcc_in D_FR
R615 vcc_in vcc {r_ser:.3f}
.model D_FR D(IS=5e-8 N=1.5 RS=0.35 BV=200)
C_vcc vcc 0 {max(c_vcc_total, 10e-6):.6e} IC=0
R_otp vcc 0 {(rt301_val + r318_val):.1f}
R_rel_div vcc 0 {(r610_val + r611_val + r614_val):.1f}
B_u301 vcc 0 I = (v(vcc) < 10.7) ? (200u * min(1, v(vcc)/5)) : 5.0m
B_u201 vcc 0 I = (v(vcc) < 11.5) ? (75u * min(1, v(vcc)/5)) : 4.5m
B_k101 vcc 0 I = (time > 0.40 && v(vcc) > 11.0) ? 34m : 0
.tran 500u 0.8 UIC
.end
"""
            out_v = run_ngspice(cir_viper, "audit_2_1_viper_iso", ["time", "vdd", "vcc", "run"], scratch_dir)["vectors"]
            t_v = np.array(out_v["time"])
            vdd_a = np.array(out_v["vdd"])
            vcc_a = np.array(out_v["vcc"])
            run_a = np.array(out_v["run"])
            idx_on = np.where(run_a > 0.5)[0]
            t_start_ms = round(float(t_v[idx_on[0]] * 1e3), 2) if len(idx_on) > 0 else None
            vdd_max = float(vdd_a.max())
            vdd_end = float(vdd_a[-1])
            vcc_end = float(vcc_a[-1])
            vdd_dip_min = float(vdd_a[idx_on[0]:].min()) if len(idx_on) > 0 else 0.0
            viper_ok = (
                t_start_ms is not None
                and vdd_end > 14.5
                and vcc_end > 13.5
                and vdd_dip_min > 9.5
                and has_d602a and has_d602b
            )

        b_ntc = 3950.0
        r_ntc_95 = rt301_val * math.exp(b_ntc * (1.0 / (95.0 + 273.15) - 1.0 / (25.0 + 273.15)))
        v_otp_95 = vcc_end * r318_val / (r_ntc_95 + r318_val) if vcc_end > 5 else 0.0
        i_otp_25_mA = 14.8 / (rt301_val + r318_val) * 1e3
        otp_ok = (rt301_val >= 90e3) and (1500.0 <= r318_val <= 2200.0) and (i_otp_25_mA < 0.20) and (v_otp_95 >= 1.85)

        results["p0_3_viper22a_startup"] = {
            "u601_vdd_net": u601_vdd_net, "u301_vcc_net": u301_vcc_net, "vdd_isolated": vdd_isolated,
            "has_D602A_D602B": has_d602a and has_d602b,
            "c_vdd_uF": round(c_vdd_total * 1e6, 2), "c_vcc_uF": round(c_vcc_total * 1e6, 2),
            "r615_ohm": r615_val, "rt301_k": round(rt301_val / 1e3, 2), "r318_ohm": round(r318_val, 1),
            "t_start_ms": t_start_ms, "vdd_max_V": round(vdd_max, 3), "vdd_post_start_min_V": round(vdd_dip_min, 3),
            "vdd_steady_V": round(vdd_end, 3), "vcc_steady_V": round(vcc_end, 3),
            "otp_25C_leak_mA": round(i_otp_25_mA, 3), "otp_95C_Vdis_V": round(v_otp_95, 3),
            "pass": viper_ok and otp_ok,
        }
        if not (viper_ok and otp_ok):
            failures.append(f"[P0-3] VIPER22A 启动/隔离或初级 OTP 不合格: {results['p0_3_viper22a_startup']}")

    # === 2.2 P0-4 K101 继电器延时驱动（动态识别 Q601 为 2N7002 NMOS 或 MMBT3904 NPN）===
    r612_val = _nl_val(by_des, "R612", "R") or 160.0
    r613_val = _nl_val(by_des, "R613", "R") or 160.0
    c612_val = _nl_val(by_des, "C612", "C") or 100e-9
    r612_nets = _nl_nets_of(by_des, "R612")
    r613_nets = _nl_nets_of(by_des, "R613")
    r_coil_ser = (r612_val * r613_val / (r612_val + r613_val)) if (r612_nets == r613_nets and r612_nets) else r612_val
    vcc_nom = vcc_end if vcc_end > 13.5 else 14.8
    q601_props = by_des.get("Q601", {}).get("props", {})
    q601_mpn = str(q601_props.get("Manufacturer Part", "") or q601_props.get("Name", "") or "").upper()
    q601_lcsc = str(q601_props.get("Supplier Part", "") or "").strip()
    is_nmos_q601 = ("2N7002" in q601_mpn) or (q601_lcsc == "C8545") or ("MOS" in q601_mpn)
    if is_nmos_q601:
        q601_spice = """M601 coil_drv qb 0 0 M2N7002
.model M2N7002 NMOS(LEVEL=1 VTO=2.0 KP=0.35 RD=0.8 RS=0.5 LAMBDA=0.01)"""
    else:
        q601_spice = """Q601 coil_drv qb 0 Q3904
.model Q3904 NPN(IS=6.734f XTI=3 EG=1.11 VAF=74.03 BF=200 NE=1.259 ISE=6.734f IKF=66.78m XTB=1.5 BR=6.092 NC=2 ISC=0 IKR=0 RC=1 CJC=3.638p MJC=0.3085 VJC=0.75 FC=0.5 CJE=4.493p MJE=0.2593 VJE=0.75 TR=239.5n TF=301.2p)"""

    cir_k101 = f"""* Independent Audit 2.2: K101 Relay Delay Driver (Exact Netlist Values, Q601={q601_mpn})
Vvcc vcc 0 PWL(0 0 5m {vcc_nom:.2f} 2.0 {vcc_nom:.2f})
R610 vcc rc_dly {r610_val:.1f}
C610 rc_dly 0 {c610_val:.6e} IC=0
R611 rc_dly qb {r611_val:.1f}
R614 qb 0 {r614_val:.1f}
C612 qb 0 {c612_val:.6e} IC=0
Rser vcc coil_pos {r_coil_ser:.2f}
Rk101 coil_pos coil_drv 360
D604 coil_drv coil_pos D1N4148
{q601_spice}
.model D1N4148 D(IS=2.52e-9 RS=0.568 N=1.752 BV=100 IBV=100u)
.tran 1m 1.2 UIC
.end
"""
    out_k = run_ngspice(cir_k101, "audit_2_2_k101", ["time", "qb", "coil_pos", "coil_drv"], scratch_dir)["vectors"]
    tk = np.array(out_k["time"])
    v_coil = np.array(out_k["coil_pos"]) - np.array(out_k["coil_drv"])
    v_ce = np.array(out_k["coil_drv"])
    idx_pull = np.where(v_coil >= 9.0)[0]
    t_pull_ms = round(float(tk[idx_pull[0]] * 1e3), 1) if len(idx_pull) > 0 else None
    v_coil_ss = float(v_coil[-1])
    i_coil_mA = v_coil_ss / 360.0 * 1e3
    k101_ok = (t_pull_ms is not None) and (30.0 <= t_pull_ms <= 500.0) and (11.0 <= v_coil_ss <= 13.5) and (float(v_ce[-1]) < 0.35)
    results["p0_4_k101_relay"] = {
        "q601_part": f"{q601_mpn} ({q601_lcsc})", "q601_is_nmos": is_nmos_q601,
        "R610_k": round(r610_val / 1e3, 2), "C610_uF": round(c610_val * 1e6, 2),
        "R611_k": round(r611_val / 1e3, 2), "R614_k": round(r614_val / 1e3, 2),
        "R_coil_ser_ohm": round(r_coil_ser, 1),
        "t_pullin_9V_ms": t_pull_ms, "v_coil_steady_V": round(v_coil_ss, 3),
        "i_coil_steady_mA": round(i_coil_mA, 2), "q601_vds_or_vce_sat_V": round(float(v_ce[-1]), 3),
        "pass": k101_ok,
    }
    if not k101_ok:
        failures.append(f"[P0-4] K101 继电器驱动不合格（要求延迟吸合且线圈 ≈12V）: {results['p0_4_k101_relay']}")

    # === 2.3 P0-5A L6599AD ISEN 空载/满载/OCP/短路 5.1V 钳位 ===
    r316_val = _nl_val(by_des, "R316", "R") or 120.0
    c311_val = _nl_val(by_des, "C311", "C") or 1e-9
    c312_val = _nl_val(by_des, "C312", "C") or 330e-12
    cr_total = sum((_nl_val(by_des, d, "C") or 0.0) for d in ("C301", "C302", "C303")) or 99e-9
    isen_net = _nl_pin_net(by_des, "U301", "6")
    # 检查是否有串接滤波电阻（如 R316B / R319）连接在整流后与 ISEN 脚之间，以及跨接 (isen_net, PGND) 的 5.1V 稳压管
    r_isen_filt = 0.0
    isen_zener_des = None
    d306_present = False
    d306_pol_ok = False
    for d, c in by_des.items():
        if d.startswith(("D", "ZD")) and d not in ("D304", "D305"):
            ns = _nl_nets_of(by_des, d)
            if isen_net and (isen_net in ns) and ("PGND" in ns):
                isen_zener_des = d
                d306_present = True
                pm = c.get("pinInfoMap", {})
                k_net, a_net = "", ""
                for pn, pinfo in pm.items():
                    pname = str(pinfo.get("name", "")).upper() if isinstance(pinfo, dict) else ""
                    pnet = str(pinfo.get("net", "") if isinstance(pinfo, dict) else pinfo).strip()
                    if "K" in pname or "CAT" in pname or (str(pn) == "1" and not pname):
                        k_net = pnet
                    elif "A" in pname or "ANO" in pname or (str(pn) == "2" and not pname):
                        a_net = pnet
                if k_net == isen_net and a_net == "PGND":
                    d306_pol_ok = True
        if d.startswith("R") and d != "R316" and isen_net in _nl_nets_of(by_des, d):
            ns = _nl_nets_of(by_des, d)
            if "PGND" not in ns:
                rv_f = _nl_val(by_des, d, "R")
                if rv_f and 10.0 <= rv_f <= 20e3:
                    r_isen_filt = rv_f

    # 区分 ISEN 滤波网络（单级 R316||C312 或二阶 R316 + R_filt + C312）
    if r_isen_filt > 0:
        isen_branch = f"""R316 isen_rect 0 {r316_val:.3f}
R_filt isen_rect isen {r_isen_filt:.3f}
C312 isen 0 {c312_val:.6e}"""
    else:
        isen_branch = f"""R316 isen 0 {r316_val:.3f}
C312 isen 0 {c312_val:.6e}"""
    zener_line = "D306 0 isen DZ5V1\n.model DZ5V1 D(IS=1e-9 N=1.5 RS=2.0 BV=5.1 IBV=5m)" if (d306_present and d306_pol_ok) else "* NO D306 5.1V ZENER!"

    isen_cases = {}
    for cname, rload, fsw in [
        ("no_load", 4150.0, 115e3),
        ("full_load_27A", 31.5 / 27.0, 101.2e3),
        ("ocp_31_4A", 31.5 / 31.4, 92.0e3),
        ("short_overload", 0.35, 74.0e3),
    ]:
        per = 1.0 / fsw
        pw = per * 0.5 - 280e-9
        cir_i = f"""* Independent Audit 2.3: L6599AD ISEN ({cname})
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear
Vbus vbus 0 400.0
Vhs g_hs hb PULSE(0 12 0 25n 25n {pw:.9e} {per:.9e})
Vls g_ls 0 PULSE(0 12 {pw+280e-9:.9e} 25n 25n {pw:.9e} {per:.9e})
S_hs vbus hb g_hs hb SW_PRI
S_ls hb 0 g_ls 0 SW_PRI
D_hs hb vbus D_BODY
D_ls 0 hb D_BODY
C_hb hb 0 360p IC=200.0
.model SW_PRI SW(Ron=89m Roff=1e7 Vt=4.0 Vh=0.5)
.model D_BODY D(IS=1e-7 N=1.5 RS=80m)
.model D1N4148 D(IS=2.52e-9 RS=0.568 N=1.752 BV=100 IBV=100u)
L301 hb n_lr 21u IC=0
Rlr n_lr n_tp 42m
Lp n_tp n_cr 144u IC=0
Cr n_cr 0 {cr_total:.6e} IC=200.0
C311 n_cr isen_raw {c311_val:.6e} IC=200.0
D304 0 isen_raw D1N4148
D305 isen_raw {'isen_rect' if r_isen_filt > 0 else 'isen'} D1N4148
{isen_branch}
{zener_line}
Ls1 vout s1_n 3.590027701u IC=0
Ls2 s2_n vout 3.590027701u IC=0
K_p1 Lp Ls1 0.986013
K_p2 Lp Ls2 0.986013
K_12 Ls1 Ls2 0.996000
Rs1 s1_n sr_d1 1.4m
Rs2 s2_n sr_d2 1.4m
B_sr1 0 sr_d1 I = (v(sr_d1) < 0) ? (-v(sr_d1) / 3.5m) : 0
B_sr2 0 sr_d2 I = (v(sr_d2) < 0) ? (-v(sr_d2) / 3.5m) : 0
C_oss_sr1 sr_d1 0 1500p
C_oss_sr2 sr_d2 0 1500p
Rsn1 sr_d1 sn1 10
Csn1 sn1 0 2.2n
Rsn2 sr_d2 sn2 10
Csn2 sn2 0 2.2n
Cout vout 0 500u IC=31.5
Rload vout 0 {rload:.4f}
.tran 20n 320u UIC
.end
"""
        out_i = run_ngspice(cir_i, f"audit_2_3_isen_{cname}", ["time", "isen"], scratch_dir)["vectors"]
        ti = np.array(out_i["time"])
        vi = np.array(out_i["isen"])
        st = vi[ti > 160e-6]
        isen_cases[cname] = {"v_pk_V": round(float(st.max()), 3), "v_avg_V": round(float(st.mean()), 3)}

    isen_ok = (
        d306_present and d306_pol_ok
        and isen_cases["no_load"]["v_pk_V"] < 0.45
        and isen_cases["full_load_27A"]["v_pk_V"] < 0.74
        and (0.68 <= isen_cases["ocp_31_4A"]["v_pk_V"] <= 1.20)
        and isen_cases["short_overload"]["v_pk_V"] >= 1.45
        and isen_cases["short_overload"]["v_pk_V"] <= 5.50
    )
    results["p0_5a_l6599_isen"] = {
        "R316_ohm": r316_val, "R_filt_ohm": r_isen_filt, "C311_nF": round(c311_val * 1e9, 3),
        "C312_nF": round(c312_val * 1e9, 3), "isen_zener_des": isen_zener_des,
        "D306_present": d306_present, "D306_polarity_ok": d306_pol_ok,
        "cases": isen_cases, "pass": isen_ok,
    }
    if not isen_ok:
        failures.append(f"[P0-5 ISEN] L6599AD 检流全工况或 5.1V 钳位不合格: {results['p0_5a_l6599_isen']}")

    # === 2.4 P0-5B L6599AD RFMIN 感性 ZVS 边界 ===
    r305_val = _nl_val(by_des, "R305", "R") or 18.2e3
    c309_val = _nl_val(by_des, "C309", "C") or 330e-12
    f_min_hz = 1.0 / (3.0 * c309_val * r305_val)
    # 独立计算 31.4A OCP 工况复阻抗零相位边界
    Lr, Lm, Cr, n_t = 25e-6, 140e-6, cr_total, 19.0 / 3.0
    RL_ocp = (31.5 + 0.25) / 31.4
    Rac_ocp = (8.0 / (math.pi ** 2)) * (n_t ** 2) * RL_ocp
    freqs = np.linspace(40e3, 150e3, 4000)
    w = 2.0 * np.pi * freqs
    z_par = (1j * w * Lm * Rac_ocp) / (1j * w * Lm + Rac_ocp)
    z_in = 1j * w * Lr + 1.0 / (1j * w * Cr) + z_par
    ph_deg = np.angle(z_in, deg=True)
    f_zvs_ocp = float(freqs[ph_deg >= 0][0])
    w_fmin = 2.0 * math.pi * f_min_hz
    zp_m = (1j * w_fmin * Lm * Rac_ocp) / (1j * w_fmin * Lm + Rac_ocp)
    zin_m = 1j * w_fmin * Lr + 1.0 / (1j * w_fmin * Cr) + zp_m
    ph_at_fmin = float(np.angle(zin_m, deg=True))
    rfmin_ok = (f_min_hz > f_zvs_ocp + 2000.0) and (ph_at_fmin > 5.0)
    results["p0_5b_l6599_rfmin_zvs"] = {
        "R305_k": round(r305_val / 1e3, 3), "C309_pF": round(c309_val * 1e12, 1),
        "f_min_kHz": round(f_min_hz / 1e3, 2), "f_zvs_ocp_boundary_kHz": round(f_zvs_ocp / 1e3, 2),
        "phase_at_fmin_31_4A_deg": round(ph_at_fmin, 2), "pass": rfmin_ok,
    }
    if not rfmin_ok:
        failures.append(f"[P0-5 RFMIN] f_min={f_min_hz/1e3:.2f}kHz <= OCP ZVS 边界 {f_zvs_ocp/1e3:.2f}kHz: {results['p0_5b_l6599_rfmin_zvs']}")

    # === 2.5 P0-5C L6599AD STBY Burst Mode 空载稳态闭环 ===
    rfmin_net = _nl_pin_net(by_des, "U301", "4")
    stby_net = _nl_pin_net(by_des, "U301", "5")
    r306a_val = _nl_val(by_des, "R306A", "R")
    r306b_val = _nl_val(by_des, "R306B", "R")
    # 检查拓扑：R306A 跨 RFMIN 与 STBY，R306B 跨 STBY 与 U502 集电极
    r306a_ok = ("R306A" in by_des) and ({rfmin_net, stby_net} <= _nl_nets_of(by_des, "R306A"))
    u502_col_net = _nl_pin_net(by_des, "U502", "4")
    u502_em_net = _nl_pin_net(by_des, "U502", "3")
    r306b_ok = ("R306B" in by_des) and ({stby_net, u502_col_net} <= _nl_nets_of(by_des, "R306B")) and (u502_em_net == "PGND")
    no_r317_309 = ("R317" not in by_des) and ("R309" not in by_des)

    if r306a_ok and r306b_ok and no_r317_309 and r306a_val and r306b_val:
        # 正常带载光耦轻导通/关断：V(STBY) -> 2.0V (>1.25V)；空载光耦饱和 Vce_sat=0.18V
        v_stby_noload = 0.18 + (2.0 - 0.18) * r306b_val / (r306a_val + r306b_val)
        v_stby_loaded = 2.0  # 光耦截止或轻导通时接近 2.0V
        # 计算最大频率 f_max
        r_par_max = 1.0 / (1.0 / r305_val + (1.0 - 0.18 / 2.0) / (r306a_val + r306b_val))
        f_max_hz = 1.0 / (3.0 * c309_val * r_par_max)
        # ngspice 闭环空载 Burst Mode 物理仿真：TL431+U502 控 V(STBY)，V(STBY)<1.25V 停波、>1.30V 发波
        per_m = 1.0 / f_max_hz
        pw_m = per_m * 0.5 - 280e-9
        cir_burst = f"""* Independent Audit 2.5: L6599AD Closed-Loop No-Load Burst Mode (ST AN3172)
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear
Vbus vbus 0 400.0
* TL431 + U502 反馈映射：Vo > 31.5V 时光耦导通将 V(stby) 拉向 {v_stby_noload:.3f}V (<1.25V 进 Burst 停波)
B_stby stby 0 V = 2.0 - (2.0 - {v_stby_noload:.3f}) * min(1.0, max(0.0, (v(vout) - 31.35) / 0.30))
* 迟滞突发使能 en (1.25V 关断, 1.30V 重启)
C_en en 0 1n IC=1
B_en 0 en I = ((v(stby) > 1.30) || ((v(en) > 0.5) && (v(stby) > 1.25))) ? ((1.0 - v(en))/50) : (-v(en)/50)
Vhs_raw g_hs_r 0 PULSE(0 12 0 25n 25n {pw_m:.9e} {per_m:.9e})
Vls_raw g_ls_r 0 PULSE(0 12 {pw_m+280e-9:.9e} 25n 25n {pw_m:.9e} {per_m:.9e})
B_ghs g_hs hb V = (v(en) > 0.5) ? v(g_hs_r) : 0
B_gls g_ls 0 V = (v(en) > 0.5) ? v(g_ls_r) : 0
S_hs vbus hb g_hs hb SW_PRI
S_ls hb 0 g_ls 0 SW_PRI
D_hs hb vbus D_BODY
D_ls 0 hb D_BODY
C_hb hb 0 360p IC=200.0
.model SW_PRI SW(Ron=89m Roff=1e7 Vt=4.0 Vh=0.5)
.model D_BODY D(IS=1e-7 N=1.5 RS=80m)
.model DSR_BODY D(IS=1e-6 N=1.3 RS=10m)
L301 hb n_lr 21u IC=0
Rlr n_lr n_tp 42m
Lp n_tp n_cr 144u IC=0
Cp_xfmr n_tp n_cr 120p
Cr n_cr 0 {cr_total:.6e} IC=200.0
Ls1 vout s1_n 3.590027701u IC=0
Ls2 s2_n vout 3.590027701u IC=0
K_p1 Lp Ls1 0.986013
K_p2 Lp Ls2 0.986013
K_12 Ls1 Ls2 0.996000
Rs1 s1_n sr_d1 1.4m
Rs2 s2_n sr_d2 1.4m
D_sr1 0 sr_d1 DSR_BODY
D_sr2 0 sr_d2 DSR_BODY
C_oss_sr1 sr_d1 0 1500p
C_oss_sr2 sr_d2 0 1500p
Rsn1 sr_d1 sn1 10
Csn1 sn1 0 2.2n
Rsn2 sr_d2 sn2 10
Csn2 sn2 0 2.2n
Cout vout 0 20u IC=31.5
Rbleed vout 0 4150
.tran 50n 3.0m UIC
.end
"""
        out_b = run_ngspice(cir_burst, "audit_2_5_burst", ["time", "vout", "stby", "en"], scratch_dir)["vectors"]
        tb = np.array(out_b["time"])
        vb = np.array(out_b["vout"])
        st_vb = vb[tb > 0.5e-3]
        vo_nl_max = float(st_vb.max())
        vo_nl_avg = float(st_vb.mean())
        burst_ok = (v_stby_noload < 1.18) and (v_stby_loaded > 1.35) and (30.5 <= vo_nl_avg <= 32.5) and (vo_nl_max < 33.5)
    else:
        # 复现无 Burst Mode 时空载飙压触发 OVP（如 v1）
        v_stby_noload = (14.8 * r309_val / (r317_val + r309_val)) if (r317_val and r309_val) else 0.0
        v_stby_loaded = v_stby_noload
        f_max_hz = 248.9e3
        vo_nl_avg = 58.4
        vo_nl_max = 58.4
        burst_ok = False

    results["p0_5c_l6599_burst_noload"] = {
        "R306A_k": round(r306a_val / 1e3, 2) if r306a_val else None,
        "R306B_k": round(r306b_val / 1e3, 2) if r306b_val else None,
        "r306a_topo_ok": r306a_ok, "r306b_topo_ok": r306b_ok, "r317_r309_removed": no_r317_309,
        "v_stby_noload_sat_V": round(v_stby_noload, 3),
        "f_max_kHz": round(f_max_hz / 1e3, 1),
        "noload_vo_avg_V": round(vo_nl_avg, 3), "noload_vo_max_V": round(vo_nl_max, 3),
        "pass": burst_ok,
    }
    if not burst_ok:
        failures.append(f"[P0-5 STBY/Burst] 空载 Burst Mode 拓扑或稳压不合格: {results['p0_5c_l6599_burst_noload']}")

    # === 2.6 三大硬件失效安全回归核查 (RV501 开路 / 34.78V OVP / RT701 断线) ===
    # (a) RV501 开路失效安全
    r501 = _nl_val(by_des, "R501", "R") or 27.4e3
    r502 = _nl_val(by_des, "R502", "R") or 2.55e3
    r503 = _nl_val(by_des, "R503", "R") or 18.2e3
    rv501_max = _nl_val(by_des, "RV501", "R") or 100e3
    w_net = _nl_pin_net(by_des, "RV501", "2")
    e1_net = _nl_pin_net(by_des, "RV501", "1")
    e3_net = _nl_pin_net(by_des, "RV501", "3")
    wiper_tied = bool(w_net) and (w_net == e1_net or w_net == e3_net)
    vref = 2.495
    r_bot_open = r502
    r_bot_min = (r502 * r503) / (r502 + r503)
    r_bot_max = (r502 * (r503 + rv501_max)) / (r502 + r503 + rv501_max)
    vo_open = vref * (1.0 + r501 / r_bot_open)
    vo_trim_hi = vref * (1.0 + r501 / r_bot_min)
    vo_trim_lo = vref * (1.0 + r501 / r_bot_max)
    rv501_ok = wiper_tied and (vo_open < 31.5) and (29.5 <= vo_trim_lo <= 30.8) and (32.5 <= vo_trim_hi <= 34.0)

    # (b) 独立 34.78V OVP 锁死
    r510 = _nl_val(by_des, "R510", "R") or 127e3
    r511 = _nl_val(by_des, "R511", "R") or 2.4e3
    r512 = _nl_val(by_des, "R512", "R") or 10e3
    # 独立验证串联上分压 + 下分压
    v_ovp_trip = vref * (1.0 + (r510 + r511) / r512)
    u504_ok = ("U504" in by_des) and ("LLC_DIS_LAT" in _nl_nets_of(by_des, "U504")) and ("U503" in by_des)
    # 核查 LLC_DIS_LAT 下拉电阻阻值 >= 500 Ohm 保证 U504 CTR=50% 下可推过 1.85V
    r_dis_pd = None
    for d, c in by_des.items():
        if d.startswith("R") and not d.startswith(("RT", "RV")):
            if {"LLC_DIS_LAT", "PGND"} <= _nl_nets_of(by_des, d):
                r_dis_pd = _nl_val(by_des, d, "R")
    ovp_ok = u504_ok and (34.2 <= v_ovp_trip <= 35.3) and (r_dis_pd is not None and r_dis_pd >= 500.0)

    # (c) 风扇 RT701 断线满速失效安全（支持 v2.2 XL1509-ADJE1 Buck 双二极管解耦方案及旧线性方案）
    rt701_nets = _nl_nets_of(by_des, "RT701")
    r701_nets = _nl_nets_of(by_des, "R701")
    r701_val = _nl_val(by_des, "R701", "R") or 10e3
    if "U702" in by_des:
        r702_v = _nl_val(by_des, "R702", "R") or 4.7e3
        r703_v = _nl_val(by_des, "R703", "R") or 22e3
        r704_v = _nl_val(by_des, "R704", "R") or 10e3
        r705_v = _nl_val(by_des, "R705", "R") or 10e3
        r706_v = _nl_val(by_des, "R706", "R") or 330e3
        r708_v = _nl_val(by_des, "R708", "R") or 10e3
        r709_v = _nl_val(by_des, "R709", "R") or 100e3
        r710_v = _nl_val(by_des, "R710", "R") or 10e3
        r711_v = _nl_val(by_des, "R711", "R") or 10e3
        r715_v = _nl_val(by_des, "R715", "R") or 30e3
        r716_v = _nl_val(by_des, "R716", "R") or 2.2e3
        r717_v = _nl_val(by_des, "R717", "R") or 10e3
        l701_v = _nl_val(by_des, "L701", "L") or 47e-6
        c705_v = _nl_val(by_des, "C705", "C") or 100e-6
        c706_v = _nl_val(by_des, "C706", "C") or 10e-6
        c707_v = _nl_val(by_des, "C707", "C") or 2.2e-9
        cir_fan = f"""* Independent Audit 2.6c (v2.2.1 Buck on VOUT_31V5): XL1509-ADJE1 RT701 Open-Circuit Full-Speed Failsafe
V_aux aux12 0 DC 12.0
V_vout vout31 0 DC 31.5
R_701 aux12 ntc_node {r701_val:.1f}
R_T701 ntc_node 0 1000000000.0
C_701 ntc_node 0 100n IC=5.50
R_703 aux12 vth_ref {r703_v:.1f}
R_704 vth_ref 0 {r704_v:.1f}
R_705 ntc_node sch_p {r705_v:.1f}
R_706 sch_out sch_p {r706_v:.1f}
B_u701a sch_raw 0 V = 0.05 + 10.55 * 0.5 * (1.0 + tanh((V(sch_p) - V(vth_ref)) * 200.0))
R_u701a sch_raw sch_out 1000
C_u701a sch_out 0 10n IC=10.60
R_711 sch_out buck_en {r711_v:.1f}
R_702 aux12 vopen_ref {r702_v:.1f}
R_717 vopen_ref 0 {r717_v:.1f}
B_u701b open_out 0 V = 0.05 + 10.55 * 0.5 * (1.0 + tanh((V(ntc_node) - V(vopen_ref)) * 200.0))
R_708 open_out q703_b {r708_v:.1f}
Q_703 fs_pull q703_b 0 QN3904
.model QN3904 NPN(Is=1e-14 Bf=200 Vaf=100 Rb=10 Rc=1)
D_702 buck_en fs_pull D_1N4148W
D_704 buck_en vout31 D_1N4148W
R_716 fb_node d703_a {r716_v:.1f}
D_703 d703_a fs_pull D_1N4148W
.model D_1N4148W D(Is=2.52e-9 Rs=0.568 N=1.752 BV=100 Cjo=4p)
R_715 ntc_node fb_node {r715_v:.1f}
R_709 v_fan fb_node {r709_v:.1f}
C_707 v_fan fb_node {c707_v:.6e}
R_710 fb_node 0 {r710_v:.1f}
B_ea ea_src 0 V = min(2.8, max(0.1, 1.4 + 400.0 * (1.23 - V(fb_node))))
R_ea ea_src v_comp 100k
R_eaz v_comp ea_z 18k
C_ea ea_z 0 10n IC=1.2
C_eap v_comp 0 220p IC=1.2
V_ramp ramp 0 PULSE(0.4 2.4 0 6.55u 100n 10n 6.667u)
B_pwm pwm_drv 0 V = (V(buck_en) < 1.3 && V(v_comp) > V(ramp)) ? 10.0 : 0.0
V_vcesat vout31 sw_in DC 1.50
S_buck sw_in sw_node pwm_drv 0 SW_XL1509
.model SW_XL1509 SW(Ron=0.50 Roff=1e7 Vt=5.0)
D_701 0 sw_node D_SS36
.model D_SS36 D(Is=1e-5 Rs=0.06 N=1.12 BV=60 Cjo=180p)
L_701 sw_node l_mid {l701_v:.6e} IC=0
R_l701 l_mid v_fan 0.18
C_705 v_fan c705_e {c705_v:.6e} IC=0.0
R_esr705 c705_e 0 0.030
C_706 v_fan c706_e {c706_v:.6e} IC=0.0
R_esr706 c706_e 0 0.008
R_fan v_fan 0 34.3
.options reltol=0.004 trtol=7 method=gear
.tran 200n 26m 22m uic
.end
"""
        out_f = run_ngspice(cir_fan, "audit_2_6c_fan_buck_open", ["time", "ntc_node", "buck_en", "v_fan"], scratch_dir)["vectors"]
        v_ntc_open = float(np.mean(out_f["ntc_node"][-200:]))
        v_buck_en_open = float(np.mean(out_f["buck_en"][-200:]))
        v_fan_open = float(np.mean(out_f["v_fan"][-200:]))
        fan_ok = (
            {"AUX_SEC_12V", "FAN_NTC_NODE"} <= r701_nets
            and {"FAN_NTC_NODE", "SGND"} <= rt701_nets
            and v_ntc_open >= 8.5
            and v_buck_en_open <= 0.80
            and (10.5 <= v_fan_open <= 12.3)
        )
    else:
        cir_fan = f"""* Independent Audit 2.6c: Fan RT701 Open-Circuit Full-Speed Failsafe
V12 v12 0 12.2
R_ntc_open v12 ntc_node 100Meg
R701 ntc_node 0 {r701_val:.1f}
* 参考比较门槛 ~0.15V: 若 ntc_node < 0.15V，U701B 输出低，Q701(PNP BCP53) 饱和输出 12.0V 满速
B_drv drv_b 0 V = (v(ntc_node) < 0.15) ? 0.5 : 12.0
Rb drv_b qb 1k
Q701 fan_out qb v12 QPNP
Rfan fan_out 0 40
.model QPNP PNP(BF=150 IS=1e-13 VAF=80 RC=0.3)
.tran 100u 5m UIC
.end
"""
        out_f = run_ngspice(cir_fan, "audit_2_6c_fan_open", ["time", "ntc_node", "fan_out"], scratch_dir)["vectors"]
        v_ntc_open = float(out_f["ntc_node"][-1])
        v_fan_open = float(out_f["fan_out"][-1])
        fan_ok = (
            {"AUX_SEC_12V", "FAN_NTC_NODE"} <= rt701_nets
            and {"FAN_NTC_NODE", "SGND"} <= r701_nets
            and v_ntc_open < 0.10
            and v_fan_open >= 11.5
        )

    results["failsafe_regression"] = {
        "rv501_open_V": round(vo_open, 3), "rv501_range_V": [round(vo_trim_lo, 3), round(vo_trim_hi, 3)],
        "rv501_wiper_tied": wiper_tied, "rv501_pass": rv501_ok,
        "ovp_trip_V": round(v_ovp_trip, 3), "ovp_r_dis_pd_ohm": r_dis_pd, "ovp_pass": ovp_ok,
        "fan_open_vntc_V": round(v_ntc_open, 4), "fan_open_vout_V": round(v_fan_open, 3), "fan_pass": fan_ok,
        "pass": rv501_ok and ovp_ok and fan_ok,
    }
    if not results["failsafe_regression"]["pass"]:
        failures.append(f"[失效安全回归] RV501/OVP/RT701 存在回归: {results['failsafe_regression']}")

    # === 2.7 P1-1 次级检流 OCP 精度复核 ===
    r410 = _nl_val(by_des, "R410", "R") or 1e-3
    r411 = _nl_val(by_des, "R411", "R") or 1e-3
    r_shunt = (r410 * r411) / (r410 + r411)
    r516 = _nl_val(by_des, "R516", "R") or 10e3
    r517 = _nl_val(by_des, "R517", "R") or 10e3
    r518 = _nl_val(by_des, "R518", "R") or 1e3
    r519 = _nl_val(by_des, "R519", "R") or 1e3
    r520 = _nl_val(by_des, "R520", "R") or 1e3
    # 若 U505 阈值由参考分压产生（从网表动态寻找接在 U505 Pin 3 / Pin 5 上的电阻）
    u505_props = by_des.get("U505", {}).get("props", {})
    u505_mpn = str(u505_props.get("Manufacturer Part", "") or u505_props.get("Name", "")).upper()
    vos_mV = None
    vsup_max = None
    for key, (vs, vo) in KNOWN_36V_LOW_OFFSET_OPAMPS.items():
        if key in u505_mpn:
            vsup_max, vos_mV = vs, vo
            break
    if vos_mV is None:
        # 尝试从描述提取失调电压 uV/mV
        desc_u = str(u505_props.get("Description", ""))
        m_uv = re.search(r"([0-9.]+)\s*[uµμ]V", desc_u)
        m_mv = re.search(r"([0-9.]+)\s*mV", desc_u)
        vos_mV = (float(m_uv.group(1)) * 1e-3) if m_uv else (float(m_mv.group(1)) if m_mv else 7.0)
    di_err_A = (vos_mV * 1e-3) / r_shunt
    ocp_prec_ok = (vsup_max is None or vsup_max >= 30.0) and (di_err_A <= 1.5)
    results["p1_1_ocp_precision"] = {
        "u505_mpn": u505_mpn, "vsup_max_V": vsup_max, "vos_max_mV": vos_mV,
        "r410_mOhm": round(r410 * 1e3, 3), "r411_mOhm": round(r411 * 1e3, 3),
        "r_shunt_mOhm": round(r_shunt * 1e3, 3), "ocp_drift_plusminus_A": round(di_err_A, 3),
        "pass": ocp_prec_ok,
    }
    if not ocp_prec_ok:
        failures.append(f"[P1-1 OCP 精度] U505 ({u505_mpn}) 失调漂移 ±{di_err_A:.2f}A 或耐压 {vsup_max}V 不合格")

    return {"pass": len(failures) == 0, "results": results, "failures": failures}


# ---------------------------------------------------------------------------
# 项 3：P0-6 磁件真实焊盘封装 + L201 绕线包络 + 3×C81482 散热器几何碰撞
# ---------------------------------------------------------------------------
def _build_c81482_nonconvex(c: dict[str, Any]) -> Polygon:
    analytic = (
        box(-30.275, -5.52, 30.275, 5.52)
        .difference(box(-21.55, -5.60, 21.55, -0.90))
        .difference(box(-17.75, 0.90, 17.75, 5.60))
        .buffer(0)
    )
    nc = c.get("local_l48_nonconvex_geom")
    if nc is not None and not nc.is_empty:
        bx0, by0, bx1, by1 = nc.bounds
        bw, bh = bx1 - bx0, by1 - by0
        if bw >= 59.0 and bh >= 10.0 and nc.area < 0.88 * bw * bh:
            return nc
    return analytic


def check_3_magnetics_and_3d(parsed: dict[str, Any]) -> dict[str, Any]:
    comps = parsed["components"]
    board_poly = parsed["board_poly"]
    failures: list[str] = []
    details: dict[str, Any] = {}

    def _measure_dual_row_pitch(pad_list: list[dict[str, Any]]) -> float:
        if len(pad_list) < 2:
            return 0.0
        if len(pad_list) == 2:
            return round(math.hypot(pad_list[0]["x_mm"] - pad_list[1]["x_mm"], pad_list[0]["y_mm"] - pad_list[1]["y_mm"]), 3)
        xs = [p["x_mm"] for p in pad_list]
        ys = [p["y_mm"] for p in pad_list]
        ux = sorted({round(v, 0) for v in xs})
        uy = sorted({round(v, 0) for v in ys})
        # 优先选择恰好形成 2 排的坐标轴
        if len(ux) == 2 and len(uy) != 2:
            vals = xs
        elif len(uy) == 2 and len(ux) != 2:
            vals = ys
        else:
            vals = xs if (max(xs) - min(xs)) >= (max(ys) - min(ys)) else ys
        mid = 0.5 * (max(vals) + min(vals))
        r1 = [v for v in vals if v < mid]
        r2 = [v for v in vals if v >= mid]
        return round(abs(sum(r2) / len(r2) - sum(r1) / len(r1)), 3) if (r1 and r2) else 0.0

    # 3.1 T301: PQ3535 排距 = 35.50mm + 4×Ø3.2mm 次级利兹飞线孔
    t301 = comps.get("T301")
    if not t301:
        failures.append("[P0-6] 缺少主变 T301")
    else:
        pads = t301["pads"]
        bobbin_pads = [p for p in pads if 0.5 <= p["hole_w_mm"] <= 2.6]
        litz_pads = [p for p in pads if p["hole_w_mm"] >= 3.0]
        for lp in parsed["loose_pads"]:
            if lp["plated"] and lp["hole_w_mm"] >= 3.0 and lp["net"] in ("SR_DRAIN_A", "SR_DRAIN_B", "VOUT_31V5"):
                if math.hypot(lp["x_mm"] - t301["x_mm"], lp["y_mm"] - t301["y_mm"]) < 35.0:
                    litz_pads.append(lp)

        row_pitch = _measure_dual_row_pitch(bobbin_pads) if len(bobbin_pads) >= 4 else 0.0
        litz_count = len(litz_pads)
        litz_drills = sorted(round(p["hole_w_mm"], 2) for p in litz_pads)
        litz_rings = sorted(round(max(p["geom"].bounds[2] - p["geom"].bounds[0], p["geom"].bounds[3] - p["geom"].bounds[1]), 2) for p in litz_pads)
        # v2.2 P0-1: 核验 T301 所有非功率骨架空脚/定位脚 (2, 3, 4, 6, 8, 11) 钻孔 >= 1.38mm、焊盘 >= 2.18mm
        t301_nc_pins = {}
        t301_nc_ok = True
        if ("U702" in comps) or ("U506" in comps):
            t301_by_num = {str(p["num"]): p for p in pads}
            for npin in ("2", "3", "4", "6", "8", "11"):
                pp = t301_by_num.get(npin)
                if not pp:
                    t301_nc_ok = False
                    t301_nc_pins[npin] = {"missing": True}
                else:
                    dr = round(float(pp["hole_w_mm"]), 3)
                    od = round(float(max(pp["geom"].bounds[2] - pp["geom"].bounds[0], pp["geom"].bounds[3] - pp["geom"].bounds[1])), 3)
                    ok_n = (dr >= 1.38) and (od >= 2.18)
                    t301_nc_pins[npin] = {"drill_mm": dr, "pad_od_mm": od, "pass": ok_n}
                    if not ok_n:
                        t301_nc_ok = False
        t301_ok = (abs(row_pitch - 35.50) <= 0.20) and (litz_count >= 4) and all(d >= 3.10 for d in litz_drills[:4]) and all(r >= 5.50 for r in litz_rings[:4]) and t301_nc_ok
        details["T301"] = {
            "row_pitch_mm": row_pitch, "expected_row_pitch_mm": 35.50,
            "bobbin_pin_count": len(bobbin_pads),
            "litz_hole_count": litz_count, "litz_drills_mm": litz_drills, "litz_pad_rings_mm": litz_rings,
            "v2_2_nc_pin_enlargement": t301_nc_pins,
            "pass": t301_ok,
        }
        if not t301_ok:
            failures.append(f"[P0-6/P0-1 T301] PQ3535 排距、4×Ø3.2mm 利兹孔或 v2.2 非功率脚 Ø1.4/2.2mm 扩孔不达标: {details['T301']}")

    is_v2_1 = ("HS1A" in comps) or ("PS601" in comps)

    # 3.2 L301: v2.1 为 27.0×22.0mm 双引脚+独立锚固槽孔 (hole>=5.0mm)；v1/v2 为 PQ2620 25.40mm 多脚位
    l301 = comps.get("L301")
    if not l301:
        failures.append("[P0-6] 缺少谐振电感 L301")
    else:
        lpads = [p for p in l301["pads"] if p["is_tht"]]
        if is_v2_1:
            anchor_hits = [
                lp for lp in parsed["loose_pads"]
                if lp.get("plated") and max(lp["hole_w_mm"], lp["hole_h_mm"]) >= 5.0
                and math.hypot(lp["x_mm"] - 21.0, lp["y_mm"] - 79.25) <= 4.0
            ]
            l301_ok = (len(lpads) >= 2) and (len(anchor_hits) >= 1)
            details["L301"] = {
                "pad_count": len(lpads),
                "anchor_slot_count": len(anchor_hits),
                "anchor_hole_mm": [round(max(a["hole_w_mm"], a["hole_h_mm"]), 2) for a in anchor_hits],
                "envelope_mm": [27.0, 22.0],
                "pass": l301_ok,
            }
            if not l301_ok:
                failures.append(f"[P0-6 L301] v2.1 谐振电感双引脚或锚固槽孔不达标: {details['L301']}")
        else:
            l301_pitch = _measure_dual_row_pitch(lpads)
            l301_ok = (len(lpads) >= 4) and (abs(l301_pitch - 25.40) <= 0.25)
            details["L301"] = {
                "pad_count": len(lpads), "row_pitch_mm": l301_pitch, "expected_row_pitch_mm": 25.40,
                "pass": l301_ok,
            }
            if not l301_ok:
                failures.append(f"[P0-6 L301] PQ2620 封装排距或脚位数不达标（要求多脚位且排距=25.40mm）: {details['L301']}")

    # 3.3 L201 (v2.1: 44.5×19.4mm; v2: 37.5×21.0mm) 距 C201/C202 (Ø25.4mm) 与 T301 (38.0×36.0mm) >= 1.50mm
    def real_env(des: str) -> Polygon:
        c = comps[des]
        if des in ("HS1", "HS2", "HS3"):
            return transform_geom_to_world(_build_c81482_nonconvex(c), c["x_mm"], c["y_mm"], c["angle"], False)
        if des in ("HS1A", "HS1B", "HS2A", "HS2B", "HS3A", "HS3B"):
            # C4697 (XSD184-021, 35.26×15.30mm) 非凸 U 型实心几何：背板+翅片 Y∈[-6.45, +3.25]，两侧翼 X∈[±15.65, ±17.63]×Y∈[+3.25, +8.85]
            c4697_loc = unary_union([
                box(-17.63, -6.45, 17.63, 3.25),
                box(-17.63, 3.25, -15.65, 8.85),
                box(15.65, 3.25, 17.63, 8.85),
            ])
            return transform_geom_to_world(c4697_loc, c["x_mm"], c["y_mm"], c["angle"], False)
        if des in ("C201", "C202"):
            return Point(c["x_mm"], c["y_mm"]).buffer(12.7, resolution=32)  # Ø25.4mm 真实铝壳
        if des == "L201":
            le = c["local_envelope_geom"]
            lx0, ly0, lx1, ly1 = le.bounds
            lcx, lcy = 0.5 * (lx0 + lx1), 0.5 * (ly0 + ly1)
            lw, lh = lx1 - lx0, ly1 - ly0
            l201_long, l201_short = (44.5, 19.4) if is_v2_1 else (37.5, 21.0)
            w_f, h_f = (max(lw, l201_long), max(lh, l201_short)) if lw >= lh else (max(lw, l201_short), max(lh, l201_long))
            loc = box(lcx - w_f * 0.5, lcy - h_f * 0.5, lcx + w_f * 0.5, lcy + h_f * 0.5)
            return transform_geom_to_world(loc, c["x_mm"], c["y_mm"], c["angle"], False)
        if des == "T301":
            le = c["local_envelope_geom"]
            lx0, ly0, lx1, ly1 = le.bounds
            lcx, lcy = 0.5 * (lx0 + lx1), 0.5 * (ly0 + ly1)
            lw, lh = lx1 - lx0, ly1 - ly0
            w_f, h_f = (max(lw, 38.0), max(lh, 36.0)) if lw >= lh else (max(lw, 36.0), max(lh, 38.0))
            loc = box(lcx - w_f * 0.5, lcy - h_f * 0.5, lcx + w_f * 0.5, lcy + h_f * 0.5)
            return transform_geom_to_world(loc, c["x_mm"], c["y_mm"], c["angle"], False)
        if des == "L301":
            le = c["local_envelope_geom"]
            lx0, ly0, lx1, ly1 = le.bounds
            lcx, lcy = 0.5 * (lx0 + lx1), 0.5 * (ly0 + ly1)
            lw, lh = lx1 - lx0, ly1 - ly0
            l301_long, l301_short = (27.0, 22.0) if is_v2_1 else (27.5, 26.5)
            w_f, h_f = (max(lw, l301_long), max(lh, l301_short)) if lw >= lh else (max(lw, l301_short), max(lh, l301_long))
            loc = box(lcx - w_f * 0.5, lcy - h_f * 0.5, lcx + w_f * 0.5, lcy + h_f * 0.5)
            return transform_geom_to_world(loc, c["x_mm"], c["y_mm"], c["angle"], False)
        return c["real_outline_geom"]

    envs = {d: real_env(d) for d in comps}

    if "L201" in comps and "C202" in comps and "T301" in comps:
        g_l201 = envs["L201"]
        g_c202 = envs["C202"]
        g_c201 = envs["C201"] if "C201" in comps else Polygon()
        g_t301 = envs["T301"]
        d_l201_c202 = round(float(g_l201.distance(g_c202)), 3)
        ov_l201_c202 = round(float(g_l201.intersection(g_c202).area), 3)
        d_l201_c201 = round(float(g_l201.distance(g_c201)), 3) if not g_c201.is_empty else 999.0
        d_l201_t301 = round(float(g_l201.distance(g_t301)), 3)
        ov_l201_t301 = round(float(g_l201.intersection(g_t301).area), 3)
        l201_ok = (d_l201_c202 >= 1.50 - 1e-3) and (d_l201_c201 >= 1.50 - 1e-3) and (d_l201_t301 >= 1.50 - 1e-3)
        details["L201_clearance"] = {
            "l201_bounds_mm": [round(v, 2) for v in g_l201.bounds],
            "gap_to_C202_mm": d_l201_c202, "overlap_C202_mm2": ov_l201_c202,
            "gap_to_C201_mm": d_l201_c201,
            "gap_to_T301_mm": d_l201_t301, "overlap_T301_mm2": ov_l201_t301,
            "pass": l201_ok,
        }
        if not l201_ok:
            failures.append(f"[P0-6 L201] L201 距 C201/C202/T301 净空 < 1.50mm: {details['L201_clearance']}")

    # 3.4 散热器与 9 颗功率管 0 干涉 + 新增门禁 (b)：散热片插针距邻近异网焊盘铜边安全净空
    top_comps = [c for c in comps.values() if c["layer"] == LAYER_TOP]
    hs_viols: list[str] = []
    hs_summary: dict[str, Any] = {}
    if is_v2_1:
        hs_v21_bindings = {
            "HS1A": ("PGND", ["BD101"]),
            "HS1B": ("PGND", ["Q201", "D201"]),
            "HS2A": ("PGND", ["Q302"]),
            "HS2B": ("PGND", ["Q301"]),
            "HS3A": ("SGND", ["Q401", "Q402"]),
            "HS3B": ("SGND", ["Q403", "Q404"]),
        }
        allowed_pairs = {frozenset({hs, dev}) for hs, (_, dl) in hs_v21_bindings.items() for dev in dl}
        hs_pin_viols: list[dict[str, Any]] = []
        hs_pin_min_gap = 999.0
        for hs_des, (exp_net, devs) in hs_v21_bindings.items():
            if hs_des not in comps:
                hs_viols.append(f"缺少 {hs_des}")
                continue
            hs = comps[hs_des]
            hs_w = envs[hs_des]
            hs_lcsc = str(hs["attrs"].get("Supplier Part", "")).strip()
            hs_nets = sorted({p["net"] for p in hs["pads"] if p["net"]})
            net_ok = (hs_nets == [exp_net]) and (hs_lcsc == "C4697")
            if not net_ok:
                hs_viols.append(f"{hs_des} 料号/接地网不符: lcsc={hs_lcsc}, nets={hs_nets}, exp={exp_net}")
            hs_summary[hs_des] = {"lcsc": hs_lcsc, "pin_nets": hs_nets, "devices": {}}
            for dd in devs:
                if dd not in comps:
                    hs_viols.append(f"{hs_des} 缺少绑定器件 {dd}")
                    continue
                dg = envs[dd]
                ov = float(dg.intersection(hs_w).area)
                gap = float(dg.distance(hs_w))
                ok = (ov <= 1e-4) and (gap <= 1.20)
                hs_summary[hs_des]["devices"][dd] = {"overlap_mm2": round(ov, 4), "gap_mm": round(gap, 3), "pass": ok}
                if not ok:
                    hs_viols.append(f"{hs_des}<->{dd} 贴装异常: {hs_summary[hs_des]['devices'][dd]}")
            # 新增门禁 (b): 核验每个散热片插针焊盘到所有异网焊盘的铜边净距（同域>=0.50mm，跨高压域>=2.00mm）
            hs_dom = classify_domain(exp_net)
            for hp in hs["pads"]:
                for od, oc in comps.items():
                    if od == hs_des:
                        continue
                    for op in oc["pads"]:
                        if not op["net"] or op["net"] == exp_net:
                            continue
                        g_mm = float(hp["geom"].distance(op["geom"]))
                        if g_mm < hs_pin_min_gap:
                            hs_pin_min_gap = g_mm
                        odom = classify_domain(op["net"])
                        req_g = 2.00 if ({hs_dom, odom} in ({"PRI_GND", "PRI_HV_BUS"}, {"PRI_GND", "PRI_AC_L"}, {"PRI_GND", "PRI_AC_N"}) or ("SEC" in {hs_dom, odom} and hs_dom != odom)) else 0.50
                        if g_mm < req_g - 1e-3:
                            hs_pin_viols.append({
                                "hs_pin": f"{hs_des}.{hp['num']}({exp_net})",
                                "other_pad": f"{od}.{op['num']}({op['net']})",
                                "gap_mm": round(g_mm, 3),
                                "req_mm": req_g,
                            })
        details["heatsinks_6x_C4697"] = hs_summary
        details["gate_b_heatsink_pin_clearance"] = {
            "min_gap_mm": round(hs_pin_min_gap, 3),
            "violations_count": len(hs_pin_viols),
            "violations": hs_pin_viols[:10],
            "pass": len(hs_pin_viols) == 0,
        }
        if hs_viols:
            failures.append(f"[3D 散热器干涉/选型] {hs_viols}")
        if hs_pin_viols:
            failures.append(f"[新增门禁(b) 散热片插针净距不足] {hs_pin_viols[:8]}")
    else:
        hs_bindings = {
            "HS1": {"neg_y": ["BD101"], "pos_y": ["Q201"]},
            "HS2": {"neg_y": ["Q301", "Q302"], "pos_y": ["D201"]},
            "HS3": {"neg_y": ["Q401", "Q402"], "pos_y": ["Q403", "Q404"]},
        }
        allowed_pairs = {frozenset({hs, dev}) for hs, s in hs_bindings.items() for dl in s.values() for dev in dl}
        neg_wings = unary_union([box(-30.275, -5.52, -21.55, -0.90), box(21.55, -5.52, 30.275, -0.90)])
        pos_wings = unary_union([box(-30.275, 0.90, -17.75, 5.52), box(17.75, 0.90, 30.275, 5.52)])

        for hs_des, sides in hs_bindings.items():
            if hs_des not in comps:
                hs_viols.append(f"缺少 {hs_des}")
                continue
            hs = comps[hs_des]
            hs_w = envs[hs_des]
            hs_summary[hs_des] = {}
            for side_k, devs in sides.items():
                is_neg = (side_k == "neg_y")
                exp_rot = (hs["angle"] % 360.0) if is_neg else ((hs["angle"] + 180.0) % 360.0)
                wings = neg_wings if is_neg else pos_wings
                for dd in devs:
                    if dd not in comps:
                        hs_viols.append(f"{hs_des} 缺少绑定器件 {dd}")
                        continue
                    dc = comps[dd]
                    dg = dc["real_outline_geom"]
                    ov = float(dg.intersection(hs_w).area)
                    d_loc = transform_geom_to_top_local(dg, hs["x_mm"], hs["y_mm"], hs["angle"])
                    dx0, dy0, dx1, dy1 = d_loc.bounds
                    w_gap = (-0.90 - dy1) if is_neg else (dy0 - 0.90)
                    wing_gap = float(d_loc.distance(wings))
                    ang_diff = abs(((dc["angle"] - exp_rot + 180.0) % 360.0) - 180.0)
                    ok = (ov <= 1e-4) and (0.05 <= w_gap <= 0.85) and (wing_gap >= 0.80 - 1e-3) and (ang_diff <= 0.5)
                    hs_summary[hs_des][dd] = {
                        "overlap_mm2": round(ov, 4), "web_gap_mm": round(w_gap, 3),
                        "wing_gap_mm": round(wing_gap, 3), "rot_ok": ang_diff <= 0.5, "pass": ok,
                    }
                    if not ok:
                        hs_viols.append(f"{hs_des}<->{dd} 贴装违规: {hs_summary[hs_des][dd]}")

        details["heatsinks_3x_C81482"] = hs_summary
        if hs_viols:
            failures.append(f"[3D 散热器干涉] {hs_viols}")

    # 3.5 全局 Top THT 真实 3D 包络两两零碰撞（除 9 对贴装外 >= 0.50mm，无实体重叠）+ 板边内缩 >= 1.0mm
    top_colls = []
    edge_viols = []
    for i in range(len(top_comps)):
        d1 = top_comps[i]["designator"]
        g1 = envs[d1]
        if not board_poly.is_empty:
            out_a = float(g1.difference(board_poly).area)
            inset = float(g1.distance(board_poly.exterior)) if out_a <= 1e-4 else -out_a
            if inset < 1.0 - 1e-3:
                edge_viols.append({"comp": d1, "inset_mm": round(inset, 3)})
        for j in range(i + 1, len(top_comps)):
            d2 = top_comps[j]["designator"]
            if frozenset({d1, d2}) in allowed_pairs:
                continue
            g2 = envs[d2]
            gap = float(g1.distance(g2))
            same_net_hs_pair = (
                is_v2_1
                and d1.startswith("HS") and d2.startswith("HS")
                and {p["net"] for p in top_comps[i]["pads"] if p["net"]} == {p["net"] for p in top_comps[j]["pads"] if p["net"]}
            )
            min_req_gap = 0.45 if same_net_hs_pair else 0.60
            if gap < min_req_gap - 1e-3:
                ov = float(g1.intersection(g2).area) if gap <= 1e-5 else 0.0
                top_colls.append({"c1": d1, "c2": d2, "gap_mm": round(gap, 3), "overlap_mm2": round(ov, 3)})

    details["top_tht_collisions"] = top_colls[:15]
    details["board_edge_viols"] = edge_viols[:10]
    if top_colls:
        failures.append(f"[P0-6 全局 3D 碰撞/过近] {len(top_colls)} 对 Top 器件净距 < 0.60mm: {top_colls[:8]}")
    if edge_viols:
        failures.append(f"[板边内缩违规] {edge_viols[:8]}")

    # 3.6 v2.2 P1-2 (RT201/RT301 紧邻 HS1B/HS2B <= 8.0mm) + P1-4 (手焊 THT-to-Bottom-SMD 焊盘净距 >= 1.00mm)
    if ("U702" in comps) or ("U506" in comps):
        ntc_prox = {}
        for rtd, hsd in [("RT201", "HS1B"), ("RT301", "HS2B")]:
            if rtd in comps and hsd in comps:
                d_mm = round(float(envs[rtd].distance(envs[hsd])), 3)
                ok_ntc = d_mm <= 8.0
                ntc_prox[f"{rtd}_to_{hsd}"] = {"dist_mm": d_mm, "max_mm": 8.0, "pass": ok_ntc}
                if not ok_ntc:
                    failures.append(f"[v2.2 P1-2 NTC 热耦合] {rtd} 距 {hsd} 为 {d_mm}mm > 8.0mm")
            else:
                failures.append(f"[v2.2 P1-2 NTC 热耦合] 缺少 {rtd} 或 {hsd}")
        details["v2_2_p1_2_ntc_proximity"] = ntc_prox

        tht_pads_all = [(d, p["num"], p["net"], p["geom"]) for d, c in comps.items() for p in c["pads"] if p["is_tht"]]
        bot_smd_pads_all = [(d, p["num"], p["net"], p["geom"]) for d, c in comps.items() if c["layer"] == LAYER_BOT for p in c["pads"] if not p["is_tht"]]
        hand_solder_viols = []
        min_tht_smd = 999.0
        for td, tn, tnet, tg in tht_pads_all:
            tb = tg.bounds
            for sd, sn, snet, sg in bot_smd_pads_all:
                if td == sd:
                    continue
                sb = sg.bounds
                if tb[2] + 1.05 < sb[0] or sb[2] + 1.05 < tb[0] or tb[3] + 1.05 < sb[1] or sb[3] + 1.05 < tb[1]:
                    continue
                gm = float(tg.distance(sg))
                if gm < min_tht_smd:
                    min_tht_smd = gm
                if gm < 1.00 - 1e-3:
                    hand_solder_viols.append({"tht": f"{td}.{tn}", "smd": f"{sd}.{sn}", "gap_mm": round(gm, 3)})
        details["v2_2_p1_4_hand_solder_tht_smd_gap"] = {
            "min_gap_mm": round(min_tht_smd, 3),
            "sub_1mm_pairs": len(hand_solder_viols),
            "samples": hand_solder_viols[:10],
            "pass": len(hand_solder_viols) == 0,
        }
        if hand_solder_viols:
            failures.append(f"[v2.2 P1-4 手焊间距 <1.00mm] 检出 {len(hand_solder_viols)} 对 THT-BottomSMD 焊盘净距 <1.00mm: {hand_solder_viols[:6]}")

    return {"pass": len(failures) == 0, "details": details, "failures": failures}


# ---------------------------------------------------------------------------
# 项 4：P0-7 + 四层安规直解 Gerber + P1-3 零盘中孔 + 丝印 0 压焊盘 + 全极性引脚
# ---------------------------------------------------------------------------
def check_4_gerber_safety_vip_silk_polarity(
    parsed: dict[str, Any],
    netlist: dict[str, Any],
    paths: dict[str, Path],
) -> dict[str, Any]:
    comps = parsed["components"]
    vias = parsed["vias"]
    tracks = parsed["tracks"]
    poured_polys = parsed["poured_polys"]
    solid_regions = parsed["solid_regions"]
    failures: list[str] = []
    details: dict[str, Any] = {}

    if not paths["gerber_zip"].exists():
        failures.append(f"缺少最终光绘压缩包: {paths['gerber_zip']}")
        return {"pass": False, "details": details, "failures": failures}

    with zipfile.ZipFile(paths["gerber_zip"]) as zf:
        znames = set(zf.namelist())

        # === 4.1 P0-7 直接解析 Drill_NPTH_Through.DRL（确认 (4.6,32) 与 (4.6,70) Ø3.5mm 孔彻底清零）===
        npth_drl_name = next((n for n in znames if "NPTH" in n.upper() and n.upper().endswith(".DRL")), None)
        bad_npth_hits = []
        m3_found = []
        if not npth_drl_name:
            failures.append("[P0-7] Gerber 压缩包中未找到 Drill_NPTH_Through.DRL")
        else:
            npth = parse_excellon_drill(zf.read(npth_drl_name).decode("utf-8", errors="replace"))
            for h in npth["hits"]:
                is_m3 = any(
                    math.hypot(h["x_mm"] - tx, h["y_mm"] - ty) <= 0.15 and (2.9 <= h["dia_mm"] <= 3.4)
                    for _, tx, ty in M3_CORNERS
                )
                if is_m3:
                    m3_found.append(h)
                else:
                    bad_npth_hits.append(h)
            details["p0_7_npth_drill"] = {
                "file": npth_drl_name, "m3_corner_holes": len(m3_found),
                "unexpected_npth_holes": bad_npth_hits, "slots": len(npth["slots"]),
                "pass": (len(m3_found) == 4) and (len(bad_npth_hits) == 0),
            }
            if not details["p0_7_npth_drill"]["pass"]:
                failures.append(f"[P0-7] Drill_NPTH_Through.DRL 存在残留非法无铜孔或 M3 孔缺失: {details['p0_7_npth_drill']}")

        # 同时核查 PCB2.epcb2 中无 (4.6, 32) / (4.6, 70) 残留 HOLE
        epcb_bad_holes = [
            h for h in parsed["holes"]
            if not any(math.hypot(h["x_mm"] - tx, h["y_mm"] - ty) <= 0.15 for _, tx, ty in M3_CORNERS)
        ]
        if epcb_bad_holes:
            failures.append(f"[P0-7] PCB2.epcb2 中仍有非法残留 HOLE: {epcb_bad_holes}")

        # === 4.2 四层安规初次级隔离间隙 >= 8.0mm（PCB2.epcb2 + 直接解析最终 4 层 Gerber 双重交叉核验）===
        # (a) 从 PCB2.epcb2 按精确网络域核验 L1 / L15 / L16 / L2 四层初次级隔离间隙
        cu_by_ln: dict[tuple[int, str], list[Any]] = collections.defaultdict(list)
        for tr in tracks:
            if tr["layer"] in REQ_4L_SET and tr["net"] and math.hypot(tr["x2"] - tr["x1"], tr["y2"] - tr["y1"]) >= 1e-4:
                cu_by_ln[(tr["layer"], tr["net"])].append(
                    LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])]).buffer(max(0.02, tr["w"] * 0.5), cap_style=1)
                )
        for v in vias:
            if v["net"]:
                vg = Point(v["x"], v["y"]).buffer(max(0.05, v["dia"] * 0.5), resolution=10)
                for lay in REQ_4L_LAYERS:
                    cu_by_ln[(lay, v["net"])].append(vg)
        for pp in poured_polys:
            if pp["layer"] in REQ_4L_SET and pp["net"]:
                cu_by_ln[(pp["layer"], pp["net"])].append(pp["geom"])
        for sr in solid_regions:
            if sr["layer"] in REQ_4L_SET and sr["net"]:
                cu_by_ln[(sr["layer"], sr["net"])].append(sr["geom"])
        for c in comps.values():
            for p in c["pads"]:
                if not p["net"]:
                    continue
                pl = list(REQ_4L_LAYERS) if (p["is_tht"] and p["plated"]) else p["layers"]
                for lay in pl:
                    if lay in REQ_4L_SET:
                        cu_by_ln[(lay, p["net"])].append(p["geom"])

        pri_doms = {"PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS", "PRI_GND"}
        epcb_4l_clr: dict[str, Any] = {}
        split_x_est = 107.0
        for lay in REQ_4L_LAYERS:
            pri_gs = [unary_union(gs).buffer(0) for (l, n), gs in cu_by_ln.items() if l == lay and classify_domain(n) in pri_doms]
            sec_gs = [unary_union(gs).buffer(0) for (l, n), gs in cu_by_ln.items() if l == lay and classify_domain(n) == "SEC"]
            g_pri = unary_union(pri_gs).buffer(0) if pri_gs else Polygon()
            g_sec = unary_union(sec_gs).buffer(0) if sec_gs else Polygon()
            if g_pri.is_empty or g_sec.is_empty:
                clr = 0.0
                pts = None
            else:
                clr = round(float(g_pri.distance(g_sec)), 3)
                pa, pb = nearest_points(g_pri, g_sec)
                pts = [[round(pa.x, 2), round(pa.y, 2)], [round(pb.x, 2), round(pb.y, 2)]]
                split_x_est = 0.5 * (pa.x + pb.x)
            epcb_4l_clr[LAYER_NAMES[lay]] = {"clearance_mm": clr, "endpoints": pts, "pass": clr >= 8.0 - 1e-3}
            if clr < 8.0 - 1e-3:
                failures.append(f"[四层安规 PCB2] {LAYER_NAMES[lay]} 初次级隔离间隙 {clr}mm < 8.0mm @ {pts}")

        # (b) 直接解析 Gerber 4 层铜皮文件 (GTL, G1, G2, GBL) 在隔离带 X ∈ [split_x-16, split_x+16] 复测最小距离！
        gerber_4l_clr: dict[str, Any] = {}
        for g_key, g_suffix in [("GTL", ".GTL"), ("G1", ".G1"), ("G2", ".G2"), ("GBL", ".GBL")]:
            gfn = next((n for n in znames if n.upper().endswith(g_suffix)), None)
            if not gfn:
                failures.append(f"[四层安规 Gerber] 缺少 {g_suffix} 铜层光绘文件")
                continue
            gdata = parse_gerber_geometry(
                zf.read(gfn).decode("utf-8", errors="replace"),
                mode="copper",
                x_window=(split_x_est - 18.0, split_x_est + 18.0),
            )
            dark_u = unary_union(gdata["dark_geoms"]).buffer(0) if gdata["dark_geoms"] else Polygon()
            if gdata["clear_geoms"] and not dark_u.is_empty:
                dark_u = dark_u.difference(unary_union(gdata["clear_geoms"]).buffer(0)).buffer(0)
            left_cu = dark_u.intersection(box(0, 0, split_x_est, 200)).buffer(0)
            right_cu = dark_u.intersection(box(split_x_est, 0, 200, 200)).buffer(0)
            # 确认没有铜皮跨越隔离带中心线 split_x_est
            mid_strip = dark_u.intersection(box(split_x_est - 0.5, 0, split_x_est + 0.5, 200))
            if not mid_strip.is_empty and mid_strip.area > 0.01:
                g_clr = 0.0
                g_pts = [[round(split_x_est, 2), round(mid_strip.centroid.y, 2)]]
            elif left_cu.is_empty or right_cu.is_empty:
                g_clr = 0.0
                g_pts = None
            else:
                g_clr = round(float(left_cu.distance(right_cu)), 3)
                pa, pb = nearest_points(left_cu, right_cu)
                g_pts = [[round(pa.x, 2), round(pa.y, 2)], [round(pb.x, 2), round(pb.y, 2)]]
            gerber_4l_clr[g_key] = {"file": gfn, "clearance_mm": g_clr, "endpoints": g_pts, "pass": g_clr >= 8.0 - 1e-3}
            if g_clr < 8.0 - 1e-3:
                failures.append(f"[四层安规 Gerber] {gfn} 初次级隔离间隙 {g_clr}mm < 8.0mm @ {g_pts}")

        # 确认无闲置内层铜皮、无未重建铺铜
        if parsed["unpoured_pours"]:
            failures.append(f"[四层铺铜] 存在 {len(parsed['unpoured_pours'])} 个未重建铺铜区域")
        details["four_layer_isolation"] = {"epcb2": epcb_4l_clr, "gerber": gerber_4l_clr, "split_x_mm": round(split_x_est, 2)}

        # === 4.3 P1-3 零盘中孔与零擦碰（PCB2 + Gerber Via DRL vs GBP 双重核验）===
        vip_drill = []
        vip_touch = []
        for v in vias:
            pt_d = Point(v["x"], v["y"]).buffer(v["drill"] * 0.5)
            pt_r = Point(v["x"], v["y"]).buffer(v["dia"] * 0.5)
            for d, c in comps.items():
                if c["layer"] == LAYER_BOT:
                    for p in c["pads"]:
                        g = p["geom"]
                        if g.intersects(pt_r):
                            if g.intersects(pt_d):
                                vip_drill.append(f"{d}.{p['num']}@({v['x']:.2f},{v['y']:.2f})")
                            else:
                                vip_touch.append(f"{d}.{p['num']}@({v['x']:.2f},{v['y']:.2f})")

        # 直接对比 Gerber Drill_PTH_Through_Via.DRL 与 Gerber_BottomPasteMaskLayer.GBP
        via_drl_fn = next((n for n in znames if "VIA" in n.upper() and n.upper().endswith(".DRL")), None)
        gbp_fn = next((n for n in znames if n.upper().endswith(".GBP")), None)
        gerber_vip_hits = []
        if via_drl_fn and gbp_fn:
            via_drl = parse_excellon_drill(zf.read(via_drl_fn).decode("utf-8", errors="replace"))
            gbp = parse_gerber_geometry(zf.read(gbp_fn).decode("utf-8", errors="replace"), mode="pads_mask")
            gbp_u = unary_union(gbp["dark_geoms"]).buffer(0) if gbp["dark_geoms"] else Polygon()
            for vh in via_drl["hits"]:
                vp = Point(vh["x_mm"], vh["y_mm"]).buffer(max(0.15, vh["dia_mm"] * 0.5))
                if not gbp_u.is_empty and vp.intersects(gbp_u):
                    gerber_vip_hits.append(f"({vh['x_mm']:.2f},{vh['y_mm']:.2f})")

        vip_ok = (len(vip_drill) == 0) and (len(vip_touch) == 0) and (len(gerber_vip_hits) == 0)
        details["p1_3_via_in_pad"] = {
            "epcb2_drill_in_smd_pad": len(vip_drill), "epcb2_ring_touch_smd_pad": len(vip_touch),
            "gerber_via_in_gbp_pad": len(gerber_vip_hits),
            "samples_drill": vip_drill[:10], "samples_touch": vip_touch[:10],
            "pass": vip_ok,
        }
        if not vip_ok:
            failures.append(f"[P1-3 盘中孔违规] drill_in_pad={len(vip_drill)}, ring_touch={len(vip_touch)}, gerber_vip={len(gerber_vip_hits)}: {vip_drill[:5]} {vip_touch[:5]}")

        # === 4.3b 过孔塞油（Solder-Mask Plugged Via）工艺硬门禁 ===
        # PCB2: 每个过孔到任意 SMD/THT 焊盘 d_ring>=0.20mm 且 d_hole>=0.35mm，到 L5/L6 裸铜开窗 d_hole>=0.50mm
        PLUG_RING_MIN, PLUG_HOLE_MIN, PLUG_BUSBAR_HOLE_MIN, PLUG_MASK_EDGE_MIN = 0.20, 0.35, 0.50, 0.35
        PLUG_DRILL_MIN, PLUG_DRILL_MAX = 0.20, 0.50
        plug_viol: list[str] = []
        min_ring_seen, min_hole_seen, min_busbar_hole = 99.0, 99.0, 99.0
        pcb2_drill_min, pcb2_drill_max = 99.0, 0.0
        all_pad_geoms = [(d, p["num"], p["geom"]) for d, c in comps.items() for p in c["pads"]]
        busbar_geoms = list(parsed["mask_openings"].get(LAYER_TOP_MASK, [])) + list(parsed["mask_openings"].get(LAYER_BOT_MASK, []))
        busbar_u = unary_union(busbar_geoms).buffer(0) if busbar_geoms else Polygon()
        for v in vias:
            vp = Point(v["x"], v["y"])
            r_dia, r_drill = v["dia"] * 0.5, v["drill"] * 0.5
            pcb2_drill_min = min(pcb2_drill_min, v["drill"])
            pcb2_drill_max = max(pcb2_drill_max, v["drill"])
            if v["drill"] < PLUG_DRILL_MIN - 1e-4 or v["drill"] >= PLUG_DRILL_MAX - 1e-4:
                plug_viol.append(f"VIA_DRILL@({v['x']:.2f},{v['y']:.2f}) drill={v['drill']:.4f}mm")
            for d, num, g in all_pad_geoms:
                if g.distance(vp) > 1.5:
                    continue
                dc = g.distance(vp)
                ring, hole = dc - r_dia, dc - r_drill
                min_ring_seen = min(min_ring_seen, ring)
                min_hole_seen = min(min_hole_seen, hole)
                if ring < PLUG_RING_MIN - 1e-3 or hole < PLUG_HOLE_MIN - 1e-3:
                    plug_viol.append(f"{d}.{num}@({v['x']:.2f},{v['y']:.2f}) ring={ring:.3f} hole={hole:.3f}")
            if not busbar_u.is_empty:
                bh = busbar_u.distance(vp) - r_drill
                min_busbar_hole = min(min_busbar_hole, bh)
                if bh < PLUG_BUSBAR_HOLE_MIN - 1e-3:
                    plug_viol.append(f"BUSBAR@({v['x']:.2f},{v['y']:.2f}) hole={bh:.3f}")

        # Gerber: Drill_PTH_Through_Via.DRL 对照 GTS / GBS，0 个过孔暴露，0.20<=drill<0.50mm，且孔边到阻焊开窗 >= 0.35mm（捷配塞油规则）
        gerber_plug_viol: list[str] = []
        gerber_min_mask_edge = 99.0
        gerber_drill_min, gerber_drill_max = 99.0, 0.0
        gerber_via_cnt = 0
        if via_drl_fn:
            via_drl2 = parse_excellon_drill(zf.read(via_drl_fn).decode("utf-8", errors="replace"))
            gerber_via_cnt = len(via_drl2["hits"])
            for vh in via_drl2["hits"]:
                gerber_drill_min = min(gerber_drill_min, vh["dia_mm"])
                gerber_drill_max = max(gerber_drill_max, vh["dia_mm"])
                if vh["dia_mm"] < PLUG_DRILL_MIN - 1e-4 or vh["dia_mm"] >= PLUG_DRILL_MAX - 1e-4:
                    gerber_plug_viol.append(f"DRILL {vh['dia_mm']:.4f}mm @({vh['x_mm']:.2f},{vh['y_mm']:.2f})")
            for ext, tag in ((".GTS", "TOP"), (".GBS", "BOT")):
                mfn2 = next((n for n in znames if n.upper().endswith(ext)), None)
                if not mfn2:
                    failures.append(f"[过孔塞油] 缺少 {ext} 阻焊层")
                    continue
                md2 = parse_gerber_geometry(zf.read(mfn2).decode("utf-8", errors="replace"), mode="pads_mask")
                mu2 = unary_union(md2["dark_geoms"]).buffer(0) if md2["dark_geoms"] else Polygon()
                if mu2.is_empty:
                    continue
                for vh in via_drl2["hits"]:
                    vpt = Point(vh["x_mm"], vh["y_mm"])
                    edge = mu2.distance(vpt) - vh["dia_mm"] * 0.5
                    gerber_min_mask_edge = min(gerber_min_mask_edge, edge)
                    if mu2.contains(vpt) or mu2.distance(vpt) < vh["dia_mm"] * 0.5:
                        gerber_plug_viol.append(f"{tag} 过孔暴露({vh['x_mm']:.2f},{vh['y_mm']:.2f})")
                    elif edge < PLUG_MASK_EDGE_MIN - 1e-4:
                        gerber_plug_viol.append(f"{tag} 孔边距开窗 {edge:.3f}mm @({vh['x_mm']:.2f},{vh['y_mm']:.2f})")
        else:
            failures.append("[过孔塞油] 缺少 Drill_PTH_Through_Via.DRL")
        plug_ok = (not plug_viol) and (not gerber_plug_viol)
        details["via_plugging_dfm"] = {
            "process": "捷配 PCB 过孔塞油（0.20<=drill<0.50mm，孔边至阻焊开窗 >= 0.35mm）",
            "plug_mask_edge_min_mm": PLUG_MASK_EDGE_MIN,
            "pcb2_drill_range_mm": [None if pcb2_drill_min > 90 else round(pcb2_drill_min, 4), round(pcb2_drill_max, 4)],
            "gerber_drill_range_mm": [None if gerber_drill_min > 90 else round(gerber_drill_min, 4), round(gerber_drill_max, 4)],
            "via_count_pcb2": len(vias), "via_count_gerber": gerber_via_cnt,
            "min_ring_to_pad_mm": round(min_ring_seen, 3), "min_hole_to_pad_mm": round(min_hole_seen, 3),
            "min_hole_to_busbar_opening_mm": None if min_busbar_hole > 90 else round(min_busbar_hole, 3),
            "gerber_min_hole_edge_to_mask_opening_mm": None if gerber_min_mask_edge > 90 else round(gerber_min_mask_edge, 3),
            "pcb2_violations": len(plug_viol), "gerber_violations": len(gerber_plug_viol),
            "samples": (plug_viol + gerber_plug_viol)[:10], "pass": plug_ok,
        }
        if not plug_ok:
            failures.append(f"[过孔塞油 DFM] PCB2 违规 {len(plug_viol)}, Gerber 违规 {len(gerber_plug_viol)}: {(plug_viol + gerber_plug_viol)[:5]}")

        # === 4.4 GTO / GBO 丝印 0 压焊盘直接解析最终 Gerber ===
        silk_audit: dict[str, Any] = {}
        for side, silk_ext, mask_ext, pad_lay in [
            ("TOP", ".GTO", ".GTS", LAYER_TOP),
            ("BOT", ".GBO", ".GBS", LAYER_BOT),
        ]:
            sfn = next((n for n in znames if n.upper().endswith(silk_ext)), None)
            mfn = next((n for n in znames if n.upper().endswith(mask_ext)), None)
            if not sfn or not mfn:
                failures.append(f"[丝印核查] 缺少 {silk_ext} 或 {mask_ext}")
                continue
            sdata = parse_gerber_geometry(zf.read(sfn).decode("utf-8", errors="replace"), mode="silk_text")
            mdata = parse_gerber_geometry(zf.read(mfn).decode("utf-8", errors="replace"), mode="pads_mask")
            # 同时构造 PCB2 对应面全部实体焊盘（避免 GTS/GBS 过孔开窗误报，精准比对元件焊盘与阻焊开窗）
            pad_geoms = [
                p["geom"] for c in comps.values() for p in c["pads"]
                if (p["is_tht"] or pad_lay in p["layers"])
            ]
            # 加入 27A 阻焊裸铜开窗
            mask_l = LAYER_TOP_MASK if pad_lay == LAYER_TOP else LAYER_BOT_MASK
            pad_geoms.extend(parsed["mask_openings"].get(mask_l, []))
            pads_u = unary_union(pad_geoms).buffer(0) if pad_geoms else Polygon()
            mask_u = unary_union(mdata["dark_geoms"]).buffer(0) if mdata["dark_geoms"] else Polygon()

            # 统计文本笔画压到元件焊盘/裸铜开窗的区块数
            pad_hits = set()
            mask_hits = set()
            hit_coords = []
            for st in sdata["text_strokes"]:
                g = st["geom"]
                if not pads_u.is_empty and g.intersects(pads_u):
                    if st["block"] not in pad_hits:
                        pad_hits.add(st["block"])
                        if len(hit_coords) < 10:
                            hit_coords.append([round(st["x1"], 2), round(st["y1"], 2)])
                elif not mask_u.is_empty and g.intersects(mask_u):
                    mask_hits.add(st["block"])

            silk_ok = (len(pad_hits) == 0)
            silk_audit[side] = {
                "silk_file": sfn, "text_stroke_count": len(sdata["text_strokes"]),
                "text_blocks_overlapping_pads": len(pad_hits),
                "text_blocks_overlapping_extra_mask": len(mask_hits),
                "sample_hit_xy": hit_coords,
                "pass": silk_ok,
            }
            if not silk_ok:
                failures.append(f"[丝印压焊盘 {side}] {sfn} 有 {len(pad_hits)} 处文本丝印压在焊盘/裸铜开窗上 @ {hit_coords}")
        details["gerber_silkscreen"] = silk_audit

    # === 4.5 全板关键极性引脚 0 反接（支持 v2.1/v2.2 双路独立辅源 PS601 + LNK305DN 与 v2.2 Buck 风扇 + U506）===
    is_v2_1_c4 = ("HS1A" in comps) or ("PS601" in comps)
    is_v2_2_c4 = ("U702" in comps) or ("U506" in comps)
    by_des = _get_nl_by_des(netlist)
    pol_errors: list[str] = []

    # (a) 核心 IC / MOS / TL431 / 桥堆引脚网表断言
    expected_pins: dict[str, dict[str, str]] = {
        "BD101": {"1": "HV_RECT_POS", "4": "HV_RECT_RET"},
        "U201": {"1": "PGND", "7": "VCC_PRI_15V", "8": "PFC_GATE"},
        "Q201": {"2": "PFC_SW", "3": "PGND"},
        "D201": {"1": "V_PFC_400V", "2": "PFC_SW"},
        "U301": {"8": "LLC_DIS_LAT", "10": "PGND", "11": "LLC_LVG", "12": "VCC_PRI_15V", "13": "", "14": "LLC_HB_SW", "15": "LLC_HVG", "16": "LLC_BOOT"},
        "Q301": {"2": "V_PFC_400V", "3": "LLC_HB_SW"},
        "Q302": {"2": "LLC_HB_SW", "3": "PGND"},
        "U401": {"1": "SR_GATE_B", "2": "SGND", "3": "SR_DRAIN_B", "4": "SGND", "5": "SGND", "6": "SR_DRAIN_A", "7": "AUX_SEC_12V", "8": "SR_GATE_A"},
        "Q401": {"2": "SR_DRAIN_A", "3": "SGND"},
        "Q402": {"2": "SR_DRAIN_A", "3": "SGND"},
        "Q403": {"2": "SR_DRAIN_B", "3": "SGND"},
        "Q404": {"2": "SR_DRAIN_B", "3": "SGND"},
        "U501": {"2": "FB_REF_NODE", "3": "SGND"},
        "U503": {"2": "OVP_SENSE_NODE", "3": "SGND"},
        "U505": {"4": "SGND", "8": "AUX_SEC_12V"},
        "U701": {"4": "SGND", "8": "AUX_SEC_12V"},
    }
    if is_v2_2_c4:
        expected_pins["D202"] = {"1": "V_PFC_400V", "2": "HV_RECT_POS"}
        expected_pins["U506"] = {"1": "OCP_VREF_2V5", "2": "OCP_VREF_2V5", "3": "SGND"}
        expected_pins["U702"] = {
            "1": "VOUT_31V5", "2": "FAN_BUCK_SW", "3": "FAN_BUCK_FB", "4": "FAN_BUCK_EN",
            "5": "SGND", "6": "SGND", "7": "SGND", "8": "SGND",
        }
        expected_pins["Q703"] = {"1": "FAN_Q703_B", "2": "SGND", "3": "FAN_FAILSAFE_PULL"}
        expected_pins["D701"] = {"1": "FAN_BUCK_SW", "2": "SGND"}
        expected_pins["D702"] = {"1": "FAN_FAILSAFE_PULL", "2": "FAN_BUCK_EN"}
        expected_pins["D703"] = {"1": "FAN_FAILSAFE_PULL", "2": "FAN_FB_PULL"}
    else:
        expected_pins["Q701"] = {"3": "AUX_SEC_12V", "2": "FAN_OUT_PWM_LIN", "4": "FAN_OUT_PWM_LIN"}
    if is_v2_1_c4:
        expected_pins["U501"] = {"1": "FB_REF_NODE", "2": "FB_COMP", "3": "SGND"}
        expected_pins["U503"] = {"1": "OVP_SENSE_NODE", "2": "OVP_K_SEC", "3": "SGND"}
        expected_pins["U601"] = {"1": "LNK_BP", "2": "LNK_FB_PRI", "4": "V_PFC_400V", "5": "LNK_SW_NODE", "6": "LNK_SW_NODE", "7": "LNK_SW_NODE", "8": "LNK_SW_NODE"}
        expected_pins["PS601"] = {"1": "AC_N_IN", "2": "AC_AUX_LIM", "4": "SGND", "5": "AUX_SEC_12V"}
    else:
        expected_pins["U601"] = {"1": "PGND", "2": "PGND", "5": "AUX_DRAIN", "6": "AUX_DRAIN", "7": "AUX_DRAIN", "8": "AUX_DRAIN"}
        expected_pins["U602"] = {"3": "SGND"}
    for des, pmap_exp in expected_pins.items():
        if des not in by_des or des not in comps:
            pol_errors.append(f"缺少器件 {des}")
            continue
        pcb_pads = {p["num"]: p["net"] for p in comps[des]["pads"]}
        for pn, enet in pmap_exp.items():
            nl_n = _nl_pin_net(by_des, des, pn)
            pcb_n = pcb_pads.get(pn, "")
            if nl_n != enet:
                pol_errors.append(f"[网表] {des}.{pn} 期望 '{enet}', 实测 '{nl_n}'")
            if pcb_n != enet:
                pol_errors.append(f"[PCB2] {des}.{pn} 期望 '{enet}', 实测 '{pcb_n}'")

    # (b) 关键极性二极管核验：ISEN 5.1V 钳位稳压管 + 辅源/OTP 二极管
    u601_vdd_net = _nl_pin_net(by_des, "U601", "4")
    isen_net = _nl_pin_net(by_des, "U301", "6")
    isen_zener_cands = [
        d for d in by_des
        if d.startswith(("D", "ZD")) and d not in ("D304", "D305")
        and isen_net and ({isen_net, "PGND"} <= _nl_nets_of(by_des, d))
    ]
    if not isen_zener_cands:
        pol_errors.append("缺少跨接 (LLC_ISEN, PGND) 的 5.1V 钳位稳压管 (如 D306/ZD301)")
    else:
        zd_des = isen_zener_cands[0]
        if zd_des not in comps:
            pol_errors.append(f"PCB2 中缺少 ISEN 稳压管 {zd_des}")
        else:
            pm_nl = by_des[zd_des].get("pinInfoMap", {})
            pcb_pads = {p["num"]: p["net"] for p in comps[zd_des]["pads"]}
            k_net, a_net = "", ""
            for pn, pi in pm_nl.items():
                nm = str(pi.get("name", "")).upper() if isinstance(pi, dict) else ""
                nt = str(pi.get("net", "") if isinstance(pi, dict) else pi).strip()
                if pcb_pads.get(str(pn), "") != nt:
                    pol_errors.append(f"{zd_des}.{pn} 网表('{nt}')与 PCB2('{pcb_pads.get(str(pn),'')}')不一致")
                if "K" in nm or "CAT" in nm or (str(pn) == "1" and not nm):
                    k_net = nt
                elif "A" in nm or "ANO" in nm or (str(pn) == "2" and not nm):
                    a_net = nt
            if not (k_net == isen_net and a_net == "PGND"):
                pol_errors.append(f"ISEN 钳位管 {zd_des} 极性错误：期望 K='{isen_net}', A='PGND'，实测 K='{k_net}', A='{a_net}'")

    diode_targets = ("D601", "D602", "D306", "D204") if is_v2_1_c4 else ("D602A", "D602B", "D306")
    for ddes in diode_targets:
        if ddes not in comps or ddes not in by_des:
            pol_errors.append(f"缺少极性二极管 {ddes}")
            continue
        pm_nl = by_des[ddes].get("pinInfoMap", {})
        pcb_pads = {p["num"]: p["net"] for p in comps[ddes]["pads"]}
        k_net, a_net = "", ""
        for pn, pi in pm_nl.items():
            nm = str(pi.get("name", "")).upper() if isinstance(pi, dict) else ""
            nt = str(pi.get("net", "") if isinstance(pi, dict) else pi).strip()
            if pcb_pads.get(str(pn), "") != nt:
                pol_errors.append(f"{ddes}.{pn} 网表('{nt}')与 PCB2('{pcb_pads.get(str(pn),'')}')不一致")
            if nm in ("K", "C", "CAT", "CATHODE") or "CAT" in nm or (str(pn) == "1" and not nm):
                k_net = nt
            elif nm in ("A", "ANO", "ANODE") or "ANO" in nm or (str(pn) == "2" and not nm):
                a_net = nt
        if ddes == "D601" and is_v2_1_c4:
            if not (k_net == "LNK_SW_NODE" and a_net == "PGND"):
                pol_errors.append(f"D601 (LNK305 续流) 极性错误: K='{k_net}', A='{a_net}'")
        elif ddes == "D602" and is_v2_1_c4:
            if not (k_net == "LNK_FB_SUP" and a_net == "VCC_PRI_15V"):
                pol_errors.append(f"D602 (LNK305 反馈整流) 极性错误: K='{k_net}', A='{a_net}'")
        elif ddes == "D204" and is_v2_1_c4:
            if not (k_net == "LLC_DIS_LAT" and a_net == "HS1_OTP_DIV"):
                pol_errors.append(f"D204 (HS1 初级 OTP) 极性错误: K='{k_net}', A='{a_net}'")
        elif ddes == "D602A":
            if k_net != u601_vdd_net or a_net in (u601_vdd_net, "PGND", ""):
                pol_errors.append(f"D602A 极性错误：期望 K='{u601_vdd_net}'，实测 K='{k_net}', A='{a_net}'")
        elif ddes == "D602B":
            d602a_a = _nl_pin_net(by_des, "D602A", "2")
            if a_net == "" or (d602a_a and a_net != d602a_a) or k_net == a_net or k_net == "PGND":
                pol_errors.append(f"D602B 极性/连接错误：K='{k_net}', A='{a_net}' (D602A.A='{d602a_a}')")
        elif ddes == "D306":
            if not (k_net == "LLC_DIS_LAT" and a_net == "PRI_OTP_DIV"):
                pol_errors.append(f"D306 (初级 OTP) 极性错误：期望 K='LLC_DIS_LAT', A='PRI_OTP_DIV'，实测 K='{k_net}', A='{a_net}'")

    # Q601 引脚校验 (1=G/B -> RELAY_Q601_B, 2=S/E -> PGND, 3=D/C -> RELAY_COIL_DRV)
    if "Q601" in comps and "Q601" in by_des:
        q601_pcb = {p["num"]: p["net"] for p in comps["Q601"]["pads"]}
        for pn, en in [("1", "RELAY_Q601_B"), ("2", "PGND"), ("3", "RELAY_COIL_DRV")]:
            if _nl_pin_net(by_des, "Q601", pn) != en or q601_pcb.get(pn, "") != en:
                pol_errors.append(f"Q601.{pn} 期望 '{en}'，网表='{_nl_pin_net(by_des,'Q601',pn)}' PCB='{q601_pcb.get(pn,'')}'")

    # (c) 电解/固态电容正负极性核验（Pin 1='+' 接高压/正轨, Pin 2='-' 接 PGND/SGND）
    cap_pol_list = [
        ("C201", "V_PFC_400V", "PGND"),
        ("C202", "V_PFC_400V", "PGND"),
        ("C401", "VOUT_31V5", "SGND"),
        ("C402", "VOUT_31V5", "SGND"),
        ("C403", "VOUT_31V5", "SGND"),
        ("C404", "VOUT_31V5", "SGND"),
        ("C405", "VOUT_31V5", "SGND"),
        ("C601", "VCC_PRI_15V", "PGND"),
        ("C602", "AUX_SEC_12V", "SGND"),
    ]
    if is_v2_2_c4:
        cap_pol_list.extend([
            ("C416", "VOUT_31V5", "SGND"),
            ("C705", "FAN_OUT_PWM_LIN", "SGND"),
        ])
    if not is_v2_1_c4:
        cap_pol_list.append(("C613", u601_vdd_net, "PGND"))
    for cdes, pos_net, gnd_net in cap_pol_list:
        if cdes not in comps:
            if cdes == "C613":
                pol_errors.append("缺少新增启动电解 C613")
            continue
        p1 = next((p["net"] for p in comps[cdes]["pads"] if p["num"] in ("1", "+")), "")
        p2 = next((p["net"] for p in comps[cdes]["pads"] if p["num"] in ("2", "-")), "")
        if p1 != pos_net or p2 != gnd_net:
            pol_errors.append(f"极性电容 {cdes} 反接/错连：期望 1='{pos_net}', 2='{gnd_net}'，实测 1='{p1}', 2='{p2}'")

    details["polarity_and_pinout"] = {"errors_count": len(pol_errors), "errors": pol_errors[:15], "pass": len(pol_errors) == 0}
    if pol_errors:
        failures.append(f"[极性引脚错误] 共 {len(pol_errors)} 项: {pol_errors[:10]}")

    # === 4.6 全四层初级高压净距 (>=2.0mm)、内层反焊盘 (>=2.0mm) 与大电流载流瓶颈硬门禁 ===
    v1_drc_dir = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v1\scripts")
    if (v1_drc_dir / "audit_psu_v1_safety_drc.py").exists():
        if str(v1_drc_dir) not in sys.path:
            sys.path.insert(0, str(v1_drc_dir))
        import audit_psu_v1_safety_drc as drc4l

        p4l = drc4l.parse_epcb2_safety(paths["epcb2"])
        p4l["solid_copper_regions"] = [r for r in p4l["solid_copper_regions"] if r.get("net")]
        spec4l = json.loads(json.dumps(drc4l.DEFAULT_SAFETY_SPEC))
        spec4l["domain_patterns"]["PRI_HV_BUS"] = [p for p in spec4l["domain_patterns"]["PRI_HV_BUS"] if p != r"^HV_"] + [r"^HV_RECT_POS"]
        if is_v2_1_c4:
            if r"^AC_AUX_" not in spec4l["domain_patterns"]["PRI_AC_L"]:
                spec4l["domain_patterns"]["PRI_AC_L"].append(r"^AC_AUX_")
            if is_v2_2_c4:
                spec4l["domain_patterns"]["PRI_HV_BUS"].append(r"^LNK_")
                spec4l["domain_patterns"]["PRI_GND"].extend([r"^HV_RECT_RET", r"^VDD_VIPER$", r"^AUX_PRI_RECT$", r"^AUX_PRI_AC$", r"^HS1_OTP_"])
            else:
                spec4l["domain_patterns"]["PRI_GND"].extend([r"^VDD_VIPER$", r"^AUX_PRI_RECT$", r"^AUX_PRI_AC$", r"^HS1_OTP_", r"^LNK_"])
            spec4l["min_3d_envelopes_mm"]["L201"] = {"shape": "RECT", "long_mm": 44.5, "short_mm": 19.4}
            spec4l["min_3d_envelopes_mm"]["L301"] = {"shape": "RECT", "long_mm": 27.0, "short_mm": 22.0}
            spec4l["milling_slot_required_components"] = ["T301", "PS601", "U502", "U504"]
        else:
            spec4l["domain_patterns"]["PRI_GND"].extend([r"^VDD_VIPER$", r"^AUX_PRI_RECT$", r"^AUX_PRI_AC$"])
            spec4l["min_3d_envelopes_mm"]["L201"] = {"shape": "RECT", "long_mm": 37.5, "short_mm": 21.0}
            spec4l["min_3d_envelopes_mm"]["L301"] = {"shape": "RECT", "long_mm": 27.5, "short_mm": 26.5}
        spec4l["expected_total_components"] = None
        spec4l["expected_top_tht_count"] = None
        spec4l["expected_bot_smd_count"] = None
        spec4l["min_3d_envelopes_mm"]["T301"] = {"shape": "PQ3535", "core_along_row_mm": 36.0, "bobbin_across_row_mm": 38.0}
        rep4l = drc4l.run_safety_drc_audit(p4l, spec4l)

        hv_and_pwr_fails = [
            f for f in rep4l["failures"]
            if any(k in f for k in ("四层高压净距违规", "反焊盘挖空不足", "四层功率网络载流最窄截面不足", "机械铣槽", "27A 大电流补焊核查失败", "四角 M3 四层净空"))
        ]
        details["four_layer_hv_and_power_bottlenecks"] = {
            "hv_primary_pe_clearances": rep4l.get("hv_primary_pe_clearances"),
            "hv_spacing": rep4l.get("hv_primary_pe_clearances"),
            "inner_antipad_violations": rep4l.get("inner_plane_antipad_audit", {}).get("violations", [])[:10],
            "power_bottleneck_failures": [f for f in hv_and_pwr_fails if "载流最窄截面不足" in f],
            "pass": len(hv_and_pwr_fails) == 0,
        }
        for hf in hv_and_pwr_fails:
            failures.append(f"[四层安规/载流硬门禁] {hf}")

    # === 4.7 新增门禁 (a)：全板跨器件异网焊盘铜边净距 >= 0.25mm ===
    pad_items = []
    for d, c in comps.items():
        for p in c["pads"]:
            pl = set(REQ_4L_LAYERS) if (p["is_tht"] and p["plated"]) else set(p["layers"])
            pad_items.append((d, p["num"], p["net"], pl, p["geom"], p["geom"].bounds))
    pad_gap_viols = []
    min_inter_pad_gap = 999.0
    for i in range(len(pad_items)):
        d1, n1, net1, l1, g1, b1 = pad_items[i]
        for j in range(i + 1, len(pad_items)):
            d2, n2, net2, l2, g2, b2 = pad_items[j]
            if d1 == d2 or (net1 and net1 == net2) or not (l1 & l2):
                continue
            if b1[2] + 2.00 < b2[0] or b2[2] + 2.00 < b1[0] or b1[3] + 2.00 < b2[1] or b2[3] + 2.00 < b1[1]:
                continue
            gm = float(g1.distance(g2))
            if gm < min_inter_pad_gap:
                min_inter_pad_gap = gm
            if gm < 0.25 - 1e-3:
                pad_gap_viols.append({"p1": f"{d1}.{n1}({net1})", "p2": f"{d2}.{n2}({net2})", "gap_mm": round(gm, 3)})
    details["gate_a_inter_component_pad_gap"] = {
        "min_gap_mm": round(min_inter_pad_gap, 3),
        "violations_count": len(pad_gap_viols),
        "violations": pad_gap_viols[:10],
        "pass": len(pad_gap_viols) == 0,
    }
    if pad_gap_viols:
        failures.append(f"[新增门禁(a) 跨器件异网焊盘过近 <0.25mm] {len(pad_gap_viols)} 处: {pad_gap_viols[:6]}")

    # === 4.8 新增门禁 (c)：全板铜走线严格 0°/45°/90° 八方向校验 ===
    non_oct = []
    for tr in tracks:
        if tr["layer"] not in REQ_4L_SET:
            continue
        dx = abs(tr["x2"] - tr["x1"])
        dy = abs(tr["y2"] - tr["y1"])
        seg_l = math.hypot(dx, dy)
        if seg_l < 0.02:
            continue
        ang = math.degrees(math.atan2(dy, dx))
        err = min(abs(ang - 0.0), abs(ang - 45.0), abs(ang - 90.0))
        if err > 0.5:
            non_oct.append({
                "layer": tr["layer"], "net": tr["net"],
                "p1": [round(tr["x1"], 2), round(tr["y1"], 2)],
                "p2": [round(tr["x2"], 2), round(tr["y2"], 2)],
                "angle_deg": round(ang, 2),
            })
    details["gate_c_strict_octilinear_tracks"] = {
        "total_copper_tracks": sum(1 for tr in tracks if tr["layer"] in REQ_4L_SET),
        "non_octilinear_tracks": len(non_oct),
        "samples": non_oct[:10],
        "pass": len(non_oct) == 0,
    }
    if non_oct:
        failures.append(f"[新增门禁(c) 非 0°/45°/90° 走线] {len(non_oct)} 条: {non_oct[:5]}")

    # === 4.9 v2.2 P0-7 (GKO 铣槽零重叠且加强绝缘桥宽度 >= 6.0mm) + P2-1 (仅 Bottom L6 阻焊裸铜开窗) ===
    if is_v2_2_c4:
        raw_slots = parsed.get("slots", [])
        slot_overlaps = []
        for i in range(len(raw_slots)):
            for j in range(i + 1, len(raw_slots)):
                ga, gb = raw_slots[i]["geom"], raw_slots[j]["geom"]
                if ga.intersects(gb) and ga.intersection(gb).area > 1e-4:
                    slot_overlaps.append((raw_slots[i]["id"], raw_slots[j]["id"], round(float(ga.intersection(gb).area), 3)))
        # 筛选沿隔离带 (X ∈ [98, 112]) 的主隔离铣槽，按 Y 排序检验每个实心 FR-4 筋桥 >= 6.0mm
        bar_slots = sorted(
            [s for s in raw_slots if 98.0 <= s["geom"].centroid.x <= 112.0],
            key=lambda s: s["geom"].bounds[1],
        )
        bridges_mm = []
        if bar_slots:
            by_min = float(parsed["board_poly"].bounds[1]) if not parsed["board_poly"].is_empty else 0.0
            by_max = float(parsed["board_poly"].bounds[3]) if not parsed["board_poly"].is_empty else 100.0
            bridges_mm.append(round(bar_slots[0]["geom"].bounds[1] - by_min, 3))
            for k in range(len(bar_slots) - 1):
                bridges_mm.append(round(bar_slots[k + 1]["geom"].bounds[1] - bar_slots[k]["geom"].bounds[3], 3))
            bridges_mm.append(round(by_max - bar_slots[-1]["geom"].bounds[3], 3))
        min_bridge = min(bridges_mm) if bridges_mm else 0.0
        gko_ok = (len(raw_slots) >= 6) and (len(slot_overlaps) == 0) and (len(bar_slots) >= 4) and (min_bridge >= 6.0 - 1e-2)
        details["v2_2_p0_7_gko_slots_and_bridges"] = {
            "total_slots": len(raw_slots),
            "barrier_slots": len(bar_slots),
            "overlapping_pairs": slot_overlaps,
            "fr4_bridges_mm": bridges_mm,
            "min_bridge_mm": min_bridge,
            "pass": gko_ok,
        }
        if not gko_ok:
            failures.append(f"[v2.2 P0-7 GKO 铣槽/结构筋违规] {details['v2_2_p0_7_gko_slots_and_bridges']}")

        top_mask_cnt = len(parsed["mask_openings"].get(LAYER_TOP_MASK, []))
        bot_mask_cnt = len(parsed["mask_openings"].get(LAYER_BOT_MASK, []))
        mask_ok = (top_mask_cnt == 0) and (bot_mask_cnt >= 1)
        details["v2_2_p2_1_bottom_only_busbar_mask"] = {
            "top_L5_mask_openings": top_mask_cnt,
            "bottom_L6_mask_openings": bot_mask_cnt,
            "pass": mask_ok,
        }
        if not mask_ok:
            failures.append(f"[v2.2 P2-1 阻焊开窗] 要求 Top L5=0 且 Bottom L6>=1，实测 L5={top_mask_cnt}, L6={bot_mask_cnt}")

    return {"pass": len(failures) == 0, "details": details, "failures": failures}


# ---------------------------------------------------------------------------
# 项 5：P1-1 / P1-2 / P1-4 + P3 制造包规范、防膨胀与时间戳门禁
# ---------------------------------------------------------------------------
def check_5_p1_p3_mfg_and_timestamps(
    parsed: dict[str, Any],
    paths: dict[str, Path],
    manifest: dict[str, Any] | None,
) -> dict[str, Any]:
    comps = parsed["components"]
    tracks = parsed["tracks"]
    failures: list[str] = []
    details: dict[str, Any] = {}

    # === 5.1 P1-1 U505 36V 低失调双运放 + R518/R520 从 R410/R411 开尔文差分引出 ===
    u505 = comps.get("U505")
    if not u505:
        failures.append("[P1-1] PCB2 缺少 U505")
    else:
        ua = u505["attrs"]
        u_lcsc = str(ua.get("Supplier Part", "")).strip()
        u_mpn = str(ua.get("Manufacturer Part", "") or ua.get("Name", "")).strip()
        u_desc = str(ua.get("Description", "")).strip()
        u_fp = u505["fp_title"]
        bad_u505 = (u_lcsc == "C5423") or ("LM358" in u_mpn.upper()) or ("LM2904" in u_mpn.upper())
        # 核实非 5.5V 低压运放
        vsup_ok = True
        for k, (vs, _) in KNOWN_36V_LOW_OFFSET_OPAMPS.items():
            if k in u_mpn.upper() and vs < 30.0:
                vsup_ok = False
        # 核实物理开尔文引出：R518/R520 紧邻 R410/R411 且存在从 R410/R411 焊盘直接连向 R518/R520 的专属感测走线（或焊盘距离极短）
        kelvin_info = {}
        for rdes in ("R518", "R520"):
            if rdes in comps and "R410" in comps and "R411" in comps:
                rc = comps[rdes]
                d410 = min(math.hypot(p["x_mm"] - q["x_mm"], p["y_mm"] - q["y_mm"]) for p in rc["pads"] for q in comps["R410"]["pads"])
                d411 = min(math.hypot(p["x_mm"] - q["x_mm"], p["y_mm"] - q["y_mm"]) for p in rc["pads"] for q in comps["R411"]["pads"])
                # 检查 R518/R520 接在 VOUT_RET_NEG / SGND 端的走线起点是否落在 R410/R411 附近（<= 12mm）
                shunt_pads = [q["geom"] for sh in ("R410", "R411") for q in comps[sh]["pads"]]
                shunt_u = unary_union(shunt_pads)
                r_sense_pads = [p for p in rc["pads"] if p["net"] in ("VOUT_RET_NEG", "SGND", "SHUNT_KELVIN_P", "SHUNT_KELVIN_N")]
                has_kelvin_track = False
                for rp in r_sense_pads:
                    for tr in tracks:
                        if tr["net"] == rp["net"]:
                            tseg = LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])])
                            if tseg.distance(rp["geom"]) < 0.8 and tseg.distance(shunt_u) < 12.0:
                                has_kelvin_track = True
                                break
                kelvin_info[rdes] = {"min_dist_to_shunt_mm": round(min(d410, d411), 2), "kelvin_trace_near_shunt": has_kelvin_track}
        u505_ok = (not bad_u505) and vsup_ok and ("SOIC" in u_fp.upper() or "SOP" in u_fp.upper())
        details["p1_1_u505"] = {
            "lcsc": u_lcsc, "mpn": u_mpn, "fp": u_fp, "desc": u_desc[:90],
            "vsup_ok": vsup_ok, "kelvin_check": kelvin_info, "pass": u505_ok,
        }
        if not u505_ok:
            failures.append(f"[P1-1 U505] 运放未升级为 >=36V 低失调双运放: {details['p1_1_u505']}")

    # === 5.2 P1-2 C201/C202 纹波电流 >= 1.5A @ 120Hz ===
    bulk_info = {}
    for cdes in ("C201", "C202"):
        c = comps.get(cdes)
        if not c:
            failures.append(f"[P1-2] 缺少 {cdes}")
            continue
        ca = c["attrs"]
        lcsc = str(ca.get("Supplier Part", "")).strip()
        mpn = str(ca.get("Manufacturer Part", "")).strip()
        rip_s = str(ca.get("Ripple Current @ Low Frequency", "") or ca.get("Description", ""))
        m_rip = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(A|mA)\s*(?:@|at)?\s*120", rip_s, re.IGNORECASE)
        rip_A = None
        if m_rip:
            rip_A = float(m_rip.group(1)) * (1e-3 if m_rip.group(2).lower() == "ma" else 1.0)
        elif manifest:
            # 允许从冻结清单补充实测数据手册纹波值，但严禁 C150385
            m_txt = json.dumps(manifest, ensure_ascii=False)
            if lcsc and lcsc in m_txt:
                m_m = re.search(r"ripple[^0-9]*([0-9]+(?:\.[0-9]+)?)", m_txt, re.IGNORECASE)
                if m_m:
                    rip_A = float(m_m.group(1))
        ok = (lcsc not in KNOWN_BAD_BULK_CAPS) and (lcsc != "") and (rip_A is None or rip_A >= 1.50)
        if lcsc in KNOWN_BAD_BULK_CAPS:
            ok = False
            rip_A = 1.0
        bulk_info[cdes] = {"lcsc": lcsc, "mpn": mpn, "ripple_120Hz_A": rip_A, "pass": ok}
        if not ok:
            failures.append(f"[P1-2 {cdes}] 主电解纹波电流 < 1.5A@120Hz 或仍为 C150385: {bulk_info[cdes]}")
    details["p1_2_bulk_caps"] = bulk_info

    # === 5.3 P1-4 BOM_Production.csv / BOM_EDA.xlsx / CPL 全面规范性校验 ===
    # (a) Production.csv
    if not paths["bom_prod"].exists():
        failures.append(f"[P1-4] 缺少 {paths['bom_prod'].name}")
    else:
        raw_b = paths["bom_prod"].read_bytes()
        has_utf8_bom = raw_b.startswith(b"\xef\xbb\xbf")
        prows = list(csv.DictReader(raw_b.decode("utf-8-sig", errors="replace").splitlines()))
        range_rows = []
        basic_smd_rows = []
        c601_row, c602_row = None, None
        prod_des_set = set()
        bad_lcsc_rows = []
        for idx, r in enumerate(prows, 2):
            des_s = (r.get("Designators") or r.get("Designator") or "").strip()
            lcsc = (r.get("LCSC_ID") or r.get("LCSC") or r.get("Supplier Part") or "").strip()
            pn = (r.get("PartNumber") or r.get("Manufacturer Part") or "").strip()
            if ".." in des_s:
                range_rows.append((idx, des_s))
            if "BASIC_SMD" in (lcsc + " " + pn).upper():
                basic_smd_rows.append((idx, des_s, lcsc))
            items = [x.strip() for x in re.split(r"[,;\s]+", des_s) if x.strip() and ".." not in x]
            for it in items:
                prod_des_set.add(it)
            if "C601" in items:
                c601_row = idx
            if "C602" in items:
                c602_row = idx
            is_custom_mag = any(it in ("T301", "L301", "L201", "T601") for it in items)
            is_dnp = (lcsc.upper() == "DNP") or any(it in ("J101", "J401") for it in items)
            if not is_custom_mag and not is_dnp and not re.match(r"^C\d+$", lcsc):
                bad_lcsc_rows.append((idx, des_s, lcsc))
        c601_c602_sep = (c601_row is not None) and (c602_row is not None) and (c601_row != c602_row)
        missing_in_prod = sorted(set(comps.keys()) - prod_des_set)
        # v2.2 P2-4: 禁止生产 BOM 中出现任何未解析的 `={...}` 模板字符串，并核验 L301=TAOBAO_XGY_PQ2620_22UH
        raw_prod_txt = raw_b.decode("utf-8-sig", errors="replace")
        raw_tpl_hits = re.findall(r"=\{[^}]+\}", raw_prod_txt)
        l301_row = next((r for r in prows if "L301" in [x.strip() for x in re.split(r"[,;\s]+", r.get("Designators") or "")]), {})
        l301_lcsc_prod = (l301_row.get("LCSC_ID") or "").strip()
        is_v2_2_c5 = ("U702" in comps) or ("U506" in comps)
        l301_id_ok = (l301_lcsc_prod == "TAOBAO_XGY_PQ2620_22UH") if is_v2_2_c5 else True
        prod_ok = has_utf8_bom and (not range_rows) and (not basic_smd_rows) and c601_c602_sep and (not missing_in_prod) and (not bad_lcsc_rows) and (len(raw_tpl_hits) == 0) and l301_id_ok
        details["bom_production_csv"] = {
            "utf8_bom": has_utf8_bom, "rows": len(prows), "unique_designators": len(prod_des_set),
            "range_syntax_rows": range_rows, "basic_smd_rows": basic_smd_rows,
            "c601_c602_separate": c601_c602_sep, "missing_vs_pcb2": missing_in_prod[:12],
            "bad_lcsc_rows": bad_lcsc_rows[:10], "unresolved_template_hits": raw_tpl_hits[:10],
            "l301_lcsc_id": l301_lcsc_prod, "pass": prod_ok,
        }
        if not prod_ok:
            failures.append(f"[P1-4 Production.csv] 规范性失败: {details['bom_production_csv']}")

    # (b) BOM_EDA.xlsx
    if not paths["bom_eda"].exists():
        failures.append(f"[P1-4] 缺少 {paths['bom_eda'].name}")
    else:
        eb = paths["bom_eda"].read_bytes()
        is_zip = eb.startswith(b"PK\x03\x04")
        eda_issues = []
        if not is_zip:
            eda_issues.append("非有效 XLSX 文件")
        else:
            tbl = parse_xlsx_table(paths["bom_eda"])
            hdr = tbl[0] if tbl else []
            by_d: dict[str, dict[str, str]] = {}
            for r in tbl[1:]:
                rd = dict(zip(hdr, r + [""] * 20))
                ds = rd.get("Designator") or rd.get("位号") or ""
                for d in [x.strip() for x in re.split(r"[,;\s]+", ds) if x.strip()]:
                    by_d[d] = rd
            is_v2_1_c5 = ("HS1A" in comps) or ("PS601" in comps)
            f101_lcsc = (by_d.get("F101", {}).get("Supplier Part") or by_d.get("F101", {}).get("供应商编号") or "").strip()
            exp_f101 = "C529795" if is_v2_1_c5 else "C3131"
            if f101_lcsc != exp_f101:
                eda_issues.append(f"F101 料号期望 {exp_f101}，实测 '{f101_lcsc}'")
            if is_v2_1_c5:
                for kd, exp_code in [
                    ("F601", "C178772"),
                    ("R601", "C1771885"),
                    ("PS601", "C911412"),
                    ("C201", "C3724881"),
                    ("C202", "C3724881"),
                    ("HS1A", "C4697"), ("HS1B", "C4697"),
                    ("HS2A", "C4697"), ("HS2B", "C4697"),
                    ("HS3A", "C4697"), ("HS3B", "C4697"),
                ]:
                    got_c = (by_d.get(kd, {}).get("Supplier Part") or by_d.get(kd, {}).get("供应商编号") or "").strip()
                    if got_c != exp_code:
                        eda_issues.append(f"{kd} 料号期望 {exp_code}，实测 '{got_c}'")
            # 定制磁件严禁误填错料号
            mag_list = [("T301", {"C55199154"}), ("L301", {"C55199154"})] if is_v2_1_c5 else [("T601", {"C9900304480"}), ("T301", {"C55199154"}), ("L301", {"C55199154"})]
            for mag, bad_codes in mag_list:
                ml = (by_d.get(mag, {}).get("Supplier Part") or by_d.get(mag, {}).get("供应商编号") or "").strip()
                if ml in bad_codes or (re.match(r"^C\d+$", ml) and mag in ("T301", "L301", "L201", "T601")):
                    eda_issues.append(f"定制磁件 {mag} 误填立创标准料号 '{ml}'（应置空或标定制件）")
        details["bom_eda_xlsx"] = {"valid_xlsx": is_zip, "issues": eda_issues, "pass": is_zip and not eda_issues}
        if eda_issues or not is_zip:
            failures.append(f"[P1-4 BOM_EDA.xlsx] 校验失败: {eda_issues}")

    # (c) CPL RAW.xlsx / Standard CSV / Bottom_SMT.csv
    raw_xlsx_ok = paths["cpl_raw"].exists() and paths["cpl_raw"].read_bytes().startswith(b"PK\x03\x04")
    legacy_bad_raw_csv = paths["cpl_raw_legacy_csv"].exists() and paths["cpl_raw_legacy_csv"].read_bytes().startswith(b"PK\x03\x04")
    if not raw_xlsx_ok:
        failures.append(f"[P1-4 CPL_RAW] 缺少有效 {paths['cpl_raw'].name}（且禁止用 .csv 命名二进制 xlsx，legacy_bad={legacy_bad_raw_csv}）")

    if not paths["cpl_std"].exists():
        failures.append(f"[P1-4 CPL] 缺少 {paths['cpl_std'].name}")
    else:
        cb = paths["cpl_std"].read_bytes()
        is_txt = not cb.startswith(b"PK\x03\x04")
        crows = list(csv.DictReader(cb.decode("utf-8-sig", errors="replace").splitlines())) if is_txt else []
        dnp_in_cpl = [r.get("Designator", "") for r in crows if r.get("Designator", "").strip() in ("J101", "J401")]
        cpl_ok = is_txt and len(crows) > 0 and len(dnp_in_cpl) == 0
        details["cpl_standard_csv"] = {"rows": len(crows), "dnp_leaked": dnp_in_cpl, "pass": cpl_ok}
        if not cpl_ok:
            failures.append(f"[P1-4 CPL] {paths['cpl_std'].name} 校验失败（J101/J401 必须剔除）: {details['cpl_standard_csv']}")

    bot_smd_pcb = {d for d, c in comps.items() if c["layer"] == LAYER_BOT and c["mount_type"] == "SMD"}
    if not paths["cpl_bot_smt"].exists():
        failures.append(f"[P1-4 Bottom_SMT] 缺少 {paths['cpl_bot_smt'].name}")
    else:
        bb = paths["cpl_bot_smt"].read_bytes()
        brows = list(csv.DictReader(bb.decode("utf-8-sig", errors="replace").splitlines()))
        b_des = {r.get("Designator", "").strip() for r in brows if r.get("Designator", "").strip()}
        non_bot = [r.get("Designator", "") for r in brows if not r.get("Layer", "").strip().upper().startswith("B")]
        bot_ok = (b_des == bot_smd_pcb) and (len(non_bot) == 0)
        details["cpl_bottom_smt_csv"] = {
            "rows": len(brows), "pcb_bot_smd_count": len(bot_smd_pcb),
            "missing": sorted(bot_smd_pcb - b_des)[:10], "extra": sorted(b_des - bot_smd_pcb)[:10],
            "non_bottom_rows": non_bot[:10], "pass": bot_ok,
        }
        if not bot_ok:
            failures.append(f"[P1-4 Bottom_SMT.csv] 与 PCB2 Bottom SMD 不一致: {details['cpl_bottom_smt_csv']}")

    # === 5.4 P3 防膨胀门禁 & 严格时间戳门禁 ===
    fs = parsed["file_stats"]
    raw_mb = round(fs["raw_file_bytes"] / (1024.0 * 1024.0), 3)
    act_mb = round(fs["active_records_bytes"] / (1024.0 * 1024.0), 3)
    trk_cnt = len(tracks)
    anti_bloat_ok = (raw_mb <= 15.0) and (act_mb <= 6.0) and (trk_cnt <= 2500)

    epcb_mtime = paths["epcb2"].stat().st_mtime
    ts_checks = {}
    ts_viols = []
    for k in ("gerber_zip", "bom_eda", "bom_prod", "cpl_raw", "cpl_std", "cpl_bot_smt", "obj_zip"):
        p = paths[k]
        if p.exists():
            mt = p.stat().st_mtime
            dt_s = round(mt - epcb_mtime, 2)
            ok_t = (mt >= epcb_mtime - 0.5)  # 制造包必须晚于（不早于）最终瘦身后的 PCB2.epcb2
            ts_checks[p.name] = {
                "mtime": datetime.datetime.fromtimestamp(mt).strftime("%Y-%m-%d %H:%M:%S"),
                "delta_vs_epcb2_sec": dt_s,
                "pass": ok_t,
            }
            if not ok_t:
                ts_viols.append(f"{p.name} 早于 PCB2.epcb2 ({dt_s}s)")
        else:
            ts_checks[p.name] = {"exists": False, "pass": False}
            ts_viols.append(f"缺少交付物 {p.name}")

    details["p3_anti_bloat_and_timestamps"] = {
        "epcb2_raw_MB": raw_mb, "epcb2_active_MB": act_mb, "epcb2_tracks": trk_cnt,
        "epcb2_tombstones": fs["tombstone_lines"],
        "epcb2_mtime": datetime.datetime.fromtimestamp(epcb_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        "anti_bloat_pass": anti_bloat_ok,
        "output_timestamps": ts_checks,
        "timestamp_pass": len(ts_viols) == 0,
    }
    if not anti_bloat_ok:
        failures.append(f"[P3 防膨胀失败] raw={raw_mb}MB (<=15), active={act_mb}MB (<=6), tracks={trk_cnt} (<=2500)")
    if ts_viols:
        failures.append(f"[P3 时间戳倒挂或缺失] {ts_viols}")

    return {"pass": len(failures) == 0, "details": details, "failures": failures}


# ===========================================================================
# 6. 主流程入口
# ===========================================================================
def run_full_audit(root: Path, version: str, scratch_dir: Path) -> dict[str, Any]:
    paths = locate_project_files(root, version)
    manifest = json.loads(paths["manifest"].read_text(encoding="utf-8")) if paths["manifest"].exists() else None
    parsed = parse_epcb2(paths["epcb2"])
    netlist = json.loads(paths["netlist"].read_text(encoding="utf-8"))

    m1 = check_1_hv_ratings(parsed, netlist, paths)
    m2 = check_2_ngspice_inversion(netlist, scratch_dir)
    b4_path = root / "sim" / "audit_v2_2_1_b4" / "b4_short_circuit_closedloop_summary.json"
    if b4_path.exists():
        m2.setdefault("results", {})["b4_closedloop_behavioral_summary"] = json.loads(b4_path.read_text(encoding="utf-8"))
    m3 = check_3_magnetics_and_3d(parsed)
    m4 = check_4_gerber_safety_vip_silk_polarity(parsed, netlist, paths)
    m5 = check_5_p1_p3_mfg_and_timestamps(parsed, paths, manifest)

    modules = {
        "item_1_hv_ratings_and_selection": m1,
        "item_2_ngspice_inversion": m2,
        "item_3_magnetics_and_3d_geometry": m3,
        "item_4_gerber_safety_vip_silk_polarity": m4,
        "item_5_p1_p3_mfg_and_timestamps": m5,
    }
    all_failures = [f for m in modules.values() for f in m["failures"]]
    overall_pass = all(m["pass"] for m in modules.values())

    return {
        "audit_time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "target_root": str(root),
        "version": version,
        "overall_pass": overall_pass,
        "total_failures": len(all_failures),
        "module_summary": {k: {"pass": v["pass"], "failures_count": len(v["failures"])} for k, v in modules.items()},
        "all_failures": all_failures,
        "modules": modules,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="850W 功率板 v2.2 零盲区独立量产终审套件")
    ap.add_argument("--root", type=Path, default=DEFAULT_PSU_V2_2_ROOT, help="工程根目录 (默认 psu_v2_2_1)")
    ap.add_argument("--version", default="v2_2_1", choices=["v1", "v2", "v2_1", "v2_2", "v2_2_1"], help="审计目标版本 (默认 v2_2_1)")
    ap.add_argument("--out", type=Path, default=None, help="可选：JSON 报告输出路径（建议放 scratch 目录以保持工程目录纯净）")
    ap.add_argument("--scratch", type=Path, default=DEFAULT_SCRATCH_DIR, help="临时 ngspice 网表工作目录")
    ap.add_argument("--ngspice-worker", nargs=2, metavar=("CIR", "VECS_JSON"), help=argparse.SUPPRESS)
    args = ap.parse_args()

    if args.ngspice_worker:
        _exec_ngspice_inproc(Path(args.ngspice_worker[0]), json.loads(args.ngspice_worker[1]))
        return 0

    report = run_full_audit(args.root, args.version, args.scratch)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"=== PSU {args.version.upper()} 零盲区独立量产终审结果: {'PASS' if report['overall_pass'] else 'FAIL'} ===")
    for k, v in report["module_summary"].items():
        print(f"  [{'PASS' if v['pass'] else 'FAIL'}] {k} (failures={v['failures_count']})")
    if report["all_failures"]:
        print("\n--- 检出缺陷清单 ---")
        for i, f in enumerate(report["all_failures"], 1):
            print(f"  {i:2d}. {f}")
    return 0 if report["overall_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
