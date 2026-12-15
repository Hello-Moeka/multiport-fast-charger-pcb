"""Apply v2.0.2 Third-Audit fixes to PCB2.epcb2 (and sync embedded footprints to P1..P5.esch2):
1. Fix embedded footprint silkscreen overlaps (VSON-CLIP-8 side bars e13/e14 -> +/-112 mil).
2. Module A (AUD3-01): Eliminate L101..L401 vs C106..C406 3D body collision cleanly with B5-FINAL spacious horizontal row/column layout:
   - C106..C406 -> X = 70.95 mm (+1.40 mm), ang = 0
   - R101..R401 -> X = 79.20 mm, Y = Y0 + 4.45 mm, ang = 0 (horizontal, R*01.2 CSN right next to Q*03 Drain)
   - C107..C407 -> X = 78.90 mm, Y = Y0 + 0.55 mm, ang = 0 (horizontal)
   - C108..C408 -> X = 78.60 mm, Y = Y0 - 3.05 mm, ang = 0 (horizontal)
   - C109..C409 -> X = 78.60 mm, Y = Y0 - 5.60 mm, ang = 0 (horizontal)
   - Rebuild/adjust connected L1/L16/L17 tracks, companion GND/VOUT/CSN/VBUS_SENSE/C2_CC2/C3_CC2 vias, and L4_C*_VOUT pours.
3. Module B (AUD3-04):
   - Move ALL 2-pin large SMD power pad VIPs (F1401, D1401, F801..F1301, L101..L601) outside GTS (>= 0.38 mm)
     with dense 0.30/0.60 mm via arrays + wide L1 copper straps and extended inner pours.
   - Enforce annular ring >= 0.150 mm on 100% of vias:
     * 0.25/0.50 -> 0.20/0.50 (AR=0.150 mm)
     * 0.30/0.55 -> 0.25/0.55 (AR=0.150 mm)
     * 0.20/0.44 -> 0.20/0.50 (AR=0.150 mm)
     * MOS Drain thermal VIPs -> 0.25/0.55 (AR=0.150 mm, less solder wicking)
   - Update PCB viaSize rule minRadius -> 0.25 mm (0.50 mm dia).
4. Module C (AUD3-02):
   - Relocate ALL outside-pad vias with GTS or GBS drill-to-mask < 0.358 mm (including any edge-straddling
     vias near F1401/0805/1210/2512/Q502) to >= 0.358 mm cleanly while keeping >= 4.0 mil copper spacing,
     AND nudge any track segments if a 0.20/0.50 resized via got closer than 0.103 mm (4.05 mil).
"""
from __future__ import annotations

import heapq
import json
import math
from collections import defaultdict
from pathlib import Path
import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\v2.0.2")
PROJ = ROOT / "project" / "六口快充模块_v2"
SRC_PCB = ROOT / "audit_backups" / "pre_audit3_fixes_20261213" / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
PCB_PATH = PROJ / "pcb" / "PCB2.epcb2"
SCH_DIR = PROJ / "sch" / "Schematic2"
SUMMARY_OUT = ROOT / "scripts" / "apply_v202_audit3_fixes_summary.json"

MIL_TO_MM = 0.0254
MM_TO_MIL = 1.0 / MIL_TO_MM
COPPER_LAYERS = {1, 2, 15, 16, 17, 18}


def mm2mil(v: float) -> float:
    return round(v * MM_TO_MIL, 3)


def is_octilinear(x1: float, y1: float, x2: float, y2: float, tol_deg: float = 0.20) -> bool:
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    if L < 0.03:
        return True
    ang = abs(math.degrees(math.atan2(dy, dx))) % 180.0
    rem = min(abs(ang - k) for k in (0.0, 45.0, 90.0, 135.0, 180.0))
    return rem <= tol_deg


def octilinear_doglegs(x1: float, y1: float, x2: float, y2: float) -> list[list[tuple[float, float]]]:
    dx, dy = x2 - x1, y2 - y1
    if is_octilinear(x1, y1, x2, y2):
        return [[(x1, y1), (x2, y2)]]
    adx, ady = abs(dx), abs(dy)
    sx = 1.0 if dx >= 0 else -1.0
    sy = 1.0 if dy >= 0 else -1.0
    d_diag = min(adx, ady)
    # 45-deg first, then axial; axial first, then 45-deg; and pure HV / VH as fallback
    cands = [
        [(x1, y1), (round(x1 + sx * d_diag, 3), round(y1 + sy * d_diag, 3)), (x2, y2)],
        [(x1, y1), (round(x2 - sx * d_diag, 3), round(y2 - sy * d_diag, 3)), (x2, y2)],
        [(x1, y1), (round(x2, 3), round(y1, 3)), (x2, y2)],
        [(x1, y1), (round(x1, 3), round(y2, 3)), (x2, y2)],
    ]
    uniq = []
    for pts in cands:
        clean = [pts[0]]
        for q in pts[1:]:
            if math.hypot(q[0] - clean[-1][0], q[1] - clean[-1][1]) >= 1e-4:
                clean.append(q)
        if len(clean) >= 2 and all(is_octilinear(a[0], a[1], b[0], b[1], tol_deg=0.30) for a, b in zip(clean[:-1], clean[1:])):
            if clean not in uniq:
                uniq.append(clean)
    return uniq


