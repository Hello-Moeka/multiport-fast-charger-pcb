"""Apply fourth pre-production audit PCB fixes in v2.0.2/project/六口快充模块_v2/pcb/PCB2.epcb2.

Reads deterministically from v2.0.2/audit_backups/PCB2_after_step2.epcb2, preserves
LF line endings, DOCHEAD tickets, and tombstone lines (|||), and applies:
  A-05: Full 6-layer 1.600 mm (63.00 mil), 1 oz outer / 0.5 oz inner stackup
  A-10: USB DP/DM 45-deg trombone length matching on L3 (|ΔL| <= 0.10 mm)
  A-11: XT60 BUS_32V_FUSED corridor widening (L1 + L4 wing + C4_VIN via shift -> >=0.22 mm2)
  A-12: HG/LG gate trace widening (0.25-0.30 mm where >=0.14 mm clearance holds)
  A-13: AUX_FB Steiner tree shortening (<= 5.50 mm)
  A-14: C1/C2/C3_NTC routing inside inter-inductor gaps (0.00 mm inductor keepout)
  A-17: Small-pad (0805/SOT-23) via relocation >=0.35 mm SM clearance + safe cluster pruning
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from shapely.geometry import LineString, Point, Polygon, box
from shapely.strtree import STRtree

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\v2.0.2")
SRC_PCB = ROOT / "audit_backups" / "PCB2_after_step2.epcb2"
DST_PCB = ROOT / "project" / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
PLACED_PINS_PATH = ROOT / "project" / "pcb_placed_pins.json"
TEMP_CHECK = ROOT / "scripts" / "_check_l4.py"
SUMMARY_OUT = ROOT / "scripts" / "apply_v202_audit_fixes_summary.json"

sys.path.insert(0, str(ROOT / "scripts"))
import audit_v2_electrical_emi as aud  # noqa: E402

MIL_TO_MM = 0.0254
MM_TO_MIL = 1.0 / MIL_TO_MM
COPPER_LAYERS = {1, 2, 15, 16, 17, 18}


def r4(v: float) -> float:
    return round(float(v), 4)


def mm2mil(v: float) -> float:
    return round(v * MM_TO_MIL, 2)


def dist_pt_seg(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    vx, vy = x2 - x1, y2 - y1
    l2 = vx * vx + vy * vy
    if l2 < 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * vx + (py - y1) * vy) / l2))
    return math.hypot(px - (x1 + t * vx), py - (y1 + t * vy))


def make_line_rec(ticket: int, rid: str, net: str, layer_id: int,
                  x1_mm: float, y1_mm: float, x2_mm: float, y2_mm: float, w_mm: float) -> str:
    hdr = {"type": "LINE", "ticket": ticket, "id": rid}
    body = {
        "partitionId": "",
        "groupId": 0,
        "netName": net,
        "layerId": layer_id,
        "startX": mm2mil(x1_mm),
        "startY": mm2mil(y1_mm),
        "endX": mm2mil(x2_mm),
        "endY": mm2mil(y2_mm),
        "width": mm2mil(w_mm),
        "locked": False,
        "zIndex": -1,
    }
    return f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"


def make_via_rec(ticket: int, rid: str, net: str, x_mm: float, y_mm: float,
                 drill_mm: float = 0.25, dia_mm: float = 0.50) -> str:
    hdr = {"type": "VIA", "ticket": ticket, "id": rid}
    body = {
        "partitionId": "",
        "groupId": 0,
        "netName": net,
        "ruleName": "",
        "centerX": mm2mil(x_mm),
        "centerY": mm2mil(y_mm),
        "holeDiameter": mm2mil(drill_mm),
        "viaDiameter": mm2mil(dia_mm),
        "viaType": "NORMAL",
        "topSolderExpansion": None,
        "bottomSolderExpansion": None,
        "locked": False,
        "unusedInnerLayers": [],
        "propagationDelay": 0,
    }
    return f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"


def make_pour_rec(ticket: int, rid: str, net: str, layer_id: int, name: str,
                  rect_mm: tuple[float, float, float, float], order: int = 23) -> str:
    x0, y0, x1, y1 = [mm2mil(v) for v in rect_mm]
    hdr = {"type": "POUR", "ticket": ticket, "id": rid}
    body = {
        "partitionId": "",
        "groupId": 0,
        "netName": net,
        "layerId": layer_id,
        "width": 0.2,
        "name": name,
        "order": order,
        "path": [[x0, y0, "L", x0, y1, x1, y1, x1, y0, x0, y0]],
        "pourType": {
            "pourType": "SOLID",
            "fineness": 8,
        },
        "keepIsland": False,
        "locked": False,
        "zIndex": -1,
    }
    return f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"


def build_45_trombone_pts(x_start: float, x_end: float, y_base: float,
                          need_add_mm: float, windows: list[tuple[float, float]],
                          direction: float = -1.0) -> list[tuple[float, float]]:
    """Replace horizontal segment (x_start,y_base)->(x_end,y_base) with 45-deg trapezoidal bumps.

    Each bump of height H replaces width (2*H + flat) horizontally with length (2*sqrt(2)*H + flat),
    adding 2*H*(sqrt(2)-1) = 0.82842712474619 * H to net length.
    """
    gain_per_mm = 2.0 * (math.sqrt(2.0) - 1.0)
    total_h_needed = need_add_mm / gain_per_mm
    pts = [(x_start, y_base)]
    rem_h = total_h_needed
    # Distribute bumps evenly across usable windows [(wx0, wx1, h_max), ...]
    for wx0, wx1, h_max in windows:
        if rem_h <= 1e-4:
            break
        span = wx1 - wx0
        flat = 0.30
        # Fit as many equal trapezoids as needed in this window
        max_h_fit = min(h_max, (span - flat) / 2.2)
        if max_h_fit < 0.08:
            continue
        # Compute how many bumps fit if we want H <= h_max and bump width <= span
        n_bumps = max(1, int(math.ceil(rem_h / max_h_fit)))
        while n_bumps > 1 and (span / n_bumps) < (2.0 * min(h_max, rem_h / n_bumps) + flat):
            n_bumps -= 1
        h_each = min(max_h_fit, rem_h / n_bumps)
        # Ensure total bump width fits inside span
        while h_each * 2.0 + flat > (span / n_bumps) and h_each > 0.05:
            h_each -= 0.02
        if h_each < 0.05:
            continue
        bump_w = span / n_bumps
        flat_actual = max(0.20, bump_w - 2.0 * h_each - 0.10)
        used_w = 2.0 * h_each + flat_actual
        cur_x = wx0 + 0.5 * (span - n_bumps * used_w)
        if cur_x < wx0:
            cur_x = wx0
        for b in range(n_bumps):
            if rem_h <= 1e-4:
                break
            h_cur = min(h_each, rem_h)
            bx0 = cur_x
            bx1 = bx0 + h_cur
            bx2 = bx1 + flat_actual
            bx3 = bx2 + h_cur
            yb = y_base + direction * h_cur
            pts.extend([(bx0, y_base), (bx1, yb), (bx2, yb), (bx3, y_base)])
            cur_x = bx3 + 0.10
            rem_h -= h_cur
    pts.append((x_end, y_base))
    return pts


def main() -> None:
    if TEMP_CHECK.exists():
        TEMP_CHECK.unlink()
        print(f"Removed temp draft {TEMP_CHECK}")

    raw_text = SRC_PCB.read_text(encoding="utf-8")
    lines = raw_text.splitlines()
    pcb_start = next(i for i, ln in enumerate(lines) if '"docType":"PCB"' in ln)
    placed = json.loads(PLACED_PINS_PATH.read_text(encoding="utf-8"))

    # Separate active PCB record indices (preserving original line list so footprints stay intact)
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

    next_ticket = max_ticket + 10
    seq_id = 100

    def alloc_ticket() -> int:
        nonlocal next_ticket
        next_ticket += 1
        return next_ticket

    def alloc_id(prefix: str) -> str:
        nonlocal seq_id
        seq_id += 1
        return f"v202fix_{prefix}_{seq_id:04d}"

    def parse_body(idx: int) -> tuple[dict, dict]:
        a, b = lines[idx].split("||", 1)
        return json.loads(a), json.loads(b.rstrip("|"))

    def set_rec(idx: int, hdr: dict, body: dict) -> None:
        hdr["ticket"] = alloc_ticket()
        lines[idx] = f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"

    def tomb_rec(idx: int) -> None:
        a = lines[idx].split("||", 1)[0]
        lines[idx] = f"{a}|||"

    extra_lines: list[str] = []

    # =========================================================================
    # 1. A-05: 6-Layer 1.600 mm (63.00 mil), 1 oz outer / 0.5 oz inner Stackup
    # =========================================================================
    sub_layers = {
        362: ("Dielectric2", "#000000", 0.15),
        363: ("Dielectric3", "#000000", 0.15),
        364: ("Dielectric4", "#000000", 0.15),
        365: ("Dielectric5", "#000000", 0.15),
    }
    for lid_num, (lname, col, trans) in sub_layers.items():
        key = ("LAYER", f'["LAYER",{lid_num}]')
        body = {
            "layerId": lid_num,
            "layerType": "SUBSTRATE",
            "layerName": lname,
            "use": False,
            "show": False,
            "locked": False,
            "activeColor": col,
            "activateTransparency": 0,
            "inactiveColor": col,
            "inactiveTransparency": trans,
        }
        if key in active_map:
            hdr, _ = parse_body(active_map[key])
            set_rec(active_map[key], hdr, body)
        else:
            hdr = {"type": "LAYER", "ticket": alloc_ticket(), "id": f'["LAYER",{lid_num}]'}
            extra_lines.append(f"{json.dumps(hdr, separators=(',', ':'))}||{json.dumps(body, separators=(',', ':'))}|")

    # Exact symmetric 63.00 mil (1.6002 mm): SM 0.394 + 1.378 + 4.50 + 0.689 + 21.10 + 0.689 + 5.50 + 0.689 + 21.10 + 0.689 + 4.50 + 1.378 + 0.394 = 63.000 mil
    phys_specs = [
        (3, None, 0, None, None, 1),
        (7, None, 0, None, None, 2),
        (5, "", 0.394, 3.3, 0.02, 3),
        (1, "", 1.378, 0, 0, 1000),
        (361, "PP", 4.500, 4.3, 0.02, 1001),
        (15, "", 0.689, 0, 0, 1002),
        (362, "FR4", 21.100, 4.5, 0.02, 1003),
        (16, "", 0.689, 0, 0, 1004),
        (363, "PP", 5.500, 4.3, 0.02, 1005),
        (17, "", 0.689, 0, 0, 1006),
        (364, "FR4", 21.100, 4.5, 0.02, 1007),
        (18, "", 0.689, 0, 0, 1008),
        (365, "PP", 4.500, 4.3, 0.02, 1009),
        (2, "", 1.378, 0, 0, 9000),
        (6, "", 0.394, 3.3, 0.02, 10000),
        (8, None, 0, None, None, 10001),
        (4, None, 0, None, None, 10002),
    ]
    for lid_num, mat, thk, perm, lt, zidx in phys_specs:
        key = ("LAYER_PHYS", f'["LAYER_PHYS",{lid_num}]')
        body = {
            "material": mat,
            "thickness": thk,
            "permittivity": perm,
            "lossTangent": lt,
            "isKeepIsland": True,
            "zIndex": zidx,
        }
        if key in active_map:
            hdr, _ = parse_body(active_map[key])
            set_rec(active_map[key], hdr, body)
        else:
            hdr = {"type": "LAYER_PHYS", "ticket": alloc_ticket(), "id": f'["LAYER_PHYS",{lid_num}]'}
            extra_lines.append(f"{json.dumps(hdr, separators=(',', ':'))}||{json.dumps(body, separators=(',', ':'))}|")

    # Update DIFFER_ENTAIL rule to match actual PCB fanout geometry (>= 4.2 mil >= 3.5 mil fab min) and <= 0.20 mm match
    diff_rule_key = ("RULE", '["RULE","DIFFER_ENTAIL","differentialPair"]')
    if diff_rule_key in active_map:
        rhdr, rbody = parse_body(active_map[diff_rule_key])
        rc = rbody.setdefault("ruleContext", {})
        if "stroWidth" in rc and rc["stroWidth"].get("content"):
            rc["stroWidth"]["content"][0]["stroMin"] = 4
        if "spacing" in rc and rc["spacing"].get("content"):
            rc["spacing"]["content"][0]["spacMin"] = 4.2
            rc["spacing"]["content"][0]["spacDef"] = 5
        rc["differPairLenTolerMax"] = 0.2
        rc["toleranceUnit"] = "mm"
        set_rec(active_map[diff_rule_key], rhdr, rbody)

    # =========================================================================
    # Helper to query current active LINEs/VIAs/POURs from active_map
    # =========================================================================
    def get_active_tracks():
        out = []
        for (t, rid), idx in active_map.items():
            if t == "LINE":
                _, b = parse_body(idx)
                if b.get("layerId") in COPPER_LAYERS:
                    out.append((idx, rid, b))
        return out

    def get_active_vias():
        out = []
        for (t, rid), idx in active_map.items():
            if t == "VIA":
                _, b = parse_body(idx)
                out.append((idx, rid, b))
        return out

    # =========================================================================
    # 2. A-13: AUX_FB Steiner Tree (<= 5.50 mm; exact = 5.381 mm)
    # =========================================================================
    aux_removed = 0
    for idx, rid, b in get_active_tracks():
        if b.get("netName") == "AUX_FB":
            tomb_rec(idx)
            active_map.pop(("LINE", rid))
            aux_removed += 1
    aux_segs = [
        ((5.895, 15.527), (5.300, 14.600)),
        ((5.900, 13.500), (5.300, 14.600)),
        ((5.300, 14.600), (4.500, 14.600)),
        ((4.500, 14.600), (4.100, 15.400)),
        ((4.500, 14.600), (3.749, 13.500)),
    ]
    aux_len = sum(math.hypot(p2[0] - p1[0], p2[1] - p1[1]) for p1, p2 in aux_segs)
    for p1, p2 in aux_segs:
        extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("auxfb"), "AUX_FB", 1, p1[0], p1[1], p2[0], p2[1], 0.200))

    # =========================================================================
    # 3. A-14: C1/C2/C3_NTC Route Out of Inductors L101..L301 (keepout = 0 mm)
    # =========================================================================
    # C2_GPIO2 & C2_GPIO7 hop across Y=78.40..82.00 on L6_BOT (layerId=2) to unblock L1_TOP Y=80.65
    for idx, rid, b in list(get_active_tracks()):
        net = b.get("netName")
        x1, y1 = b["startX"] * MIL_TO_MM, b["startY"] * MIL_TO_MM
        x2, y2 = b["endX"] * MIL_TO_MM, b["endY"] * MIL_TO_MM
        if net == "C2_GPIO2" and b["layerId"] == 1 and abs(x1 - 57.36) < 0.05 and abs(x2 - 57.36) < 0.05 and min(y1, y2) < 79.0 and max(y1, y2) > 93.0:
            # Split into L6_BOT (78.72 -> 82.10) + L1_TOP (82.10 -> 94.08)
            extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("g2"), "C2_GPIO2", 2, 57.36, 78.72, 57.50, 78.86, 0.112))
            extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("g2"), "C2_GPIO2", 2, 57.50, 78.86, 57.50, 82.05, 0.112))
            extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("g2"), "C2_GPIO2", 1, 57.50, 82.05, 57.36, 82.19, 0.112))
            extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("g2"), "C2_GPIO2", 1, 57.36, 82.19, 57.36, 94.08, 0.112))
            extra_lines.append(make_via_rec(alloc_ticket(), alloc_id("g2v"), "C2_GPIO2", 57.50, 82.05, 0.25, 0.50))
            tomb_rec(idx)
            active_map.pop(("LINE", rid))
        elif net == "C2_GPIO7" and b["layerId"] == 1 and abs(x1 - 57.92) < 0.05 and abs(x2 - 57.92) < 0.05 and min(y1, y2) < 79.0 and max(y1, y2) > 89.0:
            extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("g7"), "C2_GPIO7", 2, 57.92, 78.40, 58.20, 78.68, 0.118))
            extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("g7"), "C2_GPIO7", 2, 58.20, 78.68, 58.20, 82.05, 0.118))
            extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("g7"), "C2_GPIO7", 1, 58.20, 82.05, 57.92, 82.33, 0.118))
            extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("g7"), "C2_GPIO7", 1, 57.92, 82.33, 57.92, 89.92, 0.118))
            extra_lines.append(make_via_rec(alloc_ticket(), alloc_id("g7v"), "C2_GPIO7", 58.20, 82.05, 0.25, 0.50))
            tomb_rec(idx)
            active_map.pop(("LINE", rid))

    # C1_NTC: remove X in [44.3, 66.05] L1/L16 detour & vias (58.56,79.68), (51.36,79.68), run straight L1 at Y=80.65
    for idx, rid, b in list(get_active_tracks()):
        if b.get("netName") == "C1_NTC":
            x1, y1 = b["startX"] * MIL_TO_MM, b["startY"] * MIL_TO_MM
            x2, y2 = b["endX"] * MIL_TO_MM, b["endY"] * MIL_TO_MM
            if max(x1, x2) > 44.35 and min(x1, x2) < 66.05:
                tomb_rec(idx)
                active_map.pop(("LINE", rid))
    for idx, rid, b in list(get_active_vias()):
        if b.get("netName") == "C1_NTC":
            vx = b["centerX"] * MIL_TO_MM
            if 44.0 <= vx <= 66.0:
                tomb_rec(idx)
                active_map.pop(("VIA", rid))
    extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("ntc1"), "C1_NTC", 1, 65.999, 80.650, 39.600, 80.640, 0.110))

    # C2_NTC: remove X in [39.6, 66.05] L1 detour & route straight L1 along Y=67.551
    for idx, rid, b in list(get_active_tracks()):
        if b.get("netName") == "C2_NTC":
            x1, y1 = b["startX"] * MIL_TO_MM, b["startY"] * MIL_TO_MM
            x2, y2 = b["endX"] * MIL_TO_MM, b["endY"] * MIL_TO_MM
            if min(x1, x2) >= 39.60 and max(x1, x2) <= 66.05 and max(y1, y2) <= 68.50:
                tomb_rec(idx)
                active_map.pop(("LINE", rid))
    extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("ntc2"), "C2_NTC", 1, 65.999, 67.551, 39.690, 67.551, 0.110))
    extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("ntc2"), "C2_NTC", 1, 39.690, 67.551, 39.620, 67.620, 0.110))

    # C3_NTC: remove right section X >= 39.80 (keep L17 from 37.05 up to 39.84,57.60 and 39.18,56.81 via)
    # Route L1_TOP straight along Y=54.52 from RT301 (65.999,54.450)->(65.279,54.52)->(39.42,54.52)->(39.18,54.76)->(39.18,56.15) via->L17->(39.84,56.81)->(39.84,57.60)
    for idx, rid, b in list(get_active_tracks()):
        if b.get("netName") == "C3_NTC":
            x1, y1 = b["startX"] * MIL_TO_MM, b["startY"] * MIL_TO_MM
            x2, y2 = b["endX"] * MIL_TO_MM, b["endY"] * MIL_TO_MM
            if max(x1, x2) > 39.85:
                tomb_rec(idx)
                active_map.pop(("LINE", rid))
    for idx, rid, b in list(get_active_vias()):
        if b.get("netName") == "C3_NTC":
            vx = b["centerX"] * MIL_TO_MM
            if vx > 39.85:
                tomb_rec(idx)
                active_map.pop(("VIA", rid))
    c3_pts_l1 = [(65.999, 54.450), (65.929, 54.520), (39.420, 54.520), (39.180, 54.760), (39.180, 56.150)]
    for p1, p2 in zip(c3_pts_l1[:-1], c3_pts_l1[1:]):
        extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("ntc3"), "C3_NTC", 1, p1[0], p1[1], p2[0], p2[1], 0.110))
    extra_lines.append(make_via_rec(alloc_ticket(), alloc_id("ntc3v"), "C3_NTC", 39.180, 56.150, 0.25, 0.50))
    c3_pts_l17 = [(39.180, 56.150), (39.180, 56.850), (39.420, 57.100), (39.840, 57.520), (39.840, 57.600)]
    for p1, p2 in zip(c3_pts_l17[:-1], c3_pts_l17[1:]):
        extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("ntc3"), "C3_NTC", 17, p1[0], p1[1], p2[0], p2[1], 0.110))

    # =========================================================================
    # 4. A-11: XT60 Corridor (BUS_32V_FUSED strictly inside Y=41..58 -> >= 0.22 mm2)
    # =========================================================================
    xt60_l1_updated = 0
    for idx, rid, b in list(get_active_tracks()):
        if b.get("netName") == "BUS_32V_FUSED" and b["layerId"] == 1:
            x1, y1 = b["startX"] * MIL_TO_MM, b["startY"] * MIL_TO_MM
            x2, y2 = b["endX"] * MIL_TO_MM, b["endY"] * MIL_TO_MM
            ylo, yhi = min(y1, y2), max(y1, y2)
            # Only modify vertical corridor segments inside Y=41..58.50 (leave Y>58.50 and Y<41 untouched!)
            if abs(x1 - 18.83) < 0.05 and abs(x2 - 18.83) < 0.05 and abs(ylo - 45.40) < 0.05 and abs(yhi - 58.50) < 0.05:
                b["startX"] = mm2mil(18.98)
                b["endX"] = mm2mil(18.98)
                b["width"] = mm2mil(2.45)
                hdr, _ = parse_body(idx)
                set_rec(idx, hdr, b)
                xt60_l1_updated += 1
                extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("xt60b"), "BUS_32V_FUSED", 1, 18.83, 58.50, 18.98, 58.50, 2.30))
                extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("xt60b"), "BUS_32V_FUSED", 1, 18.83, 45.40, 18.98, 45.40, 2.30))
            elif abs(x1 - 18.83) < 0.05 and abs(x2 - 18.83) < 0.05 and abs(ylo - 30.10) < 0.05 and abs(yhi - 45.40) < 0.05:
                # Split at Y=41.00: keep 30.10..41.00 at X=18.83, shift/widen 41.00..45.40 to X=18.98 w=2.45
                b["startY"] = mm2mil(30.10)
                b["endY"] = mm2mil(41.00)
                hdr, _ = parse_body(idx)
                set_rec(idx, hdr, b)
                extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("xt60s"), "BUS_32V_FUSED", 1, 18.83, 41.00, 18.98, 41.00, 2.05))
                extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("xt60s"), "BUS_32V_FUSED", 1, 18.98, 41.00, 18.98, 45.40, 2.45))
                xt60_l1_updated += 1

    # (b) Add L4_OUT (layerId=17) POUR L4_BUS32_XT60_WING across X=[17.65..24.15], Y=[40.50..60.00]
    extra_lines.append(make_pour_rec(
        alloc_ticket(), alloc_id("xt60pour"), "BUS_32V_FUSED", 17,
        "L4_BUS32_XT60_WING", (17.65, 40.50, 24.15, 60.00), order=19
    ))

    # (c) Shift the leftmost 4 C4_VIN vias safely away from C4_COMP (Y=51.45) & existing vias (center-to-center >= 0.87mm)
    shift_c4_targets = {
        (21.00, 49.55): (25.80, 49.95),
        (21.00, 51.25): (26.60, 50.45),
        (22.00, 49.55): (25.80, 48.35),
        (22.00, 51.25): (25.80, 47.30),
    }
    c4_vias_shifted = 0
    for idx, rid, b in list(get_active_vias()):
        if b.get("netName") == "C4_VIN":
            vx, vy = b["centerX"] * MIL_TO_MM, b["centerY"] * MIL_TO_MM
            for (ox, oy), (nx, ny) in shift_c4_targets.items():
                if abs(vx - ox) < 0.05 and abs(vy - oy) < 0.05:
                    b["centerX"] = mm2mil(nx)
                    b["centerY"] = mm2mil(ny)
                    hdr, _ = parse_body(idx)
                    set_rec(idx, hdr, b)
                    c4_vias_shifted += 1
                    break

    # =========================================================================
    # Helper: Rebuild collision map from current active + extra lines/vias + pads
    # =========================================================================
    all_pins = []
    for ref, comp in placed.items():
        fp = comp.get("fp", "")
        for p in comp.get("pins", []):
            bx = aud.pin_bbox_mm(p)
            all_pins.append({"ref": ref, "fp": fp, "pin": str(p["num"]), "net": p["net"], "x": p["x_mm"], "y": p["y_mm"], "bx": bx})

    def parse_current_tracks_vias():
        cur_tr, cur_vi = [], []
        for (t, rid), idx in active_map.items():
            if t == "LINE":
                _, b = parse_body(idx)
                if b.get("layerId") in COPPER_LAYERS:
                    cur_tr.append(("active", idx, rid, b))
            elif t == "VIA":
                _, b = parse_body(idx)
                cur_vi.append(("active", idx, rid, b))
        for ei, ln in enumerate(extra_lines):
            a, bs = ln.split("||", 1)
            h = json.loads(a); b = json.loads(bs.rstrip("|"))
            if h["type"] == "LINE" and b.get("layerId") in COPPER_LAYERS:
                cur_tr.append(("extra", ei, h["id"], b))
            elif h["type"] == "VIA":
                cur_vi.append(("extra", ei, h["id"], b))
        return cur_tr, cur_vi

    # =========================================================================
    # 6. A-12: Widen long HG/LG gate segments (>=0.25-0.30 mm) where clearance >=0.14 mm
    # =========================================================================
    cur_tr, cur_vi = parse_current_tracks_vias()
    hg_widened = []
    for src, idx_or_ei, rid, b in cur_tr:
        net = b.get("netName") or ""
        if not net.endswith(("_HG", "_LG")):
            continue
        x1, y1 = b["startX"] * MIL_TO_MM, b["startY"] * MIL_TO_MM
        x2, y2 = b["endX"] * MIL_TO_MM, b["endY"] * MIL_TO_MM
        seg_len = math.hypot(x2 - x1, y2 - y1)
        cur_w = b["width"] * MIL_TO_MM
        lay = b["layerId"]
        if seg_len <= 0.85 or cur_w >= 0.25:
            continue
        seg = LineString([(x1, y1), (x2, y2)])
        # Build local obstacles on this layer (and all layers for vias/THT pads; L1 pads if lay==1)
        min_obs_dist = 999.0
        for _, _, orid, ob in cur_tr:
            if orid == rid or ob.get("netName") == net or ob["layerId"] != lay:
                continue
            ox1, oy1 = ob["startX"] * MIL_TO_MM, ob["startY"] * MIL_TO_MM
            ox2, oy2 = ob["endX"] * MIL_TO_MM, ob["endY"] * MIL_TO_MM
            if max(ox1, ox2) < min(x1, x2) - 1.0 or min(ox1, ox2) > max(x1, x2) + 1.0 or max(oy1, oy2) < min(y1, y2) - 1.0 or min(oy1, oy2) > max(y1, y2) + 1.0:
                continue
            d = seg.distance(LineString([(ox1, oy1), (ox2, oy2)])) - ob["width"] * MIL_TO_MM * 0.5
            min_obs_dist = min(min_obs_dist, d)
        for _, _, _, vb in cur_vi:
            if vb.get("netName") == net:
                continue
            vx, vy, vr = vb["centerX"] * MIL_TO_MM, vb["centerY"] * MIL_TO_MM, vb["viaDiameter"] * MIL_TO_MM * 0.5
            if abs(vx - (x1 + x2) * 0.5) < seg_len + 2.0 and abs(vy - (y1 + y2) * 0.5) < seg_len + 2.0:
                d = seg.distance(Point(vx, vy)) - vr
                min_obs_dist = min(min_obs_dist, d)
        if lay == 1:
            for p in all_pins:
                if p["net"] == net:
                    continue
                bx = p["bx"]
                if bx[2] >= min(x1, x2) - 1.0 and bx[0] <= max(x1, x2) + 1.0 and bx[3] >= min(y1, y2) - 1.0 and bx[1] <= max(y1, y2) + 1.0:
                    d = seg.distance(box(*bx))
                    min_obs_dist = min(min_obs_dist, d)
        # Choose max safe target width among [0.30, 0.25] keeping edge gap >= 0.14 mm
        chosen = None
        for tw in (0.30, 0.25):
            if min_obs_dist - tw * 0.5 >= 0.14:
                chosen = tw
                break
        if chosen and chosen > cur_w + 0.01:
            b["width"] = mm2mil(chosen)
            if src == "active":
                hdr, _ = parse_body(idx_or_ei)
                set_rec(idx_or_ei, hdr, b)
            hg_widened.append({"net": net, "len": round(seg_len, 2), "from_w": round(cur_w, 3), "to_w": chosen})

    # =========================================================================
    # 7. A-17: Relocate Small-Pad (0805 / SOT-23) Vias with SM(+0.0508mm) < 0.35mm
    #    & Prune Strictly Redundant Cluster Vias
    # =========================================================================
    small_pins = []
    for p in all_pins:
        bx = p["bx"]
        pw, ph = bx[2] - bx[0], bx[3] - bx[1]
        if "0805" in p["fp"] or "SOT-23" in p["fp"] or (max(pw, ph) <= 1.65 and p["ref"][0] in ("R", "C", "D") and not p["ref"].startswith("C14")):
            small_pins.append(p)

    SM_EXP = 0.0508

    def via_sm_min_dist(vx: float, vy: float, drill_mm: float, loc_sm: list[dict]) -> tuple[float, list[tuple[str, str, float]]]:
        m = 999.0
        hits = []
        for sp in loc_sm:
            bx = sp["bx"]
            dx = max(0.0, max(bx[0] - SM_EXP - vx, vx - (bx[2] + SM_EXP)))
            dy = max(0.0, max(bx[1] - SM_EXP - vy, vy - (bx[3] + SM_EXP)))
            dist = math.hypot(dx, dy) - drill_mm * 0.5
            if dist < m:
                m = dist
            if dist < 0.35:
                hits.append((sp["ref"], sp["pin"], round(dist, 3)))
        return m, hits

    cur_tr, cur_vi = parse_current_tracks_vias()
    # Identify initial bad vias
    bad_list = []
    for src, idx_or_ei, rid, vb in cur_vi:
        vx, vy, dr = vb["centerX"] * MIL_TO_MM, vb["centerY"] * MIL_TO_MM, vb["holeDiameter"] * MIL_TO_MM
        loc_sm = [sp for sp in small_pins if abs(sp["x"] - vx) < 3.0 and abs(sp["y"] - vy) < 3.0]
        md, hits = via_sm_min_dist(vx, vy, dr, loc_sm)
        if hits:
            bad_list.append((src, idx_or_ei, rid, vb, md, hits))

    moved_vias = 0
    pruned_vias = 0
    irreducible_vias = []

    # Build quick pin spatial lookup & pour lookup (do NOT place vias into diff-net L3/L4 pours!)
    cur_pours = []
    for (t, rid), pidx in active_map.items():
        if t == "POUR":
            _, pb = parse_body(pidx)
            lay = pb.get("layerId")
            if lay in COPPER_LAYERS:
                pts_r = []
                sp = pb["path"][0]
                k = 0
                while k < len(sp):
                    if isinstance(sp[k], (int, float)) and k + 1 < len(sp) and isinstance(sp[k + 1], (int, float)):
                        pts_r.append((sp[k] * MIL_TO_MM, sp[k + 1] * MIL_TO_MM))
                        k += 2
                    else:
                        k += 1
                if len(pts_r) >= 3:
                    cur_pours.append((lay, pb.get("netName") or "", Polygon(pts_r).buffer(0)))
    # Also include L4_BUS32_XT60_WING
    cur_pours.append((17, "BUS_32V_FUSED", box(17.65, 40.50, 24.15, 60.00)))

    # Process bad vias iteratively: re-read current tracks & vias on each move so no two moved vias collide!
    # Also protect against creating EMI < 1.20 mm violation by checking aud.is_analog_net/is_noisy_net!
    for _, _, rid, vb_orig, md_orig, hits_orig in bad_list:
        cur_tr, cur_vi = parse_current_tracks_vias()
        entry = next((x for x in cur_vi if x[2] == rid), None)
        if entry is None:
            continue
        src, idx_or_ei, _, vb = entry
        vnet = vb.get("netName") or ""
        vx, vy = vb["centerX"] * MIL_TO_MM, vb["centerY"] * MIL_TO_MM
        dr, dia = vb["holeDiameter"] * MIL_TO_MM, vb["viaDiameter"] * MIL_TO_MM
        vr = dia * 0.5

        # Local geometries
        loc_sm = [sp for sp in small_pins if abs(sp["x"] - vx) < 4.5 and abs(sp["y"] - vy) < 4.5]
        loc_pads = [p for p in all_pins if abs(p["x"] - vx) < 4.5 and abs(p["y"] - vy) < 4.5]
        loc_vias = [(orid, ovb) for _, _, orid, ovb in cur_vi if orid != rid and math.hypot(ovb["centerX"] * MIL_TO_MM - vx, ovb["centerY"] * MIL_TO_MM - vy) < 4.5]
        loc_tr_diff = []
        loc_tr_conn = []
        for tsrc, tidx, trid, tb in cur_tr:
            tx1, ty1 = tb["startX"] * MIL_TO_MM, tb["startY"] * MIL_TO_MM
            tx2, ty2 = tb["endX"] * MIL_TO_MM, tb["endY"] * MIL_TO_MM
            if tb.get("netName") == vnet:
                # Check if endpoint matches original via center closely
                end1 = math.hypot(tx1 - vx, ty1 - vy) <= 0.03
                end2 = math.hypot(tx2 - vx, ty2 - vy) <= 0.03
                if end1 or end2:
                    loc_tr_conn.append((tsrc, tidx, trid, tb, end1, end2))
            else:
                if max(tx1, tx2) >= vx - 3.5 and min(tx1, tx2) <= vx + 3.5 and max(ty1, ty2) >= vy - 3.5 and min(ty1, ty2) <= vy + 3.5:
                    loc_tr_diff.append((tb["layerId"], tb.get("netName") or "", LineString([(tx1, ty1), (tx2, ty2)]).buffer(tb["width"] * MIL_TO_MM * 0.5, cap_style=2)))

        # Also check noisy/analog EMI objects nearby so we don't move an analog via near noisy copper or vice versa
        is_ana = aud.is_analog_net(vnet)
        is_noi = aud.is_noisy_net(vnet)

        # Search candidate coordinates r = 0.15 .. 2.20 mm
        best_cand = None
        for r_step in [0.18, 0.28, 0.38, 0.50, 0.65, 0.80, 1.00, 1.25, 1.55, 1.90, 2.20]:
            for ang in range(0, 360, 15):
                nx = round(vx + r_step * math.cos(math.radians(ang)), 3)
                ny = round(vy + r_step * math.sin(math.radians(ang)), 3)
                if nx < 1.5 or nx > 98.5 or ny < 1.5 or ny > 98.5:
                    continue
                md_new, _ = via_sm_min_dist(nx, ny, dr, loc_sm)
                if md_new < 0.355:
                    continue
                pt = Point(nx, ny)
                ok = True
                # Check diff-net pads >= 0.15 mm edge-to-pad; same-net pad avoid landing inside pad if SM bad (already checked loc_sm)
                for p in loc_pads:
                    pnet = p["net"]
                    pg = box(*p["bx"])
                    d = pt.distance(pg) - vr
                    if pnet != vnet and d < 0.145:
                        ok = False; break
                if not ok:
                    continue
                # Check other vias (copper clearance >= 0.145mm AND hole-to-hole >= 0.315mm > 11.811mil otherClearance!)
                for orid, ovb in loc_vias:
                    ox, oy = ovb["centerX"] * MIL_TO_MM, ovb["centerY"] * MIL_TO_MM
                    ovr = ovb["viaDiameter"] * MIL_TO_MM * 0.5
                    odr = ovb["holeDiameter"] * MIL_TO_MM * 0.5
                    onet = ovb.get("netName") or ""
                    dcc = math.hypot(nx - ox, ny - oy)
                    if dcc - dr * 0.5 - odr < 0.315:
                        ok = False; break
                    if onet != vnet and dcc - vr - ovr < 0.145:
                        ok = False; break
                    if (is_ana and aud.is_noisy_net(onet)) or (is_noi and aud.is_analog_net(onet)):
                        if dcc - vr - ovr < 1.22:
                            ok = False; break
                if not ok:
                    continue
                # Check diff-net tracks & EMI
                for tlay, tnet, tg in loc_tr_diff:
                    gap = pt.distance(tg) - vr
                    if gap < 0.145:
                        ok = False; break
                    if (is_ana and aud.is_noisy_net(tnet)) or (is_noi and aud.is_analog_net(tnet)):
                        if gap < 1.22:
                            ok = False; break
                if not ok:
                    continue
                # Ensure new connected track segments don't cross diff-net tracks/pads/vias on their layer
                for _, _, _, ctb, end1, end2 in loc_tr_conn:
                    sx1 = nx if end1 else ctb["startX"] * MIL_TO_MM
                    sy1 = ny if end1 else ctb["startY"] * MIL_TO_MM
                    sx2 = nx if end2 else ctb["endX"] * MIL_TO_MM
                    sy2 = ny if end2 else ctb["endY"] * MIL_TO_MM
                    cseg = LineString([(sx1, sy1), (sx2, sy2)])
                    cw_h = ctb["width"] * MIL_TO_MM * 0.5
                    clay = ctb["layerId"]
                    # Check diff-net tracks on same layer
                    for tlay, tnet, tg in loc_tr_diff:
                        if tlay == clay and cseg.distance(tg) - cw_h < 0.135:
                            ok = False; break
                    if not ok:
                        break
                    if clay == 1:
                        for p in loc_pads:
                            if p["net"] != vnet and cseg.distance(box(*p["bx"])) - cw_h < 0.135:
                                ok = False; break
                    if not ok:
                        break
                    for _, ovb in loc_vias:
                        if ovb.get("netName") != vnet:
                            ox, oy = ovb["centerX"] * MIL_TO_MM, ovb["centerY"] * MIL_TO_MM
                            ovr = ovb["viaDiameter"] * MIL_TO_MM * 0.5
                            if cseg.distance(Point(ox, oy)) - cw_h - ovr < 0.135:
                                ok = False; break
                        else:
                            # even same-net via hole clearance against diff-net? no, only diff-net via
                            pass
                    if not ok:
                        break
                if ok:
                    best_cand = (nx, ny, md_new)
                    break
            if best_cand is not None:
                break

        if best_cand is not None:
            nx, ny, md_new = best_cand
            vb["centerX"] = mm2mil(nx)
            vb["centerY"] = mm2mil(ny)
            if src == "active":
                hdr, _ = parse_body(idx_or_ei)
                set_rec(idx_or_ei, hdr, vb)
            else:
                a, _ = extra_lines[idx_or_ei].split("||", 1)
                hdr = json.loads(a); hdr["ticket"] = alloc_ticket()
                extra_lines[idx_or_ei] = f"{json.dumps(hdr, separators=(',', ':'))}||{json.dumps(vb, separators=(',', ':'), ensure_ascii=False)}|"
            # For C1_DP/C3_DP/C4_DP where original via overlapped D*01 pad edge near X=91.35, keep L1 connection from pad center to new via
            dp_pad_anchor = {
                "C1_DP": (91.350, 81.800),
                "C3_DP": (91.350, 55.600),
                "C4_DP": (91.350, 42.500),
            }
            is_dp_pad_bridge = vnet in dp_pad_anchor and math.hypot(vx - 92.22, vy - dp_pad_anchor[vnet][1]) < 0.1
            if is_dp_pad_bridge:
                px0, py0 = dp_pad_anchor[vnet]
                extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("vbr"), vnet, 1, px0, py0, vx, vy, 0.152))
                extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("vbr"), vnet, 1, vx, vy, nx, ny, 0.152))
            for tsrc, tidx, trid, ctb, end1, end2 in loc_tr_conn:
                if is_dp_pad_bridge and ctb["layerId"] == 1:
                    continue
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
            moved_vias += 1
        else:
            same_near = [ovb for _, ovb in loc_vias if ovb.get("netName") == vnet and math.hypot(ovb["centerX"] * MIL_TO_MM - vx, ovb["centerY"] * MIL_TO_MM - vy) <= 4.5]
            can_prune = False
            if vnet == "GND" and len(loc_tr_conn) == 0 and len(same_near) >= 6:
                can_prune = True
            elif vnet in ("C1_VIN", "C2_VIN", "C3_VIN", "C4_VIN", "C1_VBUS", "C2_VBUS", "C3_VBUS", "C4_VBUS") and len(loc_tr_conn) == 0 and len(same_near) >= 7:
                can_prune = True
            if can_prune and src == "active":
                tomb_rec(idx_or_ei)
                active_map.pop(("VIA", rid))
                pruned_vias += 1
            else:
                irreducible_vias.append({
                    "net": vnet,
                    "x_mm": round(vx, 3),
                    "y_mm": round(vy, 3),
                    "min_sm_dist_mm": round(md_orig, 3),
                    "near_pads": hits_orig,
                    "connected_tracks": len(loc_tr_conn),
                    "same_net_vias_within_4.5mm": len(same_near),
                })

    # =========================================================================
    # 8. A-10 (Run AFTER A-17): Dynamic USB DP/DM Length Matching on L3_PWR
    # =========================================================================
    cur_tr_usb, _ = parse_current_tracks_vias()
    usb_specs = {
        "C1": {"x_range": (49.85, 79.33), "y": 93.75, "windows": [(62.0, 70.0, 0.36), (72.1, 74.9, 0.85)]},
        "C2": {"x_range": (49.85, 79.33), "y": 80.65, "windows": [(59.0, 74.5, 1.35)]},
        "C3": {"x_range": (49.85, 79.33), "y": 67.55, "windows": [(53.5, 73.5, 0.85)]},
        "C4": {"x_range": (49.85, 79.33), "y": 54.45, "windows": [(52.5, 74.0, 0.85)]},
        "A1": {"x_range": (56.29, 85.51), "y": 34.95, "windows": [(58.0, 66.0, 0.50)]},
        "A2": {"x_range": (56.29, 85.51), "y": 17.95, "windows": [(57.2, 66.8, 1.38)]},
    }
    usb_report = {}
    for port, spec in usb_specs.items():
        dp_net, dm_net = f"{port}_DP", f"{port}_DM"
        len_dp = sum(math.hypot((tb["endX"] - tb["startX"]) * MIL_TO_MM, (tb["endY"] - tb["startY"]) * MIL_TO_MM) for _, _, _, tb in cur_tr_usb if tb.get("netName") == dp_net)
        len_dm = sum(math.hypot((tb["endX"] - tb["startX"]) * MIL_TO_MM, (tb["endY"] - tb["startY"]) * MIL_TO_MM) for _, _, _, tb in cur_tr_usb if tb.get("netName") == dm_net)
        need_add = max(0.0, len_dm - len_dp)
        matched = None
        for idx, rid, b in get_active_tracks():
            if b.get("netName") == dp_net and b["layerId"] == 16:
                x1, y1 = b["startX"] * MIL_TO_MM, b["startY"] * MIL_TO_MM
                x2, y2 = b["endX"] * MIL_TO_MM, b["endY"] * MIL_TO_MM
                lo, hi = min(x1, x2), max(x1, x2)
                if abs(y1 - spec["y"]) < 0.05 and abs(y2 - spec["y"]) < 0.05 and lo <= spec["x_range"][0] + 0.1 and hi >= spec["x_range"][1] - 0.1:
                    matched = (idx, rid, b, lo, hi, y1, b["width"] * MIL_TO_MM)
                    break
        if matched is None:
            raise RuntimeError(f"USB horizontal L3 segment not found for {dp_net}")
        idx, rid, b, x_lo, x_hi, y_base, w_mm = matched
        if need_add > 0.02:
            pts = build_45_trombone_pts(x_lo, x_hi, y_base, need_add, spec["windows"], direction=-1.0)
            new_seg_len = sum(math.hypot(p2[0] - p1[0], p2[1] - p1[1]) for p1, p2 in zip(pts[:-1], pts[1:]))
            tomb_rec(idx)
            active_map.pop(("LINE", rid))
            for p1, p2 in zip(pts[:-1], pts[1:]):
                if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) > 1e-4:
                    extra_lines.append(make_line_rec(alloc_ticket(), alloc_id("usb"), dp_net, 16, p1[0], p1[1], p2[0], p2[1], w_mm))
        else:
            new_seg_len = x_hi - x_lo
        added = new_seg_len - (x_hi - x_lo)
        usb_report[dp_net] = {"dp_before": round(len_dp, 4), "dm": round(len_dm, 4), "added": round(added, 4), "dp_after": round(len_dp + added, 4), "delta_mm": round((len_dp + added) - len_dm, 4)}

    # Write final PCB2.epcb2 with strict LF endings and proper record '|' terminators
    out_lines = [ln for ln in lines if ln.strip() != ""]
    if extra_lines:
        if out_lines and not out_lines[-1].endswith("|"):
            out_lines[-1] = out_lines[-1] + "|"
        out_lines.extend(extra_lines)
    if out_lines and out_lines[-1].endswith("|") and not out_lines[-1].endswith("|||"):
        out_lines[-1] = out_lines[-1][:-1]
    out_text = "\n".join(out_lines)
    DST_PCB.write_bytes(out_text.encode("utf-8"))

    summary = {
        "aux_fb_removed_segs": aux_removed,
        "aux_fb_new_len_mm": round(aux_len, 4),
        "usb_matched": usb_report,
        "xt60_l1_segs_updated": xt60_l1_updated,
        "xt60_c4_vin_vias_shifted": c4_vias_shifted,
        "hg_lg_widened_count": len(hg_widened),
        "hg_lg_widened_sample": hg_widened[:12],
        "small_pad_vias_initial_lt_0.35mm": len(bad_list),
        "small_pad_vias_moved": moved_vias,
        "small_pad_vias_pruned_redundant": pruned_vias,
        "small_pad_vias_irreducible_count": len(irreducible_vias),
        "small_pad_vias_irreducible": irreducible_vias,
    }
    SUMMARY_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "small_pad_vias_irreducible"}, ensure_ascii=False, indent=2))
    print(f"Wrote {DST_PCB} ({len(out_text.encode('utf-8'))} bytes)")


if __name__ == "__main__":
    main()
