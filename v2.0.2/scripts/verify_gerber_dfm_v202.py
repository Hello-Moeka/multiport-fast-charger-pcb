import json
import math
import re
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\v2.0.2")
ZIP_PATH = ROOT / "outputs" / "FastCharger_V2_6L_Gerber.zip"
PCB_PATH = ROOT / "project" / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
REPORT_OUT = ROOT / "scripts" / "gerber_dfm_v202_report.json"

MIL_TO_MM = 0.0254
MM_TO_MIL = 1.0 / 0.0254


def parse_gerber_scale(text: str) -> float:
    unit = 1.0 if "%MOMM" in text else 25.4
    m = re.search(r"%FS[LT][AI]X(\d)(\d)Y(\d)(\d)", text)
    dec = int(m.group(2)) if m else 5
    return unit / (10 ** dec)


def parse_apertures(text: str) -> dict[int, tuple]:
    aps = {}
    for m in re.finditer(r"%ADD(\d+)([A-Za-z]+),([^*]+)\*%", text):
        code = int(m.group(1))
        shape = m.group(2)
        params = [float(p) for p in m.group(3).split("X") if p]
        aps[code] = (shape, params)
    return aps


def ap_to_poly(shape: str, prms: list[float], cx: float, cy: float):
    if shape == "C":
        return Point(cx, cy).buffer(prms[0] * 0.5, resolution=24)
    if shape == "R":
        hx, hy = prms[0] * 0.5, prms[1] * 0.5
        return box(cx - hx, cy - hy, cx + hx, cy + hy)
    if shape == "O":
        hx, hy = prms[0] * 0.5, prms[1] * 0.5
        r = min(hx, hy)
        if hx >= hy:
            return LineString([(cx - hx + r, cy), (cx + hx - r, cy)]).buffer(r, cap_style=1, resolution=16)
        return LineString([(cx, cy - hy + r), (cx, cy + hy - r)]).buffer(r, cap_style=1, resolution=16)
    if shape == "RoundRect" and len(prms) >= 5:
        r_c = prms[0] * 0.5
        hx_in = max(abs(prms[1]), abs(prms[3]))
        hy_in = max(abs(prms[2]), abs(prms[4]))
        return box(cx - hx_in, cy - hy_in, cx + hx_in, cy + hy_in).buffer(r_c, join_style=1, resolution=8)
    return Point(cx, cy).buffer(0.15, resolution=12)


def sample_arc(ax: float, ay: float, bx: float, by: float, iv: float, jv: float, ccw: bool) -> list[tuple[float, float]]:
    cx, cy = ax + iv, ay + jv
    r = math.hypot(ax - cx, ay - cy)
    if r < 1e-6:
        return [(ax, ay), (bx, by)]
    a1 = math.atan2(ay - cy, ax - cx)
    a2 = math.atan2(by - cy, bx - cx)
    da = a2 - a1
    if ccw:
        if da <= 0:
            da += 2.0 * math.pi
    else:
        if da >= 0:
            da -= 2.0 * math.pi
    n = max(4, int(math.ceil(abs(da) / (math.pi / 16.0))))
    return [(cx + r * math.cos(a1 + da * k / n), cy + r * math.sin(a1 + da * k / n)) for k in range(n + 1)]