def simplify_oct_grid_path(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Merge only consecutive steps with identical 8-way direction so path stays strictly 0/45/90."""
    if len(pts) <= 2:
        return pts
    out = [pts[0]]
    def step_dir(a, b):
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        return (0 if abs(dx) < 1e-4 else (1 if dx > 0 else -1),
                0 if abs(dy) < 1e-4 else (1 if dy > 0 else -1))
    cur_d = step_dir(pts[0], pts[1])
    for i in range(1, len(pts) - 1):
        nd = step_dir(pts[i], pts[i + 1])
        if nd != cur_d:
            out.append(pts[i])
            cur_d = nd
    out.append(pts[-1])
    return out


def dist_pt_to_obox(vx: float, vy: float, px: float, py: float, w: float, h: float, ang_rad: float) -> float:
    dx, dy = vx - px, vy - py
    ca, sa = math.cos(-ang_rad), math.sin(-ang_rad)
    lx, ly = dx * ca - dy * sa, dx * sa + dy * ca
    ox, oy = abs(lx) - w * 0.5, abs(ly) - h * 0.5
    if ox <= 0.0 and oy <= 0.0:
        return max(ox, oy)
    return math.hypot(max(ox, 0.0), max(oy, 0.0))


def classify_pad(fp: str, num: str, w: float, h: float, hole: float, des: str) -> str:
    if des.startswith("TP"):
        return "TESTPOINT"
    if ("QFN-32" in fp and num == "33") or ("QFN-28" in fp and num == "29") or ("ESOP-8" in fp and num == "9"):
        return "IC_THERMAL_EP"
    if ("VSON-CLIP-8" in fp and w * h > 10.0) or ("TDSON-8" in fp and num == "5"):
        return "MOS_DRAIN_LARGE"
    if any(k in fp for k in ("IND-SMD", "FUSE-SMD", "R2512", "F2410", "SMC_", "XT60", "CAP-TH", "USB-A-TH", "CONN-TH")):
        return "POWER_OR_LARGE_PAD"
    if "C1210" in fp:
        return "SMALL_PAD_1210"
    if "0805" in fp:
        return "SMALL_PAD_0805"
    if "QFN-32" in fp or "QFN-28" in fp:
        return "HIGH_RISK_QFN"
    if "USB-C" in fp:
        return "HIGH_RISK_USBC" if hole == 0 else "POWER_OR_LARGE_PAD"
    if "ESOP-8" in fp:
        return "HIGH_RISK_ESOP8"
    if "VSON-CLIP-8" in fp or "TDSON-8" in fp:
        return "HIGH_RISK_MOS_PIN"
    if "SOT-23" in fp:
        return "HIGH_RISK_SOT23"
    return "OTHER"


def patch_embedded_footprints(lines: list[str], new_ts: int = 1797150000000) -> dict:
    """Fix VSON-CLIP-8 side silkscreen lines e13/e14 to +/-112 mil and bump DOCHEAD timestamps."""
    cur_doc_type = None
    cur_doc_uuid = None
    in_Q_fp = False
    stop_idx = None
    q_silk_fixed = 0
    fp_heads_bumped = 0

    for i, ln in enumerate(lines):
        if "||" not in ln and "|" not in ln:
            continue
        parts = ln.split("||", 1) if "||" in ln else (ln.split("|")[0], "|".join(ln.split("|")[1:]))
        try:
            hdr = json.loads(parts[0])
        except Exception:
            continue
        t = hdr.get("type")
        oid = hdr.get("id", "")
        if "||" in ln:
            body_raw = ln.split("||", 1)[1].rstrip("|").strip()
        else:
            p3 = ln.split("|")
            body_raw = p3[2] if len(p3) > 2 else ""
        body = None
        if body_raw:
            try:
                body = json.loads(body_raw)
            except Exception:
                body = None

        if t == "DOCHEAD" and isinstance(body, dict):
            cur_doc_type = body.get("docType")
            cur_doc_uuid = body.get("uuid", "")
            in_Q_fp = (cur_doc_type == "FOOTPRINT" and cur_doc_uuid == "57a5f2612290ebfe")
            if cur_doc_type in ("PCB", "SHEET", "SCH_PAGE"):
                stop_idx = i
                break
            if cur_doc_type == "FOOTPRINT":
                body["updateTime"] = new_ts
                body["version"] = str(new_ts)
                lines[i] = f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"
                fp_heads_bumped += 1
            continue

        if cur_doc_type == "FOOTPRINT" and in_Q_fp and isinstance(body, dict) and t == "POLY" and body.get("layerId") == 3:
            if oid == "e13":
                body["path"] = [112.0, 96.0, "L", 112.0, -96.0]
                lines[i] = f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"
                q_silk_fixed += 1
            elif oid == "e14":
                body["path"] = [-112.0, 96.0, "L", -112.0, -96.0]
                lines[i] = f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"
                q_silk_fixed += 1

    return {"stop_idx": stop_idx, "q_silk_fixed": q_silk_fixed, "fp_heads_bumped": fp_heads_bumped}


def main() -> None:
    lines = SRC_PCB.read_text(encoding="utf-8").splitlines()
    fp_stats = patch_embedded_footprints(lines)
    pcb_start = fp_stats["stop_idx"]
    assert pcb_start is not None, "PCB DOCHEAD not found"

    # Parse embedded footprints
    docs = []
    cur_fp = None
    for idx in range(pcb_start):
        ln = lines[idx]
        if "||" not in ln and "|" not in ln:
            continue
        p0 = ln.split("||", 1)[0] if "||" in ln else ln.split("|")[0]
        try:
            hdr = json.loads(p0)
        except Exception:
            continue
        t = hdr.get("type")
        b_raw = ln.split("||", 1)[1].rstrip("|").strip() if "||" in ln else (ln.split("|")[2] if len(ln.split("|")) > 2 else "")
        body = None
        if b_raw:
            try:
                body = json.loads(b_raw)
            except Exception:
                body = None
        if t == "DOCHEAD" and isinstance(body, dict):
            if body.get("docType") == "FOOTPRINT":
                cur_fp = {"uuid": body.get("uuid", ""), "title": "", "records": {}}
                docs.append(cur_fp)
            else:
                cur_fp = None
        elif cur_fp is not None:
            if t == "META" and isinstance(body, dict):
                cur_fp["title"] = body.get("title", "")
            oid = hdr.get("id", "")
            if oid:
                if body is None:
                    cur_fp["records"].pop(oid, None)
                else:
                    if t == "ATTR" and isinstance(body, dict) and body.get("key") in ("Footprint", "Name") and not cur_fp["title"]:
                        cur_fp["title"] = body.get("value", "")
                    cur_fp["records"][oid] = (t, body)
    fps = {d["uuid"]: d for d in docs}

    # Parse PCB active records
    active_map: dict[tuple[str, str], int] = {}
    max_ticket = 0
    for i in range(pcb_start + 1, len(lines)):
        ln = lines[i]
        if "||" not in ln:
            continue
        a, b = ln.split("||", 1)
        h = json.loads(a)
        max_ticket = max(max_ticket, int(h.get("ticket", 0)))
        rid = (h.get("type"), h.get("id"))
        bs = b.rstrip("|").strip()
        if not bs:
            active_map.pop(rid, None)
        else:
            active_map[rid] = i

    next_ticket = max_ticket + 30
    seq_id = 100

    def alloc_ticket() -> int:
        nonlocal next_ticket
        next_ticket += 1
        return next_ticket

    def alloc_id(prefix: str) -> str:
        nonlocal seq_id
        seq_id += 1
        return f"v202a3_{prefix}_{seq_id:04d}"

    def tomb_rec(idx: int) -> None:
        a = lines[idx].split("||", 1)[0]
        lines[idx] = f"{a}|||"

    def parse_body(idx: int) -> tuple[dict, dict]:
        a, b = lines[idx].split("||", 1)
        return json.loads(a), json.loads(b.rstrip("|"))

    def set_rec(idx: int, hdr: dict, body: dict) -> None:
        hdr["ticket"] = alloc_ticket()
        lines[idx] = f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"

    extra_lines: list[str] = []

    def make_line_rec(net: str, layer_id: int, x1: float, y1: float, x2: float, y2: float, w_mm: float) -> str:
        hdr = {"type": "LINE", "ticket": alloc_ticket(), "id": alloc_id("ln")}
        body = {
            "partitionId": "",
            "groupId": 0,
            "netName": net,
            "layerId": layer_id,
            "startX": mm2mil(x1),
            "startY": mm2mil(y1),
            "endX": mm2mil(x2),
            "endY": mm2mil(y2),
            "width": mm2mil(w_mm),
            "locked": False,
            "zIndex": -1,
        }
        return f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"

    def make_via_rec(net: str, x: float, y: float, hole_mm: float = 0.30, dia_mm: float = 0.60) -> str:
        hdr = {"type": "VIA", "ticket": alloc_ticket(), "id": alloc_id("via")}
        body = {
            "partitionId": "",
            "groupId": 0,
            "netName": net,
            "ruleName": "",
            "centerX": mm2mil(x),
            "centerY": mm2mil(y),
            "holeDiameter": mm2mil(hole_mm),
            "viaDiameter": mm2mil(dia_mm),
            "viaType": "NORMAL",
            "topSolderExpansion": None,
            "bottomSolderExpansion": None,
            "locked": False,
            "unusedInnerLayers": [],
            "propagationDelay": 0,
        }
        return f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"

    # Map COMPONENT -> Designator / ATTR
    attrs_idx: dict[str, dict[str, int]] = defaultdict(dict)
    attrs_val: dict[str, dict[str, str]] = defaultdict(dict)
    for (t, rid), idx in active_map.items():
        if t == "ATTR":
            _, ab = parse_body(idx)
            pid = ab.get("parentId", "")
            if pid:
                attrs_idx[pid][ab.get("key", "")] = idx
                attrs_val[pid][ab.get("key", "")] = ab.get("value", "")

    comp_by_des: dict[str, tuple[str, int]] = {}
    for (t, rid), idx in active_map.items():
        if t == "COMPONENT":
            des = attrs_val.get(rid, {}).get("Designator", "")
            if des:
                comp_by_des[des] = (rid, idx)

    def shift_comp(des: str, new_x: float, new_y: float, new_angle: float | None = None):
        rid, idx = comp_by_des[des]
        hdr, cb = parse_body(idx)
        dx_mil = mm2mil(new_x) - cb["x"]
        dy_mil = mm2mil(new_y) - cb["y"]
        cb["x"] = mm2mil(new_x)
        cb["y"] = mm2mil(new_y)
        if new_angle is not None:
            cb["angle"] = new_angle
        set_rec(idx, hdr, cb)
        if "Designator" in attrs_idx[rid]:
            didx = attrs_idx[rid]["Designator"]
            dh, db = parse_body(didx)
            if db.get("x") is not None:
                db["x"] = round(db["x"] + dx_mil, 3)
                db["y"] = round(db["y"] + dy_mil, 3)
                set_rec(didx, dh, db)

    # =========================================================================
    # MODULE A: Fix L101..L401 vs C106..C406 3D collision with B5-FINAL layout
    # =========================================================================
    ch_ys = [87.20, 74.10, 61.00, 47.90]
    for k, y0 in enumerate(ch_ys, start=1):
        shift_comp(f"C{k}06", 70.95, y0, 0)
        shift_comp(f"R{k}01", 79.20, y0 + 4.45, 0)
        shift_comp(f"C{k}07", 78.90, y0 + 0.55, 0)
        shift_comp(f"C{k}08", 78.60, y0 - 3.05, 0)
        shift_comp(f"C{k}09", 78.60, y0 - 5.60, 0)

    mod_a_removed_lines = 0
    mod_a_shifted_vias = 0
    mod_a_removed_vias = 0

    for (t, rid), idx in list(active_map.items()):
        if t == "LINE":
            hdr, lb = parse_body(idx)
            lid = lb.get("layerId")
            if lid not in COPPER_LAYERS:
                continue
            net = lb.get("netName", "")
            x1, y1 = lb["startX"] * MIL_TO_MM, lb["startY"] * MIL_TO_MM
            x2, y2 = lb["endX"] * MIL_TO_MM, lb["endY"] * MIL_TO_MM

            # Special reroute in C3 for C2_CC2 and C3_CC2 around new C307/C308/VOUT/CSN
            if net == "C2_CC2" and 58.0 <= y1 <= 69.0 and 58.0 <= y2 <= 69.0:
                if lid == 16 and max(x1, x2) > 73.5 and min(x1, x2) < 46.0:
                    lb["endX"] = mm2mil(73.65)
                    lb["endY"] = mm2mil(65.08)
                    set_rec(idx, hdr, lb)
                    continue
                elif lid == 17 and min(x1, x2) >= 73.0 and max(x1, x2) <= 84.5:
                    tomb_rec(idx); active_map.pop((t, rid), None); mod_a_removed_lines += 1; continue
            if net == "C3_CC2" and 56.0 <= y1 <= 62.0 and 56.0 <= y2 <= 62.0:
                if lid == 16 and min(x1, x2) < 62.0 and max(x1, x2) > 74.0:
                    lb["endX"] = mm2mil(74.50)
                    lb["endY"] = mm2mil(58.32)
                    set_rec(idx, hdr, lb)
                    continue
                elif lid == 16 and min(x1, x2) >= 77.5 and max(x1, x2) <= 78.5:
                    tomb_rec(idx); active_map.pop((t, rid), None); mod_a_removed_lines += 1; continue
                elif lid == 16 and abs(x1 - 80.16) < 0.1 and abs(x2 - 84.72) < 0.1:
                    lb["startX"] = mm2mil(79.15)
                    set_rec(idx, hdr, lb)
                    continue
                elif lid == 16 and abs(x2 - 80.16) < 0.1 and abs(x1 - 84.72) < 0.1:
                    lb["endX"] = mm2mil(79.15)
                    set_rec(idx, hdr, lb)
                    continue
                elif lid == 17 and min(x1, x2) >= 77.5 and max(x1, x2) <= 81.0:
                    tomb_rec(idx); active_map.pop((t, rid), None); mod_a_removed_lines += 1; continue

            if net == "GND" and lid == 1 and rid in ("d880d5ed84eab7b3", "4aeffacd94cbbbfd", "78422303398d33d9"):
                tomb_rec(idx); active_map.pop((t, rid), None); mod_a_removed_lines += 1; continue
            for k, y0 in enumerate(ch_ys, start=1):
                ch = f"C{k}"
                if not (y0 - 6.5 <= min(y1, y2) and max(y1, y2) <= y0 + 7.2):
                    continue
                # 1. C*_VOUT L1 copper between L*01.2 (64.05) and X=82.5, below y0+6.0
                if net == f"{ch}_VOUT" and lid == 1:
                    if 62.0 <= min(x1, x2) and max(x1, x2) <= 82.5 and max(y1, y2) <= y0 + 6.0:
                        tomb_rec(idx); active_map.pop((t, rid), None); mod_a_removed_lines += 1; break
                # 2. C*_VOUT L16/L17 sense transition & old isolated L17 stubs
                elif net == f"{ch}_VOUT" and lid in (16, 17):
                    if lid == 17 and min(x1, x2) < 50.0 and max(x1, x2) > 74.0:
                        if x2 > x1:
                            lb["endX"] = mm2mil(74.43)
                        else:
                            lb["startX"] = mm2mil(74.43)
                        set_rec(idx, hdr, lb)
                        extra_lines.append(make_line_rec(net, 17, 74.43, y0 + 6.42, 74.90, y0 + 5.95, 0.15))
                        break
                    elif min(x1, x2) >= 74.5 and max(x1, x2) <= 82.0 and y0 - 5.5 <= min(y1, y2) and max(y1, y2) <= y0 + 6.8:
                        tomb_rec(idx); active_map.pop((t, rid), None); mod_a_removed_lines += 1; break
                # 3. C*_CSN L1/L16/L17 in C*09/R*01/Q*03 pocket (rebuild cleanly)
                elif net == f"{ch}_CSN" and lid in (1, 16, 17):
                    if lid == 1 and 79.0 <= min(x1, x2) and max(x1, x2) <= 86.2 and y0 + 0.5 <= min(y1, y2) and max(y1, y2) <= y0 + 5.5:
                        tomb_rec(idx); active_map.pop((t, rid), None); mod_a_removed_lines += 1; break
                    elif lid in (16, 17) and 76.0 <= min(x1, x2) and max(x1, x2) <= 81.0 and y0 + 0.5 <= min(y1, y2) and max(y1, y2) <= y0 + 7.0:
                        tomb_rec(idx); active_map.pop((t, rid), None); mod_a_removed_lines += 1; break
                # 4. C*_VBUS_SENSE L16/L17 drop segment at X=81.35, Y=[y0+3.0..y0+5.2] (reroute cleanly to 82.40, y0+1.95)
                elif net == f"{ch}_VBUS_SENSE" and lid in (16, 17):
                    if 81.2 <= min(x1, x2) and max(x1, x2) <= 81.5 and y0 + 2.9 <= min(y1, y2) and max(y1, y2) <= y0 + 5.1:
                        if lid == 17:
                            # Keep segment down to y0+3.40 (from y0+4.94) or trim endpoint at y0+3.40 -> y0+3.00 -> (82.40, y0+1.95)
                            pass
                        else:
                            tomb_rec(idx); active_map.pop((t, rid), None); mod_a_removed_lines += 1; break
                # 5. C*_GATE L1 between X=69.5 and X=84.2 (reroute cleanly along top corridor above horizontal R*01)
                elif net == f"{ch}_GATE" and lid == 1 and 69.5 <= min(x1, x2) and max(x1, x2) <= 84.2 and y0 + 5.0 <= min(y1, y2) and max(y1, y2) <= y0 + 6.9:
                    tomb_rec(idx); active_map.pop((t, rid), None); mod_a_removed_lines += 1; break
                # 6. GND starburst at C*06.2 (+1.40 mm) & old C*07.2/C*08.1/C*09.2 local GND stubs
                elif net == "GND" and lid == 1:
                    if 70.5 <= min(x1, x2) and max(x1, x2) <= 73.5 and y0 - 1.7 <= min(y1, y2) and max(y1, y2) <= y0 + 1.7:
                        lb["startX"] = round(lb["startX"] + 1.40 * MM_TO_MIL, 3)
                        lb["endX"] = round(lb["endX"] + 1.40 * MM_TO_MIL, 3)
                        # Narrow bottom-right spoke (73.45, y0-0.20)->(74.60, y0-1.35) from 0.90 to 0.55 mm to clear C*_VOUT cleanly
                        if max(x1, x2) > 72.5 and min(y1, y2) < y0 - 0.8:
                            lb["width"] = mm2mil(0.55)
                        set_rec(idx, hdr, lb)
                        break
                    elif (75.5 <= min(x1, x2) and max(x1, x2) <= 78.0 and (
                            (y0 - 2.6 <= min(y1, y2) and max(y1, y2) <= y0 - 1.4) or
                            (y0 + 3.8 <= min(y1, y2) and max(y1, y2) <= y0 + 5.2))) or (
                            80.5 <= min(x1, x2) and max(x1, x2) <= 83.0 and y0 + 4.0 <= min(y1, y2) and max(y1, y2) <= y0 + 6.0) or (
                            rid in ("d880d5ed84eab7b3", "4aeffacd94cbbbfd", "78422303398d33d9")):
                        tomb_rec(idx); active_map.pop((t, rid), None); mod_a_removed_lines += 1; break

        elif t == "VIA":
            hdr, vb = parse_body(idx)
            vx, vy = vb["centerX"] * MIL_TO_MM, vb["centerY"] * MIL_TO_MM
            vnet = vb.get("netName", "")
            # Move C2_CC2 & C3_CC2 vias in C3
            if vnet == "C2_CC2" and abs(vx - 74.46) < 0.15 and abs(vy - 65.084) < 0.15:
                vb["centerX"] = mm2mil(73.65); vb["centerY"] = mm2mil(65.08)
                set_rec(idx, hdr, vb); mod_a_shifted_vias += 1; continue
            if vnet == "C3_CC2" and abs(vx - 78.24) < 0.15 and abs(vy - 58.08) < 0.15:
                vb["centerX"] = mm2mil(74.80); vb["centerY"] = mm2mil(58.02)
                set_rec(idx, hdr, vb); mod_a_shifted_vias += 1; continue
            if vnet == "C3_CC2" and abs(vx - 80.16) < 0.15 and abs(vy - 60.00) < 0.15:
                vb["centerX"] = mm2mil(78.90); vb["centerY"] = mm2mil(59.75)
                set_rec(idx, hdr, vb); mod_a_shifted_vias += 1; continue

            for k, y0 in enumerate(ch_ys, start=1):
                ch = f"C{k}"
                if not (y0 - 6.5 <= vy <= y0 + 7.2):
                    continue
                # Shift C*06.2 GND companion vias +1.40 mm
                if vnet == "GND" and 70.6 <= vx <= 73.5 and y0 - 1.6 <= vy <= y0 + 1.6:
                    vb["centerX"] = mm2mil(vx + 1.40)
                    set_rec(idx, hdr, vb)
                    mod_a_shifted_vias += 1
                    break
                # Remove old C*07.2/C*08.1/C*09.2 GND vias
                elif vnet == "GND" and (
                    (abs(vx - 76.35) < 0.1 and (abs(vy - (y0 + 4.72)) < 0.2 or abs(vy - (y0 - 1.68)) < 0.2)) or
                    (82.2 <= vx <= 82.6 and y0 + 4.3 <= vy <= y0 + 5.2) or
                    (k == 3 and abs(vx - 82.90) < 0.1 and abs(vy - 67.46) < 0.1)
                ):
                    tomb_rec(idx); active_map.pop((t, rid), None); mod_a_removed_vias += 1; break
                # Remove old C*_VOUT vias in X=[74.5..81.2], Y=[y0-5.6..y0+5.0] plus stray C3 (79.101, 66.941)
                elif vnet == f"{ch}_VOUT" and ((74.5 <= vx <= 81.2 and y0 - 5.6 <= vy <= y0 + 5.0) or (k == 3 and abs(vx - 79.10) < 0.2 and abs(vy - 66.94) < 0.2)):
                    tomb_rec(idx); active_map.pop((t, rid), None); mod_a_removed_vias += 1; break
                # Move C*_VOUT sense via (75.685, y0+6.065) -> (74.90, y0+5.95)
                elif vnet == f"{ch}_VOUT" and abs(vx - 75.685) < 0.15 and abs(vy - (y0 + 6.065)) < 0.15:
                    vb["centerX"] = mm2mil(74.90); vb["centerY"] = mm2mil(y0 + 5.95)
                    set_rec(idx, hdr, vb); mod_a_shifted_vias += 1; break
                # Remove old C*_CSN top via (77.1..77.6, y0+6.07) & old R*01.2 via (79.40, y0+0.90) -> replaced by clean (82.40, y0+1.00)
                elif vnet == f"{ch}_CSN" and ((77.0 <= vx <= 77.6 and abs(vy - (y0 + 6.07)) < 0.15) or (abs(vx - 79.40) < 0.1 and abs(vy - (y0 + 0.90)) < 0.1)):
                    tomb_rec(idx); active_map.pop((t, rid), None); mod_a_removed_vias += 1; break
                # Move C*_VBUS_SENSE via (81.35, y0+3.40) -> (82.40, y0+1.95)
                elif vnet == f"{ch}_VBUS_SENSE" and abs(vx - 81.35) < 0.1 and abs(vy - (y0 + 3.40)) < 0.1:
                    vb["centerX"] = mm2mil(82.40); vb["centerY"] = mm2mil(y0 + 1.95)
                    set_rec(idx, hdr, vb); mod_a_shifted_vias += 1; break

    # Extend L4_C*_VOUT pours so top/bottom vias & R*01/C*08 area are cleanly inside
    for (t, rid), idx in active_map.items():
        if t == "POUR":
            hdr, pb = parse_body(idx)
            pname = pb.get("name", "")
            for k, y0 in enumerate(ch_ys, start=1):
                if pname == f"L4_C{k}_VOUT":
                    p0 = pb["path"][0]
                    for j in range(len(p0)):
                        if isinstance(p0[j], (int, float)):
                            yv = p0[j] * MIL_TO_MM
                            if abs(yv - (y0 - 5.57)) < 0.12:
                                p0[j] = mm2mil(y0 - 5.95)
                            elif abs(yv - (y0 + 3.33)) < 0.12:
                                p0[j] = mm2mil(y0 + 4.30)
                    set_rec(idx, hdr, pb)

    # Rebuild C2_CC2 and C3_CC2 clean 0/45/90 L16/L17 segments in C3
    for u, v in [((73.65,65.08),(73.73,65.16)), ((73.73,65.16),(79.20,65.16)), ((79.20,65.16),(79.60,64.76)),
                 ((79.60,64.76),(79.60,60.20)), ((79.60,60.20),(83.70,60.20)), ((83.70,60.20),(83.70,68.22)),
                 ((83.70,68.22),(84.24,68.76))]:
        extra_lines.append(make_line_rec("C2_CC2", 17, u[0], u[1], v[0], v[1], 0.11))
    # Bridge A1_DP & A2_DP L16 endpoints (89.60, 30.85/13.85) directly to their L1<->L16 vias (89.18, 30.85/13.85)
    extra_lines.append(make_line_rec("A1_DP", 16, 89.60, 30.85, 89.18, 30.85, 0.215))
    extra_lines.append(make_line_rec("A2_DP", 16, 89.60, 13.85, 89.18, 13.85, 0.215))
    # Add clean 0.20/0.50 small passive VIP at C221.2 (85.30, 70.25) replacing removed long trailing stub to (82.90, 67.46)
    extra_lines.append(make_via_rec("GND", 85.30, 70.25, 0.20, 0.50))
    extra_lines.append(make_line_rec("C3_CC2", 16, 74.50, 58.32, 74.80, 58.02, 0.105))
    for u, v in [((74.80,58.02),(78.60,58.02)), ((78.60,58.02),(78.90,58.32)), ((78.90,58.32),(78.90,59.75))]:
        extra_lines.append(make_line_rec("C3_CC2", 17, u[0], u[1], v[0], v[1], 0.105))
    extra_lines.append(make_line_rec("C3_CC2", 16, 78.90, 59.75, 79.15, 60.00, 0.105))

    # Rebuild clean C*_VOUT, C*_CSN, C*_VBUS_SENSE, C*_GATE, and GND connections for C1..C4
    gate_entry_ys = [93.76, 80.64, 67.52, 54.48]
    gate_end_ys = [92.97, 79.88, 66.77, 53.68]
    for k, y0 in enumerate(ch_ys, start=1):
        vout = f"C{k}_VOUT"
        csn = f"C{k}_CSN"
        vsense = f"C{k}_VBUS_SENSE"
        gate = f"C{k}_GATE"

        # 1. C*_VOUT L1 power routing (C*06.1=68.45, R*01.1=(76.13,+4.45), C*07.1=(77.38,+0.55), C*08.1=(77.08,-3.05), C*09.1=(77.60,-5.60))
        extra_lines.append(make_line_rec(vout, 1, 64.05, y0, 68.45, y0, 2.45))
        # Upper feeder to R*01.1 & C*07.1
        extra_lines.append(make_line_rec(vout, 1, 68.45, y0, 68.45, y0 + 2.50, 1.20))
        extra_lines.append(make_line_rec(vout, 1, 68.45, y0 + 2.50, 69.00, y0 + 3.05, 1.20))
        extra_lines.append(make_line_rec(vout, 1, 69.00, y0 + 3.05, 74.35, y0 + 3.05, 1.20))
        extra_lines.append(make_line_rec(vout, 1, 74.35, y0 + 3.05, 75.75, y0 + 4.45, 1.20))
        extra_lines.append(make_line_rec(vout, 1, 75.75, y0 + 4.45, 76.13, y0 + 4.45, 1.20))
        # Lower feeder to C*08.1 & C*09.1
        extra_lines.append(make_line_rec(vout, 1, 68.45, y0, 68.45, y0 - 2.50, 1.20))
        extra_lines.append(make_line_rec(vout, 1, 68.45, y0 - 2.50, 69.00, y0 - 3.05, 1.20))
        extra_lines.append(make_line_rec(vout, 1, 69.00, y0 - 3.05, 77.08, y0 - 3.05, 1.20))
        extra_lines.append(make_line_rec(vout, 1, 77.08, y0 - 3.05, 77.08, y0 - 5.08, 0.60))
        extra_lines.append(make_line_rec(vout, 1, 77.08, y0 - 5.08, 77.60, y0 - 5.60, 0.60))
        # Vertical spine connecting R*01.1 -> C*07.1 -> C*08.1
        extra_lines.append(make_line_rec(vout, 1, 76.13, y0 + 4.45, 76.13, y0 + 1.80, 1.25))
        extra_lines.append(make_line_rec(vout, 1, 76.13, y0 + 1.80, 77.38, y0 + 0.55, 1.25))
        extra_lines.append(make_line_rec(vout, 1, 77.38, y0 + 0.55, 77.38, y0 - 2.75, 1.25))
        extra_lines.append(make_line_rec(vout, 1, 77.38, y0 - 2.75, 77.08, y0 - 3.05, 1.25))

        # C*_VOUT clean external vias (0.30/0.60, >= 0.45 mm outside all GTS, strict 0/45/90 links)
        for vx, vy, tx, ty in [
            (73.65, y0 + 3.75, 74.35, y0 + 3.05),
            (74.60, y0 + 3.75, 76.13, y0 + 3.75),
            (75.50, y0 - 0.35, 77.38, y0 - 0.35),
            (75.50, y0 - 1.70, 77.38, y0 - 1.70),
        ]:
            extra_lines.append(make_via_rec(vout, vx, vy, 0.30, 0.60))
            extra_lines.append(make_line_rec(vout, 1, vx, vy, tx, ty, 0.55 if vy < y0 else 0.70))
        extra_lines.append(make_via_rec(vout, 75.50, y0 - 3.55, 0.30, 0.60))
        extra_lines.append(make_line_rec(vout, 1, 75.50, y0 - 3.55, 76.58, y0 - 3.55, 0.80))
        extra_lines.append(make_line_rec(vout, 1, 76.58, y0 - 3.55, 77.08, y0 - 3.05, 0.80))

        # Kelvin C*_VOUT sense L16 from (74.90, y0+5.95) -> (74.60, y0+5.65) -> (74.60, y0+3.75)
        extra_lines.append(make_line_rec(vout, 16, 74.90, y0 + 5.95, 74.60, y0 + 5.65, 0.15))
        extra_lines.append(make_line_rec(vout, 16, 74.60, y0 + 5.65, 74.60, y0 + 3.75, 0.15))

        # 2. C*_CSN high-current L1 strap from R*01.2 (82.27, y0+3.75) -> Q*03 Drain (85.85, y0+2.23) + sense via (82.40, y0+1.00)
        extra_lines.append(make_line_rec(csn, 1, 82.27, y0 + 3.75, 82.93, y0 + 3.75, 1.50))
        extra_lines.append(make_line_rec(csn, 1, 82.93, y0 + 3.75, 84.45, y0 + 2.23, 1.50))
        extra_lines.append(make_line_rec(csn, 1, 84.45, y0 + 2.23, 85.85, y0 + 2.23, 1.50))
        extra_lines.append(make_line_rec(csn, 1, 82.27, y0 + 3.45, 83.85, y0 + 3.45, 1.20))
        extra_lines.append(make_line_rec(csn, 1, 83.85, y0 + 3.45, 85.07, y0 + 2.23, 1.20))
        extra_lines.append(make_line_rec(csn, 1, 85.07, y0 + 2.23, 85.85, y0 + 2.23, 1.20))
        extra_lines.append(make_via_rec(csn, 82.40, y0 + 1.00, 0.20, 0.50))
        extra_lines.append(make_line_rec(csn, 17, 76.64, y0 + 6.72, 81.65, y0 + 6.72, 0.15))
        extra_lines.append(make_line_rec(csn, 17, 81.65, y0 + 6.72, 83.00, y0 + 5.37, 0.15))
        extra_lines.append(make_line_rec(csn, 17, 83.00, y0 + 5.37, 83.00, y0 + 1.60, 0.15))
        extra_lines.append(make_line_rec(csn, 17, 83.00, y0 + 1.60, 82.40, y0 + 1.00, 0.15))
        extra_lines.append(make_line_rec(csn, 1, 82.40, y0 + 1.00, 82.95, y0 + 1.55, 0.15))
        extra_lines.append(make_line_rec(csn, 1, 82.95, y0 + 1.55, 82.95, y0 + 2.60, 0.15))
        extra_lines.append(make_line_rec(csn, 1, 82.95, y0 + 2.60, 82.27, y0 + 3.28, 0.15))
        extra_lines.append(make_line_rec(csn, 1, 82.27, y0 + 3.28, 82.27, y0 + 4.45, 0.15))

        # 3. C*_VBUS_SENSE L17 & L16 connections to moved via (82.40, y0+1.95)
        extra_lines.append(make_line_rec(vsense, 17, 81.35, y0 + 3.40, 81.35, y0 + 3.00, 0.15))
        extra_lines.append(make_line_rec(vsense, 17, 81.35, y0 + 3.00, 82.40, y0 + 1.95, 0.15))
        extra_lines.append(make_line_rec(vsense, 16, 82.40, y0 + 1.95, 81.35, y0 + 3.00, 0.15))

        # 4. C*_GATE L1 top-corridor reroute clear of R*01 (Y<=y0+6.18) and C_above*09 (Y>=y0+6.82)
        gy_in = gate_entry_ys[k - 1]
        gy_end = gate_end_ys[k - 1]
        gy_cor = y0 + 6.50
        gx_in = 72.64 if k == 1 else (69.60 if k == 4 else 69.76)
        extra_lines.append(make_line_rec(gate, 1, gx_in, gy_in, gx_in + abs(gy_in - gy_cor), gy_cor, 0.12))
        extra_lines.append(make_line_rec(gate, 1, gx_in + abs(gy_in - gy_cor), gy_cor, 83.18, gy_cor, 0.12))
        extra_lines.append(make_line_rec(gate, 1, 83.18, gy_cor, 83.35, gy_cor - 0.17, 0.12))
        extra_lines.append(make_line_rec(gate, 1, 83.35, gy_cor - 0.17, 83.35, gy_end, 0.12))
        extra_lines.append(make_line_rec(gate, 1, 83.35, gy_end, 83.94, gy_end, 0.12))

        # 5. GND vias & strict 0/45/90 links for C*07.2 (80.42,+0.55), C*08.2 (80.12,-3.05), C*09.2 (79.60,-5.60)
        extra_lines.append(make_via_rec("GND", 80.42, y0 + 0.55, 0.20, 0.50))  # 0805/1210 small passive VIP
        extra_lines.append(make_via_rec("GND", 80.12, y0 - 3.05, 0.20, 0.50))  # 0805/1210 small passive VIP
        extra_lines.append(make_via_rec("GND", 79.40, y0 - 4.40, 0.20, 0.50))  # External GND via above C*09.2 (avoids L16 C*_DM!)
        extra_lines.append(make_line_rec("GND", 1, 80.42, y0 + 0.55, 80.42, y0 - 2.75, 0.70))
        extra_lines.append(make_line_rec("GND", 1, 80.42, y0 - 2.75, 80.12, y0 - 3.05, 0.70))
        extra_lines.append(make_line_rec("GND", 1, 80.12, y0 - 3.05, 80.12, y0 - 3.68, 0.70))
        extra_lines.append(make_line_rec("GND", 1, 80.12, y0 - 3.68, 79.40, y0 - 4.40, 0.70))
        extra_lines.append(make_line_rec("GND", 1, 79.40, y0 - 4.40, 79.40, y0 - 5.40, 0.70))
        extra_lines.append(make_line_rec("GND", 1, 79.40, y0 - 5.40, 79.60, y0 - 5.60, 0.70))

    # =========================================================================
    # MODULE B1: Move 2-pin large SMD power pad VIPs (F1401, D1401, F801..F1301, L101..L601) outside GTS
    # =========================================================================
    mod_b_removed_vias = 0
    mod_b_added_vias = 0

    def inside_box(x, y, cx, cy, hw, hh):
        return (cx - hw <= x <= cx + hw) and (cy - hh <= y <= cy + hh)

    # 1. Remove inside-pad & straddling vias for F1401, D1401, F801..F1301, L101..L601
    fuse_ys = [87.20, 74.10, 61.00, 47.90, 32.60, 15.60]
    a_ys = [32.60, 15.60]

    for (t, rid), idx in list(active_map.items()):
        if t != "VIA":
            continue
        _, vb = parse_body(idx)
        vx, vy = vb["centerX"] * MIL_TO_MM, vb["centerY"] * MIL_TO_MM
        vnet = vb.get("netName", "")
        drop = False
        # F1401.1 (3.70, 62.00) 4.50x5.60 + straddling top/right edge
        if vnet == "MAIN_IN_RAW" and inside_box(vx, vy, 3.70, 62.00, 2.70, 3.25):
            drop = True
        # F1401.2 (14.70, 62.00) 4.50x5.60 + straddling right edge (X=17.10)
        elif vnet == "BUS_32V_FUSED" and inside_box(vx, vy, 14.70, 62.00, 2.70, 3.25):
            drop = True
        # D1401.1 (10.49, 70.00) & D1401.2 (3.11, 70.00) 2.70x3.30
        elif vnet == "BUS_32V_FUSED" and inside_box(vx, vy, 10.49, 70.00, 1.80, 2.05):
            drop = True
        elif vnet == "GND" and inside_box(vx, vy, 3.11, 70.00, 1.80, 2.05):
            drop = True
        # F801..F1301 (X=22.00, Y=Yf+/-2.50, 3.20x2.00)
        for yf in fuse_ys:
            if inside_box(vx, vy, 22.00, yf - 2.50, 1.95, 1.35) or inside_box(vx, vy, 22.00, yf + 2.50, 1.95, 1.35):
                drop = True
                break
        # L101..L401 PAD2 (64.05, y0, 3.80x4.60)
        for y0 in ch_ys:
            if vnet.endswith("_VOUT") and inside_box(vx, vy, 64.05, y0, 2.30, 2.70):
                drop = True
                break
        # L501..L601 PAD2 (66.92, y0, 3.73x5.00)
        for ya in a_ys:
            if vnet.endswith("_VOUT") and inside_box(vx, vy, 66.92, ya, 2.25, 2.90):
                drop = True
                break
        if drop:
            tomb_rec(idx)
            active_map.pop((t, rid), None)
            mod_b_removed_vias += 1

    # Add clean external via arrays (>= 0.38 mm outside GTS) + wide L1 copper connections
    # A. F1401.1 (MAIN_IN_RAW): GTS=[1.41..5.99, 59.16..64.84], L1/L3/L4_MAIN_IN_RAW=[0.75..17.15, 49.15..65.80]
    # Note: below Y=58.40 (dist to GTS = 59.16 - 58.40 - 0.15 = 0.61 mm), right X=6.65..8.00 (dist to GTS = 6.65-5.99-0.15 = 0.51 mm)
    f14_1_vias = [
        (1.80, 58.35), (3.00, 58.35), (4.20, 58.35), (5.40, 58.35), (6.60, 58.35),
        (1.80, 56.25), (3.00, 56.25), (4.20, 56.25), (5.40, 56.25), (6.60, 56.25),
        (6.65, 59.60), (6.65, 60.80), (6.65, 62.00), (6.65, 63.20), (6.65, 64.40),
        (7.75, 60.20), (7.75, 61.40), (7.75, 62.60), (7.75, 63.80),
    ]
    for vx, vy in f14_1_vias:
        extra_lines.append(make_via_rec("MAIN_IN_RAW", vx, vy, 0.30, 0.60))
        mod_b_added_vias += 1
    for dx in (-0.80, 0.80):
        extra_lines.append(make_line_rec("MAIN_IN_RAW", 1, 3.70 + dx, 62.00, 3.70 + dx, 58.35, 2.40))
    for dy in (-1.20, 1.20):
        extra_lines.append(make_line_rec("MAIN_IN_RAW", 1, 3.70, 62.00 + dy, 7.20, 62.00 + dy, 2.40))
    extra_lines.append(make_line_rec("MAIN_IN_RAW", 1, 6.65, 59.60, 6.65, 64.40, 0.90))
    extra_lines.append(make_line_rec("MAIN_IN_RAW", 1, 7.75, 60.20, 7.75, 63.80, 0.90))

    # B. F1401.2 (BUS_32V_FUSED): GTS=[12.41..16.99, 59.16..64.84], L1/L3/L4_BUS32_F14=[12.15..19.55, 58.10..66.00]
    f14_2_vias = [
        (12.60, 58.35), (13.80, 58.35), (15.00, 58.35), (16.20, 58.35),
        (17.55, 59.80), (17.55, 61.00), (17.55, 62.20), (17.55, 63.40), (17.55, 64.60),
    ]
    for vx, vy in f14_2_vias:
        extra_lines.append(make_via_rec("BUS_32V_FUSED", vx, vy, 0.30, 0.60))
        mod_b_added_vias += 1
    for dx in (-0.80, 0.80):
        extra_lines.append(make_line_rec("BUS_32V_FUSED", 1, 14.70 + dx, 62.00, 14.70 + dx, 58.35, 2.40))
    for dy in (-1.20, 1.20):
        extra_lines.append(make_line_rec("BUS_32V_FUSED", 1, 14.70, 62.00 + dy, 17.55, 62.00 + dy, 2.40))
    extra_lines.append(make_line_rec("BUS_32V_FUSED", 1, 17.55, 59.80, 17.55, 64.60, 0.90))

    # C. D1401 (6.80, 70.00): PAD 1 BUS_32V_FUSED (10.49, 70.00), PAD 2 GND (3.11, 70.00)
    # GTS PAD1=[9.10..11.88, 68.31..71.69], PAD2=[1.72..4.50, 68.31..71.69]
    for vx, vy in [(9.80, 67.70), (11.10, 67.70), (9.80, 72.30), (11.10, 72.30)]:
        extra_lines.append(make_via_rec("BUS_32V_FUSED", vx, vy, 0.30, 0.60))
        mod_b_added_vias += 1
    extra_lines.append(make_line_rec("BUS_32V_FUSED", 1, 10.49, 67.70, 10.49, 72.30, 2.00))
    for vx, vy in [(2.45, 67.70), (3.75, 67.70), (2.45, 72.30), (3.75, 72.30)]:
        extra_lines.append(make_via_rec("GND", vx, vy, 0.30, 0.60))
        mod_b_added_vias += 1
    extra_lines.append(make_line_rec("GND", 1, 3.11, 67.70, 3.11, 72.30, 2.00))

    # D. F801..F1301 (X=22.00, yf): PAD1 BUS_32V_FUSED (22.00, yf-2.50), PAD2 *_VIN (22.00, yf+2.50)
    # Expand L3_BUS_F* / L4_BUS_F* bottom Y by 0.60 mm so bottom vias at yf-4.10 sit inside pour
    for (t, rid), idx in list(active_map.items()):
        if t == "POUR":
            hdr, pb = parse_body(idx)
            pname = pb.get("name", "")
            for idx_f, yf in enumerate(fuse_ys):
                fnum = 801 + idx_f * 100
                if pname in (f"L3_BUS_F{fnum}", f"L4_BUS_F{fnum}"):
                    p0 = pb["path"][0]
                    for j in range(len(p0)):
                        if isinstance(p0[j], (int, float)) and abs(p0[j] * MIL_TO_MM - (yf - 3.95)) < 0.12:
                            p0[j] = mm2mil(yf - 4.55)
                    set_rec(idx, hdr, pb)

    vin_nets = ["C1_VIN", "C2_VIN", "C3_VIN", "C4_VIN", "A1_VIN", "A2_VIN"]
    for yf, vnet in zip(fuse_ys, vin_nets):
        # PAD1 (BUS_32V_FUSED): spine X=18.85 (clears X=18.13 hole-to-hole) + 3 bottom vias at Y=yf-4.08 with 0.65mm bus (clears C*_GPIO7/C*11.1)
        for vx, vy in [(18.85, yf - 3.05), (18.85, yf - 1.95), (20.80, yf - 4.08), (21.85, yf - 4.08), (22.90, yf - 4.08)]:
            extra_lines.append(make_via_rec("BUS_32V_FUSED", vx, vy, 0.30, 0.60))
            mod_b_added_vias += 1
        extra_lines.append(make_line_rec("BUS_32V_FUSED", 1, 21.85, yf - 2.50, 21.85, yf - 4.08, 0.80))
        extra_lines.append(make_line_rec("BUS_32V_FUSED", 1, 20.80, yf - 4.08, 22.90, yf - 4.08, 0.65))
        extra_lines.append(make_line_rec("BUS_32V_FUSED", 16, 18.85, yf - 3.05, 19.65, yf - 3.05, 0.80))
        extra_lines.append(make_line_rec("BUS_32V_FUSED", 16, 18.85, yf - 1.95, 19.65, yf - 1.95, 0.80))
        # PAD2 (*_VIN): add 2 vias at (24.30, yf+1.90) & (24.30, yf+3.10) (>=0.51 mm right of GTS 23.64)
        for vx, vy in [(24.30, yf + 1.90), (24.30, yf + 3.10)]:
            extra_lines.append(make_via_rec(vnet, vx, vy, 0.30, 0.60))
            mod_b_added_vias += 1
        extra_lines.append(make_line_rec(vnet, 1, 22.00, yf + 2.50, 24.30, yf + 2.50, 2.00))
        extra_lines.append(make_line_rec(vnet, 1, 24.30, yf + 1.90, 24.30, yf + 3.10, 0.90))

    # E. L101..L401 PAD2 (64.05, y0, GTS=[62.11..65.99, y0-2.34..y0+2.34]): add 10 vias outside GTS
    for k, y0 in enumerate(ch_ys, start=1):
        vout = f"C{k}_VOUT"
        l_vias = [
            (66.70, y0 - 1.80), (66.70, y0 - 0.60), (66.70, y0 + 0.60), (66.70, y0 + 1.80),
            (62.60, y0 - 2.95), (63.80, y0 - 2.95), (65.00, y0 - 2.95),
            (62.60, y0 + 2.95), (63.80, y0 + 2.95), (65.00, y0 + 2.95),
        ]
        for vx, vy in l_vias:
            extra_lines.append(make_via_rec(vout, vx, vy, 0.30, 0.60))
            mod_b_added_vias += 1
        extra_lines.append(make_line_rec(vout, 1, 63.35, y0 - 2.95, 63.35, y0 + 2.95, 1.80))
        extra_lines.append(make_line_rec(vout, 1, 64.75, y0 - 2.95, 64.75, y0 + 2.95, 1.80))
        extra_lines.append(make_line_rec(vout, 1, 62.60, y0 - 2.95, 65.00, y0 - 2.95, 0.80))
        extra_lines.append(make_line_rec(vout, 1, 62.60, y0 + 2.95, 65.00, y0 + 2.95, 0.80))
        extra_lines.append(make_line_rec(vout, 1, 66.70, y0 - 1.80, 66.70, y0 + 1.80, 0.90))

    # F. L501..L601 PAD2 (66.92, ya, GTS=[65.01..68.83, ya-2.54..ya+2.54]), C506/C606 at 74.10 (PAD1=71.60, GTS_left=70.76)
    # Expand L4_A*_VOUT top Y by 0.45 mm so top vias at ya+3.12 sit inside pour
    for (t, rid), idx in list(active_map.items()):
        if t == "POUR":
            hdr, pb = parse_body(idx)
            pname = pb.get("name", "")
            for ka, ya in enumerate(a_ys, start=1):
                if pname == f"L4_A{ka}_VOUT":
                    p0 = pb["path"][0]
                    for j in range(len(p0)):
                        if isinstance(p0[j], (int, float)) and abs(p0[j] * MIL_TO_MM - (ya + 3.33)) < 0.15:
                            p0[j] = mm2mil(ya + 3.80)
                    set_rec(idx, hdr, pb)

    for ka, ya in enumerate(a_ys, start=1):
        vout = f"A{ka}_VOUT"
        la_vias = [
            (69.55, ya - 1.80), (69.55, ya - 0.60), (69.55, ya + 0.60), (69.55, ya + 1.80),
            (66.50, ya - 3.12), (67.70, ya - 3.12),
            (66.50, ya + 3.12), (67.70, ya + 3.12),
        ]
        for vx, vy in la_vias:
            extra_lines.append(make_via_rec(vout, vx, vy, 0.30, 0.60))
            mod_b_added_vias += 1
        extra_lines.append(make_line_rec(vout, 1, 66.92, ya - 3.12, 66.92, ya + 3.12, 2.20))
        extra_lines.append(make_line_rec(vout, 1, 66.50, ya - 3.12, 67.70, ya - 3.12, 0.80))
        extra_lines.append(make_line_rec(vout, 1, 66.50, ya + 3.12, 67.70, ya + 3.12, 0.80))
        extra_lines.append(make_line_rec(vout, 1, 69.55, ya - 1.80, 69.55, ya + 1.80, 0.90))
        extra_lines.append(make_line_rec(vout, 1, 66.92, ya, 69.55, ya, 2.40))

    # =========================================================================
    # MODULE B2: Resize ALL vias so 100% have Annular Ring >= 0.150 mm + update viaSize DRC rule
    # =========================================================================
    vs_key = ("RULE", '["RULE","RADIUS","viaSize"]')
    if vs_key in active_map:
        rhdr, rbody = parse_body(active_map[vs_key])
        rc = rbody.get("ruleContext") or rbody
        rc["minInner"] = 3.937    # 0.20 mm drill dia -> 0.10 mm radius
        rc["minRadius"] = 9.8425  # 0.50 mm via pad dia -> 0.25 mm radius (AR >= 0.15 mm)
        set_rec(active_map[vs_key], rhdr, rbody)

    ar_resized = defaultdict(int)
    for (t, rid), idx in active_map.items():
        if t == "VIA":
            hdr, vb = parse_body(idx)
            h_mm = vb["holeDiameter"] * MIL_TO_MM
            d_mm = vb["viaDiameter"] * MIL_TO_MM
            changed = False
            # 0.25/0.50 -> 0.20/0.50
            if 0.23 <= h_mm <= 0.27 and d_mm < 0.54:
                vb["holeDiameter"] = mm2mil(0.20)
                vb["viaDiameter"] = mm2mil(0.50)
                ar_resized["0.25/0.50->0.20/0.50"] += 1
                changed = True
            # 0.30/0.55 -> 0.25/0.55 (EP thermal vias)
            elif 0.28 <= h_mm <= 0.32 and d_mm < 0.58:
                vb["holeDiameter"] = mm2mil(0.25)
                vb["viaDiameter"] = mm2mil(0.55)
                ar_resized["0.30/0.55->0.25/0.55"] += 1
                changed = True
            # 0.20/0.44 -> 0.20/0.50
            elif h_mm < 0.23 and d_mm < 0.49:
                vb["holeDiameter"] = mm2mil(0.20)
                vb["viaDiameter"] = mm2mil(0.50)
                ar_resized["0.20/0.44->0.20/0.50"] += 1
                changed = True
            # MOS Drain thermal vias 0.30/0.60 -> 0.25/0.55 (inside VSON-CLIP-8 Drain PAD 8)
            elif h_mm >= 0.28 and 44.8 <= vb["centerX"] * MIL_TO_MM <= 48.6 and 9.0 <= vb["centerY"] * MIL_TO_MM <= 94.0:
                # Check if net is *_VIN or *_SW (Drain thermal vias are inside Q*01/Q*02 Drain PAD 8)
                if vb.get("netName", "").endswith(("_VIN", "_SW")):
                    vb["holeDiameter"] = mm2mil(0.25)
                    vb["viaDiameter"] = mm2mil(0.55)
                    ar_resized["drain_0.30/0.60->0.25/0.55"] += 1
                    changed = True
            if changed:
                set_rec(idx, hdr, vb)

    # Nudge C1_GATE via (45.540, 89.432) up by 0.035 mm to 89.467 so 0.20/0.50 vs C1_LG (45.596, 88.837) > 5.0 mil
    for (t, rid), idx in list(active_map.items()):
        if t == "VIA":
            hdr, vb = parse_body(idx)
            if vb.get("netName") == "C1_GATE" and abs(vb["centerX"]*MIL_TO_MM - 45.540) < 0.02 and abs(vb["centerY"]*MIL_TO_MM - 89.432) < 0.02:
                vb["centerY"] = mm2mil(89.467)
                set_rec(idx, hdr, vb)
        elif t == "LINE":
            hdr, lb = parse_body(idx)
            if lb.get("netName") == "C1_GATE":
                ch = False
                if abs(lb["startX"]*MIL_TO_MM - 45.540) < 0.02 and abs(lb["startY"]*MIL_TO_MM - 89.432) < 0.02:
                    lb["startY"] = mm2mil(89.467); ch = True
                if abs(lb["endX"]*MIL_TO_MM - 45.540) < 0.02 and abs(lb["endY"]*MIL_TO_MM - 89.432) < 0.02:
                    lb["endY"] = mm2mil(89.467); ch = True
                if ch:
                    set_rec(idx, hdr, lb)

    # Nudge C2_GPIO3 L1 vertex (37.038, 70.897) down by 0.07 mm to 70.827 so C2_GPIO2 0.20/0.50 via keeps >4.5 mil gap
    for (t, rid), idx in list(active_map.items()):
        if t == "LINE":
            hdr, lb = parse_body(idx)
            if lb.get("netName") == "C2_GPIO3" and lb.get("layerId") == 1:
                x1, y1 = lb["startX"] * MIL_TO_MM, lb["startY"] * MIL_TO_MM
                x2, y2 = lb["endX"] * MIL_TO_MM, lb["endY"] * MIL_TO_MM
                ch = False
                if abs(x1 - 37.038) < 0.02 and abs(y1 - 70.897) < 0.02:
                    lb["startY"] = mm2mil(70.827); ch = True
                if abs(x2 - 37.038) < 0.02 and abs(y2 - 70.897) < 0.02:
                    lb["endY"] = mm2mil(70.827); ch = True
                if ch:
                    set_rec(idx, hdr, lb)

    # =========================================================================
    # MODULE C: Full-board non-VIP via relocator (GTS & GBS < 0.358 mm -> >= 0.358 mm)
    # Also fixes any copper clearance < 0.103 mm caused by 0.20/0.44 -> 0.20/0.50 expansion!
    # =========================================================================
    sm_exp_mm = 1.4 * MIL_TO_MM
    pad_net_map = {}
    for (t, rid), idx in active_map.items():
        if t == "PAD_NET":
            arr = json.loads(rid)
            _, pb = parse_body(idx)
            pad_net_map[(arr[1], str(arr[2]))] = pb.get("padNet", "")

    all_pads = []
    npth_holes = []
    ind_keepouts = []
    for (t, rid), idx in active_map.items():
        if t == "PAD":
            _, pb = parse_body(idx)
            hw = ((pb.get("hole") or {}).get("width") or 0) * MIL_TO_MM
            if hw > 0:
                npth_holes.append(((pb.get("centerX") or 0) * MIL_TO_MM, (pb.get("centerY") or 0) * MIL_TO_MM, hw * 0.5))
            continue
        if t != "COMPONENT":
            continue
        _, cb = parse_body(idx)
        a = attrs_val.get(rid, {})
        des = a.get("Designator", rid)
        fp_uuid = a.get("Footprint", "")
        if fp_uuid not in fps:
            continue
        fp = fps[fp_uuid]
        title = fp["title"] or a.get("Supplier Footprint", "")
        cx, cy = (cb.get("x") or 0) * MIL_TO_MM, (cb.get("y") or 0) * MIL_TO_MM
        if des in ("L101", "L201", "L301", "L401", "L501", "L601", "L701"):
            bw = 11.0 if des in ("L101", "L201", "L301", "L401") else (13.6 if des in ("L501", "L601") else 6.1)
            bh = 10.2 if des in ("L101", "L201", "L301", "L401") else (13.0 if des in ("L501", "L601") else 6.1)
            ind_keepouts.append(box(cx - bw * 0.5, cy - bh * 0.5, cx + bw * 0.5, cy + bh * 0.5))

        ang = math.radians(cb.get("angle") or 0)
        ca, sa = math.cos(ang), math.sin(ang)
        for pid, (pt, pb) in fp["records"].items():
            if pt != "PAD":
                continue
            pnum = str(pb.get("num", ""))
            lx, ly = (pb.get("centerX") or 0) * MIL_TO_MM, (pb.get("centerY") or 0) * MIL_TO_MM
            wx, wy = cx + lx * ca - ly * sa, cy + lx * sa + ly * ca
            dp = pb.get("defaultPad") or {}
            pw, ph = (dp.get("width") or 0) * MIL_TO_MM, (dp.get("height") or 0) * MIL_TO_MM
            if dp.get("padType") == "POLYGON" and dp.get("path"):
                nums = [v for v in dp["path"] if isinstance(v, (int, float))]
                xs = [nums[k] * MIL_TO_MM for k in range(0, len(nums) - 1, 2)]
                ys = [nums[k + 1] * MIL_TO_MM for k in range(0, len(nums) - 1, 2)]
                if xs and ys:
                    plx, ply = (min(xs) + max(xs)) * 0.5, (min(ys) + max(ys)) * 0.5
                    wx, wy = cx + plx * ca - ply * sa, cy + plx * sa + ply * ca
                    pw, ph = max(xs) - min(xs), max(ys) - min(ys)
            pang = math.radians((cb.get("angle") or 0) + (pb.get("padAngle") or 0))
            hw = ((pb.get("hole") or {}).get("width") or 0) * MIL_TO_MM
            pnet = pad_net_map.get((rid, pnum), "")
            cls = classify_pad(title, pnum, pw, ph, hw, des)
            pca, psa = math.cos(pang), math.sin(pang)
            hx, hy = pw * 0.5, ph * 0.5
            corners = [(wx + sx_c * pca - sy_c * psa, wy + sx_c * psa + sy_c * pca)
                       for sx_c, sy_c in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy))]
            all_pads.append({
                "des": des, "fp": title, "num": pnum, "net": pnet, "cls": cls,
                "wx": wx, "wy": wy, "w": pw, "h": ph, "ang": pang, "hole": hw, "poly": Polygon(corners),
            })

    cur_tracks = []
    cur_vias = []
    for (t, rid), idx in active_map.items():
        if t == "LINE":
            _, b = parse_body(idx)
            if b.get("layerId") in COPPER_LAYERS:
                dx_l = (b.get("endX") or 0) - (b.get("startX") or 0)
                dy_l = (b.get("endY") or 0) - (b.get("startY") or 0)
                if math.hypot(dx_l, dy_l) * MIL_TO_MM >= 1e-4:
                    cur_tracks.append(("active", idx, rid, b))
        elif t == "VIA":
            _, b = parse_body(idx)
            cur_vias.append(("active", idx, rid, b))
    for ei, ln in enumerate(extra_lines):
        if not ln:
            continue
        a, b = ln.split("||", 1)
        h = json.loads(a)
        body = json.loads(b.rstrip("|"))
        if h["type"] == "LINE" and body.get("layerId") in COPPER_LAYERS:
            dx_l = (body.get("endX") or 0) - (body.get("startX") or 0)
            dy_l = (body.get("endY") or 0) - (body.get("startY") or 0)
            if math.hypot(dx_l, dy_l) * MIL_TO_MM >= 1e-4:
                cur_tracks.append(("extra", ei, h["id"], body))
        elif h["type"] == "VIA":
            cur_vias.append(("extra", ei, h["id"], body))

    def get_track_geom(tb):
        w = (tb.get("width") or tb.get("lineWidth") or 4.0) * MIL_TO_MM
        return LineString([
            ((tb.get("startX") or 0) * MIL_TO_MM, (tb.get("startY") or 0) * MIL_TO_MM),
            ((tb.get("endX") or 0) * MIL_TO_MM, (tb.get("endY") or 0) * MIL_TO_MM),
        ]).buffer(w * 0.5, cap_style=1, join_style=1)

    track_geoms = {(tr[0], tr[1]): get_track_geom(tr[3]) for tr in cur_tracks}

    ALLOWED_VIP_CLASSES = {"IC_THERMAL_EP", "MOS_DRAIN_LARGE", "SMALL_PAD_0805", "SMALL_PAD_1210"}
    TARGET_SM = 0.358   # strictly >= 0.350 mm with RoundRect/rounding margin
    CU_CLR = 0.1030     # >= 4.055 mil (strictly > 3.5 mil and > 4.016 mil JLCEDA 1oz rule)

    def collect_candidates():
        cands = []
        for v_entry in cur_vias:
            _, _, rid, vb = v_entry
            vx, vy = (vb.get("centerX") or 0) * MIL_TO_MM, (vb.get("centerY") or 0) * MIL_TO_MM
            vr_dr = (vb.get("holeDiameter") or 0) * MIL_TO_MM * 0.5
            vr_cu = (vb.get("viaDiameter") or 0) * MIL_TO_MM * 0.5
            vnet = vb.get("netName", "")
            if vnet == "AUX_FB":
                continue

            # Check if truly inside an allowed VIP pad (drill center strictly inside pad copper!)
            in_allowed_vip = False
            hits = []
            for p in all_pads:
                if abs(vx - p["wx"]) > max(p["w"], p["h"]) + 1.5 or abs(vy - p["wy"]) > max(p["w"], p["h"]) + 1.5:
                    continue
                same = (vnet == p["net"] and vnet != "")
                d_center_to_pad = dist_pt_to_obox(vx, vy, p["wx"], p["wy"], p["w"], p["h"], p["ang"])
                d_sm = dist_pt_to_obox(vx, vy, p["wx"], p["wy"], p["w"] + 2 * sm_exp_mm, p["h"] + 2 * sm_exp_mm, p["ang"]) - vr_dr
                if same and p["cls"] in ALLOWED_VIP_CLASSES and d_center_to_pad < -0.02:
                    # Also ensure drill edge doesn't poke out of small passive pad!
                    if p["cls"] in ("SMALL_PAD_0805", "SMALL_PAD_1210"):
                        if d_center_to_pad + vr_dr <= 0.0:
                            in_allowed_vip = True
                    else:
                        in_allowed_vip = True
                if d_sm < TARGET_SM:
                    # Violation if diff-net, OR THT/large/HR pad, OR via center is outside pad copper (non-VIP!)
                    if (not same) or (p["cls"] not in ALLOWED_VIP_CLASSES) or (d_center_to_pad + vr_dr > 0.0):
                        hits.append((d_sm, same, p))

            # Also check if expanded 0.20/0.50 via pad violates CU_CLR against nearby diff-net tracks
            cu_tight = False
            if not in_allowed_vip:
                pt = Point(vx, vy)
                for tr in cur_tracks:
                    tb = tr[3]
                    if tb.get("netName", "") == vnet:
                        continue
                    tx1, ty1 = tb["startX"] * MIL_TO_MM, tb["startY"] * MIL_TO_MM
                    tx2, ty2 = tb["endX"] * MIL_TO_MM, tb["endY"] * MIL_TO_MM
                    if min(tx1, tx2) > vx + 0.8 or max(tx1, tx2) < vx - 0.8 or min(ty1, ty2) > vy + 0.8 or max(ty1, ty2) < vy - 0.8:
                        continue
                    if pt.distance(track_geoms[(tr[0], tr[1])]) - vr_cu < CU_CLR:
                        cu_tight = True
                        break

            if in_allowed_vip and not any((not same) for _, same, _ in hits):
                continue
            if hits or cu_tight:
                worst = min((x[0] for x in hits), default=0.50)
                has_diff = any(not same for _, same, _ in hits)
                prio = 0 if (has_diff or worst <= 0.0) else (1 if cu_tight else 2)
                cands.append((prio, worst, v_entry, hits, cu_tight))
        cands.sort(key=lambda x: (x[0], x[1]))
        return cands

    def check_seg_ok(sx1, sy1, sx2, sy2, clay, cw_mm, vnet, loc_pads, loc_vias, loc_tr_diff, ignore_rid=""):
        if math.hypot(sx2 - sx1, sy2 - sy1) < 1e-4:
            return True
        cseg = LineString([(sx1, sy1), (sx2, sy2)])
        cw_h = cw_mm * 0.5
        for tlay, tnet, tg in loc_tr_diff:
            if tlay == clay and cseg.distance(tg) - cw_h < CU_CLR:
                return False
        if clay == 1:
            for p in loc_pads:
                if p["net"] != vnet and cseg.distance(p["poly"]) - cw_h < CU_CLR:
                    return False
        for _, _, orid, ovb in loc_vias:
            if orid == ignore_rid:
                continue
            if ovb.get("netName", "") != vnet:
                ox, oy = ovb["centerX"] * MIL_TO_MM, ovb["centerY"] * MIL_TO_MM
                ovr = ovb["viaDiameter"] * MIL_TO_MM * 0.5
                if cseg.distance(Point(ox, oy)) - cw_h - ovr < CU_CLR:
                    return False
        return True

    def spot_ok(nx, ny, vr_cu, vr_dr, rid, vnet, loc_pads, loc_vias, loc_tr_diff):
        if not (0.90 <= nx <= 99.10 and 0.90 <= ny <= 99.10):
            return None
        for hx, hy, hr in npth_holes:
            if math.hypot(nx - hx, ny - hy) - hr - vr_dr < 0.40:
                return None
        pt = Point(nx, ny)
        if "NTC" in vnet:
            for kb in ind_keepouts:
                if pt.distance(kb) - vr_cu < 0.15:
                    return None
        worst_sm = 999.0
        for p in loc_pads:
            same = (p["net"] == vnet and vnet != "")
            d_cu = dist_pt_to_obox(nx, ny, p["wx"], p["wy"], p["w"], p["h"], p["ang"]) - vr_cu
            d_sm = dist_pt_to_obox(nx, ny, p["wx"], p["wy"], p["w"] + 2 * sm_exp_mm, p["h"] + 2 * sm_exp_mm, p["ang"]) - vr_dr
            if not same:
                if d_cu < 0.112 or d_sm < TARGET_SM:
                    return None
                worst_sm = min(worst_sm, d_sm)
            else:
                # For ALL outside-pad candidate targets: strictly require >= TARGET_SM outside!
                # Exception: if center is strictly inside an allowed small passive pad (0805/1210) with drill inside
                d_center = dist_pt_to_obox(nx, ny, p["wx"], p["wy"], p["w"], p["h"], p["ang"])
                if p["cls"] in ("SMALL_PAD_0805", "SMALL_PAD_1210") and (d_center + vr_dr <= -0.02):
                    worst_sm = min(worst_sm, 0.40)
                else:
                    if d_sm < TARGET_SM:
                        return None
                    worst_sm = min(worst_sm, d_sm)
        for _, _, orid, ovb in loc_vias:
            if orid == rid:
                continue
            ox, oy = ovb["centerX"] * MIL_TO_MM, ovb["centerY"] * MIL_TO_MM
            ovr = ovb["viaDiameter"] * MIL_TO_MM * 0.5
            odr = ovb["holeDiameter"] * MIL_TO_MM * 0.5
            onet = ovb.get("netName", "")
            dcc = math.hypot(nx - ox, ny - oy)
            if dcc - vr_dr - odr < 0.300:
                return None
            if onet != vnet and dcc - vr_cu - ovr < 0.112:
                return None
        for tlay, tnet, tg in loc_tr_diff:
            if pt.distance(tg) - vr_cu < 0.112:
                return None
        return worst_sm

    def build_layer_obs_geom(clay, cw, vnet, loc_pads, loc_vias, loc_tr_diff, rid):
        obs = []
        buf_r = cw * 0.5 + CU_CLR + 0.005
        for tlay, tnet, tg in loc_tr_diff:
            if tlay == clay:
                obs.append(tg.buffer(buf_r, cap_style=1, join_style=1))
        if clay == 1:
            for p in loc_pads:
                if p["net"] != vnet:
                    obs.append(p["poly"].buffer(buf_r, cap_style=1, join_style=1))
        for _, _, orid, ovb in loc_vias:
            if orid == rid:
                continue
            if ovb.get("netName", "") != vnet:
                ox, oy = ovb["centerX"] * MIL_TO_MM, ovb["centerY"] * MIL_TO_MM
                ovr = ovb["viaDiameter"] * MIL_TO_MM * 0.5
                obs.append(Point(ox, oy).buffer(ovr + buf_r, resolution=12))
        return unary_union(obs) if obs else None

    def make_grid_mask(vx, vy, step, rad, obs_geom):
        n_half = int(round(rad / step))
        xs = vx + np.arange(-n_half, n_half + 1) * step
        ys = vy + np.arange(-n_half, n_half + 1) * step
        gx, gy = np.meshgrid(xs, ys, indexing="ij")
        oob = (gx < 0.90) | (gx > 99.10) | (gy < 0.90) | (gy > 99.10)
        if obs_geom is not None:
            blk = shapely.contains_xy(obs_geom, gx.ravel(), gy.ravel()).reshape(gx.shape) | oob
        else:
            blk = oob
        blk[n_half, n_half] = False
        return n_half, blk

    def simplify_grid_path(vx, vy, target_cell, parent, step, clay, cw, vnet, loc_pads, loc_vias, loc_tr_diff, rid):
        raw_pts = []
        cur = target_cell
        while cur is not None:
            raw_pts.append((round(vx + cur[0] * step, 3), round(vy + cur[1] * step, 3)))
            cur = parent[cur]
        raw_pts.reverse()
        simp = simplify_oct_grid_path(raw_pts)
        for p_a, p_b in zip(simp[:-1], simp[1:]):
            if not check_seg_ok(p_a[0], p_a[1], p_b[0], p_b[1], clay, cw, vnet, loc_pads, loc_vias, loc_tr_diff, rid):
                return None
        return simp

    def bfs_find_best(v_entry, vr_cu, vr_dr, loc_pads, loc_vias, loc_tr_diff, loc_tr_conn, wide_bfs=False):
        _, _, rid, vb = v_entry
        vnet = vb.get("netName", "")
        vx, vy = vb["centerX"] * MIL_TO_MM, vb["centerY"] * MIL_TO_MM
        layers_needed = {}
        for _, _, _, ctb, _, _ in loc_tr_conn:
            clay = ctb.get("layerId")
            cw = (ctb.get("width") or ctb.get("lineWidth") or 4.0) * MIL_TO_MM
            layers_needed[clay] = max(layers_needed.get(clay, 0.0), cw)
        if not layers_needed:
            return None

        search_cfgs = [(0.04, 3.5)] + ([(0.05, 5.8)] if wide_bfs else [])
        for step, rad in search_cfgs:
            layer_info = {}
            all_ok_layers = True
            for clay, cw_orig in layers_needed.items():
                cws = [cw_orig] if cw_orig <= 0.105 or cw_orig > 0.25 else [cw_orig, 0.104, 0.1025]
                chosen = None
                for cw_try in cws:
                    obs_g = build_layer_obs_geom(clay, cw_try, vnet, loc_pads, loc_vias, loc_tr_diff, rid)
                    nh, blk = make_grid_mask(vx, vy, step, rad, obs_g)
                    size = 2 * nh + 1
                    pq = [(0.0, 0, 0)]
                    dist = {(0, 0): 0.0}
                    parent = {(0, 0): None}
                    nbrs = [(1,0,1.0),(-1,0,1.0),(0,1,1.0),(0,-1,1.0),(1,1,1.4142),(-1,1,1.4142),(1,-1,1.4142),(-1,-1,1.4142)]
                    while pq:
                        cd, ix, iy = heapq.heappop(pq)
                        if cd > dist[(ix, iy)]:
                            continue
                        for dx_i, dy_i, dm in nbrs:
                            nix, niy = ix + dx_i, iy + dy_i
                            gx_i, gy_i = nix + nh, niy + nh
                            if not (0 <= gx_i < size and 0 <= gy_i < size) or blk[gx_i, gy_i]:
                                continue
                            nd = cd + dm * step
                            if nd < dist.get((nix, niy), 1e9):
                                dist[(nix, niy)] = nd
                                parent[(nix, niy)] = (ix, iy)
                                heapq.heappush(pq, (nd, nix, niy))
                    if len(parent) > 1:
                        chosen = (cw_try, parent)
                        if len(parent) >= 40 or cw_try == cws[-1]:
                            break
                if chosen is None:
                    all_ok_layers = False
                    break
                layer_info[clay] = chosen
            if not all_ok_layers:
                continue

            common = None
            for clay, (cw_use, pmap) in layer_info.items():
                ks = set(pmap.keys())
                common = ks if common is None else (common & ks)
            if not common:
                continue
            common.discard((0, 0))
            for cell in sorted(common, key=lambda c: c[0] * c[0] + c[1] * c[1]):
                nx = round(vx + cell[0] * step, 3)
                ny = round(vy + cell[1] * step, 3)
                w_sm = spot_ok(nx, ny, vr_cu, vr_dr, rid, vnet, loc_pads, loc_vias, loc_tr_diff)
                if w_sm is None:
                    continue
                lpaths = {}
                ok = True
                for clay, (cw_use, pmap) in layer_info.items():
                    sp = simplify_grid_path(vx, vy, cell, pmap, step, clay, cw_use, vnet, loc_pads, loc_vias, loc_tr_diff, rid)
                    if sp is None:
                        ok = False
                        break
                    lpaths[clay] = (cw_use, sp)
                if ok:
                    return ("bfs", nx, ny, w_sm, math.hypot(nx - vx, ny - vy), lpaths)
        return None

    def eval_candidate(nx, ny, v_entry, vr_cu, vr_dr, loc_pads, loc_vias, loc_tr_diff, loc_tr_conn):
        _, _, rid, vb = v_entry
        vnet = vb.get("netName", "")
        vx, vy = vb["centerX"] * MIL_TO_MM, vb["centerY"] * MIL_TO_MM
        worst_sm = spot_ok(nx, ny, vr_cu, vr_dr, rid, vnet, loc_pads, loc_vias, loc_tr_diff)
        if worst_sm is None:
            return None
        mode1_ok = True
        for tsrc, tidx, trid, ctb, end1, end2 in loc_tr_conn:
            sx1 = nx if end1 else ctb["startX"] * MIL_TO_MM
            sy1 = ny if end1 else ctb["startY"] * MIL_TO_MM
            sx2 = nx if end2 else ctb["endX"] * MIL_TO_MM
            sy2 = ny if end2 else ctb["endY"] * MIL_TO_MM
            cw = (ctb.get("width") or ctb.get("lineWidth") or 4.0) * MIL_TO_MM
            if (not is_octilinear(sx1, sy1, sx2, sy2, tol_deg=0.20)) or \
               (not check_seg_ok(sx1, sy1, sx2, sy2, ctb.get("layerId"), cw, vnet, loc_pads, loc_vias, loc_tr_diff, rid)):
                mode1_ok = False
                break
        if mode1_ok:
            return ("stretch", worst_sm, math.hypot(nx - vx, ny - vy), None)
        layers_needed = {}
        for _, _, _, ctb, _, _ in loc_tr_conn:
            clay = ctb.get("layerId")
            cw = (ctb.get("width") or ctb.get("lineWidth") or 4.0) * MIL_TO_MM
            layers_needed[clay] = max(layers_needed.get(clay, 0.0), cw)
        if is_octilinear(vx, vy, nx, ny, tol_deg=0.20) and \
           all(check_seg_ok(vx, vy, nx, ny, clay, cw, vnet, loc_pads, loc_vias, loc_tr_diff, rid) for clay, cw in layers_needed.items()):
            return ("bridge", worst_sm, math.hypot(nx - vx, ny - vy), None)
        doglegs = octilinear_doglegs(vx, vy, nx, ny)
        layer_paths = {}
        for clay, cw in layers_needed.items():
            chosen_seq = None
            for pts_seq in doglegs:
                if all(check_seg_ok(pa[0], pa[1], pb[0], pb[1], clay, cw, vnet, loc_pads, loc_vias, loc_tr_diff, rid)
                       for pa, pb in zip(pts_seq[:-1], pts_seq[1:])):
                    chosen_seq = pts_seq
                    break
            if chosen_seq is None:
                return None
            layer_paths[clay] = (cw, chosen_seq)
        return ("poly", worst_sm, math.hypot(nx - vx, ny - vy), layer_paths)

    ring_offsets = []
    for r in [0.04, 0.08, 0.14, 0.20, 0.26, 0.34, 0.42, 0.52, 0.64, 0.78, 0.94, 1.12, 1.32, 1.55, 1.80, 2.10, 2.45, 2.85, 3.30]:
        n_ang = 24 if r <= 0.6 else 36
        for k in range(n_ang):
            ang = 2.0 * math.pi * k / n_ang
            ring_offsets.append((r, r * math.cos(ang), r * math.sin(ang)))

    moved = []

    def apply_move(prio, orig_worst, v_entry, loc_tr_conn, best, new_hole_mm=None, new_dia_mm=None):
        src, idx_or_ei, rid, vb = v_entry
        vx, vy = vb["centerX"] * MIL_TO_MM, vb["centerY"] * MIL_TO_MM
        vnet = vb.get("netName", "")
        mode, nx, ny, new_worst, shift_d, layer_paths = best
        vb["centerX"] = mm2mil(nx)
        vb["centerY"] = mm2mil(ny)
        if new_hole_mm is not None:
            vb["holeDiameter"] = mm2mil(new_hole_mm)
            vb["viaDiameter"] = mm2mil(new_dia_mm)
        if src == "active":
            hdr, _ = parse_body(idx_or_ei)
            set_rec(idx_or_ei, hdr, vb)
        else:
            a, _ = extra_lines[idx_or_ei].split("||", 1)
            hdr = json.loads(a); hdr["ticket"] = alloc_ticket()
            extra_lines[idx_or_ei] = f"{json.dumps(hdr, separators=(',', ':'))}||{json.dumps(vb, separators=(',', ':'), ensure_ascii=False)}|"

        if mode in ("bridge", "poly", "bfs", "shove"):
            if layer_paths is None:
                layers_needed = {}
                for _, _, _, ctb, _, _ in loc_tr_conn:
                    clay = ctb.get("layerId")
                    cw = (ctb.get("width") or ctb.get("lineWidth") or 4.0) * MIL_TO_MM
                    layers_needed[clay] = max(layers_needed.get(clay, 0.0), cw)
                layer_paths = {clay: (cw, [(vx, vy), (nx, ny)]) for clay, cw in layers_needed.items()}
            for clay, (cw, pts_seq) in layer_paths.items():
                for p1, p2 in zip(pts_seq[:-1], pts_seq[1:]):
                    if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-4:
                        continue
                    rec_line = make_line_rec(vnet, clay, p1[0], p1[1], p2[0], p2[1], cw)
                    ei_new = len(extra_lines)
                    extra_lines.append(rec_line)
                    bnew = json.loads(rec_line.split("||", 1)[1].rstrip("|"))
                    cur_tracks.append(("extra", ei_new, json.loads(rec_line.split("||", 1)[0])["id"], bnew))
                    track_geoms[("extra", ei_new)] = get_track_geom(bnew)
        else:
            for tsrc, tidx, trid, ctb, end1, end2 in loc_tr_conn:
                if end1:
                    ctb["startX"] = mm2mil(nx); ctb["startY"] = mm2mil(ny)
                if end2:
                    ctb["endX"] = mm2mil(nx); ctb["endY"] = mm2mil(ny)
                if tsrc == "active":
                    hdr, _ = parse_body(tidx)
                    set_rec(tidx, hdr, ctb)
                else:
                    a, _ = extra_lines[tidx].split("||", 1)
                    hdr = json.loads(a); hdr["ticket"] = alloc_ticket()
                    extra_lines[tidx] = f"{json.dumps(hdr, separators=(',', ':'))}||{json.dumps(ctb, separators=(',', ':'), ensure_ascii=False)}|"
                track_geoms[(tsrc, tidx)] = get_track_geom(ctb)
        moved.append({"prio": prio, "mode": mode + ("_020" if new_hole_mm else ""), "net": vnet,
                      "from": [round(vx, 3), round(vy, 3)], "to": [round(nx, 3), round(ny, 3)],
                      "orig_sm": round(orig_worst, 3), "new_sm": round(new_worst, 3)})

    def run_pass(cand_list, allow_shrink=False, wide_bfs=False):
        rem = []
        for prio, orig_worst, v_entry, hits, cu_tight in cand_list:
            src, idx_or_ei, rid, vb = v_entry
            vx, vy = vb["centerX"] * MIL_TO_MM, vb["centerY"] * MIL_TO_MM
            vnet = vb.get("netName", "")
            hole_mm = vb["holeDiameter"] * MIL_TO_MM
            dia_mm = vb["viaDiameter"] * MIL_TO_MM
            if allow_shrink and hole_mm <= 0.31:
                use_h = 0.20
                use_d = 0.50
            else:
                use_h = hole_mm
                use_d = dia_mm
            vr_cu = use_d * 0.5
            vr_dr = use_h * 0.5

            loc_pads = [p for p in all_pads if abs(p["wx"] - vx) < 8.5 and abs(p["wy"] - vy) < 8.5]
            loc_vias = [ov for ov in cur_vias if abs(ov[3]["centerX"] * MIL_TO_MM - vx) < 7.5 and abs(ov[3]["centerY"] * MIL_TO_MM - vy) < 7.5]
            loc_tr_diff, loc_tr_conn = [], []
            for tr in cur_tracks:
                tsrc, tidx, trid, tb = tr
                tx1, ty1 = tb["startX"] * MIL_TO_MM, tb["startY"] * MIL_TO_MM
                tx2, ty2 = tb["endX"] * MIL_TO_MM, tb["endY"] * MIL_TO_MM
                if tb.get("netName", "") == vnet:
                    e1 = math.hypot(tx1 - vx, ty1 - vy) < 0.03
                    e2 = math.hypot(tx2 - vx, ty2 - vy) < 0.03
                    if e1 or e2:
                        loc_tr_conn.append((tsrc, tidx, trid, tb, e1, e2))
                elif min(tx1, tx2) < vx + 7.5 and max(tx1, tx2) > vx - 7.5 and min(ty1, ty2) < vy + 7.5 and max(ty1, ty2) > vy - 7.5:
                    loc_tr_diff.append((tb.get("layerId"), tb.get("netName", ""), track_geoms[(tsrc, tidx)]))

            best = None
            stretch_cand = bridge_cand = poly_cand = None
            for _, dx, dy in ring_offsets:
                nx, ny = round(vx + dx, 3), round(vy + dy, 3)
                res = eval_candidate(nx, ny, v_entry, vr_cu, vr_dr, loc_pads, loc_vias, loc_tr_diff, loc_tr_conn)
                if res is not None:
                    mode, new_worst, shift_d, lpaths = res
                    if mode == "stretch" and stretch_cand is None:
                        stretch_cand = (mode, nx, ny, new_worst, shift_d, lpaths)
                        break
                    elif mode == "bridge" and bridge_cand is None:
                        bridge_cand = (mode, nx, ny, new_worst, shift_d, lpaths)
                    elif mode == "poly" and poly_cand is None:
                        poly_cand = (mode, nx, ny, new_worst, shift_d, lpaths)
            best = stretch_cand or bridge_cand or poly_cand
            if best is None:
                best = bfs_find_best(v_entry, vr_cu, vr_dr, loc_pads, loc_vias, loc_tr_diff, loc_tr_conn, wide_bfs=wide_bfs)

            if best is not None:
                if allow_shrink and (use_h != hole_mm or use_d != dia_mm):
                    apply_move(prio, orig_worst, v_entry, loc_tr_conn, best, use_h, use_d)
                else:
                    apply_move(prio, orig_worst, v_entry, loc_tr_conn, best)
            else:
                rem.append((prio, orig_worst, v_entry, hits, cu_tight))
        return rem

    candidates = collect_candidates()
    print(f"Identified {len(candidates)} outside-pad/cu-tight vias (< {TARGET_SM} mm or cu<{CU_CLR} mm)", flush=True)

    rem1 = run_pass(candidates, allow_shrink=False, wide_bfs=False)
    print(f"After Pass 1 (orig size): moved={len(moved)}, remaining={len(rem1)}", flush=True)
    rem2 = run_pass(rem1, allow_shrink=False, wide_bfs=True)
    print(f"After Pass 2 (wide BFS): moved={len(moved)}, remaining={len(rem2)}", flush=True)
    rem3 = run_pass(rem2, allow_shrink=True, wide_bfs=True)
    print(f"After Pass 3 (shrink to 0.20/0.50): moved={len(moved)}, remaining={len(rem3)}", flush=True)

    # Pass 4: Shove/reroute 1..2 thin blocking tracks for any remaining vias
    def remove_track_entry(tr_entry):
        tsrc, tidx, trid, tb = tr_entry
        if tsrc == "active":
            tomb_rec(tidx)
        else:
            extra_lines[tidx] = ""
        if tr_entry in cur_tracks:
            cur_tracks.remove(tr_entry)
        track_geoms.pop((tsrc, tidx), None)

    def add_track_seg(net, clay, p1, p2, cw):
        if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-4:
            return
        rec_line = make_line_rec(net, clay, p1[0], p1[1], p2[0], p2[1], cw)
        ei_new = len(extra_lines)
        extra_lines.append(rec_line)
        bnew = json.loads(rec_line.split("||", 1)[1].rstrip("|"))
        cur_tracks.append(("extra", ei_new, json.loads(rec_line.split("||", 1)[0])["id"], bnew))
        track_geoms[("extra", ei_new)] = get_track_geom(bnew)

    def route_pts_bfs(p_start, p_end, clay, cw, net, loc_pads, loc_vias_custom, loc_tr_diff, ignore_rid=""):
        if check_seg_ok(p_start[0], p_start[1], p_end[0], p_end[1], clay, cw, net, loc_pads, loc_vias_custom, loc_tr_diff, ignore_rid):
            return [p_start, p_end]
        sx, sy = p_start
        ex, ey = p_end
        obs_g = build_layer_obs_geom(clay, cw, net, loc_pads, loc_vias_custom, loc_tr_diff, ignore_rid)
        step = 0.04
        rad = max(2.2, math.hypot(ex - sx, ey - sy) + 1.5)
        nh, blk = make_grid_mask(sx, sy, step, rad, obs_g)
        size = 2 * nh + 1
        pq = [(math.hypot(ex - sx, ey - sy), 0.0, 0, 0)]
        dist = {(0, 0): 0.0}
        parent = {(0, 0): None}
        nbrs = [(1,0,1.0),(-1,0,1.0),(0,1,1.0),(0,-1,1.0),(1,1,1.4142),(-1,1,1.4142),(1,-1,1.4142),(-1,-1,1.4142)]
        reached = None
        while pq and len(dist) < 12000:
            _, cd, ix, iy = heapq.heappop(pq)
            if cd > dist.get((ix, iy), 1e9):
                continue
            px, py = round(sx + ix * step, 3), round(sy + iy * step, 3)
            if abs(px - ex) <= 0.28 and abs(py - ey) <= 0.28:
                if check_seg_ok(px, py, ex, ey, clay, cw, net, loc_pads, loc_vias_custom, loc_tr_diff, ignore_rid):
                    reached = (ix, iy)
                    break
            for dx_i, dy_i, dm in nbrs:
                nix, niy = ix + dx_i, iy + dy_i
                gx_i, gy_i = nix + nh, niy + nh
                if not (0 <= gx_i < size and 0 <= gy_i < size) or blk[gx_i, gy_i]:
                    continue
                ngx, ngy = round(sx + nix * step, 3), round(sy + niy * step, 3)
                nd = cd + dm * step
                if nd < dist.get((nix, niy), 1e9):
                    dist[(nix, niy)] = nd
                    parent[(nix, niy)] = (ix, iy)
                    heapq.heappush(pq, (nd + math.hypot(ex - ngx, ey - ngy) * 1.15, nd, nix, niy))
        if reached is None:
            return None
        raw = []
        cur = reached
        while cur is not None:
            raw.append((round(sx + cur[0] * step, 3), round(sy + cur[1] * step, 3)))
            cur = parent[cur]
        raw.reverse()
        simp = simplify_oct_grid_path(raw)
        # Connect last grid node to exact (ex, ey) using octilinear_doglegs
        tail_ok = None
        if math.hypot(simp[-1][0] - ex, simp[-1][1] - ey) >= 1e-4:
            for dseq in octilinear_doglegs(simp[-1][0], simp[-1][1], ex, ey):
                if all(check_seg_ok(pa[0], pa[1], pb[0], pb[1], clay, cw, net, loc_pads, loc_vias_custom, loc_tr_diff, ignore_rid)
                       for pa, pb in zip(dseq[:-1], dseq[1:])):
                    tail_ok = dseq[1:]
                    break
            if tail_ok is None:
                return None
            simp.extend(tail_ok)
        for pa, pb in zip(simp[:-1], simp[1:]):
            if not check_seg_ok(pa[0], pa[1], pb[0], pb[1], clay, cw, net, loc_pads, loc_vias_custom, loc_tr_diff, ignore_rid):
                return None
        return simp

    def shove_reroute_move(item) -> bool:
        prio, orig_worst, v_entry, hits, cu_tight = item
        src, idx_or_ei, rid, vb = v_entry
        vx, vy = vb["centerX"] * MIL_TO_MM, vb["centerY"] * MIL_TO_MM
        vnet = vb.get("netName", "")
        loc_pads = [p for p in all_pads if abs(p["wx"] - vx) < 6.5 and abs(p["wy"] - vy) < 6.5]
        loc_vias = [ov for ov in cur_vias if abs(ov[3]["centerX"] * MIL_TO_MM - vx) < 5.5 and abs(ov[3]["centerY"] * MIL_TO_MM - vy) < 5.5]
        loc_tr_conn, cand_diff_trs = [], []
        for tr in cur_tracks:
            tsrc, tidx, trid, tb = tr
            tx1, ty1 = tb["startX"] * MIL_TO_MM, tb["startY"] * MIL_TO_MM
            tx2, ty2 = tb["endX"] * MIL_TO_MM, tb["endY"] * MIL_TO_MM
            if tb.get("netName", "") == vnet:
                e1 = math.hypot(tx1 - vx, ty1 - vy) < 0.03
                e2 = math.hypot(tx2 - vx, ty2 - vy) < 0.03
                if e1 or e2:
                    loc_tr_conn.append((tsrc, tidx, trid, tb, e1, e2))
            elif min(tx1, tx2) < vx + 5.5 and max(tx1, tx2) > vx - 5.5 and min(ty1, ty2) < vy + 5.5 and max(ty1, ty2) > vy - 5.5:
                cand_diff_trs.append(tr)
        layers_needed = {}
        for _, _, _, ctb, _, _ in loc_tr_conn:
            clay = ctb.get("layerId")
            cw = (ctb.get("width") or ctb.get("lineWidth") or 4.0) * MIL_TO_MM
            layers_needed[clay] = max(layers_needed.get(clay, 0.0), cw)

        spot_cands = []
        for dx in [i * 0.05 for i in range(-50, 51)]:
            for dy in [j * 0.05 for j in range(-50, 51)]:
                nx, ny = round(vx + dx, 3), round(vy + dy, 3)
                w_sm = spot_ok(nx, ny, 0.25, 0.10, rid, vnet, loc_pads, loc_vias, [])
                if w_sm is None:
                    continue
                pt = Point(nx, ny)
                blockers = [tr for tr in cand_diff_trs if pt.distance(track_geoms[(tr[0], tr[1])]) - 0.25 < 0.112]
                if len(blockers) <= 2 and all(((btr[3].get("width") or 4.0) * MIL_TO_MM) <= 0.185 for btr in blockers):
                    spot_cands.append((len(blockers), math.hypot(dx, dy), nx, ny, w_sm, blockers))
        spot_cands.sort(key=lambda z: (z[1], z[0]))
        for _, _, nx, ny, w_sm, blockers in spot_cands[:30]:
            virt_via = ("virt", -1, rid + "_virt", {"centerX": mm2mil(nx), "centerY": mm2mil(ny), "viaDiameter": mm2mil(0.50), "holeDiameter": mm2mil(0.20), "netName": vnet})
            removed_trs = list(blockers)
            removed_keys = {(tr[0], tr[1]) for tr in removed_trs}
            temp_tr_diff = [(tr[3].get("layerId"), tr[3].get("netName", ""), track_geoms[(tr[0], tr[1])])
                            for tr in cand_diff_trs if (tr[0], tr[1]) not in removed_keys]
            new_segs = []
            shove_ok = True
            for btr in blockers:
                btb = btr[3]
                bnet, blay = btb.get("netName", ""), btb.get("layerId")
                bw = min(0.115, max(0.104, (btb.get("width") or 4.0) * MIL_TO_MM))
                p_a = (btb["startX"] * MIL_TO_MM, btb["startY"] * MIL_TO_MM)
                p_b = (btb["endX"] * MIL_TO_MM, btb["endY"] * MIL_TO_MM)
                other_diff = [(tr[3].get("layerId"), tr[3].get("netName", ""), track_geoms[(tr[0], tr[1])])
                              for tr in cur_tracks if tr[3].get("netName", "") != bnet and (tr[0], tr[1]) not in removed_keys
                              and min(tr[3]["startX"] * MIL_TO_MM, tr[3]["endX"] * MIL_TO_MM) < nx + 4.5
                              and max(tr[3]["startX"] * MIL_TO_MM, tr[3]["endX"] * MIL_TO_MM) > nx - 4.5
                              and min(tr[3]["startY"] * MIL_TO_MM, tr[3]["endY"] * MIL_TO_MM) < ny + 4.5
                              and max(tr[3]["startY"] * MIL_TO_MM, tr[3]["endY"] * MIL_TO_MM) > ny - 4.5]
                rpath = route_pts_bfs(p_a, p_b, blay, bw, bnet, loc_pads, [ov for ov in loc_vias if ov[2] != rid] + [virt_via], other_diff, "")
                if rpath is None:
                    shove_ok = False
                    break
                for u_pt, v_pt in zip(rpath[:-1], rpath[1:]):
                    new_segs.append((bnet, blay, u_pt, v_pt, bw))
                    if bnet != vnet:
                        temp_tr_diff.append((blay, bnet, LineString([u_pt, v_pt]).buffer(bw * 0.5, cap_style=1, join_style=1)))
            if not shove_ok:
                continue
            via_lpaths = {}
            for clay, cw_orig in layers_needed.items():
                cws = [cw_orig] if cw_orig <= 0.105 or cw_orig > 0.25 else [cw_orig, 0.104, 0.1025]
                rp = None; ucw = cw_orig
                for ctry in cws:
                    rp = route_pts_bfs((vx, vy), (nx, ny), clay, ctry, vnet, loc_pads, loc_vias, temp_tr_diff, rid)
                    if rp is not None:
                        ucw = ctry; break
                if rp is None:
                    via_lpaths = None; break
                via_lpaths[clay] = (ucw, rp)
            if via_lpaths is None:
                continue
            for tr in removed_trs:
                remove_track_entry(tr)
            for bnet, blay, u_pt, v_pt, bw in new_segs:
                add_track_seg(bnet, blay, u_pt, v_pt, bw)
            apply_move(prio, orig_worst, v_entry, loc_tr_conn, ("shove", nx, ny, w_sm, math.hypot(nx - vx, ny - vy), via_lpaths), 0.20, 0.50)
            return True
        return False

    rem4 = []
    for item in rem3:
        if not shove_reroute_move(item):
            rem4.append(item)
    print(f"After Pass 4 (shove/reroute): moved={len(moved)}, remaining={len(rem4)}", flush=True)

    # Re-check any remaining diff-net track vs resized 0.20/0.50 via pad conflicts (< 0.103 mm)
    post_cands = collect_candidates()
    print(f"Post-check remaining candidates: {len(post_cands)}", flush=True)
    if post_cands:
        rem_post = run_pass(post_cands, allow_shrink=True, wide_bfs=True)
        for item in rem_post:
            shove_reroute_move(item)
        post_cands = collect_candidates()
        print(f"Post-check after extra pass: {len(post_cands)}", flush=True)

    unmoved = []
    for prio, orig_worst, v_entry, hits, cu_tight in post_cands:
        _, _, _, vb = v_entry
        unmoved.append({
            "prio": prio, "net": vb.get("netName", ""),
            "pos": [round(vb["centerX"] * MIL_TO_MM, 3), round(vb["centerY"] * MIL_TO_MM, 3)],
            "orig_sm": round(orig_worst, 3), "cu_tight": cu_tight,
            "hits": [[round(h[0], 3), h[1], f"{h[2]['des']}.{h[2]['num']}"] for h in hits[:3]],
        })

    # Fix A1_NTC L16 0.080mm bridge exposed when via f81ae4f622e3df5e shifted out of pad/GTS
    add_track_seg("A1_NTC", 16, (47.121, 25.730), (47.201, 25.810), 0.118)

    # Write PCB2.epcb2
    out_lines = [ln for ln in lines if ln.strip() != ""]
    active_extra = [ln for ln in extra_lines if ln.strip() != ""]
    if active_extra:
        if out_lines and not out_lines[-1].endswith("|"):
            out_lines[-1] = out_lines[-1] + "|"
        out_lines.extend(active_extra)
    if out_lines and out_lines[-1].endswith("|") and not out_lines[-1].endswith("|||"):
        out_lines[-1] = out_lines[-1][:-1]
    PCB_PATH.write_bytes("\n".join(out_lines).encode("utf-8"))

    # Sync embedded footprint silkscreen fix to P1..P5.esch2
    sch_synced = {}
    for sch_file in sorted(SCH_DIR.glob("*.esch2")):
        orig_txt = sch_file.read_text(encoding="utf-8")
        sch_lines = orig_txt.splitlines()
        sch_synced[sch_file.name] = patch_embedded_footprints(sch_lines)
        sch_file.write_bytes(("\n".join(sch_lines) + ("\n" if orig_txt.endswith("\n") else "")).encode("utf-8"))

    summary = {
        "fp_stats": fp_stats,
        "mod_a_removed_lines": mod_a_removed_lines,
        "mod_a_shifted_vias": mod_a_shifted_vias,
        "mod_a_removed_vias": mod_a_removed_vias,
        "mod_b_removed_vias": mod_b_removed_vias,
        "mod_b_added_vias": mod_b_added_vias,
        "ar_resized": dict(ar_resized),
        "candidates_initial": len(candidates),
        "moved_count": len(moved),
        "unmoved_count": len(unmoved),
        "unmoved": unmoved,
        "sch_synced": sch_synced,
    }
    SUMMARY_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
