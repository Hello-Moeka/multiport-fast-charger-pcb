"""Modular, zero-hardcoding power, heavy-bus, hot-loop, and via-array router for PCB2 v2.

Dynamically computes all pours, tracks, and vias from `v2/project/pcb_placed_pins.json`.
Generates `v2/project/v2_power_routing_manifest.json` and `v2/scripts/apply_v2_power.js`.
"""
import json
import math
import pathlib

PLACED_PINS_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\pcb_placed_pins.json")
PLACEMENT_PLAN_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_placement_plan.json")
EPCB2_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\六口快充模块_v2\pcb\PCB2.epcb2")
OUT_JS = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\scripts\apply_v2_power.js")
OUT_MANIFEST = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_power_routing_manifest.json")

MIL_TO_MM = 0.0254
MM_TO_MIL = 1.0 / MIL_TO_MM

# Layer IDs in JLCEDA Pro
L1_TOP = 1
L6_BOT = 2
L2_GND = 15
L3_PWR = 16
L4_OUT = 17
L5_GND = 18

M3_CENTERS = [(4.5, 4.5), (95.5, 4.5), (4.5, 95.5), (95.5, 95.5)]
M3_KEEPOUT_R = 4.05  # strictly >= 4.00 mm clearance to M3 centers


def to_mil(v_mm: float) -> float:
    return round(v_mm * MM_TO_MIL, 2)


def dist_point_to_rect(px: float, py: float, r: tuple) -> float:
    x0, y0, x1, y1 = r
    dx = max(x0 - px, 0.0, px - x1)
    dy = max(y0 - py, 0.0, py - y1)
    return math.hypot(dx, dy)


def dist_seg_to_point(ax: float, ay: float, bx: float, by: float, px: float, py: float) -> float:
    vx, vy = bx - ax, by - ay
    l2 = vx * vx + vy * vy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / l2))
    cx, cy = ax + t * vx, ay + t * vy
    return math.hypot(px - cx, py - cy)


def dist_seg_to_seg(ax: float, ay: float, bx: float, by: float, cx: float, cy: float, dx: float, dy: float) -> float:
    def ccw(p1x, p1y, p2x, p2y, p3x, p3y):
        return (p3y - p1y) * (p2x - p1x) > (p2y - p1y) * (p3x - p1x)

    if (ccw(ax, ay, cx, cy, dx, dy) != ccw(bx, by, cx, cy, dx, dy) and
            ccw(ax, ay, bx, by, cx, cy) != ccw(ax, ay, bx, by, dx, dy)):
        return 0.0
    return min(
        dist_seg_to_point(ax, ay, bx, by, cx, cy),
        dist_seg_to_point(ax, ay, bx, by, dx, dy),
        dist_seg_to_point(cx, cy, dx, dy, ax, ay),
        dist_seg_to_point(cx, cy, dx, dy, bx, by),
    )


def dist_seg_to_rect(ax: float, ay: float, bx: float, by: float, r: tuple, samples: int = 11) -> float:
    x0, y0, x1, y1 = r
    md = 1e9
    for i in range(samples + 1):
        t = i / samples
        d = dist_point_to_rect(ax + t * (bx - ax), ay + t * (by - ay), r)
        if d < md:
            md = d
    for cx, cy in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        d = dist_seg_to_point(ax, ay, bx, by, cx, cy)
        if d < md:
            md = d
    if min(ax, bx) <= x1 and max(ax, bx) >= x0 and min(ay, by) <= y1 and max(ay, by) >= y0:
        for i in range(samples * 2 + 1):
            t = i / (samples * 2)
            sx = ax + t * (bx - ax)
            sy = ay + t * (by - ay)
            if x0 <= sx <= x1 and y0 <= sy <= y1:
                return 0.0
    return md


def build_obstacles(placed: dict):
    pads = []   # (des, num, net, layer, rect_mm)
    holes = []  # (label, net, x_mm, y_mm, radius_mm)
    for des, info in placed.items():
        for p in info["pins"]:
            ps = p["pad"] or ["RECT", 20, 20]
            if ps[0] == "POLYGON":
                ns = [v for v in ps[1] if isinstance(v, (int, float))]
                xs = [ns[i] * MIL_TO_MM for i in range(0, len(ns) - 1, 2)]
                ys = [ns[i + 1] * MIL_TO_MM for i in range(0, len(ns) - 1, 2)]
                rect = (min(xs), min(ys), max(xs), max(ys))
            else:
                w = float(ps[1]) * MIL_TO_MM
                h = float(ps[2] if len(ps) > 2 else ps[1]) * MIL_TO_MM
                rad = math.radians(p.get("rot", 0))
                dx = abs(w / 2.0 * math.cos(rad)) + abs(h / 2.0 * math.sin(rad))
                dy = abs(w / 2.0 * math.sin(rad)) + abs(h / 2.0 * math.cos(rad))
                rect = (p["x_mm"] - dx, p["y_mm"] - dy, p["x_mm"] + dx, p["y_mm"] + dy)
            pads.append((des, str(p["num"]), p["net"], p["layer"], rect))

            hl = p.get("hole")
            if hl:
                hw = float(hl[1]) * MIL_TO_MM if len(hl) > 1 else 0.0
                hh = float(hl[2]) * MIL_TO_MM if len(hl) > 2 else hw
                hr = max(hw, hh) / 2.0
                if hr > 0.05:
                    holes.append((f"{des}.{p['num']}", p["net"], p["x_mm"], p["y_mm"], hr))

    for idx, (mx, my) in enumerate(M3_CENTERS):
        holes.append((f"M3_{idx}", "__NPTH__", mx, my, 1.60))

    for k in range(1, 5):
        j = placed[f"J{k}01"]
        jx, jy = j["x_mm"], j["y_mm"]
        rot = int(round(j.get("rot", 0))) % 360
        if rot in (0, 180):
            holes.append((f"J{k}01_NPTH_L", "__NPTH__", jx - 4.00, jy, 0.36))
            holes.append((f"J{k}01_NPTH_R", "__NPTH__", jx + 4.00, jy, 0.45))

    return pads, holes


def pin_obj(placed: dict, des: str, pin_num: str) -> dict:
    matches = [p for p in placed[des]["pins"] if str(p["num"]) == str(pin_num)]
    assert matches, f"Pin {des}.{pin_num} not found"
    return matches[0]


def pin_xy(placed: dict, des: str, pin_num: str):
    matches = [p for p in placed[des]["pins"] if str(p["num"]) == str(pin_num)]
    assert matches, f"Pin {des}.{pin_num} not found"
    if len(matches) == 1:
        return (matches[0]["x_mm"], matches[0]["y_mm"])
    return [(m["x_mm"], m["y_mm"]) for m in matches]


def pin_rect(placed: dict, des: str, pin_num: str) -> tuple:
    p = pin_obj(placed, des, pin_num)
    ps = p["pad"] or ["RECT", 20, 20]
    w = float(ps[1]) * MIL_TO_MM
    h = float(ps[2] if len(ps) > 2 else ps[1]) * MIL_TO_MM
    rad = math.radians(p.get("rot", 0))
    dx = abs(w / 2.0 * math.cos(rad)) + abs(h / 2.0 * math.sin(rad))
    dy = abs(w / 2.0 * math.sin(rad)) + abs(h / 2.0 * math.cos(rad))
    return (p["x_mm"] - dx, p["y_mm"] - dy, p["x_mm"] + dx, p["y_mm"] + dy)


def rect_pts(x0: float, y0: float, x1: float, y1: float) -> list:
    return [(round(x0, 3), round(y0, 3)), (round(x1, 3), round(y0, 3)),
            (round(x1, 3), round(y1, 3)), (round(x0, 3), round(y1, 3)),
            (round(x0, 3), round(y0, 3))]


def full_gnd_plane_pts(x0: float = 0.5, y0: float = 0.5, x1: float = 99.5, y1: float = 99.5, m3_r: float = 4.20) -> list:
    """Build full-board GND polygon with >= 4.20 mm chamfered corner keepouts around the 4 M3 holes."""
    # Bottom-left (4.5, 4.5), Bottom-right (95.5, 4.5), Top-right (95.5, 95.5), Top-left (4.5, 95.5)
    d_diag = m3_r * math.sqrt(2.0)
    # Corner cut coordinates: edge at 4.5 + m3_r = 8.70, chamfer intercepts at (4.5 + m3_r, 4.5 + d_diag - m3_r)
    c_in = round(4.5 + m3_r, 3)
    c_ch = round(4.5 + d_diag - m3_r, 3)
    pts = [
        (c_in, y0),
        (round(100.0 - c_in, 3), y0),
        (round(100.0 - c_in, 3), c_ch),
        (round(100.0 - c_ch, 3), c_in),
        (x1, c_in),
        (x1, round(100.0 - c_in, 3)),
        (round(100.0 - c_ch, 3), round(100.0 - c_in, 3)),
        (round(100.0 - c_in, 3), round(100.0 - c_ch, 3)),
        (round(100.0 - c_in, 3), y1),
        (c_in, y1),
        (c_in, round(100.0 - c_ch, 3)),
        (c_ch, round(100.0 - c_in, 3)),
        (x0, round(100.0 - c_in, 3)),
        (x0, c_in),
        (c_ch, c_in),
        (c_in, c_ch),
        (c_in, y0),
    ]
    return pts