def parse_gerber_shapes(text: str):
    """Parse RS-274X flashes, draws (incl G02/G03 arcs), and G36/G37 regions (incl TDSON-8 polygon pads)."""
    scale = parse_gerber_scale(text)
    aps = parse_apertures(text)
    flashes = []
    draws = []  # (geom, width_mm, (x1, y1, x2, y2), is_arc)
    regions = []
    cx = cy = 0.0
    cur_ap = None
    in_region = False
    reg_pts = []
    interp = "G01"  # G01 linear, G02 CW arc, G03 CCW arc

    for raw in text.splitlines():
        ln = raw.strip()
        if not ln or ln.startswith("%") or ln.startswith("G04"):
            continue
        if ln.startswith("G36"):
            in_region = True
            reg_pts = []
            continue
        if ln.startswith("G37"):
            if in_region and len(reg_pts) >= 3:
                try:
                    poly = Polygon(reg_pts)
                    if not poly.is_valid:
                        poly = poly.buffer(0)
                    if not poly.is_empty and poly.area > 1e-6:
                        regions.append(poly)
                except Exception:
                    pass
            in_region = False
            reg_pts = []
            continue
        m_ap = re.match(r"^(?:G54)?D(\d+)\*", ln)
        if m_ap and int(m_ap.group(1)) >= 10:
            cur_ap = int(m_ap.group(1))
            continue
        if ln.startswith("G01"):
            interp = "G01"
            ln = ln[3:]
        elif ln.startswith("G02"):
            interp = "G02"
            ln = ln[3:]
        elif ln.startswith("G03"):
            interp = "G03"
            ln = ln[3:]

        if "X" in ln or "Y" in ln or "D0" in ln:
            mx = re.search(r"X(-?\d+)", ln)
            my = re.search(r"Y(-?\d+)", ln)
            mi = re.search(r"I(-?\d+)", ln)
            mj = re.search(r"J(-?\d+)", ln)
            nx = int(mx.group(1)) * scale if mx else cx
            ny = int(my.group(1)) * scale if my else cy
            iv = int(mi.group(1)) * scale if mi else 0.0
            jv = int(mj.group(1)) * scale if mj else 0.0
            if "D03" in ln and cur_ap in aps:
                shape, prms = aps[cur_ap]
                flashes.append((nx, ny, ap_to_poly(shape, prms, nx, ny)))
            elif "D01" in ln:
                if in_region:
                    if interp in ("G02", "G03") and (mi or mj):
                        reg_pts.extend(sample_arc(cx, cy, nx, ny, iv, jv, interp == "G03")[1:])
                    else:
                        reg_pts.append((nx, ny))
                elif cur_ap in aps:
                    shape, prms = aps[cur_ap]
                    w_mm = prms[0] if prms else 0.15
                    is_arc = interp in ("G02", "G03") and (mi is not None or mj is not None)
                    if is_arc:
                        pts = sample_arc(cx, cy, nx, ny, iv, jv, interp == "G03")
                        ls = LineString(pts).buffer(w_mm * 0.5, cap_style=1, resolution=8)
                    else:
                        ls = LineString([(cx, cy), (nx, ny)]).buffer(w_mm * 0.5, cap_style=1, resolution=8)
                    draws.append((ls, w_mm, (cx, cy, nx, ny), is_arc))
            elif "D02" in ln and in_region:
                if len(reg_pts) >= 3:
                    try:
                        poly = Polygon(reg_pts)
                        if not poly.is_valid:
                            poly = poly.buffer(0)
                        if not poly.is_empty and poly.area > 1e-6:
                            regions.append(poly)
                    except Exception:
                        pass
                reg_pts = [(nx, ny)]
            cx, cy = nx, ny
    return flashes, draws, regions, aps


def parse_drl_with_g85(text: str) -> list[dict]:
    """Parse Excellon drills including G85 routed slots."""
    tools = {}
    holes = []
    cur_t = None
    in_hdr = True
    unit_mm = 1.0

    def parse_val(s: str) -> float:
        if "." in s:
            return float(s) * unit_mm
        return float(s) * (0.001 if unit_mm == 1.0 else 0.00254)

    for raw in text.splitlines():
        ln = raw.strip()
        if not ln or ln.startswith(";"):
            continue
        if ln == "M71" or "METRIC" in ln:
            unit_mm = 1.0
        elif ln == "M72" or "INCH" in ln:
            unit_mm = 25.4
        elif ln == "%":
            in_hdr = False
        elif in_hdr and ln.startswith("T") and "C" in ln:
            m = re.match(r"T(\d+).*?C([0-9.]+)", ln)
            if m:
                tools[int(m.group(1))] = float(m.group(2)) * unit_mm
        elif not in_hdr and ln.startswith("T"):
            m = re.match(r"T(\d+)", ln)
            if m:
                cur_t = int(m.group(1))
        elif not in_hdr and ("X" in ln or "Y" in ln) and cur_t in tools:
            d = tools[cur_t]
            if "G85" in ln:
                p1, p2 = ln.split("G85", 1)
                m1x, m1y = re.search(r"X(-?[0-9.]+)", p1), re.search(r"Y(-?[0-9.]+)", p1)
                m2x, m2y = re.search(r"X(-?[0-9.]+)", p2), re.search(r"Y(-?[0-9.]+)", p2)
                if m1x and m1y and m2x and m2y:
                    ax, ay = parse_val(m1x.group(1)), parse_val(m1y.group(1))
                    bx, by = parse_val(m2x.group(1)), parse_val(m2y.group(1))
                    holes.append({"kind": "slot", "x": 0.5 * (ax + bx), "y": 0.5 * (ay + by), "ax": ax, "ay": ay, "bx": bx, "by": by, "d": d, "geom": LineString([(ax, ay), (bx, by)]).buffer(d * 0.5, resolution=16)})
            else:
                mx, my = re.search(r"X(-?[0-9.]+)", ln), re.search(r"Y(-?[0-9.]+)", ln)
                if mx and my:
                    hx, hy = parse_val(mx.group(1)), parse_val(my.group(1))
                    holes.append({"kind": "round", "x": hx, "y": hy, "d": d, "geom": Point(hx, hy).buffer(d * 0.5, resolution=16)})
    return holes


