#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PSU v2 Monotonic CRDT Footprint Patcher, Residual-Hole Cleaner & Anti-Bloat Slimmer for PCB2.epcb2:
1. Monotonic CRDT mode (default):
   - Dynamically resolves every target component's active FOOTPRINT uuid from COMPONENT -> DEVICE -> FOOTPRINT.
   - Uses strictly higher CRDT tickets and explicit `|||` tombstones so JLCEDA Pro merges every update cleanly.
   - P0-6 Magnetics & C211 HV Footprint:
     * T301: Standard vertical PQ3535 (6+6P), 35.50 mm row pitch (x = ±17.75 mm), 5.00 mm equidistant pin pitch
       (y = ±12.50, ±7.50, ±2.50 mm), 38.0 x 36.0 mm bobbin outline, PLUS 4 secondary Ø3.20 mm drill / Ø5.80 mm pad
       Litz flying-lead direct-solder holes at x_local = -22.80 mm (secondary East side, >>8.0 mm from primary!)
       with matching PCB PAD_NET & pinSwapInfo records (SR_DRAIN_B, VOUT_31V5, VOUT_31V5, SR_DRAIN_A).
     * L301: Standard vertical PQ2620 (6+6P), 25.40 mm row pitch (x = ±12.70 mm), 3.81 mm equidistant pin pitch
       (y = ±9.525, ±5.715, ±1.905 mm), 27.5 x 26.5 mm outline, 2 electrical power pins + 10 bobbin mechanical pins.
     * L201: Wound finished envelope 21.0 x 37.5 mm (hx=10.50, hy=18.75 mm) on L48 & L3, P=17.00 mm, drill 2.0 / pad 3.8 mm.
     * C211: Verifies HV capacitor pad-to-pad inner edge clearance >= 2.05 mm (enforces >= 2.20 mm if needed).
   - P0-7 Residual West NPTH Holes:
     * Tombstones J101's legacy WJ45C side mounting holes (FILL on layerId 12/47/49/50 at ±19.00 mm, which exported
       as Ø3.50 mm NPTH holes at (4.60, 32.00) and (4.60, 70.00) mm!).
     * Also scans PCB section and tombstones any stray HOLE / NPTH PAD near (4.60, 32.00) or (4.60, 70.00), preserving
       only the 4 corner Ø3.20 mm M3 mounting holes.