def main():
    raw_placed = json.loads(PLACED_PINS_PATH.read_text(encoding="utf-8"))
    placed = raw_placed["placedPins"] if "placedPins" in raw_placed else raw_placed
    if PLACEMENT_PLAN_PATH.exists():
        raw_plan = json.loads(PLACEMENT_PLAN_PATH.read_text(encoding="utf-8"))
        plan_map = raw_plan.get("placement", raw_plan)
        for des, info in placed.items():
            if not info.get("fp") and des in plan_map and isinstance(plan_map[des], dict):
                info["fp"] = plan_map[des].get("fp", "")
    pads, holes = build_obstacles(placed)

    tracks = []  # (net, layer, x1, y1, x2, y2, w_mm)
    vias = []    # (net, x, y, drill_mm, dia_mm, tag)
    pours = []   # (net, layer, name, priority, pts_mm)

    def add_track(net, layer, x1, y1, x2, y2, w_mm):
        if math.hypot(x2 - x1, y2 - y1) < 0.02:
            return
        w_mm = min(w_mm, 2.48)  # strictly < 100 mil (2.54 mm) JLCEDA Physical Track Max Width
        tracks.append((net, layer, round(x1, 3), round(y1, 3), round(x2, 3), round(y2, 3), round(w_mm, 3)))

    def add_hv45(net, layer, x1, y1, x2, y2, w_mm, axial_first=True):
        dx = x2 - x1
        dy = y2 - y1
        adx, ady = abs(dx), abs(dy)
        if adx < 0.01 or ady < 0.01 or abs(adx - ady) < 0.012:
            add_track(net, layer, x1, y1, x2, y2, w_mm)
            return
        d = min(adx, ady)
        sx = 1.0 if dx > 0 else -1.0
        sy = 1.0 if dy > 0 else -1.0
        if axial_first:
            mx, my = (x2 - sx * d, y1) if adx >= ady else (x1, y2 - sy * d)
        else:
            mx, my = (x1 + sx * d, y2) if adx >= ady else (x2, y1 + sy * d)
        add_track(net, layer, x1, y1, mx, my, w_mm)
        add_track(net, layer, mx, my, x2, y2, w_mm)

    def add_poly_135(net, layer, pts, w_mm, chamfer=0.45):
        if len(pts) < 2:
            return
        if len(pts) == 2:
            add_hv45(net, layer, pts[0][0], pts[0][1], pts[1][0], pts[1][1], w_mm)
            return
        exp = [pts[0]]
        for p in pts[1:]:
            ax, ay = exp[-1]
            bx, by = p
            dx, dy = bx - ax, by - ay
            adx, ady = abs(dx), abs(dy)
            if adx >= 0.015 and ady >= 0.015 and abs(adx - ady) >= 0.015:
                d = min(adx, ady)
                sx = 1.0 if dx > 0 else -1.0
                sy = 1.0 if dy > 0 else -1.0
                if adx >= ady:
                    exp.append((round(bx - sx * d, 3), ay))
                else:
                    exp.append((ax, round(by - sy * d, 3)))
            exp.append(p)

        out = [exp[0]]
        for i in range(1, len(exp) - 1):
            ax, ay = out[-1]
            bx, by = exp[i]
            cx, cy = exp[i + 1]
            ux, uy = bx - ax, by - ay
            vx, vy = cx - bx, cy - by
            lu = math.hypot(ux, uy)
            lv = math.hypot(vx, vy)
            if lu < 0.02 or lv < 0.02:
                continue
            dot = (ux * vx + uy * vy) / (lu * lv)
            if abs(dot) < 0.35:
                c = min(chamfer, 0.35 * lu, 0.35 * lv)
                if c >= 0.08:
                    b1 = (round(bx - ux / lu * c, 3), round(by - uy / lu * c, 3))
                    b2 = (round(bx + vx / lv * c, 3), round(by + vy / lv * c, 3))
                    out.append(b1)
                    out.append(b2)
                else:
                    out.append((bx, by))
            else:
                out.append((bx, by))
        out.append(exp[-1])
        for a, b in zip(out[:-1], out[1:]):
            add_hv45(net, layer, a[0], a[1], b[0], b[1], w_mm)

    def via_ok(net, x, y, drill_mm, dia_mm, allow_in_same_pad=True):
        if not (0.9 <= x <= 99.1 and 0.9 <= y <= 99.1):
            return False, "oob"
        for mx, my in M3_CENTERS:
            if math.hypot(x - mx, y - my) < M3_KEEPOUT_R + dia_mm / 2.0:
                return False, "m3"
        for lbl, hnet, hx, hy, hr in holes:
            d = math.hypot(x - hx, y - hy)
            if d < hr + drill_mm / 2.0 + 0.36:
                return False, f"hole:{lbl}"
            if hnet != "__NPTH__" and hnet != net and d < hr + 0.25 + dia_mm / 2.0 + 0.24:
                return False, f"th_pad:{lbl}"
        for des, num, pnet, player, rect in pads:
            if pnet == net and allow_in_same_pad:
                continue
            d = dist_point_to_rect(x, y, rect)
            if d < dia_mm / 2.0 + 0.22:
                return False, f"pad:{des}.{num}({pnet}) d={d:.3f}"
        for vnet, vx, vy, vdrill, vdia, _ in vias:
            d = math.hypot(x - vx, y - vy)
            min_hole_cc = drill_mm / 2.0 + vdrill / 2.0 + 0.36
            if vnet == net:
                if d < max(min_hole_cc, 0.70):
                    return False, "via_same"
            else:
                if d < max(min_hole_cc, dia_mm / 2.0 + vdia / 2.0 + 0.23):
                    return False, "via_diff"
        for tnet, tlay, ax, ay, bx, by, tw in tracks:
            if tnet == net:
                continue
            d_tr = dist_seg_to_point(ax, ay, bx, by, x, y) - tw / 2.0
            if d_tr < dia_mm / 2.0 + 0.22:
                return False, f"track:{tnet}@L{tlay}"
        return True, "ok"

    def add_via(net, x, y, drill_mm=0.30, dia_mm=0.60, tag="", must=False, allow_in_same_pad=True):
        ok, reason = via_ok(net, x, y, drill_mm, dia_mm, allow_in_same_pad=allow_in_same_pad)
        if not ok:
            if must:
                raise RuntimeError(f"Required via failed for {net} at ({x:.2f},{y:.2f}) [{tag}]: {reason}")
            return False
        vias.append((net, round(x, 3), round(y, 3), drill_mm, dia_mm, tag))
        return True

    def add_via_near(net, tx, ty, offsets, drill_mm=0.30, dia_mm=0.60, tag="", connect_l1_w=0.40):
        for dx, dy in offsets:
            vx, vy = round(tx + dx, 3), round(ty + dy, 3)
            if add_via(net, vx, vy, drill_mm, dia_mm, tag=tag):
                if connect_l1_w > 0:
                    add_hv45(net, L1_TOP, tx, ty, vx, vy, connect_l1_w)
                return (vx, vy)
        return None

    # =========================================================================
    # 1. FULL-BOARD SOLID GND PLANES (L2, L5, L6) WITH >= 4.20mm M3 CORNER CUTOUTS
    # =========================================================================
    gnd_plane = full_gnd_plane_pts(0.5, 0.5, 99.5, 99.5, m3_r=4.20)
    pours.append(("GND", L2_GND, "L2_GND_PLANE", 1, gnd_plane))
    pours.append(("GND", L5_GND, "L5_GND_PLANE", 1, gnd_plane))
    pours.append(("GND", L6_BOT, "L6_GND_THERMAL", 1, gnd_plane))

    # =========================================================================
    # 2. MAIN_IN_RAW (J1401.3 -> F1401.1): L1 + L3 + L4 WIDE COPPER + >= 28 VIAS
    # =========================================================================
    j14_1 = pin_xy(placed, "J1401", "1")
    j14_3 = pin_xy(placed, "J1401", "3")
    j14_4 = pin_xy(placed, "J1401", "4")
    f14_1 = pin_xy(placed, "F1401", "1")
    f14_2 = pin_xy(placed, "F1401", "2")
    f14_1_rect = pin_rect(placed, "F1401", "1")
    j14_1_rect = pin_rect(placed, "J1401", "1")
    j14_3_rect = pin_rect(placed, "J1401", "3")
    j14_4_rect = pin_rect(placed, "J1401", "4")

    # Corridor boundaries computed dynamically from XT60 & F1401
    raw_y_bot = round(j14_1_rect[3] + 0.55, 2)    # clear above J1401.1
    raw_y_top = round(j14_4_rect[1] - 0.85, 2)    # clear below J1401.4
    raw_x_max = round(j14_3_rect[2] - 0.15, 2)    # ~17.15, leaves gap to BUS_32V_FUSED at X>=17.55
    raw_x_vert = 7.70                             # widens vertical neck to 6.95mm (0.75..7.70), >=0.40mm clear of J1401.2 (X>=8.10)
    raw_x_min = 0.75
    raw_y_fmax = round(f14_1_rect[3] + 0.65, 2)

    raw_poly = [
        (raw_x_min, raw_y_bot),
        (raw_x_max, raw_y_bot),
        (raw_x_max, raw_y_top),
        (raw_x_vert, raw_y_top),
        (raw_x_vert, raw_y_fmax),
        (raw_x_min, raw_y_fmax),
        (raw_x_min, raw_y_bot),
    ]
    for lay, nm in [(L1_TOP, "L1_MAIN_IN_RAW"), (L3_PWR, "L3_MAIN_IN_RAW"), (L4_OUT, "L4_MAIN_IN_RAW"), (L6_BOT, "L6_MAIN_IN_RAW")]:
        pours.append(("MAIN_IN_RAW", lay, nm, 0, raw_poly))

    mid_raw_y = round(0.5 * (raw_y_bot + raw_y_top), 2)
    pts_raw = [j14_3, (j14_3[0] - 2.0, mid_raw_y), (f14_1[0], mid_raw_y), f14_1]
    for lay in (L1_TOP, L3_PWR, L4_OUT, L6_BOT):
        add_poly_135("MAIN_IN_RAW", lay, pts_raw, 2.45, chamfer=1.2)
    add_poly_135("MAIN_IN_RAW", L1_TOP, [j14_3, (j14_3[0] - 2.5, raw_y_bot + 1.4), (f14_1[0] + 1.0, raw_y_bot + 1.4), (f14_1[0] + 1.0, f14_1[1])], 2.0, chamfer=1.0)

    # >= 32 vias (0.30/0.60 mm): 4x4 on F1401.1 + staggered 4x4 vertical neck + horizontal near J1401.3
    main_raw_vias = 0
    for ix in range(4):
        vx = round(f14_1_rect[0] + 0.90 + ix * 1.25, 2)
        for iy in range(4):
            vy = round(f14_1_rect[1] + 0.65 + iy * 1.05, 2)
            if add_via("MAIN_IN_RAW", vx, vy, 0.30, 0.60, tag="raw_f1401"):
                main_raw_vias += 1
    stag_rows = [
        (round(raw_y_top + 1.4, 2), (1.8, 3.4, 5.0, 6.6)),
        (round(raw_y_top + 3.1, 2), (2.6, 4.2, 5.8, 7.1)),
        (round(raw_y_top + 4.8, 2), (1.8, 3.4, 5.0, 6.6)),
        (round(raw_y_top + 6.5, 2), (2.6, 4.2, 5.8, 7.1)),
    ]
    for vy, vx_row in stag_rows:
        for vx in vx_row:
            if add_via("MAIN_IN_RAW", vx, vy, 0.30, 0.60, tag="raw_vert"):
                main_raw_vias += 1
    for vx in (7.8, 9.6, 11.4, 13.0):
        for vy in (round(raw_y_bot + 1.2, 2), round(raw_y_top - 1.2, 2)):
            if add_via("MAIN_IN_RAW", vx, vy, 0.30, 0.60, tag="raw_horiz"):
                main_raw_vias += 1
    assert main_raw_vias >= 28, f"MAIN_IN_RAW needs >= 28 vias, got {main_raw_vias}"

    # =========================================================================
    # 3. BUS_32V_FUSED DUAL-LAYER SPINE (L3 + L4) + L1 XT60 BYPASS BUS (>= 24 VIAS)
    # =========================================================================
    # Dynamically find corridor between XT60 right edge & branch fuses left edge
    branch_fuses = ["F801", "F901", "F1001", "F1101", "F1201", "F1301"]
    min_fuse_x = min(pin_rect(placed, fd, "1")[0] for fd in branch_fuses)  # ~21.75
    corr_x0 = round(j14_3_rect[2] + 0.25, 2)   # ~17.55
    corr_x1 = round(min_fuse_x - 0.30, 2)      # ~21.45 (3.90mm clear corridor!)
    corr_xc = round(0.5 * (corr_x0 + corr_x1), 2)  # ~19.50

    d14_1 = pin_xy(placed, "D1401", "1")
    c1402_1 = pin_xy(placed, "C1402", "1")
    c1403_1 = pin_xy(placed, "C1403", "1")
    c1404_1 = pin_xy(placed, "C1404", "1")
    c1405_1 = pin_xy(placed, "C1405", "1")
    r1401_1 = pin_xy(placed, "R1401", "1")
    f14_2_rect = pin_rect(placed, "F1401", "2")
    j14_2_rect = pin_rect(placed, "J1401", "2")
    c704_rect = pin_rect(placed, "C704", "2")
    l701_rect = pin_rect(placed, "L701", "2")
    f801_1 = pin_xy(placed, "F801", "1")
    f1301_1 = pin_xy(placed, "F1301", "1")

    # L3 & L4 dual-layer BUS_32V_FUSED distribution pours extending south to Y = 10.5 mm
    bus_upper_x0 = round(min(max(8.70, c1403_1[0] - 1.25), d14_1[0] - 1.35), 2)  # >= 4.2mm from M3 & D1401.2 (4.46)
    bus_upper_y0 = round(f14_2_rect[3] + 1.0, 2)
    bus_upper_y1 = round(c1403_1[1] + 1.6, 2)
    bus_f14_x0 = round(f14_2_rect[0] - 0.30, 2)
    bus_f14_y0 = round(j14_2_rect[3] + 0.60, 2)
    bus_f14_y1 = round(bus_upper_y0 + 0.5, 2)

    bus_spine_y0 = 10.50
    bus_spine_y1 = bus_upper_y1

    bus_lower_x0 = round(c1405_1[0] - 2.4, 2)
    bus_lower_y0 = round(c1405_1[1] - 4.8, 2)
    bus_lower_y1 = round(j14_1_rect[1] - 1.2, 2)

    bus_polys = [
        ("upper", rect_pts(bus_upper_x0, bus_upper_y0, corr_x1, bus_upper_y1)),
        ("f14", rect_pts(bus_f14_x0, bus_f14_y0, corr_x1, bus_f14_y1)),
        ("spine", rect_pts(corr_x0, bus_spine_y0, corr_x1, bus_spine_y1)),
        ("lower", rect_pts(bus_lower_x0, bus_lower_y0, corr_x0 + 0.4, bus_lower_y1)),
    ]
    for lay, lpfx in [(L3_PWR, "L3"), (L4_OUT, "L4")]:
        for bname, bpoly in bus_polys:
            pours.append(("BUS_32V_FUSED", lay, f"{lpfx}_BUS32_{bname}", 1, bpoly))

    # Wide copper fingers on BOTH L3 and L4 + L1 2.2-2.6mm copper bar into every branch fuse pin 1
    l1_bus_y0 = round(f1301_1[1], 3)
    l1_bus_y1 = round(f801_1[1], 3)
    bevel_bus = 1.40
    y_rail_lo = round(l1_bus_y0 + bevel_bus, 3)
    y_rail_hi = round(l1_bus_y1 - bevel_bus, 3)

    for fdes in branch_fuses:
        fx, fy = pin_xy(placed, fdes, "1")
        frect = pin_rect(placed, fdes, "1")
        finger = rect_pts(corr_x1 - 0.5, fy - 1.45, frect[2] + 0.15, fy + 1.45)
        pours.append(("BUS_32V_FUSED", L3_PWR, f"L3_BUS_{fdes}", 1, finger))
        pours.append(("BUS_32V_FUSED", L4_OUT, f"L4_BUS_{fdes}", 1, finger))
        # Direct L1 heavy bar from corridor centerline into fuse pad (>= 2.2 mm wide), 45deg beveled at top/bottom!
        if fdes == "F801":
            add_track("BUS_32V_FUSED", L1_TOP, corr_xc, y_rail_hi, round(corr_xc + bevel_bus, 3), l1_bus_y1, 2.30)
            add_track("BUS_32V_FUSED", L1_TOP, round(corr_xc + bevel_bus, 3), l1_bus_y1, fx, l1_bus_y1, 2.30)
        elif fdes == "F1301":
            add_track("BUS_32V_FUSED", L1_TOP, corr_xc, y_rail_lo, round(corr_xc + bevel_bus, 3), l1_bus_y0, 2.30)
            add_track("BUS_32V_FUSED", L1_TOP, round(corr_xc + bevel_bus, 3), l1_bus_y0, fx, l1_bus_y0, 2.30)
        else:
            add_track("BUS_32V_FUSED", L1_TOP, corr_xc, fy, fx, fy, 2.30)
        # >= 6 vias (0.30/0.60 mm) per fuse pin 1
        fv_cnt = 0
        for vx in (round(fx - 1.1, 2), round(fx, 2), round(fx + 1.1, 2)):
            for vy in (round(fy - 0.85, 2), round(fy + 0.85, 2)):
                if add_via("BUS_32V_FUSED", vx, vy, 0.30, 0.60, tag=f"{fdes}_1"):
                    fv_cnt += 1
        for vy in (round(fy - 0.55, 2), round(fy + 0.55, 2)):
            if add_via("BUS_32V_FUSED", round(corr_x1 - 0.45, 2), vy, 0.30, 0.60, tag=f"{fdes}_1c"):
                fv_cnt += 1
        assert fv_cnt >= 6, f"{fdes}.1 only placed {fv_cnt} vias"

    # L1_TOP bus strip fitting cleanly inside [corr_x0, corr_x1] (2.55mm clear corridor -> w=2.05mm + L3/L4 planes!)
    bus_w_l1 = round(min(2.45, max(1.80, (corr_x1 - corr_x0) - 0.50)), 2)
    add_track("BUS_32V_FUSED", L1_TOP, corr_xc, y_rail_lo, corr_xc, y_rail_hi, bus_w_l1)
    # Connect F1401.2 directly into corridor on L1_TOP
    add_track("BUS_32V_FUSED", L1_TOP, f14_2[0], f14_2[1] - 0.60, corr_xc, f14_2[1] - 0.60, 2.00)
    add_track("BUS_32V_FUSED", L1_TOP, f14_2[0], f14_2[1] + 0.60, corr_xc, f14_2[1] + 0.60, 2.00)

    # >= 24 stitching vias along L1+L3+L4 corridor (extra dense in XT60 bypass Y=41..58mm)
    corridor_vias = 0
    vx_cols = (round(corr_xc - 0.70, 2), round(corr_xc + 0.70, 2))
    y_cursor = round(y_rail_lo + 0.25, 2)
    while y_cursor <= y_rail_hi - 0.25:
        step_y = 2.0 if 40.5 <= y_cursor <= 58.5 else 3.2
        for vx in vx_cols:
            if add_via("BUS_32V_FUSED", vx, y_cursor, 0.30, 0.60, tag="bus_corridor"):
                corridor_vias += 1
        y_cursor = round(y_cursor + step_y, 2)
    assert corridor_vias >= 24, f"Corridor needs >= 24 vias, got {corridor_vias}"

    # 4x4 via matrix on F1401.2
    f14_2_vias = 0
    for ix in range(4):
        vx = round(f14_2_rect[0] + 0.90 + ix * 1.25, 2)
        for iy in range(4):
            vy = round(f14_2_rect[1] + 0.65 + iy * 1.05, 2)
            if add_via("BUS_32V_FUSED", vx, vy, 0.30, 0.60, tag="f1401_2"):
                f14_2_vias += 1
    assert f14_2_vias >= 12

    # D1401.1 (BUS_32V_FUSED Cathode at rot=180), R1401.1, C1402.1/C1403.1, C1404.1, C1405.1
    for dx, dy in [(-0.45, -0.85), (0.45, -0.85), (-0.45, 0.85), (0.45, 0.85)]:
        add_via("BUS_32V_FUSED", d14_1[0] + dx, d14_1[1] + dy, 0.30, 0.60, tag="d1401_1")
    add_track("BUS_32V_FUSED", L1_TOP, d14_1[0], d14_1[1] - 0.85, d14_1[0], d14_1[1] + 0.85, 1.6)
    add_hv45("BUS_32V_FUSED", L1_TOP, d14_1[0], d14_1[1], r1401_1[0], r1401_1[1], 0.40, axial_first=True)

    add_track("BUS_32V_FUSED", L1_TOP, c1402_1[0], c1402_1[1], c1403_1[0], c1403_1[1], 1.4)
    for vy in (c1402_1[1] - 0.8, c1402_1[1] + 0.8, 0.5 * (c1402_1[1] + c1403_1[1]), c1403_1[1]):
        add_via("BUS_32V_FUSED", c1402_1[0], vy, 0.30, 0.60, tag="c1402_3_1")

    for cx, cy, tg in [(c1404_1[0], c1404_1[1], "c1404_1"), (c1405_1[0], c1405_1[1], "c1405_1")]:
        if add_via("BUS_32V_FUSED", cx + 1.4, cy, 0.30, 0.60, tag=tg):
            add_track("BUS_32V_FUSED", L1_TOP, cx, cy, cx + 1.4, cy, 1.2)

    # Aux U701 BUS_32V_FUSED input: C701.1 <-> C702.1 -> L3/L4 BUS_32V_FUSED
    c701_1 = pin_xy(placed, "C701", "1")
    c702_1 = pin_xy(placed, "C702", "1")
    u7_2 = pin_xy(placed, "U701", "2")
    u7_3 = pin_xy(placed, "U701", "3")
    add_track("BUS_32V_FUSED", L1_TOP, c701_1[0], c701_1[1], c702_1[0], c702_1[1], 1.0)
    add_track("BUS_32V_FUSED", L1_TOP, u7_2[0], u7_2[1], u7_3[0], u7_3[1], 0.55)
    # Leave C701.1 <-> U701.2 L1_TOP direct path unobstructed for critical_links (or tie cleanly)
    add_hv45("BUS_32V_FUSED", L1_TOP, u7_2[0], u7_2[1], c701_1[0], c701_1[1], 0.40)
    # Connect C702.1 eastward into L3+L4 BUS_32V_FUSED spine at Y=23.36 (leaves X<=11.2 open on L4 for AUX_SW!)
    bus_aux_finger = rect_pts(c702_1[0] - 0.8, c702_1[1] - 0.9, corr_x0 + 0.4, c702_1[1] + 0.9)
    pours.append(("BUS_32V_FUSED", L3_PWR, "L3_BUS_AUX", 1, bus_aux_finger))
    pours.append(("BUS_32V_FUSED", L4_OUT, "L4_BUS_AUX", 1, bus_aux_finger))
    for vx in (round(c702_1[0], 2), round(c702_1[0] + 1.2, 2), round(c702_1[0] + 2.4, 2)):
        if add_via("BUS_32V_FUSED", vx, c702_1[1], 0.30, 0.60, tag="c702_bus"):
            add_track("BUS_32V_FUSED", L1_TOP, c702_1[0], c702_1[1], vx, c702_1[1], 0.90)

    # =========================================================================
    # 4. AUX 12V POWER: AUX_SW & FAN_12V (STRICTLY CLEAR OF AUX_FB / L701)
    # =========================================================================
    u7_8 = pin_xy(placed, "U701", "8")
    l7_1 = pin_xy(placed, "L701", "1")
    l7_2 = pin_xy(placed, "L701", "2")
    c705_1 = pin_xy(placed, "C705", "1")
    r704_1 = pin_xy(placed, "R704", "1")
    c703_1 = pin_xy(placed, "C703", "1")
    c704_1 = pin_xy(placed, "C704", "1")
    c706_2 = pin_xy(placed, "C706", "2")
    r702_1 = pin_xy(placed, "R702", "1")
    j701_2 = pin_xy(placed, "J701", "2")

    # Main AUX_SW switching path on L1_TOP: U701.8 -> L701.1 <- C705.1
    add_hv45("AUX_SW", L1_TOP, u7_8[0], u7_8[1], l7_1[0], l7_1[1], 0.70, axial_first=False)
    add_hv45("AUX_SW", L1_TOP, c705_1[0], c705_1[1], l7_1[0], l7_1[1], 0.45, axial_first=False)

    # R704.1 (2.10, 19.60) -> U701.8 (9.71, 15.30) via L4_OUT (completely avoids AUX_FB/AUX_RIPPLE & L701 & L3 FAN_12V!)
    v_r704 = add_via_near("AUX_SW", r704_1[0], r704_1[1], [(0.0, 1.05), (-0.8, 0.8)], 0.25, 0.50, tag="r704_sw", connect_l1_w=0.25)
    v_u7sw = add_via_near("AUX_SW", u7_8[0], u7_8[1], [(0.65, 0.0), (0.55, 0.55)], 0.25, 0.50, tag="u7_sw_r", connect_l1_w=0.25)
    assert v_r704 and v_u7sw
    y_sw_top = round(max(v_r704[1], c701_1[1]) + 4.3, 2)  # ~27.66, well above C701.2 (26.4) & R701.2 (25.4)
    add_poly_135("AUX_SW", L4_OUT, [
        v_r704, (v_r704[0] + 0.85, v_r704[1] + 0.85), (v_r704[0] + 0.85, y_sw_top),
        (v_u7sw[0] + 0.45, y_sw_top), (v_u7sw[0] + 0.45, v_u7sw[1] + 0.45), v_u7sw
    ], 0.25, chamfer=0.55)

    # FAN_12V main power on L1_TOP: L701.2 -> C704.1, L701.2 -> C703.1 -> J701.2, R702.1 -> J701.2
    add_hv45("FAN_12V", L1_TOP, l7_2[0], l7_2[1], c704_1[0], c704_1[1], 0.80, axial_first=False)
    x_fan_r = round(max(l7_2[0] + 2.8, c703_1[0] + 1.8), 2)
    y_fan_turn = round(c703_1[1] + (x_fan_r - c703_1[0]), 2)
    y_fan_bot = 2.45
    add_poly_135("FAN_12V", L1_TOP, [
        l7_2, (x_fan_r, l7_2[1]), (x_fan_r, y_fan_turn), c703_1,
        (c703_1[0], y_fan_bot), (j701_2[0], y_fan_bot), j701_2
    ], 0.55, chamfer=0.45)
    add_poly_135("FAN_12V", L1_TOP, [r702_1, (r702_1[0], 9.20), (j701_2[0], 4.30), j701_2], 0.30, chamfer=0.45)

    # C706.2 (4.10, 17.50) -> C704.1 (13.08, 20.00) via L3_PWR (south of L3_BUS_AUX at Y=22.4!)
    v_f12a = add_via_near("FAN_12V", c706_2[0], c706_2[1], [(0.80, 0.0), (0.60, 0.70)], 0.25, 0.50, tag="c706_2", connect_l1_w=0.25)
    v_f12b = add_via_near("FAN_12V", c704_1[0], c704_1[1], [(-1.0, 0.0), (0.0, -1.35)], 0.25, 0.50, tag="c704_1", connect_l1_w=0.35)
    assert v_f12a and v_f12b
    add_hv45("FAN_12V", L3_PWR, v_f12a[0], v_f12a[1], v_f12b[0], v_f12b[1], 0.35, axial_first=False)

    # =========================================================================
    # 5. 6x INDEPENDENT CHANNELS (DYNAMIC FROM pcb_placed_pins.json)
    # =========================================================================
    c_defs = [(k, f"C{k}", f"F{7 + k}01", True) for k in range(1, 5)]
    a_defs = [(5, "A1", "F1201", False), (6, "A2", "F1301", False)]

    for k, pfx, fdes, is_c in c_defs + a_defs:
        yc = placed[f"L{k}01"]["y_mm"]

        # --- 5A. Ck_VIN / Ak_VIN ---
        vin_net = f"{pfx}_VIN"
        f2 = pin_xy(placed, fdes, "2")
        f2_rect = pin_rect(placed, fdes, "2")
        c01_1 = pin_xy(placed, f"C{k}01", "1")
        c03_1 = pin_xy(placed, f"C{k}03", "1")
        c04_1 = pin_xy(placed, f"C{k}04", "1")
        c05_1 = pin_xy(placed, f"C{k}05", "1")
        u_cx = placed[f"U{k}01"]["x_mm"]

        q1_8s = pin_xy(placed, f"Q{k}01", "8")
        q1_ep = max(q1_8s, key=lambda pt: pt[0])
        q1_5 = pin_xy(placed, f"Q{k}01", "5")
        q1_8_pin = min(q1_8s, key=lambda pt: pt[0])
        q1_ep_rect = None
        for mp in placed[f"Q{k}01"]["pins"]:
            if str(mp["num"]) == "8" and abs(mp["x_mm"] - q1_ep[0]) < 0.05:
                ps = mp["pad"]
                w = float(ps[1]) * MIL_TO_MM
                h = float(ps[2]) * MIL_TO_MM
                rad = math.radians(mp.get("rot", 0))
                dx = abs(w / 2.0 * math.cos(rad)) + abs(h / 2.0 * math.sin(rad))
                dy = abs(w / 2.0 * math.sin(rad)) + abs(h / 2.0 * math.cos(rad))
                q1_ep_rect = (mp["x_mm"] - dx, mp["y_mm"] - dy, mp["x_mm"] + dx, mp["y_mm"] + dy)
                break

        # L3_Ck_VIN notched around Uk01 EPAD and Ck03.2/Ck04.2 GND vias while covering Fk01.2, Ck01.1, Ck03.1, Ck04.1, Ck05.1 & Qk01
        vx0 = round(f2_rect[0] - 0.20, 2)          # ~20.80
        vx_f_r = round(c01_1[0] - 0.20, 2)         # ~26.35
        vx_u0 = round(c03_1[0] + 1.00, 2)          # ~38.40 (covers Ck03.1, clear west of Ck03.2 GND)
        vx_mid = round(u_cx - 2.30, 2)             # ~36.60 (clears Uk01 left signals/EPAD on central strip)
        vx_c4 = round(c04_1[0] - 1.10, 2)          # ~39.34 (clear east of Ck04.2 GND)
        vx_u1 = round(c05_1[0] - 0.85, 2)          # ~41.80 (covers Ck05.1 & Qk01.5..8)
        vx1 = round(q1_ep_rect[2] + 0.15, 2)       # ~49.61
        vy_lo = round(min(c04_1[1], q1_8_pin[1]) - 0.90, 2)  # ~yc-5.91
        vy_hi = round(c03_1[1] + 0.85, 2)          # ~yc+5.70
        vy_f_lo = round(yc - 3.60, 2)
        vy_f_hi = round(f2_rect[3] + 0.35, 2)      # ~yc+4.45
        vy_bridge_lo = round(yc - 3.05, 2)         # above Ck04.2 GND vias (yc-3.95) & below Uk01 EPAD (yc-1.40)
        vy_bridge_hi = round(yc - 1.85, 2)
        vy_right_hi = round(c05_1[1] + 0.95, 2)    # ~yc+2.20, covers Ck05.1 & clears Ck05.2 GND (yc+3.25)

        # Clean non-self-intersecting notch polygon around Uk01 EPAD & Ck03.2/Ck04.2 GND
        vy_north_bot = round(c03_1[1] - 1.35, 2)   # ~yc+3.50, covers Ck03.1 & above Uk01 pins
        vin_poly = [
            (vx0, vy_f_lo),
            (vx_f_r, vy_f_lo),
            (vx_f_r, vy_bridge_lo),
            (vx_c4, vy_bridge_lo),
            (vx_c4, vy_lo),
            (vx1, vy_lo),
            (vx1, vy_right_hi),
            (vx_u1, vy_right_hi),
            (vx_u1, vy_bridge_hi),
            (vx_mid, vy_bridge_hi),
            (vx_mid, vy_north_bot),
            (vx_u0, vy_north_bot),
            (vx_u0, vy_hi),
            (vx_f_r, vy_hi),
            (vx_f_r, vy_f_hi),
            (vx0, vy_f_hi),
            (vx0, vy_f_lo),
        ]
        pours.append((vin_net, L3_PWR, f"L3_{vin_net}", 0, vin_poly))

        # L1_TOP heavy tracks: Fk01.2 -> Ck01.1, Ck04.1 -> Qk01.5..8 -> Qk01 EPAD
        add_poly_135(vin_net, L1_TOP, [f2, (f2[0], c01_1[1] + 1.8), (c01_1[0], c01_1[1] + 1.8), c01_1], 1.8, chamfer=0.65)
        add_poly_135(vin_net, L1_TOP, [c04_1, (round(c04_1[0] + 1.3, 2), round(q1_8_pin[1] - 0.15, 2)), (q1_8_pin[0], round(q1_8_pin[1] - 0.15, 2))], 1.35, chamfer=0.45)
        # Qk01.5..8 vertical bar flush right inside pins + twin 1.60mm horizontal bars into EPAD (round endcap clears Ck12.2!)
        add_track(vin_net, L1_TOP, q1_8_pin[0] + 0.15, q1_8_pin[1], q1_5[0] + 0.15, q1_5[1], 0.90)
        add_track(vin_net, L1_TOP, q1_5[0] + 0.45, q1_ep[1] - 0.90, q1_ep[0], q1_ep[1] - 0.90, 1.60)
        add_track(vin_net, L1_TOP, q1_5[0] + 0.45, q1_ep[1] + 0.90, q1_ep[0], q1_ep[1] + 0.90, 1.60)

        # >= 6 vias at Fk01.2, >= 6 vias at Ck01.1 (merged cluster), 6 vias at Ck03.1, 6 vias at Ck04.1, 9 vias in Qk01 EPAD + 1 in Ck05.1
        v_f2_cnt = 0
        for dx in (-1.0, 0.0, 1.0):
            for dy in (-0.85, 0.85):
                if add_via(vin_net, f2[0] + dx, f2[1] + dy, 0.30, 0.60, tag=f"{vin_net}_f2"):
                    v_f2_cnt += 1
        assert v_f2_cnt >= 6

        v_c01_cnt = 0
        for vx, vy in [
            (c01_1[0] - 1.5, c01_1[1]), (c01_1[0] - 1.5, c01_1[1] - 1.1), (c01_1[0] - 1.5, c01_1[1] + 1.1),
            (c01_1[0], c01_1[1] - 1.5), (c01_1[0], c01_1[1] + 1.5), (c01_1[0] + 1.3, c01_1[1] - 1.1),
        ]:
            if add_via(vin_net, vx, vy, 0.30, 0.60, tag=f"{vin_net}_c01"):
                add_hv45(vin_net, L1_TOP, vx, vy, c01_1[0], c01_1[1], 0.85)
                v_c01_cnt += 1
        assert v_c01_cnt >= 6

        for cap_pt, ctag in [(c03_1, "c03"), (c04_1, "c04")]:
            vc_cnt = 0
            for dx in (-0.40, 0.40):
                for dy in (-0.90, 0.0, 0.90):
                    if add_via(vin_net, cap_pt[0] + dx, cap_pt[1] + dy, 0.30, 0.60, tag=f"{vin_net}_{ctag}"):
                        vc_cnt += 1
            assert vc_cnt >= 6, f"{vin_net} {ctag} placed {vc_cnt} vias"

        # Ck05.1 off-pad first with fallback via-in-pad + 3x3 array in Qk01 EPAD
        v_c05 = add_via_near(vin_net, c05_1[0], c05_1[1], [(0.95, 0.0), (0.95, -0.50), (0.0, 0.0)], 0.25, 0.50, tag=f"{vin_net}_c05", connect_l1_w=0.35)
        assert v_c05, f"Missing via for {vin_net} C{k}05.1"
        q1_v_cnt = 0
        for dx in (-1.25, 0.0, 1.25):
            for dy in (-1.20, 0.0, 1.20):
                if add_via(vin_net, q1_ep[0] + dx, q1_ep[1] + dy, 0.30, 0.60, tag=f"{vin_net}_q1"):
                    q1_v_cnt += 1
        assert q1_v_cnt >= 8

        # --- 5B. Ck_SW / Ak_SW (L1_TOP ONLY, leave Qk01.4 HG pad & Uk01->Qk01 gate corridor clear!) ---
        sw_net = f"{pfx}_SW"
        q1_1 = pin_xy(placed, f"Q{k}01", "1")
        q1_3 = pin_xy(placed, f"Q{k}01", "3")
        q2_8s = pin_xy(placed, f"Q{k}02", "8")
        q2_ep = min(q2_8s, key=lambda pt: pt[0])
        q2_5 = pin_xy(placed, f"Q{k}02", "5")
        q2_8d = max(q2_8s, key=lambda pt: pt[0])
        l_1 = pin_xy(placed, f"L{k}01", "1")
        c12_2 = pin_xy(placed, f"C{k}12", "2")

        # Qk01.1..3 vertical bar (stops at Qk01.3 so Qk01.4 HG is completely clear!)
        add_track(sw_net, L1_TOP, q1_1[0] + 0.10, q1_1[1], q1_3[0] + 0.10, q1_3[1], 1.00)
        # Qk02.5..8 & EPAD heavy copper
        add_track(sw_net, L1_TOP, q2_5[0] + 0.10, q2_5[1], q2_8d[0] + 0.10, q2_8d[1], 1.00)
        add_track(sw_net, L1_TOP, q2_ep[0], q2_ep[1] - 0.90, q2_5[0] - 0.40, q2_ep[1] - 0.90, 1.60)
        add_track(sw_net, L1_TOP, q2_ep[0], q2_ep[1] + 0.90, q2_5[0] - 0.40, q2_ep[1] + 0.90, 1.60)

        sw_turn_x = round(l_1[0], 2)         # straight down Lk01.1 pad centerline (~55.30), >=1.4mm east of Rk05/Ck23 (52.92)
        y_sw_hi = round(yc + 3.45, 2)
        y_sw_lo = round(yc - 4.95, 2)
        # Connect Qk01.1..3 & Qk02.5..8 via twin non-blocking L1_TOP SW trunks (above Rk05.2 and below Ck23.2)
        add_poly_135(sw_net, L1_TOP, [(q1_1[0] + 0.10, y_sw_lo), (sw_turn_x, y_sw_lo), (sw_turn_x, l_1[1])], 1.85, chamfer=0.55)
        add_poly_135(sw_net, L1_TOP, [(q2_5[0] + 0.10, y_sw_hi), (sw_turn_x, y_sw_hi), (sw_turn_x, l_1[1])], 2.00, chamfer=0.55)
        # Note: Ck12.2 (SW bootstrap) and Uk01.SW sense are intentionally left to signal-router for tight HG-SW co-routing & 0mm inductor keepout!
        # 6x Tight RC Snubbers (Rk05 + Ck23): Qk02/SW -> Rk05.1 (SW) | Rk05.2 -> Ck23.1 (SNUB)
        r05_1 = pin_xy(placed, f"R{k}05", "1")
        r05_2 = pin_xy(placed, f"R{k}05", "2")
        c23_1 = pin_xy(placed, f"C{k}23", "1")
        add_track(sw_net, L1_TOP, r05_1[0], r05_1[1], r05_1[0], y_sw_hi, 0.70)
        add_track(f"{pfx}_SNUB", L1_TOP, r05_2[0], r05_2[1], c23_1[0], c23_1[1], 0.75)

        # --- 5C. Ck_VOUT / Ak_VOUT (PURE KELVIN BOUNDARY: L4_OUT strictly between Lk01.2 and Rk01.1!) ---
        vout_net = f"{pfx}_VOUT"
        l_2 = pin_xy(placed, f"L{k}01", "2")
        c06_1 = pin_xy(placed, f"C{k}06", "1")
        c07_1 = pin_xy(placed, f"C{k}07", "1")
        c08_1 = pin_xy(placed, f"C{k}08", "1")
        c09_1 = pin_xy(placed, f"C{k}09", "1")
        r01_1 = pin_xy(placed, f"R{k}01", "1")
        r01_1_rect = pin_rect(placed, f"R{k}01", "1")

        # L4_Ck_VOUT NEVER extends west past Lk01.2 and leaves Rk01 inner Kelvin tap edge open!
        vo_x0 = round(l_2[0] - 0.90, 2)
        vo_x_mid = round(r01_1_rect[0] - 0.70, 2)
        vo_x1 = round(r01_1_rect[2] + 0.70, 2)
        vo_y0 = round(min(c08_1[1], r01_1[1]) - 0.85, 2)
        vo_y1 = round(c07_1[1] + 1.65, 2)
        vo_r1_top = round(r01_1[1] + 0.45, 2)  # stops >= 0.70 mm below Kelvin tap1 (r01_1 + 1.15)!

        vout_poly = [
            (vo_x0, vo_y0),
            (vo_x1, vo_y0),
            (vo_x1, vo_r1_top),
            (vo_x_mid, vo_r1_top),
            (vo_x_mid, vo_y1),
            (vo_x0, vo_y1),
            (vo_x0, vo_y0),
        ]
        pours.append((vout_net, L4_OUT, f"L4_{vout_net}", 0, vout_poly))

        # L1_TOP heavy connections: Lk01.2 -> Ck06.1 -> Ck07.1 / Ck08.1 (bypassing Ck06.2 GND vias!) -> Rk01.1 & Ck09.1
        add_track(vout_net, L1_TOP, l_2[0], l_2[1], c06_1[0], c06_1[1], 2.45)
        x_c7_in = round(c07_1[0] - abs((yc + 3.05) - c07_1[1]), 3)
        x_c8_in = round(c08_1[0] - abs(c08_1[1] - (yc - 3.30)), 3)
        add_poly_135(vout_net, L1_TOP, [c06_1, (c06_1[0], yc + 3.05), (x_c7_in, yc + 3.05), c07_1], 0.95, chamfer=0.50)
        add_poly_135(vout_net, L1_TOP, [c06_1, (c06_1[0], yc - 3.30), (x_c8_in, yc - 3.30), c08_1], 0.95, chamfer=0.50)
        # Ck08.1 -> Rk01.1 outer edge (never crossing Rk01 inner Kelvin tap!)
        add_poly_135(vout_net, L1_TOP, [c08_1, (c08_1[0], r01_1[1] - 0.50), (r01_1[0], r01_1[1] - 0.50), r01_1], 1.10, chamfer=0.45)
        if is_c:
            y_c9_gap = round(yc + 3.15, 2)  # cleanly between Rk01.2 (yc+2.51) and Ck07.2 (yc+3.90)!
            add_poly_135(vout_net, L1_TOP, [c07_1, (c07_1[0], y_c9_gap), (c09_1[0], y_c9_gap), c09_1], 0.55, chamfer=0.35)
        else:
            # In Type-A, Ck07.2 (GND) sits between Ck07.1 and Ck09.1 -> bypass cleanly between Ck06.2 GND vias & Ck07.2!
            x_bypass = round(c07_1[0] - 1.85, 2)
            add_poly_135(vout_net, L1_TOP, [c07_1, (x_bypass, c07_1[1]), (x_bypass, c09_1[1]), c09_1], 0.65, chamfer=0.45)

        # >= 6 vias at Lk01.2 + Ck06.1 cluster, >= 6 vias at Ck07.1/Ck09.1 cluster, >= 6 vias at Ck08.1/Rk01.1 cluster
        vo_l2_cnt = 0
        for vx, vy in [
            (l_2[0] + 0.8, l_2[1] - 1.5), (l_2[0] + 0.8, l_2[1]), (l_2[0] + 0.8, l_2[1] + 1.5),
            (l_2[0] + 1.8, l_2[1] - 1.0), (l_2[0] + 1.8, l_2[1] + 1.0),
            (c06_1[0] - 1.4, c06_1[1] - 0.8), (c06_1[0] - 1.4, c06_1[1] + 0.8),
        ]:
            if add_via(vout_net, vx, vy, 0.30, 0.60, tag=f"{vout_net}_l2c6"):
                add_hv45(vout_net, L1_TOP, vx, vy, c06_1[0] if vx > l_2[0] + 2.5 else l_2[0], l_2[1], 0.90)
                vo_l2_cnt += 1
        assert vo_l2_cnt >= 6

        vo_hi_cnt = 0
        for vx, vy in [
            (c07_1[0] - 1.5, c07_1[1]), (c07_1[0] - 1.5, c07_1[1] - 1.1),
            (c07_1[0] - 0.5, c07_1[1]), (c07_1[0] + 0.5, c07_1[1]),
            (c07_1[0], c07_1[1] - 1.1), (c07_1[0] + 1.1, c07_1[1] - 0.8),
            (c07_1[0] + 1.1, c07_1[1] + 0.3), (c09_1[0], c09_1[1]),
            (c09_1[0] - 0.3, c09_1[1] - 1.2),
        ]:
            if add_via(vout_net, vx, vy, 0.30, 0.60, tag=f"{vout_net}_c079"):
                ref = c09_1 if vy > c07_1[1] + 1.5 else c07_1
                if math.hypot(vx - ref[0], vy - ref[1]) > 0.25:
                    add_hv45(vout_net, L1_TOP, vx, vy, ref[0], ref[1], 0.80)
                vo_hi_cnt += 1
        assert vo_hi_cnt >= 6, f"{vout_net} hi only {vo_hi_cnt} vias"

        vo_lo_cnt = 0
        for vx, vy in [
            (c08_1[0] - 1.2, c08_1[1]), (c08_1[0] + 1.1, c08_1[1]),
            (r01_1[0] - 1.2, r01_1[1] - 0.5), (r01_1[0] - 0.4, r01_1[1] - 0.8),
            (r01_1[0] + 0.4, r01_1[1] - 0.8), (r01_1[0] + 0.4, r01_1[1] + 0.1),
        ]:
            if add_via(vout_net, vx, vy, 0.30, 0.60, tag=f"{vout_net}_c08r1"):
                ref = r01_1 if vx > c08_1[0] + 1.8 else c08_1
                add_hv45(vout_net, L1_TOP, vx, vy, ref[0], ref[1], 0.85)
                vo_lo_cnt += 1
        assert vo_lo_cnt >= 6

        # --- 5D. Ck_CSN / Ak_CSNA (L1_TOP ONLY, keep Rk01.2 inner Kelvin tap2 edge completely open!) ---
        csn_net = f"{pfx}_CSN" if is_c else f"{pfx}_CSNA"
        r01_2 = pin_xy(placed, f"R{k}01", "2")
        qsw_des = f"Q{k}03" if is_c else f"Q{k}04"
        q_5 = pin_xy(placed, qsw_des, "5")
        if is_c:
            # Start from outer/upper side of Rk01.2 (r01_2[1] + 0.50) straight to Qk03.5!
            add_poly_135(csn_net, L1_TOP, [r01_2, (r01_2[0] + 0.9, r01_2[1] + 0.2), (q_5[0] - 0.8, q_5[1]), q_5], 1.60, chamfer=0.40)
            add_hv45(csn_net, L1_TOP, r01_2[0], r01_2[1] + 0.45, q_5[0], q_5[1] + 0.45, 1.20, axial_first=True)
        else:
            add_poly_135(csn_net, L1_TOP, [r01_2, (r01_2[0], q_5[1] - 1.58), q_5], 1.40, chamfer=0.45)
            # Connect C522.1/C622.1 (A_CSNA) purely on L1_TOP along south edge of channel -> Qk04.5!
            c22_1 = pin_xy(placed, f"C{k}22", "1")
            y_csna_bot = round(c22_1[1] - 1.95, 2)
            x_csna_up = round(r01_1_rect[2] + 0.42, 2)
            add_poly_135(csn_net, L1_TOP, [c22_1, (c22_1[0], y_csna_bot), (x_csna_up, y_csna_bot), (x_csna_up, q_5[1] - 1.0), q_5], 0.40, chamfer=0.45)

        # --- 5E. Ck_VBUS / Ak_VBUS (L1 + L4 pour, >= 6 vias at Qk03/04 & >= 6 vias at Jk01) ---
        vbus_net = f"{pfx}_VBUS"
        q_1 = pin_xy(placed, qsw_des, "1")
        q_2 = pin_xy(placed, qsw_des, "2")
        q_3 = pin_xy(placed, qsw_des, "3")
        add_track(vbus_net, L1_TOP, q_1[0], q_1[1], q_3[0], q_3[1], 1.20)

        if is_c:
            c21_1 = pin_xy(placed, f"C{k}21", "1")
            r04_1 = pin_xy(placed, f"R{k}04", "1")
            add_track(vbus_net, L1_TOP, c21_1[0], c21_1[1], r04_1[0], r04_1[1], 0.55)

            j_a4 = pin_xy(placed, f"J{k}01", "A4")
            j_a9 = pin_xy(placed, f"J{k}01", "A9")
            j_b9 = pin_xy(placed, f"J{k}01", "B9")
            j_b4 = pin_xy(placed, f"J{k}01", "B4")
            # L4_Ck_VBUS covers Ck21.1/Rk04.1 (X>=82.05 in south half) & Qk03..Jk01 (X>=84.0 in north half)
            vb_x_sw = round(r01_1_rect[2] + 0.25, 2)  # ~82.08, strictly clear of Rk01!
            vb_x_nw = round(q_3[0] - 1.20, 2)
            vb_y_mid = round(r04_1[1] + 0.90, 2)
            if k == 1:
                # Chamfer top-right away from M3_TR (95.5, 95.5) keeping >= 4.20 mm clearance
                vb_poly = [
                    (vb_x_sw, round(yc - 4.20, 2)),
                    (round(j_a9[0] + 1.20, 2), round(yc - 4.20, 2)),
                    (round(j_a9[0] + 1.20, 2), 91.25),
                    (91.20, 91.25),
                    (91.20, round(q_3[1] + 1.40, 2)),
                    (vb_x_nw, round(q_3[1] + 1.40, 2)),
                    (vb_x_nw, vb_y_mid),
                    (vb_x_sw, vb_y_mid),
                    (vb_x_sw, round(yc - 4.20, 2)),
                ]
            else:
                vb_poly = [
                    (vb_x_sw, round(yc - 4.20, 2)),
                    (round(j_a9[0] + 1.20, 2), round(yc - 4.20, 2)),
                    (round(j_a9[0] + 1.20, 2), round(q_3[1] + 1.40, 2)),
                    (vb_x_nw, round(q_3[1] + 1.40, 2)),
                    (vb_x_nw, vb_y_mid),
                    (vb_x_sw, vb_y_mid),
                    (vb_x_sw, round(yc - 4.20, 2)),
                ]
            pours.append((vbus_net, L4_OUT, f"L4_{vbus_net}", 0, vb_poly))

            # >= 6 vias at Ck21.1 / Rk04.1 dropping straight into L4_Ck_VBUS (avoids crossing Ck_CSN on L1!)
            c21_v_cnt = 0
            for vx in (round(c21_1[0] - 0.80, 2), round(c21_1[0], 2)):
                for vy in (round(c21_1[1], 2), round(0.5 * (c21_1[1] + r04_1[1]), 2), round(r04_1[1], 2)):
                    if add_via(vbus_net, vx, vy, 0.25, 0.50, tag=f"{vbus_net}_c21"):
                        if abs(vx - c21_1[0]) > 0.1:
                            add_track(vbus_net, L1_TOP, vx, vy, c21_1[0], vy, 0.45)
                        c21_v_cnt += 1
            assert c21_v_cnt >= 6, f"{vbus_net} C21/R04 only {c21_v_cnt} vias"

            # >= 6 vias at Qk03.1..3
            q3_v_cnt = 0
            for vx in (q_3[0], q_2[0], q_1[0]):
                for vy in (round(q_2[1], 2), round(q_2[1] + 0.72, 2)):
                    if add_via(vbus_net, vx, vy, 0.30, 0.60, tag=f"{vbus_net}_q3"):
                        add_track(vbus_net, L1_TOP, vx, q_2[1], vx, vy, 0.75)
                        q3_v_cnt += 1
            assert q3_v_cnt >= 6, f"{vbus_net} Q3 only {q3_v_cnt} vias"

            # Jk01 top VBUS bar (A4/A9) + 6 vias; bottom B9/B4 fan out LEFT & RIGHT without blocking B7/B6/B5 (DM/DP/CC2)!
            y_t1 = round(yc + 2.85, 2)
            y_t2 = round(yc + 3.65, 2)
            add_track(vbus_net, L1_TOP, j_a4[0], j_a4[1], j_a4[0], y_t1, 0.30)
            add_track(vbus_net, L1_TOP, j_a9[0], j_a9[1], j_a9[0], y_t1, 0.30)
            add_track(vbus_net, L1_TOP, j_a4[0], y_t1, j_a9[0], y_t1, 0.80)
            for vx in (j_a4[0], 0.5 * (j_a4[0] + j_a9[0]), j_a9[0]):
                add_via(vbus_net, vx, y_t1, 0.30, 0.60, tag=f"j{k}_vb_t1", must=True)
                if add_via(vbus_net, vx, y_t2, 0.30, 0.60, tag=f"j{k}_vb_t2"):
                    add_track(vbus_net, L1_TOP, vx, y_t1, vx, y_t2, 0.65)
            # B9 -> left into Dk01 center gap; B4 -> right into Dk02 center gap (keeps DP/DM/CC2 completely open!)
            d1_cx = placed[f"D{k}01"]["x_mm"]
            d2_cx = placed[f"D{k}02"]["x_mm"]
            v_b9 = add_via_near(vbus_net, d1_cx, round(yc - 2.55, 2), [(0.0, 0.0), (-0.15, 0.1)], 0.25, 0.50, tag=f"j{k}_b9", connect_l1_w=0.0)
            v_b4 = add_via_near(vbus_net, d2_cx, round(yc - 2.55, 2), [(0.0, 0.0), (0.15, 0.1)], 0.25, 0.50, tag=f"j{k}_b4", connect_l1_w=0.0)
            assert v_b9 and v_b4
            add_poly_135(vbus_net, L1_TOP, [j_b9, (j_b9[0], round(v_b9[1] + abs(j_b9[0] - v_b9[0]), 3)), v_b9], 0.25, chamfer=0.20)
            add_poly_135(vbus_net, L1_TOP, [j_b4, (j_b4[0], round(v_b4[1] + abs(v_b4[0] - j_b4[0]), 3)), v_b4], 0.25, chamfer=0.20)
        else:
            c19_1 = pin_xy(placed, f"C{k}19", "1")
            j_1 = pin_xy(placed, f"J{k}01", "1")
            vb_x0 = round(q_1[0] - 2.0, 2)
            vb_x1 = round(j_1[0] + 1.6, 2)
            vb_y0 = round(c19_1[1] - 1.0, 2)
            vb_y1 = round(q_2[1] + 2.2, 2)
            if k == 6:
                # Chamfer bottom-right away from M3 (95.5, 4.5) keeping >= 4.20 mm clearance
                vb_poly = [
                    (vb_x0, vb_y0), (91.20, vb_y0), (91.20, 8.70), (vb_x1, 8.70),
                    (vb_x1, vb_y1), (vb_x0, vb_y1), (vb_x0, vb_y0),
                ]
            else:
                vb_poly = rect_pts(vb_x0, vb_y0, vb_x1, vb_y1)
            pours.append((vbus_net, L4_OUT, f"L4_{vbus_net}", 0, vb_poly))

            # >= 6 vias at Qk04.1..3
            q4_v_cnt = 0
            for vy in (q_1[1], q_2[1], q_3[1]):
                for vx in (round(q_1[0], 2), round(q_1[0] + 0.80, 2)):
                    if add_via(vbus_net, vx, vy, 0.30, 0.60, tag=f"{vbus_net}_q4"):
                        add_track(vbus_net, L1_TOP, q_1[0], vy, vx, vy, 0.75)
                        q4_v_cnt += 1
            assert q4_v_cnt >= 6

            # Ck19.1 <-> Jk01.1 (L1 + >= 6 vias merged cluster!)
            add_hv45(vbus_net, L1_TOP, c19_1[0], c19_1[1], j_1[0], j_1[1], 1.50, axial_first=True)
            j_vb_cnt = 0
            for vx, vy in [
                (j_1[0] - 1.4, j_1[1]), (j_1[0] - 1.4, j_1[1] - 1.2), (j_1[0] - 1.4, j_1[1] + 1.2),
                (j_1[0] - 2.2, j_1[1] - 0.6), (j_1[0] - 2.2, j_1[1] + 0.6),
                (j_1[0], j_1[1] - 1.6), (c19_1[0] + 1.0, c19_1[1]), (c19_1[0] + 1.8, c19_1[1] + 0.8),
            ]:
                if add_via(vbus_net, vx, vy, 0.30, 0.60, tag=f"j{k}_vb"):
                    ref = c19_1 if vx < j_1[0] - 2.8 else j_1
                    add_hv45(vbus_net, L1_TOP, vx, vy, ref[0], ref[1], 0.65)
                    j_vb_cnt += 1
            assert j_vb_cnt >= 6

    # =========================================================================
    # 6. HIGH-CURRENT GND VIA ARRAYS, BUCK HF INPUT LOOP & SMD GND STITCHING
    # =========================================================================
    # 6A. QFN EPAD 2x2 arrays inside U101..U601 and U701
    for udes in ["U101", "U201", "U301", "U401", "U501", "U601", "U701"]:
        ep_num = "33" if udes in ("U101", "U201", "U301", "U401") else ("29" if udes in ("U501", "U601") else "9")
        ux, uy = pin_xy(placed, udes, ep_num)
        for dx, dy in [(-0.6, -0.6), (0.6, -0.6), (-0.6, 0.6), (0.6, 0.6)]:
            add_via("GND", ux + dx, uy + dy, 0.30, 0.55, tag=f"{udes}_ep")

    # 6B. High-current GND pins: D1401.2 (Anode at rot=180), J1401.4 (>= 14 vias), J501/J601.4 (>= 6 vias), 14 TH caps (>= 4 vias)
    d14_2 = pin_xy(placed, "D1401", "2")
    add_track("GND", L1_TOP, d14_2[0], d14_2[1] - 0.9, d14_2[0], d14_2[1] + 0.9, 1.4)
    for dx, dy in [(-0.7, -0.7), (0.7, -0.7), (-0.7, 0.7), (0.7, 0.7)]:
        if add_via("GND", d14_2[0] + dx, d14_2[1] + dy, 0.30, 0.60, tag="d1401_g"):
            add_hv45("GND", L1_TOP, d14_2[0], d14_2[1], d14_2[0] + dx, d14_2[1] + dy, 0.6)

    # J1401.4 (15.4, 53.6): non-crossing orthogonal GND bus grid (0 crossing diagonals -> 0 JLCEDA snapped oblique segs!)
    j14_4_vias = 0
    x_l1 = round(j14_4[0] - 3.2, 3)
    x_l2 = round(j14_4[0] - 2.3, 3)
    x_bl = round(j14_4[0] - 1.6, 3)
    y_t1 = round(j14_4[1] + 2.5, 3)
    y_t2 = round(j14_4[1] + 3.25, 3)
    j14_4_cands = [
        (x_l1, round(j14_4[1] - 1.6, 3)), (x_l1, round(j14_4[1] - 0.5, 3)),
        (x_l1, round(j14_4[1] + 0.6, 3)), (x_l1, round(j14_4[1] + 1.6, 3)),
        (x_l2, round(j14_4[1] - 2.0, 3)), (x_l2, round(j14_4[1] - 0.9, 3)),
        (x_l2, round(j14_4[1] + 0.2, 3)), (x_l2, round(j14_4[1] + 1.3, 3)), (x_l2, round(j14_4[1] + 2.3, 3)),
        (round(j14_4[0] - 1.4, 3), y_t1), (round(j14_4[0] - 0.4, 3), y_t1),
        (round(j14_4[0] + 0.6, 3), y_t1), (round(j14_4[0] + 1.4, 3), y_t1),
        (round(j14_4[0] - 1.0, 3), y_t2), (round(j14_4[0], 3), y_t2), (round(j14_4[0] + 1.0, 3), y_t2),
        (x_bl, round(j14_4[1] - 2.2, 3)),
    ]
    for vx, vy in j14_4_cands:
        if add_via("GND", vx, vy, 0.30, 0.60, tag="j1401_4g"):
            j14_4_vias += 1
    assert j14_4_vias >= 14, f"J1401.4 needs >= 14 GND vias, got {j14_4_vias}"
    # Clean orthogonal T-junction bus bars linking all 17 vias straight to J1401.4 pad
    add_track("GND", L1_TOP, x_l1, round(j14_4[1] - 1.6, 3), x_l1, round(j14_4[1] + 1.6, 3), 1.50)
    add_track("GND", L1_TOP, x_l2, round(j14_4[1] - 2.0, 3), x_l2, round(j14_4[1] + 2.3, 3), 1.50)
    add_track("GND", L1_TOP, x_l1, j14_4[1], j14_4[0], j14_4[1], 2.00)
    add_track("GND", L1_TOP, x_bl, round(j14_4[1] - 2.2, 3), x_bl, j14_4[1], 1.20)
    add_track("GND", L1_TOP, round(j14_4[0] - 1.4, 3), y_t1, round(j14_4[0] + 1.4, 3), y_t1, 1.50)
    add_track("GND", L1_TOP, round(j14_4[0] - 1.0, 3), y_t2, round(j14_4[0] + 1.0, 3), y_t2, 1.20)
    add_track("GND", L1_TOP, j14_4[0], j14_4[1], j14_4[0], y_t2, 2.00)

    # J501.4 & J601.4 (>= 6 GND vias within 3.5 mm + L1 1.4 mm copper bar)
    for jdes in ["J501", "J601"]:
        j_g4 = pin_xy(placed, jdes, "4")
        j_g5 = pin_xy(placed, jdes, "5")
        j_g6 = pin_xy(placed, jdes, "6")
        jv_cnt = 0
        for vx, vy in [
            (j_g4[0] + 1.6, j_g4[1] - 1.1), (j_g4[0] + 1.6, j_g4[1]), (j_g4[0] + 1.6, j_g4[1] + 1.1),
            (j_g4[0] + 2.6, j_g4[1] - 1.1), (j_g4[0] + 2.6, j_g4[1]), (j_g4[0] + 2.6, j_g4[1] + 1.1),
            (j_g4[0], j_g4[1] + 2.0), (j_g4[0] - 1.1, j_g4[1] + 2.0),
        ]:
            if add_via("GND", vx, vy, 0.30, 0.60, tag=f"{jdes}_4g"):
                add_hv45("GND", L1_TOP, j_g4[0], j_g4[1], vx, vy, 1.40)
                jv_cnt += 1
        assert jv_cnt >= 6, f"{jdes}.4 needs >= 6 GND vias, got {jv_cnt}"
        # Also stitch J501.5/6 & J601.5/6 mounting lugs
        for jg, sgn in [(j_g5, 1.0), (j_g6, -1.0)]:
            for dx, dy in [(1.1, 0.0), (1.1, sgn * 1.1), (-1.1, sgn * 0.8)]:
                if add_via("GND", jg[0] + dx, jg[1] + dy, 0.30, 0.60, tag=f"{jdes}_lug"):
                    add_hv45("GND", L1_TOP, jg[0], jg[1], jg[0] + dx, jg[1] + dy, 0.80)

    # All 14 TH GND caps (C1404, C1405, C101..C601, C106..C606): >= 4 GND vias within 3.5 mm + L1 >= 0.85 mm copper
    th_caps = ["C1404", "C1405"] + [f"C{k}01" for k in range(1, 7)] + [f"C{k}06" for k in range(1, 7)]
    for cdes in th_caps:
        cx, cy = pin_xy(placed, cdes, "2")
        cv_cnt = 0
        is_out_cap = cdes.endswith("06")
        offsets = (
            [(-1.20, -1.35), (-1.20, 1.35), (1.15, -1.35), (1.15, 1.35), (0.0, -1.45), (0.0, 1.45)]
            if is_out_cap else
            [(0.0, -1.75), (0.0, 1.75), (-1.55, -1.25), (-1.55, 1.25), (1.55, -1.25), (1.55, 1.25), (1.95, 0.0), (-1.95, 0.0)]
        )
        for dx, dy in offsets:
            if add_via("GND", cx + dx, cy + dy, 0.30, 0.60, tag=f"{cdes}_2g"):
                add_hv45("GND", L1_TOP, cx, cy, cx + dx, cy + dy, 0.90 if is_out_cap else 1.20)
                cv_cnt += 1
                if cv_cnt >= 6:
                    break
        assert cv_cnt >= 4, f"{cdes}.2 only placed {cv_cnt} GND vias"

    # 6C. Buck HF Input Loop GND: Qk02.1..3 + Ck05.2 (>= 8 tight GND vias) + Ck03.2/Ck04.2 (6 vias each)
    for k in range(1, 7):
        q2_1 = pin_xy(placed, f"Q{k}02", "1")
        q2_2 = pin_xy(placed, f"Q{k}02", "2")
        q2_3 = pin_xy(placed, f"Q{k}02", "3")
        c05_2 = pin_xy(placed, f"C{k}05", "2")
        c03_2 = pin_xy(placed, f"C{k}03", "2")
        c04_2 = pin_xy(placed, f"C{k}04", "2")

        # Offset vertical bar +0.15mm right so vias at -0.45mm inside pads 1-3 never touch track centerline!
        add_track("GND", L1_TOP, q2_1[0] + 0.15, q2_1[1], q2_3[0] + 0.15, q2_3[1], 0.90)
        # Direct fat L1 bar connecting Ck03.2 <-> Qk02.1 and Ck05.2 <-> Qk02.2 for ~2.2mm HF return loop
        add_hv45("GND", L1_TOP, c03_2[0], c03_2[1], q2_1[0] + 0.15, q2_1[1], 1.50, axial_first=True)
        add_track("GND", L1_TOP, c05_2[0], c05_2[1], q2_2[0] + 0.15, c05_2[1], 1.35)

        q2_g_cnt = 0
        for qp in (q2_1, q2_2, q2_3):
            if add_via("GND", qp[0] - 0.45, qp[1], 0.30, 0.60, tag=f"Q{k}02_g_in"):
                q2_g_cnt += 1
        # Tight GND vias around Ck05.2 & Qk02.1..3
        for vx, vy in [
            (c05_2[0], c05_2[1]), (c05_2[0], c05_2[1] + 1.05), (c05_2[0], c05_2[1] + 2.10),
            (c05_2[0] + 0.60, c05_2[1] - 0.50), (c05_2[0] + 0.80, c05_2[1] + 2.60),
            (q2_1[0] + 0.15, q2_1[1] + 1.05), (q2_1[0] - 0.90, q2_1[1] + 0.85),
            (q2_1[0] + 0.45, q2_1[1] - 0.50),
        ]:
            if add_via("GND", vx, vy, 0.30, 0.60, tag=f"Q{k}02_g_hf"):
                if math.hypot(vx - c05_2[0], vy - c05_2[1]) > 0.1:
                    add_hv45("GND", L1_TOP, c05_2[0], c05_2[1], vx, vy, 0.55)
                q2_g_cnt += 1
        assert q2_g_cnt >= 8, f"Q{k}02/C{k}05 HF GND loop needs >= 8 vias, got {q2_g_cnt}"

        # Tight GND via arrays in Ck03.2 and Ck04.2
        for cap_g, ctag in [(c03_2, f"C{k}03_2"), (c04_2, f"C{k}04_2")]:
            for dx in (-0.40, 0.40):
                for dy in (-0.90, 0.0, 0.90):
                    add_via("GND", cap_g[0] + dx, cap_g[1] + dy, 0.30, 0.60, tag=ctag)

        # Dual tight GND vias at Ck23.2 (clear of Qk01/Lk01.1 & lower SW branch y_sw_lo)
        c23_2 = pin_xy(placed, f"C{k}23", "2")
        snub_g_vias = 0
        for dx in (-0.36, 0.36):
            vx_g = round(c23_2[0] + dx, 3)
            vy_g = round(c23_2[1], 3)
            if add_via("GND", vx_g, vy_g, 0.25, 0.50, tag=f"C{k}23_2"):
                add_track("GND", L1_TOP, c23_2[0], c23_2[1], vx_g, vy_g, 0.45)
                snub_g_vias += 1
        assert snub_g_vias >= 2, f"C{k}23.2 needs >= 2 GND vias, got {snub_g_vias}"

    # 6D. All remaining SMD GND pins (off-pad preferred for 0805 passives, strictly H/V/45deg!)
    offpad_offsets = []
    for rad_step in [0.95, 1.15, 1.45, 1.80, 2.20, 2.70]:
        for ang_deg in [90, 270, 180, 45, 135, 225, 315, 0]:
            ar = math.radians(ang_deg)
            offpad_offsets.append((round(rad_step * math.cos(ar), 2), round(rad_step * math.sin(ar), 2)))
    cand_offsets = [(0.0, 0.0)] + offpad_offsets
    cand_offsets_0805 = offpad_offsets + [(0.0, 0.0)]

    skip_gnd = {
        ("U101", "33"), ("U201", "33"), ("U301", "33"), ("U401", "33"),
        ("U501", "29"), ("U601", "29"), ("U701", "9"), ("D1401", "2"),
    }
    for k in range(1, 7):
        for pn in ("1", "2", "3"):
            skip_gnd.add((f"Q{k}02", pn))
        skip_gnd.add((f"C{k}05", "2"))
        skip_gnd.add((f"C{k}03", "2"))
        skip_gnd.add((f"C{k}04", "2"))
        skip_gnd.add((f"C{k}23", "2"))

    unconnected_gnd = []
    for des, info in sorted(placed.items()):
        for p in info["pins"]:
            if p["net"] != "GND" or p["layer"] == 12:
                continue
            pnum = str(p["num"])
            if (des, pnum) in skip_gnd:
                continue

            px, py = p["x_mm"], p["y_mm"]
            if des in ("J101", "J201", "J301", "J401") and pnum in ("A1", "A12", "B12", "B1"):
                sx = placed[des]["x_mm"] + (-4.0 if pnum in ("A1", "B12") else 4.0)
                sy = placed[des]["y_mm"] + (1.43 if pnum in ("A1", "A12") else -1.43)
                add_hv45("GND", L1_TOP, px, py, sx, sy, 0.35, axial_first=False)
                continue

            # Dynamic inward EPAD connection for U501/U601 peripheral GND pins (13, 26) and U701.1
            if des in ("U501", "U601") and pnum in ("13", "26"):
                ep_x, ep_y = pin_xy(placed, des, "29")
                if abs(py - ep_y) >= abs(px - ep_x):
                    add_track("GND", L1_TOP, px, py, px, ep_y, 0.20)
                else:
                    add_track("GND", L1_TOP, px, py, ep_x, py, 0.20)
                continue
            if des == "U701" and pnum == "1":
                add_via("GND", px, py, 0.25, 0.50, tag="U701.1_in", must=True)
                continue

            is_0805 = info.get("fp") in ("C0805", "R0805")
            offsets_use = cand_offsets_0805 if is_0805 else cand_offsets
            placed_v = add_via_near("GND", px, py, offsets_use, 0.30, 0.60, tag=f"{des}.{pnum}", connect_l1_w=0.35)
            if not placed_v:
                placed_v = add_via_near("GND", px, py, offsets_use, 0.25, 0.50, tag=f"{des}.{pnum}_sm", connect_l1_w=0.30)
            if not placed_v:
                unconnected_gnd.append((des, pnum, px, py))

    # 6E. Perimeter GND stitching grid (~7mm pitch, strictly outside M3 keepout)
    stitch_pts = []
    for x in range(10, 92, 7):
        stitch_pts.append((float(x), 1.6))
        stitch_pts.append((float(x), 98.4))
    for y in range(10, 92, 7):
        stitch_pts.append((1.6, float(y)))
    for vx, vy in stitch_pts:
        add_via("GND", vx, vy, 0.30, 0.60, tag="stitch")

    # =========================================================================
    # 7. MANDATORY PYTHON PRE-FLIGHT VALIDATOR
    # =========================================================================
    track_violations = []
    for net, layer, x1, y1, x2, y2, w in tracks:
        hw = w / 2.0
        for mx, my in M3_CENTERS:
            if dist_seg_to_point(x1, y1, x2, y2, mx, my) - hw < 4.00:
                track_violations.append((net, layer, (x1, y1, x2, y2, w), f"M3({mx},{my})", 0.0))
        for des, num, pnet, player, rect in pads:
            if pnet == net:
                continue
            if layer != L1_TOP and player == 1:
                continue
            d = dist_seg_to_rect(x1, y1, x2, y2, rect) - hw
            if d < 0.16:
                track_violations.append((net, layer, (x1, y1, x2, y2, w), f"{des}.{num}({pnet})", round(d, 3)))
        for lbl, hnet, hx, hy, hr in holes:
            if hnet == net:
                continue
            d = dist_seg_to_point(x1, y1, x2, y2, hx, hy) - hw - hr
            if d < 0.16:
                track_violations.append((net, layer, (x1, y1, x2, y2, w), f"HOLE:{lbl}", round(d, 3)))
        for vnet, vx, vy, vdrill, vdia, tg in vias:
            if vnet == net:
                continue
            d_pad = dist_seg_to_point(x1, y1, x2, y2, vx, vy) - hw - vdia / 2.0
            d_hole = dist_seg_to_point(x1, y1, x2, y2, vx, vy) - hw - vdrill / 2.0
            if d_pad < 0.18 or d_hole < 0.25:
                track_violations.append((net, layer, (x1, y1, x2, y2, w), f"VIA:{tg}({vnet})", round(min(d_pad, d_hole), 3)))
        if w > 2.50:
            track_violations.append((net, layer, (x1, y1, x2, y2, w), "MAX_WIDTH>2.50", w))

    for i_t in range(len(tracks)):
        n1, l1, ax, ay, bx, by, w1 = tracks[i_t]
        for j_t in range(i_t + 1, len(tracks)):
            n2, l2, cx, cy, dx, dy, w2 = tracks[j_t]
            if l1 != l2 or n1 == n2:
                continue
            if max(ax, bx) + (w1 + w2) / 2.0 + 0.15 < min(cx, dx) or max(cx, dx) + (w1 + w2) / 2.0 + 0.15 < min(ax, bx):
                continue
            if max(ay, by) + (w1 + w2) / 2.0 + 0.15 < min(cy, dy) or max(cy, dy) + (w1 + w2) / 2.0 + 0.15 < min(ay, by):
                continue
            d = dist_seg_to_seg(ax, ay, bx, by, cx, cy, dx, dy) - (w1 + w2) / 2.0
            if d < 0.12:
                track_violations.append((n1, l1, (ax, ay, bx, by, w1), f"TRK:{n2}({cx},{cy}->{dx},{dy})", round(d, 3)))

    pad_centers_by_net = set()
    via_centers_by_net = {(n, vx, vy) for n, vx, vy, _, _, _ in vias}
    for info in placed.values():
        for p in info["pins"]:
            pad_centers_by_net.add((p["net"], round(p["x_mm"], 2), round(p["y_mm"], 2)))

    oblique_segs = []
    bad_bends = []
    adj = {}
    for net, lay, x1, y1, x2, y2, w in tracks:
        ang = abs(math.degrees(math.atan2(y2 - y1, x2 - x1))) % 45.0
        err_45 = min(ang, 45.0 - ang)
        if err_45 > 1.2:
            oblique_segs.append((net, lay, (x1, y1, x2, y2), round(err_45, 2)))
        adj.setdefault((net, lay, x1, y1), []).append((x2 - x1, y2 - y1))
        adj.setdefault((net, lay, x2, y2), []).append((x1 - x2, y1 - y2))

    for (net, lay, vx, vy), vecs in adj.items():
        if len(vecs) == 2:
            if any(math.hypot(vx - px, vy - py) < 0.15 for pn, px, py in pad_centers_by_net if pn == net):
                continue
            if any(math.hypot(vx - ux, vy - uy) < 0.05 for un, ux, uy in via_centers_by_net if un == net):
                continue
            u, v = vecs
            lu, lv = math.hypot(*u), math.hypot(*v)
            if lu > 0.05 and lv > 0.05:
                dot = (u[0] * v[0] + u[1] * v[1]) / (lu * lv)
                if dot > -0.55:
                    ang_deg = round(math.degrees(math.acos(max(-1.0, min(1.0, dot)))), 1)
                    bad_bends.append((net, lay, (vx, vy), ang_deg))

    print(f"Tracks: {len(tracks)}, Vias: {len(vias)}, Pours: {len(pours)}")
    print(f"MAIN_IN_RAW vias: {main_raw_vias}, BUS_32V_FUSED corridor vias: {corridor_vias}")
    print(f"Unconnected SMD GND pins: {len(unconnected_gnd)} -> {unconnected_gnd}")
    print(f"Pre-flight Track violations (<0.16mm): {len(track_violations)}")
    print(f"Geometry Self-Check -> Oblique segs: {len(oblique_segs)}, Bad deg-2 bends: {len(bad_bends)}")
    for ob in oblique_segs[:10]:
        print("  OBL:", ob)
    for bb in bad_bends[:10]:
        print("  BEND:", bb)
    for tv in track_violations[:20]:
        print("  TV:", tv)
    assert len(unconnected_gnd) == 0, f"Unconnected GND pins: {unconnected_gnd}"
    assert len(track_violations) == 0, "Track clearance violations found!"
    assert len(oblique_segs) == 0 and len(bad_bends) == 0, "Power geometry rules violated!"

    manifest = {
        "counts": {"tracks": len(tracks), "vias": len(vias), "pours": len(pours)},
        "summary": {
            "main_in_raw_vias": main_raw_vias,
            "bus32v_corridor_vias": corridor_vias,
            "bus32v_corridor_x_mm": [corr_x0, corr_x1],
            "j1401_4_gnd_vias": j14_4_vias,
        },
        "pours": [{"net": n, "layer": l, "name": nm, "prio": pr, "pts_mm": pts} for n, l, nm, pr, pts in pours],
        "tracks": [{"net": n, "layer": l, "x1": x1, "y1": y1, "x2": x2, "y2": y2, "w": w} for n, l, x1, y1, x2, y2, w in tracks],
        "vias": [{"net": n, "x": x, "y": y, "drill": dr, "dia": di, "tag": tg} for n, x, y, dr, di, tg in vias],
    }
    OUT_MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    js_pours_fmt = []
    for n, l, nm, pr, pts in pours:
        arr = [to_mil(pts[0][0]), to_mil(pts[0][1]), "L"]
        for px, py in pts[1:]:
            arr.extend([to_mil(px), to_mil(py)])
        js_pours_fmt.append([n, l, nm, pr, arr])

    js_tracks = [
        [n, l, to_mil(x1), to_mil(y1), to_mil(x2), to_mil(y2), to_mil(w)]
        for n, l, x1, y1, x2, y2, w in tracks
    ]
    js_vias = [
        [n, to_mil(x), to_mil(y), to_mil(dr), to_mil(di)]
        for n, x, y, dr, di, _ in vias
    ]

    js_code = f"""const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const pcbUuid = '79e1dd1d493ba9a1';
await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(1000);

// Idempotent reset: delete POURED fills BEFORE deleting POURs so JLCEDA does not leak new orphan POURED records
const COPPER = new Set([1, 2, 15, 16, 17, 18]);
let deletedPoured = 0;
try {{
  const oldPouredIds = await eda.pcb_PrimitivePoured.getAllPrimitiveId();
  if (Array.isArray(oldPouredIds) && oldPouredIds.length) {{
    await eda.pcb_PrimitivePoured.delete(oldPouredIds);
    deletedPoured = oldPouredIds.length;
  }}
}} catch (e) {{
  // Non-fatal if beta API unavailable
}}
const oldPours = (await eda.pcb_PrimitivePour.getAll()).map((x) => x.getState_PrimitiveId());
if (oldPours.length) await eda.pcb_PrimitivePour.delete(oldPours);
const oldLines = (await eda.pcb_PrimitiveLine.getAll()).filter((x) => COPPER.has(x.getState_Layer())).map((x) => x.getState_PrimitiveId());
if (oldLines.length) await eda.pcb_PrimitiveLine.delete(oldLines);
const oldVias = (await eda.pcb_PrimitiveVia.getAll()).map((x) => x.getState_PrimitiveId());
if (oldVias.length) await eda.pcb_PrimitiveVia.delete(oldVias);

const POURS = {json.dumps(js_pours_fmt, separators=(',', ':'))};
const TRACKS = {json.dumps(js_tracks, separators=(',', ':'))};
const VIAS = {json.dumps(js_vias, separators=(',', ':'))};

let pourOk = 0, trackOk = 0, viaOk = 0;
const errors = [];

for (const [net, layer, name, prio, polyArr] of POURS) {{
  try {{
    const poly = eda.pcb_MathPolygon.createPolygon(polyArr);
    await eda.pcb_PrimitivePour.create(net, layer, poly, 'solid', false, name, prio, 10, false);
    pourOk++;
  }} catch (e) {{
    errors.push({{ type: 'pour', net, layer, name, err: String(e) }});
  }}
}}

for (const [net, x, y, dr, di] of VIAS) {{
  try {{
    await eda.pcb_PrimitiveVia.create(net, x, y, dr, di);
    viaOk++;
  }} catch (e) {{
    errors.push({{ type: 'via', net, x, y, err: String(e) }});
  }}
}}

for (const [net, layer, x1, y1, x2, y2, w] of TRACKS) {{
  try {{
    await eda.pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, w, false);
    trackOk++;
  }} catch (e) {{
    errors.push({{ type: 'track', net, layer, x1, y1, x2, y2, err: String(e) }});
  }}
}}

const pouredList = await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
await sleep(1500);
const saved = await eda.pcb_Document.save();
await sleep(1000);

const drcRes = await eda.pcb_Drc.checkDetailed({{ includeGroups: true }});
const strictRes = await eda.pcb_Drc.check(true, false, true);
const ratlines = await eda.pcb_Document.getRatlines();
const groupCounts = {{}};
for (const g of (drcRes?.groups || [])) {{
  groupCounts[g.name] = g.count;
}}
const unroutedNets = [...new Set((ratlines?.items || []).map((r) => r.net))];

return {{
  deletedPours: oldPours.length,
  deletedPoured,
  deletedLines: oldLines.length,
  deletedVias: oldVias.length,
  pourOk, trackOk, viaOk,
  errorsCount: errors.length,
  errors: errors.slice(0, 10),
  rebuiltGroups: Array.isArray(pouredList) ? pouredList.length : null,
  saved,
  strictPass: strictRes,
  ratlineTotal: ratlines?.total ?? (ratlines?.items?.length ?? null),
  groupCounts,
  nonConnViolations: (drcRes?.violations || []).filter((v) => v.errorType !== 'No Connection').slice(0, 20),
  unroutedNetsCount: unroutedNets.length,
  unroutedNets,
}};
"""
    OUT_JS.write_text(js_code, encoding="utf-8")
    print(f"Generated {OUT_JS} and {OUT_MANIFEST}")


if __name__ == "__main__":
    main()