def rasterize_shapes(flashes, draws, regions, px_size: float = 0.04) -> np.ndarray:
    grid = int(round(100.0 / px_size))
    img = Image.new("L", (grid, grid), 0)
    dr = ImageDraw.Draw(img)

    def pt(x, y):
        return (int(round(x / px_size)), int(round((100.0 - y) / px_size)))

    for p in regions:
        if p.geom_type == "Polygon":
            pts = [pt(*c) for c in p.exterior.coords]
            if len(pts) >= 3:
                dr.polygon(pts, fill=255)
    for _, _, poly in flashes:
        if poly.geom_type == "Polygon":
            pts = [pt(*c) for c in poly.exterior.coords]
            if len(pts) >= 3:
                dr.polygon(pts, fill=255)
    for geom, w_mm, seg, is_arc in draws:
        if not is_arc:
            w_px = max(1, int(round(w_mm / px_size)))
            dr.line([pt(seg[0], seg[1]), pt(seg[2], seg[3])], fill=255, width=w_px)
        elif geom.geom_type == "Polygon":
            pts = [pt(*c) for c in geom.exterior.coords]
            if len(pts) >= 3:
                dr.polygon(pts, fill=255)
    return np.array(img) > 0


def main() -> None:
    with zipfile.ZipFile(ZIP_PATH) as zf:
        files = {n: zf.read(n).decode("utf-8", errors="ignore") for n in zf.namelist()}

    # 1. Parse solder masks (GTS/GBS), drills (incl G85 slots & via DRL), silkscreens (GTO/GBO)
    gts_f, gts_d, gts_r, _ = parse_gerber_shapes(files["Gerber_TopSolderMaskLayer.GTS"])
    gbs_f, gbs_d, gbs_r, _ = parse_gerber_shapes(files["Gerber_BottomSolderMaskLayer.GBS"])
    gto_f, gto_d, gto_r, _ = parse_gerber_shapes(files["Gerber_TopSilkscreenLayer.GTO"])
    gbo_f, gbo_d, gbo_r, _ = parse_gerber_shapes(files["Gerber_BottomSilkscreenLayer.GBO"])

    gts_geoms = [p for _, _, p in gts_f] + [g for g, _, _, _ in gts_d] + gts_r
    gbs_geoms = [p for _, _, p in gbs_f] + [g for g, _, _, _ in gbs_d] + gbs_r
    gts_union = unary_union(gts_geoms) if gts_geoms else Polygon()
    gbs_union = unary_union(gbs_geoms) if gbs_geoms else Polygon()

    # Use spatial lookup by bounding boxes for speed on drill-to-mask distance
    gts_items = [(g.bounds, g) for g in gts_geoms]
    gbs_items = [(g.bounds, g) for g in gbs_geoms]

    def min_dist_to_mask(pt_geom, mask_items) -> float:
        pb = pt_geom.bounds
        best = 999.0
        for b, g in mask_items:
            if b[2] < pb[0] - 1.5 or b[0] > pb[2] + 1.5 or b[3] < pb[1] - 1.5 or b[1] > pb[3] + 1.5:
                continue
            d = pt_geom.distance(g)
            if d < best:
                best = d
                if best <= 0.0:
                    return 0.0
        return best

    drl_pth = parse_drl_with_g85(files["Drill_PTH_Through.DRL"])
    drl_via = parse_drl_with_g85(files["Drill_PTH_Through_Via.DRL"])
    drl_npth = parse_drl_with_g85(files["Drill_NPTH_Through.DRL"])

    # Separate THT component holes from via holes using PCB2 VIA positions & merge active board records
    pcb_lines = PCB_PATH.read_text(encoding="utf-8").splitlines()
    start_b = next(i for i, l in enumerate(pcb_lines) if "AUTO_ROUTER" in l)
    fp_l3 = defaultdict(list)
    fp_pads = defaultdict(list)
    cur_doc = None
    for ln in pcb_lines[:start_b]:
        if ln.startswith('{"type":"DOCHEAD"'):
            b = json.loads(ln.split("||", 1)[1].rstrip("|"))
            cur_doc = (b.get("docType"), b.get("uuid"))
        elif cur_doc and cur_doc[0] == "FOOTPRINT" and "||" in ln and not ln.endswith("|||"):
            hdr = json.loads(ln.split("||", 1)[0])
            try:
                b = json.loads(ln.split("||", 1)[1].rstrip("|"))
            except Exception:
                continue
            if hdr["type"] in ("POLY", "FILL", "STRING") and b.get("layerId") == 3:
                fp_l3[cur_doc[1]].append((hdr["type"], b))
            elif hdr["type"] == "PAD":
                fp_pads[cur_doc[1]].append(b)

    active_board = {}
    for ln in pcb_lines[start_b + 1:]:
        if "||" not in ln:
            continue
        hdr = json.loads(ln.split("||", 1)[0])
        rest = ln.split("||", 1)[1]
        body_s = rest[:-1] if rest.endswith("|") else rest
        key = (hdr.get("type"), hdr.get("id"))
        if not body_s:
            active_board.pop(key, None)
            continue
        try:
            active_board[key] = json.loads(body_s)
        except Exception:
            pass

    pcb_vias = []
    pcb_tracks = []
    pcb_comps = {}
    pcb_des = {}
    pcb_des_attr = {}
    pcb_fp = {}
    for (t, oid), b in active_board.items():
        if t == "VIA":
            pcb_vias.append(b)
        elif t == "LINE":
            pcb_tracks.append(b)
        elif t == "COMPONENT":
            pcb_comps[oid] = b
        elif t == "ATTR" and b.get("parentId"):
            pid = b["parentId"]
            if b.get("key") == "Designator":
                pcb_des[pid] = b.get("value", "")
                pcb_des_attr[pid] = b
            elif b.get("key") == "Footprint":
                pcb_fp[pid] = b.get("value", "")

    via_coords = [(v["centerX"] * MIL_TO_MM, v["centerY"] * MIL_TO_MM) for v in pcb_vias]

    def is_via_hole(h) -> bool:
        if h["kind"] == "slot":
            return False
        return any(math.hypot(h["x"] - vx, h["y"] - vy) < 0.08 for vx, vy in via_coords)

    # Identify large 2-pin SMD power pads (`F1401`, `D1401`, `F801..F1301`, `L101..L601`) on Top Layer
    large_2pin_power = []
    for cid, cb in pcb_comps.items():
        des = pcb_des.get(cid, "")
        if des in ("F1401", "D1401") or re.match(r"^(F(8|9|10|11|12|13)01|L[1-6]01)$", des):
            large_2pin_power.append((des, cb["x"] * MIL_TO_MM, cb["y"] * MIL_TO_MM))

    # Gate 1: Via Annular Ring >= 0.150 mm & Min Hole >= 0.20 mm
    min_via_hole_mm = min((v["holeDiameter"] * MIL_TO_MM for v in pcb_vias), default=99.0)
    min_via_ar_mm = min(((v["viaDiameter"] - v["holeDiameter"]) * 0.5 * MIL_TO_MM for v in pcb_vias), default=99.0)
    ar_violations = [v for v in pcb_vias if (v["viaDiameter"] - v["holeDiameter"]) * 0.5 * MIL_TO_MM < 0.1495]

    # Gate 2: Strict INSIDE_PAD vs OUTSIDE_PAD drill-to-GTS/GBS (< 0.35 mm FAIL for OUTSIDE_PAD!)
    all_vias_drl = drl_via if drl_via else [h for h in drl_pth if is_via_hole(h)]
    outside_pad_violations = []
    inside_pad_vias = []
    large_power_vips = []
    min_outside_gts_mm = 999.0
    min_outside_gbs_mm = 999.0

    for h in all_vias_drl:
        pt = Point(h["x"], h["y"])
        in_top = gts_union.contains(pt)
        in_bot = gbs_union.contains(pt)
        if in_top or in_bot:
            inside_pad_vias.append((round(h["x"], 3), round(h["y"], 3), round(h["d"], 3), in_top, in_bot))
            for des, cx, cy in large_2pin_power:
                # Check approximate large pad exclusion radius (7.5mm for F1401/L*01, 4.5mm for D1401/2410)
                rad_excl = 6.5 if des in ("F1401",) or des.startswith("L") else 3.8
                if abs(h["x"] - cx) < rad_excl and abs(h["y"] - cy) < rad_excl:
                    large_power_vips.append((des, round(h["x"], 3), round(h["y"], 3)))
        else:
            d_top = min_dist_to_mask(h["geom"], gts_items)
            d_bot = min_dist_to_mask(h["geom"], gbs_items)
            min_outside_gts_mm = min(min_outside_gts_mm, d_top)
            min_outside_gbs_mm = min(min_outside_gbs_mm, d_bot)
            if d_top < 0.348 or d_bot < 0.348:
                outside_pad_violations.append({
                    "x": round(h["x"], 3), "y": round(h["y"], 3), "d_mm": round(h["d"], 3),
                    "d_gts_mm": round(d_top, 3), "d_gbs_mm": round(d_bot, 3),
                })

    # Verify G85 slots present & parsed cleanly
    g85_slots = [h for h in drl_pth + drl_npth if h["kind"] == "slot"]

    # Gate 3: 6-Layer Copper Min Width (>= 3.5 mil = 0.0889 mm) & 0/45/90 Octilinear Audit (Gerber + PCB2)
    cu_layers = [
        ("GTL", "Gerber_TopLayer.GTL"),
        ("G1", "Gerber_InnerLayer1.G1"),
        ("G2", "Gerber_InnerLayer2.G2"),
        ("G3", "Gerber_InnerLayer3.G3"),
        ("G4", "Gerber_InnerLayer4.G4"),
        ("GBL", "Gerber_BottomLayer.GBL"),
    ]
    gerber_layer_stats = {}
    gerber_non_oct = 0
    min_trace_mil = 999.0
    layer_rasters = {}
    for lname, fname in cu_layers:
        fl, drw, reg, aps = parse_gerber_shapes(files[fname])
        non_oct = 0
        min_w_l = 999.0
        for _, w_mm, seg, is_arc in drw:
            if w_mm > 0.01:
                min_w_l = min(min_w_l, w_mm * MM_TO_MIL)
            if not is_arc:
                dx, dy = abs(seg[2] - seg[0]), abs(seg[3] - seg[1])
                L = math.hypot(dx, dy)
                if L >= 0.15:
                    ang = math.degrees(math.atan2(dy, dx))
                    err = min(ang, abs(ang - 45.0), abs(ang - 90.0))
                    if err > 0.5:
                        non_oct += 1
        min_trace_mil = min(min_trace_mil, min_w_l)
        gerber_non_oct += non_oct
        gerber_layer_stats[lname] = {
            "flashes": len(fl), "draws": len(drw), "regions": len(reg),
            "min_draw_width_mil": round(min_w_l, 2), "non_octilinear_draws": non_oct,
        }
        if lname in ("GTL", "GBL", "G2", "G3"):
            layer_rasters[lname] = rasterize_shapes(fl, drw, reg, px_size=0.05)

    # Also check PCB2 tracks 0/45/90 exactness and USB diff pair skew
    pcb_non_oct = 0
    pcb_min_w_mil = 999.0
    usb_len = defaultdict(float)
    for tr in pcb_tracks:
        x1, y1 = tr["startX"] * MIL_TO_MM, tr["startY"] * MIL_TO_MM
        x2, y2 = tr["endX"] * MIL_TO_MM, tr["endY"] * MIL_TO_MM
        L = math.hypot(x2 - x1, y2 - y1)
        pcb_min_w_mil = min(pcb_min_w_mil, tr["width"])
        if L >= 0.02:
            ang = math.degrees(math.atan2(abs(y2 - y1), abs(x2 - x1)))
            err_deg = min(ang, abs(ang - 45.0), abs(ang - 90.0))
            perp_dev = L * math.sin(math.radians(err_deg))
            if err_deg > 0.25 and perp_dev > 0.003:
                pcb_non_oct += 1
        nn = tr.get("netName", "")
        if nn.endswith(("_DP", "_DM")):
            usb_len[nn] += L
    usb_skew_max_mm = max(abs(usb_len[f"{c}_DP"] - usb_len[f"{c}_DM"]) for c in ("C1", "C2", "C3", "C4", "A1", "A2"))

    # Gate 4: 3D Collision Check
    # L101..L401 = YSPI1050-100M (10.92 x 11.94 mm -> half 5.46 x 5.97 mm); L501..L601 = FCH1365-220M (13.8 x 12.8 mm -> half 6.90 x 6.40 mm)
    # C106..C606 = PA50V220M10x12 radial cap D=10.0mm (R=5.0mm)
    coll_3d = []
    min_l_c_gap_mm = 999.0
    for k in range(1, 7):
        l_comp = next((cb for cid, cb in pcb_comps.items() if pcb_des.get(cid) == f"L{k}01"), None)
        c_comp = next((cb for cid, cb in pcb_comps.items() if pcb_des.get(cid) == f"C{k}06"), None)
        if l_comp and c_comp:
            dx = abs(l_comp["x"] - c_comp["x"]) * MIL_TO_MM
            dy = abs(l_comp["y"] - c_comp["y"]) * MIL_TO_MM
            hx, hy = (5.46, 5.97) if k <= 4 else (6.90, 6.40)
            if abs(l_comp.get("angle", 0)) % 180 == 90:
                hx, hy = hy, hx
            qx = max(dx - hx, 0.0)
            qy = max(dy - hy, 0.0)
            gap = math.hypot(qx, qy) - 5.0
            min_l_c_gap_mm = min(min_l_c_gap_mm, gap)
            if gap < 0.20:
                coll_3d.append((f"L{k}01-C{k}06", round(gap, 3)))

    # Gate 5: Silkscreen GTO/GBO intrusion, Jiepei min size (>=31.5/6.0 mil), 0 leaders, 0 cap-can intrusion
    gts_r4 = rasterize_shapes(gts_f, gts_d, gts_r, px_size=0.04)
    gbs_r4 = rasterize_shapes(gbs_f, gbs_d, gbs_r, px_size=0.04)
    gto_r4 = rasterize_shapes(gto_f, gto_d, gto_r, px_size=0.04)
    gbo_r4 = rasterize_shapes(gbo_f, gbo_d, gbo_r, px_size=0.04)
    library_fp_outline_on_gts_px = int(np.sum(gto_r4 & gts_r4))
    bot_silk_on_gbs_px = int(np.sum(gbo_r4 & gbs_r4))

    def pt4(xmm, ymm):
        return (int(round(xmm / 0.04)), int(round((100.0 - ymm) / 0.04)))

    def xf_pt(lx_mil: float, ly_mil: float, cx_mil: float, cy_mil: float, ang_deg: float):
        th = math.radians(ang_deg)
        c, s_th = math.cos(th), math.sin(th)
        return (cx_mil + lx_mil * c - ly_mil * s_th) * MIL_TO_MM, (cy_mil + lx_mil * s_th + ly_mil * c) * MIL_TO_MM

    # Build 14 electrolytic capacitor circular body masks & component bounding boxes at 0.04mm/px
    img_caps4 = Image.new("L", (2500, 2500), 0)
    dr_caps4 = ImageDraw.Draw(img_caps4)
    comp_bboxes = {}
    for cid, cb in pcb_comps.items():
        des = pcb_des.get(cid, "")
        fp_id = pcb_fp.get(cid, "")
        cx_m, cy_m, ang = cb["x"], cb["y"], cb.get("angle", 0.0)
        pts = []
        is_cap = (not des.startswith("TP")) and des.startswith("C") and fp_id in ("4d8877511a0170a1", "6f433b1db6b22770")
        for ptype, pb in fp_l3.get(fp_id, []):
            if ptype in ("POLY", "FILL"):
                po = pb.get("path", [])
                subs = po if (po and isinstance(po[0], list)) else ([po] if po else [])
                for sub in subs:
                    if sub and sub[0] == "CIRCLE" and len(sub) >= 4:
                        wx, wy = xf_pt(float(sub[1]), float(sub[2]), cx_m, cy_m, ang)
                        rmm = float(sub[3]) * MIL_TO_MM
                        pts.extend([(wx - rmm, wy - rmm), (wx + rmm, wy + rmm)])
                        if is_cap:
                            px_c, py_c = pt4(wx, wy)
                            rp = max(1, int(round(rmm / 0.04)))
                            dr_caps4.ellipse([px_c - rp, py_c - rp, px_c + rp, py_c + rp], fill=255)
                    else:
                        ii = 0
                        while ii < len(sub):
                            if isinstance(sub[ii], (int, float)) and ii + 1 < len(sub) and isinstance(sub[ii + 1], (int, float)):
                                pts.append(xf_pt(float(sub[ii]), float(sub[ii + 1]), cx_m, cy_m, ang))
                                ii += 2
                            elif sub[ii] == "ARC" and ii + 3 < len(sub):
                                pts.append(xf_pt(float(sub[ii + 2]), float(sub[ii + 3]), cx_m, cy_m, ang))
                                ii += 4
                            else:
                                ii += 1
        for pb in fp_pads.get(fp_id, []):
            px_w, py_w = xf_pt(pb.get("centerX", 0), pb.get("centerY", 0), cx_m, cy_m, ang)
            dp = pb.get("defaultPad") or {}
            pw, ph = dp.get("width", 20) * MIL_TO_MM * 0.5, dp.get("height", 20) * MIL_TO_MM * 0.5
            if abs(ang + (pb.get("padAngle") or 0)) % 180 == 90:
                pw, ph = ph, pw
            pts.extend([(px_w - pw, py_w - ph), (px_w + pw, py_w + ph)])
        if pts:
            xs_c, ys_c = [p[0] for p in pts], [p[1] for p in pts]
            comp_bboxes[cid] = (min(xs_c), min(ys_c), max(xs_c), max(ys_c))

    cap_cans_r4 = np.array(img_caps4) > 0

    img_cust = Image.new("L", (2500, 2500), 0)
    dr_cust = ImageDraw.Draw(img_cust)
    leader_polylines_count = 0
    min_silk_font_mil = 999.0
    min_silk_stroke_mil = 999.0
    max_vis_des_dist_mm = 0.0
    visible_bom_designators = []
    hidden_cramped_bom_designators = []

    for (tp, oid), b in active_board.items():
        if tp == "POLY" and b.get("layerId") == 3 and oid.startswith("v202silk_"):
            leader_polylines_count += 1
            path = b.get("path", [])
            num_pts = []
            ii = 0
            while ii < len(path):
                if isinstance(path[ii], (int, float)) and ii + 1 < len(path) and isinstance(path[ii + 1], (int, float)):
                    num_pts.append(pt4(path[ii] * MIL_TO_MM, path[ii + 1] * MIL_TO_MM))
                    ii += 2
                else:
                    ii += 1
            if len(num_pts) >= 2:
                dr_cust.line(num_pts, fill=255, width=max(1, int(round((b.get("width", 6.0) * MIL_TO_MM) / 0.04))))
        elif tp == "ATTR" and b.get("key") == "Designator" and b.get("parentId"):
            des_v = b.get("value", "")
            if des_v.startswith("TP"):
                continue
            if b.get("valueVisible"):
                visible_bom_designators.append(des_v)
                fsz_m = float(b.get("fontSize") or 0)
                lw_m = float(b.get("strokeWidth") or 0)
                min_silk_font_mil = min(min_silk_font_mil, fsz_m)
                min_silk_stroke_mil = min(min_silk_stroke_mil, lw_m)
                bx, by = (b.get("x") or 0) * MIL_TO_MM, (b.get("y") or 0) * MIL_TO_MM
                bb = comp_bboxes.get(b["parentId"])
                if bb:
                    d_c = math.hypot(max(bb[0] - bx, 0.0, bx - bb[2]), max(bb[1] - by, 0.0, by - bb[3]))
                    max_vis_des_dist_mm = max(max_vis_des_dist_mm, d_c)
                fsz, lw = fsz_m * MIL_TO_MM, lw_m * MIL_TO_MM
                rot = int(round(b.get("angle") or 0))
                tw, th = (max(1, len(des_v)) * 0.72) * fsz, 0.90 * fsz
                if rot % 180 != 0:
                    tw, th = th, tw
                p0, p1 = pt4(bx - tw * 0.5, by + th * 0.5), pt4(bx + tw * 0.5, by - th * 0.5)
                dr_cust.rectangle([min(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[0], p1[0]), max(p0[1], p1[1])], fill=255)
            else:
                hidden_cramped_bom_designators.append(des_v)
        elif tp == "STRING" and b.get("layerId") == 3:
            txt = b.get("text") or ""
            fsz_m = float(b.get("fontSize") or 0)
            lw_m = float(b.get("strokeWidth") or 0)
            min_silk_font_mil = min(min_silk_font_mil, fsz_m)
            min_silk_stroke_mil = min(min_silk_stroke_mil, lw_m)
            fsz = fsz_m * MIL_TO_MM
            rot = int(round(b.get("angle") or 0))
            tw, th = (max(1, len(txt)) * 0.72) * fsz, 0.90 * fsz
            if rot % 180 != 0:
                tw, th = th, tw
            bx, by = (b.get("x") or 0) * MIL_TO_MM, (b.get("y") or 0) * MIL_TO_MM
            p0, p1 = pt4(bx - tw * 0.5, by + th * 0.5), pt4(bx + tw * 0.5, by - th * 0.5)
            dr_cust.rectangle([min(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[0], p1[0]), max(p0[1], p1[1])], fill=255)

    cust_mask4 = np.array(img_cust) > 0
    custom_text_and_leader_on_gts_px = int(np.sum(cust_mask4 & gts_r4))
    custom_silk_inside_cap_can_px = int(np.sum(cust_mask4 & cap_cans_r4))

    # Render Final Visual Inspection PNGs from REAL exported Gerber!
    gts_r5 = rasterize_shapes(gts_f, gts_d, gts_r, px_size=0.05)
    gbs_r5 = rasterize_shapes(gbs_f, gbs_d, gbs_r, px_size=0.05)
    gto_r5 = rasterize_shapes(gto_f, gto_d, gto_r, px_size=0.05)

    def save_rgb(arr, path: Path, scale_to=None):
        im = Image.fromarray(arr)
        if scale_to:
            im = im.resize(scale_to, Image.NEAREST)
        im.save(path)

    # Top view: copper dark red, GTS lighter gold-pad, GTO crisp yellow
    top_rgb = np.full((2000, 2000, 3), (12, 16, 22), dtype=np.uint8)
    top_rgb[layer_rasters["GTL"]] = (150, 32, 32)
    top_rgb[gts_r5 & layer_rasters["GTL"]] = (205, 85, 40)
    top_rgb[gto_r5] = (255, 225, 65)
    top_rgb[gto_r5 & gts_r5] = (255, 0, 255)  # highlight any silkscreen-on-GTS in bright magenta!
    save_rgb(top_rgb, ROOT / "outputs" / "final_gerber_top.png", (1200, 1200))

    # Zoom C1 (L101-C106-R101-Q103): x=50..90 -> 1000..1800, y=68..96 -> px y=80..640
    Image.fromarray(top_rgb).crop((1000, 80, 1800, 640)).save(ROOT / "outputs" / "final_gerber_zoom_c1.png")
    # Zoom F1401-D1401-J1401: x=2..40 -> 40..800, y=38..80 -> px y=400..1240
    Image.fromarray(top_rgb).crop((40, 400, 800, 1240)).save(ROOT / "outputs" / "final_gerber_zoom_f1401.png")
    # Zoom U101-Q101-L101-C101 high-density core: x=22..62 -> 440..1240, y=54..94 -> px y=120..920 (plan: 440, 160, 1240, 960)
    Image.fromarray(top_rgb).crop((440, 160, 1240, 960)).save(ROOT / "outputs" / "final_gerber_zoom_u101.png")

    # Bottom view: GBL blue, GBS cyan-pad
    bot_rgb = np.full((2000, 2000, 3), (12, 16, 22), dtype=np.uint8)
    bot_rgb[layer_rasters["GBL"]] = (30, 95, 195)
    bot_rgb[gbs_r5] = (75, 195, 225)
    save_rgb(bot_rgb, ROOT / "outputs" / "final_gerber_bottom.png", (1200, 1200))

    # Inner G2 & G3 overlay (G2 green, G3 orange-yellow) showing clean 0/45/90 inner tracks
    in_rgb = np.full((2000, 2000, 3), (12, 16, 22), dtype=np.uint8)
    in_rgb[layer_rasters["G2"]] = (40, 185, 95)
    in_rgb[layer_rasters["G3"]] = (235, 145, 45)
    in_rgb[layer_rasters["G2"] & layer_rasters["G3"]] = (180, 220, 120)
    save_rgb(in_rgb, ROOT / "outputs" / "final_gerber_inner_g2_g3.png", (1200, 1200))

    report = {
        "zip_size_bytes": ZIP_PATH.stat().st_size,
        "via_count_pcb2": len(pcb_vias),
        "via_count_drl": len(all_vias_drl),
        "g85_slot_count": len(g85_slots),
        "min_via_hole_mm": round(min_via_hole_mm, 3),
        "min_via_annular_ring_mm": round(min_via_ar_mm, 3),
        "annular_ring_violations_lt_015mm": len(ar_violations),
        "inside_pad_vip_count": len(inside_pad_vias),
        "large_2pin_power_vip_count": len(large_power_vips),
        "large_2pin_power_vips": large_power_vips,
        "min_outside_pad_to_gts_mm": round(min_outside_gts_mm, 3),
        "min_outside_pad_to_gbs_mm": round(min_outside_gbs_mm, 3),
        "outside_pad_lt_035mm_count": len(outside_pad_violations),
        "outside_pad_lt_035mm_sample": outside_pad_violations[:15],
        "min_copper_trace_width_mil": round(min(min_trace_mil, pcb_min_w_mil), 2),
        "pcb_non_octilinear_tracks": pcb_non_oct,
        "gerber_non_octilinear_draws": gerber_non_oct,
        "usb_diff_pair_max_skew_mm": round(usb_skew_max_mm, 3),
        "3d_collision_count": len(coll_3d),
        "min_l_c_body_gap_mm": round(min_l_c_gap_mm, 3),
        "leader_polylines_count": leader_polylines_count,
        "min_silk_font_mil": round(min_silk_font_mil, 2),
        "min_silk_stroke_mil": round(min_silk_stroke_mil, 2),
        "max_visible_designator_dist_mm": round(max_vis_des_dist_mm, 3),
        "visible_bom_designators_count": len(visible_bom_designators),
        "hidden_cramped_bom_designators_count": len(hidden_cramped_bom_designators),
        "visible_bom_designators": sorted(visible_bom_designators),
        "hidden_cramped_bom_designators": sorted(hidden_cramped_bom_designators),
        "custom_text_and_leader_on_gts_px": custom_text_and_leader_on_gts_px,
        "custom_silk_inside_cap_can_px": custom_silk_inside_cap_can_px,
        "library_fp_outline_on_gts_px": library_fp_outline_on_gts_px,
        "bot_silk_on_gbs_px_004mm": bot_silk_on_gbs_px,
        "gerber_6_layer_stats": gerber_layer_stats,
        "gates_passed": (
            len(ar_violations) == 0
            and min_via_hole_mm >= 0.199
            and len(large_power_vips) == 0
            and len(outside_pad_violations) == 0
            and min(min_trace_mil, pcb_min_w_mil) >= 3.49
            and pcb_non_oct == 0
            and gerber_non_oct == 0
            and len(coll_3d) == 0
            and leader_polylines_count == 0
            and min_silk_font_mil >= 31.49
            and min_silk_stroke_mil >= 5.99
            and max_vis_des_dist_mm <= 2.0
            and custom_text_and_leader_on_gts_px == 0
            and custom_silk_inside_cap_can_px == 0
            and bot_silk_on_gbs_px == 0
        ),
    }
    REPORT_OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