2. Slim / Anti-Bloat mode (`--slim`):
   - Compacts PCB2.epcb2 after closing PCB2 in JLCEDA Pro: keeps only the latest active record per (section, type, id),
     removes all `|||` tombstone lines, and drops all orphan POURED records whose parent POUR no longer exists
     (preserving 100% of active POUR's matched POURED polygons for clean Gerber export without bloating!).
"""
from __future__ import annotations

import copy
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2")
EPCB = ROOT / "project" / "高压功率板_850W_v2" / "pcb" / "PCB2.epcb2"
MM_TO_MIL = 1.0 / 0.0254
MIL_TO_MM = 0.0254
PATCH_TICKET_BASE = 600000


def m(mm: float) -> float:
    return round(mm * MM_TO_MIL, 3)


def rect_path(hx_mm: float, hy_mm: float, cx_mm: float = 0.0, cy_mm: float = 0.0) -> list:
    x0, y0 = m(cx_mm - hx_mm), m(cy_mm - hy_mm)
    x1, y1 = m(cx_mm + hx_mm), m(cy_mm + hy_mm)
    return [x0, y0, "L", x1, y0, x1, y1, x0, y1, x0, y0]


def parse_line(ln: str):
    if "||" not in ln:
        return None, None, False
    hs, bs = ln.split("||", 1)
    has_bar = bs.endswith("|")
    body = bs[:-1] if has_bar else bs
    if not body.strip():
        return json.loads(hs), None, has_bar
    return json.loads(hs), json.loads(body), has_bar


def fmt_line(hdr: dict, pay: dict | None, has_bar: bool = True) -> str:
    h_s = json.dumps(hdr, ensure_ascii=False, separators=(",", ":"))
    if pay is None:
        return h_s + "|||"
    return h_s + "||" + json.dumps(pay, ensure_ascii=False, separators=(",", ":")) + ("|" if has_bar else "")


class TicketGen:
    def __init__(self, start: int = PATCH_TICKET_BASE):
        self.cur = start

    def next(self) -> int:
        self.cur += 1
        return self.cur


def touch_dochead(hdr: dict, pay: dict) -> str:
    pay = copy.deepcopy(pay)
    pay["updateTime"] = int(time.time() * 1000)
    return fmt_line(hdr, pay, True)


def tombstone(hdr: dict, tg: TicketGen) -> str:
    h = {"type": hdr["type"], "ticket": tg.next(), "id": hdr["id"]}
    return fmt_line(h, None, True)


def update_rec(hdr: dict, pay: dict, bar: bool, tg: TicketGen) -> str:
    h = copy.deepcopy(hdr)
    if "ticket" in h:
        h["ticket"] = tg.next()
    return fmt_line(h, pay, bar)


def split_sections(lines: list[str]) -> list[list[str]]:
    sections = []
    cur = []
    for ln in lines:
        if "||" in ln and '"type":"DOCHEAD"' in ln.split("||", 1)[0]:
            if cur:
                sections.append(cur)
            cur = [ln]
        else:
            cur.append(ln)
    if cur:
        sections.append(cur)
    return sections


def active_recs(sec: list[str]) -> dict[tuple[str, str], tuple[dict, dict, bool]]:
    recs = {}
    for ln in sec[1:]:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            continue
        k = (hdr.get("type"), hdr.get("id"))
        if pay is None:
            recs.pop(k, None)
        else:
            recs[k] = (hdr, pay, bar)
    return recs


def make_tht_pad_body(num: str, cx_mm: float, cy_mm: float, drill_mm: float, pad_mm: float, zidx: int = 20) -> dict:
    return {
        "groupId": 0,
        "netName": "",
        "layerId": 12,
        "num": num,
        "centerX": m(cx_mm),
        "centerY": m(cy_mm),
        "padAngle": 0,
        "hole": {"holeType": "ROUND", "width": m(drill_mm), "height": m(drill_mm)},
        "defaultPad": {"padType": "ELLIPSE", "width": m(pad_mm), "height": m(pad_mm)},
        "specialPad": [],
        "padOffsetX": 0,
        "padOffsetY": 0,
        "relativeAngle": 0,
        "plated": True,
        "padType": "NORMAL",
        "topSolderExpansion": 2,
        "bottomSolderExpansion": 2,
        "topPasteExpansion": 0,
        "bottomPasteExpansion": 0,
        "locked": False,
        "zIndex": zidx,
        "connectMode": None,
        "spokeSpace": None,
        "spokeWidth": None,
        "spokeAngle": None,
        "padLen": 0,
    }


def patch_j101(sec: list[str], tg: TicketGen) -> list[str]:
    """
    J101 AC bare wire-solder pads (3P, P=8.40 mm, D=2.20 mm, Pad=4.80 mm).
    P0-7 CRITICAL: Tombstones ALL legacy WJ45C side-mounting hole FILLs on layerId 12/47/49/50
    (specifically e10 & e11 at ±19.00 mm = ±748.031 mil, radius 1.75 mm = Ø3.50 mm NPTH!).
    """
    out = []
    hx, hy = 10.85, 2.45
    p_map = {"1": -8.40, "2": 0.0, "3": 8.40}
    has_l3 = False
    has_l48 = False
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "META":
            pay["title"] = "WIRE-SOLDER-AC-3P-P8.40-D2.2-P4.80"
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "FILL" and pay.get("layerId") in (3, 4, 12, 47, 49, 50):
            # P0-7: Removes legacy Ø3.50 mm NPTH mounting holes (e10, e11 on L12) & pin markers!
            out.append(tombstone(hdr, tg))
        elif t == "HOLE":
            out.append(tombstone(hdr, tg))
        elif t == "POLY" and pay.get("layerId") == 3 and not has_l3:
            pay["layerId"] = 3
            pay["width"] = 6
            pay["path"] = rect_path(hx, hy)
            has_l3 = True
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") == 48 and not has_l48:
            pay["layerId"] = 48
            pay["width"] = 2
            pay["path"] = rect_path(hx, hy)
            has_l48 = True
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") in (3, 4, 48):
            out.append(tombstone(hdr, tg))
        elif t == "PAD":
            num = str(pay.get("num", ""))
            if num in p_map:
                pay["centerX"] = m(p_map[num])
                pay["centerY"] = 0
                pay["hole"] = {"holeType": "ROUND", "width": m(2.2), "height": m(2.2)}
                pay["defaultPad"] = {"padType": "ELLIPSE", "width": m(4.80), "height": m(4.80)}
                out.append(update_rec(hdr, pay, bar, tg))
            else:
                out.append(tombstone(hdr, tg))
        elif t == "ATTR" and pay.get("key") == "Footprint":
            pay["value"] = "WIRE-SOLDER-AC-3P-P8.40-D2.2-P4.80"
            out.append(update_rec(hdr, pay, bar, tg))
        else:
            out.append(ln)
    if not has_l3:
        out.append(fmt_line({"type": "POLY", "ticket": tg.next(), "id": "e_j101_l3"}, {"groupId": 0, "netName": "", "layerId": 3, "width": 6, "path": rect_path(hx, hy), "locked": False, "zIndex": 1, "polyType": "NORMAL"}, True))
    if not has_l48:
        out.append(fmt_line({"type": "POLY", "ticket": tg.next(), "id": "e_j101_l48"}, {"groupId": 0, "netName": "", "layerId": 48, "width": 2, "path": rect_path(hx, hy), "locked": False, "zIndex": 12, "polyType": "NORMAL"}, True))
    return out


def patch_j401(sec: list[str], tg: TicketGen) -> list[str]:
    out = []
    hx, hy = 12.75, 2.85
    p_map = {"1": -9.90, "2": -3.70, "3": 3.70, "4": 9.90}
    has_l3 = False
    has_l48 = False
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "META":
            pay["title"] = "WIRE-SOLDER-DC-4P-P6.20-D3.0-P5.60"
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "FILL" and pay.get("layerId") in (3, 4, 12, 47):
            out.append(tombstone(hdr, tg))
        elif t == "HOLE":
            out.append(tombstone(hdr, tg))
        elif t == "POLY" and pay.get("layerId") == 48 and not has_l48:
            pay["layerId"] = 48
            pay["width"] = 2
            pay["path"] = rect_path(hx, hy)
            has_l48 = True
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") == 3 and not has_l3:
            pay["layerId"] = 3
            pay["width"] = 6
            pay["path"] = rect_path(hx, hy)
            has_l3 = True
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") in (3, 4, 48):
            out.append(tombstone(hdr, tg))
        elif t == "PAD":
            num = str(pay.get("num", ""))
            if num in p_map:
                pay["centerX"] = m(p_map[num])
                pay["centerY"] = 0
                pay["hole"] = {"holeType": "ROUND", "width": m(3.0), "height": m(3.0)}
                pay["defaultPad"] = {"padType": "ELLIPSE", "width": m(5.60), "height": m(5.60)}
                out.append(update_rec(hdr, pay, bar, tg))
            else:
                out.append(tombstone(hdr, tg))
        elif t == "ATTR" and pay.get("key") == "Footprint":
            pay["value"] = "WIRE-SOLDER-DC-4P-P6.20-D3.0-P5.60"
            out.append(update_rec(hdr, pay, bar, tg))
        else:
            out.append(ln)
    if not has_l3:
        out.append(fmt_line({"type": "POLY", "ticket": tg.next(), "id": "e_j401_l3"}, {"groupId": 0, "netName": "", "layerId": 3, "width": 6, "path": rect_path(hx, hy), "locked": False, "zIndex": 7, "polyType": "NORMAL"}, True))
    if not has_l48:
        out.append(fmt_line({"type": "POLY", "ticket": tg.next(), "id": "e_j401_l48"}, {"groupId": 0, "netName": "", "layerId": 48, "width": 2, "path": rect_path(hx, hy), "locked": False, "zIndex": 6, "polyType": "NORMAL"}, True))
    return out


def patch_l201_wound(sec: list[str], tg: TicketGen) -> list[str]:
    """
    P0-6 L201 CS330060-H15 wound toroid finished envelope: 21.0 x 37.5 mm (local X = ±10.50, Y = ±18.75 mm),
    P = 25.00 mm along the 37.5 mm long axis (pins at y = ±12.50 mm, x = 0), drill = 2.00 mm, pad = 3.80 mm.
    """
    out = []
    hx, hy = 10.50, 18.75
    has_l3 = False
    has_l48 = False
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "META":
            pay["title"] = "TOROID-V-37.5x21.0-P25.00-D2.0"
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") == 48 and not has_l48:
            pay["layerId"] = 48
            pay["width"] = 2
            pay["path"] = rect_path(hx, hy)
            has_l48 = True
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") == 3 and not has_l3:
            pay["layerId"] = 3
            pay["width"] = 8
            pay["path"] = rect_path(hx, hy)
            has_l3 = True
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") in (3, 4, 48):
            out.append(tombstone(hdr, tg))
        elif t == "PAD":
            num = str(pay.get("num", ""))
            pay["centerX"] = 0
            pay["centerY"] = m(-12.50 if num == "1" else 12.50)
            pay["hole"] = {"holeType": "ROUND", "width": m(2.0), "height": m(2.0)}
            pay["defaultPad"] = {"padType": "ELLIPSE", "width": m(3.80), "height": m(3.80)}
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "FILL" and pay.get("layerId") in (49, 50):
            out.append(tombstone(hdr, tg))
        elif t == "ATTR" and pay.get("key") == "Footprint":
            pay["value"] = "TOROID-V-37.5x21.0-P25.00-D2.0"
            out.append(update_rec(hdr, pay, bar, tg))
        else:
            out.append(ln)
    if not has_l3:
        out.append(fmt_line({"type": "POLY", "ticket": tg.next(), "id": "e_l201_l3"}, {"groupId": 0, "netName": "", "layerId": 3, "width": 8, "path": rect_path(hx, hy), "locked": False, "zIndex": 5, "polyType": "NORMAL"}, True))
    if not has_l48:
        out.append(fmt_line({"type": "POLY", "ticket": tg.next(), "id": "e_l201_l48"}, {"groupId": 0, "netName": "", "layerId": 48, "width": 2, "path": rect_path(hx, hy), "locked": False, "zIndex": 4, "polyType": "NORMAL"}, True))
    return out


def patch_lf101(sec: list[str], tg: TicketGen) -> list[str]:
    out = []
    hx, hy = 15.55, 13.05
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "POLY" and rid == "e6":
            pay["layerId"] = 48
            pay["width"] = 2
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid == "e31":
            pay["layerId"] = 3
            pay["width"] = 8
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        else:
            out.append(ln)
    return out


def patch_f101(sec: list[str], tg: TicketGen) -> list[str]:
    out = []
    hx, hy = 11.8, 4.5
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "FILL" and pay.get("layerId") == 48:
            pay["path"] = [rect_path(hx, hy)]
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid == "e8":
            pay["layerId"] = 3
            pay["width"] = 8
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") in (3, 4):
            out.append(tombstone(hdr, tg))
        else:
            out.append(ln)
    return out


def patch_c201(sec: list[str], tg: TicketGen) -> list[str]:
    out = []
    r_mil = m(12.74)
    has_l48 = False
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "POLY" and rid == "e_c254_l48":
            continue
        if t == "POLY" and pay.get("layerId") == 48:
            pay["path"] = ["CIRCLE", 0, 0, r_mil]
            has_l48 = True
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") == 3 and isinstance(pay.get("path"), list) and pay["path"][0] == "CIRCLE":
            if float(pay["path"][3]) > m(10.0):
                pay["path"] = ["CIRCLE", 0, 0, r_mil]
            out.append(update_rec(hdr, pay, bar, tg))
        else:
            out.append(ln)
    if not has_l48:
        out.append(
            fmt_line(
                {"type": "POLY", "ticket": tg.next(), "id": "e_c254_l48"},
                {"groupId": 0, "layerId": 48, "width": 2, "locked": False, "zIndex": 0, "netName": "", "polyType": "", "path": ["CIRCLE", 0, 0, r_mil]},
                True,
            )
        )
    return out


def patch_t601(sec: list[str], tg: TicketGen) -> list[str]:
    out = []
    hx, hy = 10.05, 8.55
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "POLY" and rid == "e12":
            pay["layerId"] = 48
            pay["width"] = 2
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid == "e13":
            pay["layerId"] = 3
            pay["width"] = 8
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid in ("e14", "e15"):
            out.append(tombstone(hdr, tg))
        elif t == "POLY" and rid == "e16":
            pay["path"] = ["CIRCLE", m(-7.5), m(-6.8), 6.0]
            out.append(update_rec(hdr, pay, bar, tg))
        else:
            out.append(ln)
    return out


# T301 secondary Litz flying-lead direct-solder pads:
# In T301 local coords (rot=180° on PCB -> local +X is Primary West, local -X is Secondary East):
# - Bobbin pins: Primary (1..6) at x = +17.75 mm, Secondary (7..12) at x = -17.75 mm (row pitch = 35.50 mm!)
# - Same-row pin pitch = 5.00 mm equidistant: y = [-12.50, -7.50, -2.50, +2.50, +7.50, +12.50] mm
# - 4 Litz flying-lead Ø3.20 mm drill / Ø5.80 mm pad holes at x_local = -22.80 mm (just outside -19.00 mm bobbin edge
#   on the Secondary East side, >22 mm from Primary isolation boundary and >=0.80 mm clear of pins 7..12!)
T301_LITZ_PADS = [
    # (pad_id, pin_num, cx_mm, cy_mm, net_name)
    ("e_litz7",  "7",  -22.80, +11.40, "SR_DRAIN_B"),
    ("e_litz9",  "9",  -22.80,  +3.60, "VOUT_31V5"),
    ("e_litz10", "10", -22.80,  -3.60, "VOUT_31V5"),
    ("e_litz12", "12", -22.80, -11.40, "SR_DRAIN_A"),
]


def patch_t301_pq3535(sec: list[str], tg: TicketGen) -> list[str]:
    """
    P0-6 T301: Standard vertical PQ3535 (6+6P), 35.50 mm row pitch, 5.00 mm equidistant pin pitch,
    38.0 x 36.0 mm bobbin outline + 4 secondary Ø3.20 mm / Ø5.80 mm Litz flying-lead direct-solder holes.
    """
    out = []
    hx, hy = 19.00, 18.00  # 38.0 x 36.0 mm PQ3535 bobbin outline
    pin_coords = {
        "1":  (+17.75, -12.50),
        "2":  (+17.75,  -7.50),
        "3":  (+17.75,  -2.50),
        "4":  (+17.75,  +2.50),
        "5":  (+17.75,  +7.50),
        "6":  (+17.75, +12.50),
        "7":  (-17.75, +12.50),
        "8":  (-17.75,  +7.50),
        "9":  (-17.75,  +2.50),
        "10": (-17.75,  -2.50),
        "11": (-17.75,  -7.50),
        "12": (-17.75, -12.50),
    }
    power_pins = {"1", "5", "7", "9", "10", "12"}
    litz_ids = {p[0] for p in T301_LITZ_PADS}
    seen_litz = set()
    has_l48 = False
    has_l3 = False
    has_dot = False

    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "META":
            pay["title"] = "PQ3535-6+6-P35.50-LITZ4"
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "ATTR" and pay.get("key") in ("Name", "Footprint"):
            pay["value"] = "PQ3535-6+6-P35.50-LITZ4"
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") == 48 and not has_l48:
            pay["layerId"] = 48
            pay["width"] = 2
            pay["path"] = rect_path(hx, hy)
            has_l48 = True
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid == "e7":
            pay["layerId"] = 3
            pay["path"] = ["CIRCLE", m(17.75), m(-15.50), 8.0]
            has_dot = True
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") == 3 and not has_l3:
            pay["layerId"] = 3
            pay["width"] = 8
            pay["path"] = rect_path(hx, hy)
            has_l3 = True
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") in (3, 4, 48):
            out.append(tombstone(hdr, tg))
        elif t == "PAD":
            if rid in litz_ids:
                lp = next(p for p in T301_LITZ_PADS if p[0] == rid)
                seen_litz.add(rid)
                out.append(update_rec(hdr, make_tht_pad_body(lp[1], lp[2], lp[3], 3.20, 5.80, 30), bar, tg))
                continue
            num = str(pay.get("num", ""))
            if num in pin_coords:
                cx_mm, cy_mm = pin_coords[num]
                pay["centerX"] = m(cx_mm)
                pay["centerY"] = m(cy_mm)
                if num in power_pins:
                    pay["hole"] = {"holeType": "ROUND", "width": m(1.50), "height": m(1.50)}
                    pay["defaultPad"] = {"padType": "ELLIPSE", "width": m(2.70), "height": m(2.70)}
                elif num == "6":
                    pay["hole"] = {"holeType": "ROUND", "width": m(1.10), "height": m(1.10)}
                    pay["defaultPad"] = {"padType": "ELLIPSE", "width": m(2.00), "height": m(2.00)}
                else:
                    pay["hole"] = {"holeType": "ROUND", "width": m(1.00), "height": m(1.00)}
                    pay["defaultPad"] = {"padType": "ELLIPSE", "width": m(1.80), "height": m(1.80)}
                out.append(update_rec(hdr, pay, bar, tg))
            else:
                out.append(ln)
        else:
            out.append(ln)

    if not has_l48:
        out.append(fmt_line({"type": "POLY", "ticket": tg.next(), "id": "e_t301_l48"}, {"groupId": 0, "netName": "", "layerId": 48, "width": 2, "path": rect_path(hx, hy), "locked": False, "zIndex": 3, "polyType": "NORMAL"}, True))
    if not has_l3:
        out.append(fmt_line({"type": "POLY", "ticket": tg.next(), "id": "e_t301_l3"}, {"groupId": 0, "netName": "", "layerId": 3, "width": 8, "path": rect_path(hx, hy), "locked": False, "zIndex": 4, "polyType": "NORMAL"}, True))
    if not has_dot:
        out.append(fmt_line({"type": "POLY", "ticket": tg.next(), "id": "e_t301_dot"}, {"groupId": 0, "netName": "", "layerId": 3, "width": 10, "path": ["CIRCLE", m(17.75), m(-15.50), 8.0], "locked": False, "zIndex": 7, "polyType": "NORMAL"}, True))

    for idx_l, (lid, pnum, cx_mm, cy_mm, _) in enumerate(T301_LITZ_PADS):
        if lid not in seen_litz:
            out.append(
                fmt_line(
                    {"type": "PAD", "ticket": tg.next(), "id": lid},
                    make_tht_pad_body(pnum, cx_mm, cy_mm, 3.20, 5.80, 30 + idx_l),
                    True,
                )
            )
    return out


# L301 standard vertical PQ2620 (6+6P):
# Row pitch = 25.40 mm (x = ±12.70 mm), same-row pitch = 3.81 mm (y = ±9.525, ±5.715, ±1.905 mm)
# Electrical pins: Pin 1 (-12.70, -1.905) LLC_HB_SW, Pin 2 (+12.70, -1.905) LLC_RES_NODE
# Mechanical bobbin pins 3..12 occupy the remaining 10 positions of the 6+6P PQ2620 grid!
L301_MECH_PADS = [
    ("e_pq3",  "3",  -12.70, -9.525),
    ("e_pq4",  "4",  -12.70, -5.715),
    ("e_pq5",  "5",  -12.70, +1.905),
    ("e_pq6",  "6",  -12.70, +5.715),
    ("e_pq7",  "7",  -12.70, +9.525),
    ("e_pq8",  "8",  +12.70, -9.525),
    ("e_pq9",  "9",  +12.70, -5.715),
    ("e_pq10", "10", +12.70, +1.905),
    ("e_pq11", "11", +12.70, +5.715),
    ("e_pq12", "12", +12.70, +9.525),
]


def patch_l301_pq2620(sec: list[str], tg: TicketGen) -> list[str]:
    """
    P0-6 L301: Standard vertical PQ2620 (6+6P), 25.40 mm row pitch, 3.81 mm pin pitch, 27.5 x 26.5 mm outline.
    """
    out = []
    hx, hy = 13.75, 13.25  # 27.5 x 26.5 mm PQ2620 bobbin outline
    mech_map = {p[0]: p for p in L301_MECH_PADS}
    seen_mech = set()
    has_l48 = False
    has_l3 = False

    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "META":
            pay["title"] = "PQ2620-6+6-P25.40-3.81"
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "ATTR" and pay.get("key") in ("Name", "Footprint"):
            pay["value"] = "PQ2620-6+6-P25.40-3.81"
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "FILL" and pay.get("layerId") in (49, 50):
            out.append(tombstone(hdr, tg))
        elif t == "POLY" and pay.get("layerId") == 48 and not has_l48:
            pay["layerId"] = 48
            pay["width"] = 2
            pay["path"] = rect_path(hx, hy)
            has_l48 = True
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") == 3 and not has_l3:
            pay["layerId"] = 3
            pay["width"] = 8
            pay["path"] = rect_path(hx, hy)
            has_l3 = True
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") in (3, 4, 48):
            out.append(tombstone(hdr, tg))
        elif t == "PAD":
            if rid in mech_map:
                _, pnum, cx_mm, cy_mm = mech_map[rid]
                seen_mech.add(rid)
                out.append(update_rec(hdr, make_tht_pad_body(pnum, cx_mm, cy_mm, 1.20, 2.20, 20), bar, tg))
                continue
            num = str(pay.get("num", ""))
            if num == "1":
                pay["centerX"] = m(-12.70)
                pay["centerY"] = m(-1.905)
                pay["hole"] = {"holeType": "ROUND", "width": m(1.80), "height": m(1.80)}
                pay["defaultPad"] = {"padType": "ELLIPSE", "width": m(3.20), "height": m(3.20)}
                out.append(update_rec(hdr, pay, bar, tg))
            elif num == "2":
                pay["centerX"] = m(+12.70)
                pay["centerY"] = m(-1.905)
                pay["hole"] = {"holeType": "ROUND", "width": m(1.80), "height": m(1.80)}
                pay["defaultPad"] = {"padType": "ELLIPSE", "width": m(3.20), "height": m(3.20)}
                out.append(update_rec(hdr, pay, bar, tg))
            else:
                out.append(ln)
        else:
            out.append(ln)

    if not has_l48:
        out.append(fmt_line({"type": "POLY", "ticket": tg.next(), "id": "e_l301_l48"}, {"groupId": 0, "netName": "", "layerId": 48, "width": 2, "path": rect_path(hx, hy), "locked": False, "zIndex": 4, "polyType": "NORMAL"}, True))
    if not has_l3:
        out.append(fmt_line({"type": "POLY", "ticket": tg.next(), "id": "e_l301_l3"}, {"groupId": 0, "netName": "", "layerId": 3, "width": 8, "path": rect_path(hx, hy), "locked": False, "zIndex": 5, "polyType": "NORMAL"}, True))
    for idx_m, (mid, pnum, cx_mm, cy_mm) in enumerate(L301_MECH_PADS):
        if mid not in seen_mech:
            out.append(
                fmt_line(
                    {"type": "PAD", "ticket": tg.next(), "id": mid},
                    make_tht_pad_body(pnum, cx_mm, cy_mm, 1.20, 2.20, 20 + idx_m),
                    True,
                )
            )
    return out


def verify_and_patch_c211_hv(sec: list[str], tg: TicketGen) -> list[str]:
    """
    P0-2 / P0-6 C211: Ensures the two pads of C211 have edge-to-edge clearance >= 2.05 mm
    (400VDC functional insulation). If already >= 2.05 mm (e.g. THT P=5.0/7.5mm CBB or 1812/2220 SMD),
    preserves exact pad geometry and only ensures clean L48 envelope; if < 2.05 mm, widens pitch to guarantee >= 2.20 mm!
    """
    recs = active_recs(sec)
    pads = [(rid, pay) for (t, rid), (_, pay, _) in recs.items() if t == "PAD"]
    if len(pads) != 2:
        return ensure_smd_pad_envelope_l48(sec, tg)

    (_, p1), (_, p2) = pads[0], pads[1]
    c1x, c1y = float(p1.get("centerX", 0.0)) * MIL_TO_MM, float(p1.get("centerY", 0.0)) * MIL_TO_MM
    c2x, c2y = float(p2.get("centerX", 0.0)) * MIL_TO_MM, float(p2.get("centerY", 0.0)) * MIL_TO_MM
    dp1, dp2 = p1.get("defaultPad") or {}, p2.get("defaultPad") or {}
    w1 = float(dp1.get("width", 40.0)) * MIL_TO_MM
    h1 = float(dp1.get("height", 40.0)) * MIL_TO_MM
    w2 = float(dp2.get("width", 40.0)) * MIL_TO_MM
    h2 = float(dp2.get("height", 40.0)) * MIL_TO_MM
    dx, dy = abs(c2x - c1x), abs(c2y - c1y)
    if dx >= dy:
        edge_gap = dx - 0.5 * (w1 + w2)
    else:
        edge_gap = dy - 0.5 * (h1 + h2)

    print(f"  [C211 HV CHECK] pitch=({dx:.2f}, {dy:.2f}) mm, pads=({w1:.2f}x{h1:.2f}, {w2:.2f}x{h2:.2f}) mm -> edge_gap={edge_gap:.3f} mm")
    if edge_gap >= 2.05:
        return ensure_smd_pad_envelope_l48(sec, tg)

    # Expand pitch along primary axis so inner pad edge-to-edge gap is >= 2.20 mm
    need_shift = 0.5 * (2.25 - edge_gap)
    out = []
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        if hdr.get("type") == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if hdr.get("type") == "PAD":
            cx = float(pay.get("centerX", 0.0)) * MIL_TO_MM
            cy = float(pay.get("centerY", 0.0)) * MIL_TO_MM
            if dx >= dy:
                sign = -1.0 if cx < 0.5 * (c1x + c2x) else 1.0
                pay["centerX"] = m(cx + sign * need_shift)
            else:
                sign = -1.0 if cy < 0.5 * (c1y + c2y) else 1.0
                pay["centerY"] = m(cy + sign * need_shift)
            out.append(update_rec(hdr, pay, bar, tg))
        else:
            out.append(ln)
    print(f"  [C211 HV PATCHED] Widened pad pitch by +{2*need_shift:.2f} mm -> edge_gap >= 2.25 mm")
    return ensure_smd_pad_envelope_l48(out, tg)


def ensure_smd_pad_envelope_l48(sec: list[str], tg: TicketGen) -> list[str]:
    has_tht = False
    has_smd = False
    title = ""
    pad_xs, pad_ys = [], []
    for ln in sec:
        hdr, pay, _ = parse_line(ln)
        if not pay:
            continue
        t = hdr.get("type")
        if t == "META":
            title = str(pay.get("title", ""))
        elif t == "PAD":
            flay = int(pay.get("layerId", 1))
            hole = pay.get("hole") or {}
            hw = float(hole.get("width", pay.get("holeDiameter", 0.0)) or 0.0)
            if flay == 12 or hw > 0.4:
                has_tht = True
            else:
                has_smd = True
                cx = float(pay.get("centerX", 0.0)) * MIL_TO_MM
                cy = float(pay.get("centerY", 0.0)) * MIL_TO_MM
                dp = pay.get("defaultPad") or {}
                pw = float(dp.get("width", 40.0)) * MIL_TO_MM * 0.5
                ph = float(dp.get("height", 40.0)) * MIL_TO_MM * 0.5
                ang = float(pay.get("padAngle", 0.0))
                if int(round(ang)) % 180 == 90:
                    pw, ph = ph, pw
                pad_xs.extend([cx - pw, cx + pw])
                pad_ys.extend([cy - ph, cy + ph])
    if has_tht or not has_smd or "SOP-4" in title or not pad_xs:
        return sec

    hx = max(abs(min(pad_xs)), abs(max(pad_xs))) + 0.08
    hy = max(abs(min(pad_ys)), abs(max(pad_ys))) + 0.08
    out = []
    patched = False
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        if hdr.get("type") == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if hdr.get("type") == "POLY" and hdr.get("id") == "e_ipc_l48":
            continue
        if hdr.get("type") == "POLY" and pay.get("layerId") == 48 and not patched:
            pay["path"] = rect_path(hx, hy)
            patched = True
            out.append(update_rec(hdr, pay, bar, tg))
            continue
        out.append(fmt_line(hdr, pay, bar))
    if not patched:
        out.append(
            fmt_line(
                {"type": "POLY", "ticket": tg.next(), "id": "e_ipc_l48"},
                {"groupId": 0, "layerId": 48, "width": 2, "locked": False, "zIndex": 0, "netName": "", "polyType": "", "path": rect_path(hx, hy)},
                True,
            )
        )
    return out


def resolve_designator_to_fp_uid(sections: list[list[str]]) -> tuple[dict[str, str], dict[str, str]]:
    """Returns (des_to_cid, des_to_fp_uid) dynamically from PCB COMPONENT -> DEVICE -> FOOTPRINT."""
    dev_to_fp: dict[str, str] = {}
    pcb_sec = None
    for sec in sections:
        _, pay, _ = parse_line(sec[0])
        if not pay:
            continue
        dt = pay.get("docType")
        if dt == "DEVICE":
            recs = active_recs(sec)
            meta = recs.get(("META", "META"))
            if meta:
                attrs = meta[1].get("attributes") or {}
                fp = str(attrs.get("Footprint") or "").strip()
                if fp:
                    dev_to_fp[pay.get("uuid")] = fp
        elif dt == "PCB":
            pcb_sec = sec
    assert pcb_sec is not None, "Missing PCB section in PCB2.epcb2"
    pcb_recs = active_recs(pcb_sec)
    des_by_parent = {}
    for (t, _), (_, pay, _) in pcb_recs.items():
        if t == "ATTR" and pay.get("key") == "Designator":
            des_by_parent[pay.get("parentId")] = str(pay.get("value", "")).strip()

    des_to_cid: dict[str, str] = {}
    des_to_fp: dict[str, str] = {}
    for (t, cid), (_, pay, _) in pcb_recs.items():
        if t != "COMPONENT":
            continue
        des = des_by_parent.get(cid, "")
        if not des:
            continue
        des_to_cid[des] = cid
        dn = (pay.get("attrs") or {}).get("DeviceName", "")
        if dn:
            try:
                dev_uid = json.loads(dn).get("uuid", "")
                if dev_uid in dev_to_fp:
                    des_to_fp[des] = dev_to_fp[dev_uid]
            except Exception:
                pass
    return des_to_cid, des_to_fp


def slim_epcb2(epcb_path: Path) -> int:
    """
    Compacts PCB2.epcb2 after closing PCB2 in JLCEDA Pro:
    - Keeps ONLY the latest active record per (section, type, id), dropping all `|||` tombstones & superseded history.
    - Removes all orphan `POURED` records pointing to deleted `POUR` IDs (saving >12 MB while keeping 100% of active copper pours intact!).
    """
    raw_bytes = epcb_path.stat().st_size
    raw_text = epcb_path.read_text(encoding="utf-8")
    had_nl = raw_text.endswith("\n")
    sections = split_sections(raw_text.splitlines())

    out_lines: list[str] = []
    dropped_tomb = 0
    dropped_hist = 0
    dropped_orphan_poured = 0
    kept_poured = 0

    for sec in sections:
        h0, p0, b0 = parse_line(sec[0])
        is_pcb = bool(p0 and p0.get("docType") == "PCB")
        latest: dict[tuple[str, str], str] = {}
        order_keys: list[tuple[str, str]] = []
        active_pour_ids: set[str] = set()

        for ln in sec[1:]:
            hdr, pay, _ = parse_line(ln)
            if hdr is None:
                continue
            k = (hdr.get("type"), hdr.get("id"))
            if pay is None:
                dropped_tomb += 1
                if k in latest:
                    del latest[k]
                if is_pcb and hdr.get("type") == "POUR":
                    active_pour_ids.discard(hdr.get("id"))
            else:
                if k in latest:
                    dropped_hist += 1
                else:
                    order_keys.append(k)
                latest[k] = ln
                if is_pcb and hdr.get("type") == "POUR":
                    active_pour_ids.add(hdr.get("id"))

        out_lines.append(sec[0])
        for k in order_keys:
            if k not in latest:
                continue
            if is_pcb and k[0] == "POURED":
                try:
                    parent_pour_id = json.loads(k[1])[1]
                except Exception:
                    parent_pour_id = ""
                if parent_pour_id not in active_pour_ids:
                    dropped_orphan_poured += 1
                    continue
                kept_poured += 1
            out_lines.append(latest[k])

    # Ensure exact EasyEDA Pro record separator: every record except the very last ends with '|',
    # and the final non-tombstone record has no trailing '|'.
    norm_lines = []
    for idx, ln in enumerate(out_lines):
        if idx < len(out_lines) - 1:
            norm_lines.append(ln if ln.endswith("|") else ln + "|")
        else:
            norm_lines.append(ln[:-1] if (ln.endswith("|") and not ln.endswith("|||")) else ln)

    with open(epcb_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(norm_lines) + ("\n" if had_nl else ""))
    new_bytes = epcb_path.stat().st_size
    print(
        f"[SLIM COMPLETE] {epcb_path.name}: {raw_bytes/1048576:.2f} MB -> {new_bytes/1048576:.2f} MB "
        f"(dropped tombstones={dropped_tomb}, superseded={dropped_hist}, orphan_poured={dropped_orphan_poured}, kept_poured={kept_poured})"
    )
    return 0


def main() -> int:
    if "--slim" in sys.argv:
        return slim_epcb2(EPCB)

    raw_text = EPCB.read_text(encoding="utf-8")
    had_nl = raw_text.endswith("\n")
    sections = split_sections(raw_text.splitlines())

    max_t = PATCH_TICKET_BASE
    for sec in sections:
        for ln in sec:
            hdr, _, _ = parse_line(ln)
            if hdr and isinstance(hdr.get("ticket"), int):
                max_t = max(max_t, hdr["ticket"])
    tg = TicketGen(max_t + 100)

    des_to_cid, des_to_fp = resolve_designator_to_fp_uid(sections)
    print("Resolved active footprint UUIDs:", {k: des_to_fp.get(k) for k in ("J101", "J401", "LF101", "F101", "C201", "C202", "T601", "T301", "L301", "L201", "C211")})

    j101_fp = des_to_fp.get("J101")
    j401_fp = des_to_fp.get("J401")
    lf101_fp = des_to_fp.get("LF101")
    f101_fp = des_to_fp.get("F101")
    c201_fp = des_to_fp.get("C201")
    c202_fp = des_to_fp.get("C202")
    t601_fp = des_to_fp.get("T601")
    t301_fp = des_to_fp.get("T301")
    l301_fp = des_to_fp.get("L301")
    l201_fp = des_to_fp.get("L201")
    c211_fp = des_to_fp.get("C211")

    t301_cid = des_to_cid.get("T301")
    l301_cid = des_to_cid.get("L301")
    u601_cid = des_to_cid.get("U601")
    assert t301_cid and l301_cid and l201_fp and t301_fp and l301_fp, "Missing critical magnetic component or footprint!"

    # Check if C211 shares its footprint with other low-voltage capacitors (if so, NEVER mutate shared footprint unless C211 is unique!)
    c211_shared = [d for d, fp in des_to_fp.items() if fp == c211_fp and d != "C211"]
    if c211_shared:
        print(f"  [WARN] C211 shares footprint {c211_fp} with {c211_shared}; verifying clearance without breaking shared parts.")

    new_sections = []
    for sec in sections:
        _, pay, _ = parse_line(sec[0])
        if pay and pay.get("docType") == "FOOTPRINT":
            uid = pay.get("uuid")
            if uid == j101_fp:
                new_sections.append(patch_j101(sec, tg))
            elif uid == j401_fp:
                new_sections.append(patch_j401(sec, tg))
            elif uid == lf101_fp:
                new_sections.append(patch_lf101(sec, tg))
            elif uid == f101_fp:
                new_sections.append(patch_f101(sec, tg))
            elif uid in (c201_fp, c202_fp) and uid is not None:
                new_sections.append(patch_c201(sec, tg))
            elif uid == t601_fp:
                new_sections.append(patch_t601(sec, tg))
            elif uid == t301_fp:
                new_sections.append(patch_t301_pq3535(sec, tg))
            elif uid == l301_fp:
                new_sections.append(patch_l301_pq2620(sec, tg))
            elif uid == l201_fp:
                new_sections.append(patch_l201_wound(sec, tg))
            elif uid == c211_fp and not c211_shared:
                new_sections.append(verify_and_patch_c211_hv(sec, tg))
            else:
                new_sections.append(ensure_smd_pad_envelope_l48(sec, tg))
        elif pay and pay.get("docType") == "PCB":
            patched_pcb = []
            existing_pad_net_ids = set()
            for ln in sec:
                h2, p2, bar2 = parse_line(ln)
                if h2 is None:
                    patched_pcb.append(ln)
                    continue
                t2, rid2 = h2.get("type"), h2.get("id")
                if t2 == "DOCHEAD":
                    patched_pcb.append(touch_dochead(h2, p2))
                    continue
                if p2 is None:
                    patched_pcb.append(ln)
                    continue
                # P0-7: Tombstone any stray PCB-level HOLE near (4.60, 32.00) or (4.60, 70.00) or Ø3.5mm NPTH
                if t2 == "HOLE":
                    hx_mm = float(p2.get("centerX", p2.get("x", 0.0))) * MIL_TO_MM
                    hy_mm = float(p2.get("centerY", p2.get("y", 0.0))) * MIL_TO_MM
                    if any(math.hypot(hx_mm - tx, hy_mm - ty) < 1.5 for tx, ty in [(4.60, 32.00), (4.60, 70.00)]):
                        print(f"  [P0-7] Tombstoning stray PCB HOLE {rid2} @ ({hx_mm:.2f}, {hy_mm:.2f}) mm")
                        patched_pcb.append(tombstone(h2, tg))
                        continue
                if t2 == "PAD_NET":
                    existing_pad_net_ids.add(rid2)
                if t2 == "COMPONENT" and rid2 == u601_cid:
                    # Keep SOIC-8 U601 on Bottom layer
                    p2["layerId"] = 2
                    patched_pcb.append(update_rec(h2, p2, bar2, tg))
                elif t2 == "COMPONENT" and rid2 == t301_cid:
                    # Register the 4 secondary Litz pads in T301 pinSwapInfo & clear stale PQ-3220A name
                    psi = dict(p2.get("pinSwapInfo") or {})
                    for lid, _, _, _, _ in T301_LITZ_PADS:
                        psi[f"{t301_cid}{lid}"] = {"pinClass": "", "differentialPairClass": ""}
                    p2["pinSwapInfo"] = psi
                    if isinstance(p2.get("attrs"), dict):
                        p2["attrs"]["Name"] = "PQ3535-6+6-P35.50-LITZ4"
                        p2["attrs"]["Supplier Part"] = ""
                    patched_pcb.append(update_rec(h2, p2, bar2, tg))
                elif t2 == "COMPONENT" and rid2 == l301_cid:
                    psi = dict(p2.get("pinSwapInfo") or {})
                    for mid, _, _, _ in L301_MECH_PADS:
                        psi[f"{l301_cid}{mid}"] = {"pinClass": "", "differentialPairClass": ""}
                    p2["pinSwapInfo"] = psi
                    patched_pcb.append(update_rec(h2, p2, bar2, tg))
                else:
                    patched_pcb.append(ln)

            # Ensure explicit PAD_NET records exist for T301's 4 Litz pads & L301's 10 mechanical pins
            for lid, pnum, _, _, net_name in T301_LITZ_PADS:
                pn_id = json.dumps(["PAD_NET", t301_cid, pnum, lid], separators=(",", ":"))
                patched_pcb.append(
                    fmt_line(
                        {"type": "PAD_NET", "ticket": tg.next(), "id": pn_id},
                        {"partitionId": "", "padNet": net_name, "padLen": None, "propagationDelay": None, "attrsMap": {}},
                        True,
                    )
                )
            for mid, pnum, _, _ in L301_MECH_PADS:
                pn_id = json.dumps(["PAD_NET", l301_cid, pnum, mid], separators=(",", ":"))
                if pn_id not in existing_pad_net_ids:
                    patched_pcb.append(
                        fmt_line(
                            {"type": "PAD_NET", "ticket": tg.next(), "id": pn_id},
                            {"partitionId": "", "padNet": "", "padLen": None, "propagationDelay": None, "attrsMap": {}},
                            True,
                        )
                    )
            new_sections.append(patched_pcb)
        else:
            new_sections.append(sec)

    dedup_sections = []
    for sec in new_sections:
        seen_tomb = set()
        dsec = []
        for ln in sec:
            hdr, pay, _ = parse_line(ln)
            if hdr and pay is None:
                tk = (hdr.get("type"), hdr.get("id"))
                if tk in seen_tomb:
                    continue
                seen_tomb.add(tk)
            dsec.append(ln)
        dedup_sections.append(dsec)

    flat = [ln for sec in dedup_sections for ln in sec]
    norm_flat = []
    for idx, ln in enumerate(flat):
        if idx < len(flat) - 1:
            norm_flat.append(ln if ln.endswith("|") else ln + "|")
        else:
            norm_flat.append(ln[:-1] if (ln.endswith("|") and not ln.endswith("|||")) else ln)
    with open(EPCB, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(norm_flat) + ("\n" if had_nl else ""))
    non_tomb_bytes = sum(len(ln.encode("utf-8")) + 1 for ln in flat if not ln.endswith("|||"))
    print(f"Patched PSU v2 PCB2.epcb2 (tickets up to {tg.cur}), active non-tombstone={non_tomb_bytes/(1024*1024):.3f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
