import heapq
import json
import math
import re
import uuid
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\v2.0.2")
PCB_PATH = ROOT / "project" / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
ZIP_PATH = ROOT / "outputs" / "FastCharger_V2_6L_Gerber.zip"
SUMMARY_OUT = ROOT / "scripts" / "silkscreen_audit3_summary.json"
IMG_OVERVIEW = ROOT / "outputs" / "audit3_silkscreen_overview.png"
IMG_ZOOM_C1C2 = ROOT / "outputs" / "audit3_silkscreen_zoom_c1c2.png"
IMG_ZOOM_F1401 = ROOT / "outputs" / "audit3_silkscreen_zoom_f1401.png"

MIL_TO_MM = 0.0254
MM_TO_MIL = 1.0 / 0.0254
RES = 0.05  # mm/px -> 2000 x 2000
GRID = int(round(100.0 / RES))


def mm2mil(v: float) -> float:
    return round(v * MM_TO_MIL, 3)


def mm2px(x: float, y: float) -> tuple[int, int]:
    return int(round(x / RES)), int(round((100.0 - y) / RES))


def px_r(mm: float) -> int:
    return max(1, int(math.ceil(mm / RES)))


def parse_apertures(text: str) -> dict[int, tuple]:
    aps = {}
    for m in re.finditer(r"%ADD(\d+)([A-Za-z]+),([^*]+)\*%", text):
        code = int(m.group(1))
        shape = m.group(2)
        params = [float(p) for p in m.group(3).split("X") if p]
        aps[code] = (shape, params)
    return aps


def parse_gerber_scale(text: str) -> float:
    unit = 1.0 if "%MOMM" in text else 25.4
    m = re.search(r"%FS[LT][AI]X(\d)(\d)Y(\d)(\d)", text)
    dec = int(m.group(2)) if m else 5
    return unit / (10 ** dec)


def draw_gerber_layer(text: str, inflate_mm: float = 0.0) -> np.ndarray:
    img = Image.new("L", (GRID, GRID), 0)
    draw = ImageDraw.Draw(img)
    aps = parse_apertures(text)
    scale = parse_gerber_scale(text)
    cx = cy = 0.0
    cur_ap = None
    in_region = False
    reg_pts = []
    inf_px = px_r(inflate_mm) if inflate_mm > 0 else 0

    def paint_ap(px_mm: float, py_mm: float):
        if cur_ap not in aps:
            return
        shape, prms = aps[cur_ap]
        ix, iy = mm2px(px_mm, py_mm)
        if shape == "C":
            rad = px_r(prms[0] * 0.5 + inflate_mm)
            draw.ellipse([ix - rad, iy - rad, ix + rad, iy + rad], fill=255)
        elif shape == "R":
            hx = px_r(prms[0] * 0.5 + inflate_mm)
            hy = px_r(prms[1] * 0.5 + inflate_mm)
            draw.rectangle([ix - hx, iy - hy, ix + hx, iy + hy], fill=255)
        elif shape == "O":
            hx = px_r(prms[0] * 0.5 + inflate_mm)
            hy = px_r(prms[1] * 0.5 + inflate_mm)
            rad = min(hx, hy)
            draw.rounded_rectangle([ix - hx, iy - hy, ix + hx, iy + hy], radius=rad, fill=255)
        elif shape == "RoundRect" and len(prms) >= 5:
            r_c = prms[0] * 0.5
            hx = px_r(max(abs(prms[1]), abs(prms[3])) + r_c + inflate_mm)
            hy = px_r(max(abs(prms[2]), abs(prms[4])) + r_c + inflate_mm)
            rad = min(px_r(r_c + inflate_mm), hx, hy)
            draw.rounded_rectangle([ix - hx, iy - hy, ix + hx, iy + hy], radius=rad, fill=255)

    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith("%") or ln.startswith("G04"):
            continue
        if ln.startswith("G36"):
            in_region = True
            reg_pts = []
            continue
        if ln.startswith("G37"):
            if in_region and len(reg_pts) >= 3:
                poly = [mm2px(px, py) for px, py in reg_pts]
                draw.polygon(poly, fill=255)
                if inf_px > 0:
                    for a, b in zip(poly, poly[1:] + [poly[0]]):
                        draw.line([a, b], fill=255, width=max(1, 2 * inf_px))
            in_region = False
            reg_pts = []
            continue
        m_ap = re.match(r"^(?:G54)?D(\d+)\*", ln)
        if m_ap and int(m_ap.group(1)) >= 10:
            cur_ap = int(m_ap.group(1))
            continue
        if "X" in ln or "Y" in ln or "D0" in ln:
            mx = re.search(r"X(-?\d+)", ln)
            my = re.search(r"Y(-?\d+)", ln)
            nx = int(mx.group(1)) * scale if mx else cx
            ny = int(my.group(1)) * scale if my else cy
            if "D03" in ln:
                paint_ap(nx, ny)
            elif "D01" in ln:
                if in_region:
                    reg_pts.append((nx, ny))
                elif cur_ap in aps:
                    shape, prms = aps[cur_ap]
                    w_mm = prms[0] if prms else 0.2
                    w_px = max(1, int(round((w_mm + 2 * inflate_mm) / RES)))
                    draw.line([mm2px(cx, cy), mm2px(nx, ny)], fill=255, width=w_px)
                    paint_ap(cx, cy)
                    paint_ap(nx, ny)
            elif "D02" in ln and in_region:
                if len(reg_pts) >= 3:
                    poly = [mm2px(px, py) for px, py in reg_pts]
                    draw.polygon(poly, fill=255)
                reg_pts = [(nx, ny)]
            cx, cy = nx, ny
    return np.array(img) > 0


def parse_drills(text: str) -> list[tuple[float, float, float]]:
    tools = {}
    holes = []
    cur_t = None
    in_header = True
    unit_mm = 1.0
    for raw in text.splitlines():
        ln = raw.strip()
        if ln == "M71" or "METRIC" in ln:
            unit_mm = 1.0
        elif ln == "M72" or "INCH" in ln:
            unit_mm = 25.4
        elif ln == "%":
            in_header = False
        elif in_header and ln.startswith("T") and "C" in ln:
            m = re.match(r"T(\d+).*?C([0-9.]+)", ln)
            if m:
                tools[int(m.group(1))] = float(m.group(2)) * unit_mm
        elif not in_header and ln.startswith("T"):
            m = re.match(r"T(\d+)", ln)
            if m:
                cur_t = int(m.group(1))
        elif not in_header and ("X" in ln or "Y" in ln):
            mx = re.search(r"X(-?[0-9.]+)", ln)
            my = re.search(r"Y(-?[0-9.]+)", ln)
            def parse_coord(s):
                if "." in s:
                    return float(s) * unit_mm
                return float(s) * (0.001 if unit_mm == 1.0 else 0.00254)
            if mx and my and cur_t in tools:
                holes.append((parse_coord(mx.group(1)), parse_coord(my.group(1)), tools[cur_t]))
    return holes


def xform_pt(lx_mil: float, ly_mil: float, cx_mil: float, cy_mil: float, ang_deg: float) -> tuple[float, float]:
    th = math.radians(ang_deg)
    c, s = math.cos(th), math.sin(th)
    bx = cx_mil + (lx_mil * c - ly_mil * s)
    by = cy_mil + (lx_mil * s + ly_mil * c)
    return bx * MIL_TO_MM, by * MIL_TO_MM


def sample_jlc_arc(p0: tuple[float, float], p1: tuple[float, float], ang_deg: float) -> list[tuple[float, float]]:
    if abs(ang_deg) < 1e-3:
        return [p0, p1]
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    d = math.hypot(dx, dy)
    if d < 1e-6:
        return [p0]
    th = math.radians(ang_deg)
    half_th = th * 0.5
    sin_h = math.sin(abs(half_th))
    if sin_h < 1e-6:
        return [p0, p1]
    r = d / (2.0 * sin_h)
    # Distance from midpoint to center along left normal (-dy/d, dx/d)
    h = d / (2.0 * math.tan(half_th))
    mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
    cx = mx - h * (dy / d)
    cy = my + h * (dx / d)
    a0 = math.atan2(p0[1] - cy, p0[0] - cx)
    n = max(6, int(math.ceil(abs(ang_deg) / 10.0)))
    return [(cx + r * math.cos(a0 + th * k / n), cy + r * math.sin(a0 + th * k / n)) for k in range(n + 1)]


def decode_epcb_paths(path_obj) -> tuple[list[list[tuple[float, float]]], list[tuple[float, float, float]]]:
    """Decode JLCEDA POLY/FILL paths (including nested lists, ARC sweeps, and CIRCLE). Returns (polylines_mil, circles_mil)."""
    if not path_obj:
        return [], []
    sublists = path_obj if isinstance(path_obj[0], list) else [path_obj]
    polylines = []
    circles = []
    for sub in sublists:
        if not sub:
            continue
        if isinstance(sub[0], str) and sub[0] == "CIRCLE" and len(sub) >= 4:
            circles.append((float(sub[1]), float(sub[2]), float(sub[3])))
            continue
        pts = []
        i = 0
        while i < len(sub):
            it = sub[i]
            if isinstance(it, (int, float)) and i + 1 < len(sub) and isinstance(sub[i + 1], (int, float)):
                pts.append((float(it), float(sub[i + 1])))
                i += 2
            elif it == "ARC" and i + 3 < len(sub) and pts:
                sweep = float(sub[i + 1])
                nx, ny = float(sub[i + 2]), float(sub[i + 3])
                arc_pts = sample_jlc_arc(pts[-1], (nx, ny), sweep)
                pts.extend(arc_pts[1:])
                i += 4
            else:
                i += 1
        if pts:
            polylines.append(pts)
    return polylines, circles


def text_dims_mm(text: str, fsz_mil: float, lw_mil: float, rot: int) -> tuple[float, float]:
    # Empirically calibrated JLCEDA default stroke font box (compatible with DFM 0.72*n verifier)
    fsz = fsz_mil * MIL_TO_MM
    lw = lw_mil * MIL_TO_MM
    n = max(1, len(text))
    w = (n * 0.70 + 0.14) * fsz + lw
    h = 0.96 * fsz + lw
    return (w, h) if rot % 180 == 0 else (h, w)


def dist_pt_to_bbox(px: float, py: float, bb: tuple[float, float, float, float]) -> float:
    dx = max(bb[0] - px, 0.0, px - bb[2])
    dy = max(bb[1] - py, 0.0, py - bb[3])
    return math.hypot(dx, dy)


def closest_pt_on_bbox(px: float, py: float, bb: tuple[float, float, float, float]) -> tuple[float, float]:
    return (min(max(px, bb[0]), bb[2]), min(max(py, bb[1]), bb[3]))


def main() -> None:
    lines = PCB_PATH.read_text(encoding="utf-8").splitlines()
    start_board = next(i for i, l in enumerate(lines) if "AUTO_ROUTER" in l)

    # 1. Extract embedded footprint silkscreen & pads
    fp_l3 = defaultdict(list)
    fp_pads = defaultdict(list)
    cur_doc = None
    for idx in range(start_board):
        ln = lines[idx]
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

    # 2. Extract active board primitives
    active_recs = {}
    max_ticket = 0
    for idx in range(len(lines)):
        ln = lines[idx]
        if "||" not in ln:
            continue
        hdr_s, rest = ln.split("||", 1)
        try:
            hdr = json.loads(hdr_s)
        except Exception:
            continue
        max_ticket = max(max_ticket, int(hdr.get("ticket") or 0))
        if idx <= start_board:
            continue
        key = (hdr.get("type"), hdr.get("id"))
        body_s = rest[:-1] if rest.endswith("|") else rest
        if body_s:
            try:
                active_recs[key] = (idx, hdr, json.loads(body_s))
            except Exception:
                pass
        else:
            active_recs.pop(key, None)

    def alloc_ticket() -> int:
        nonlocal max_ticket
        max_ticket += 1
        return max_ticket

    # 3. Collect placed components
    comps = {}
    des_attr = {}
    comp_fp = {}
    for (tp, oid), (idx, hdr, b) in active_recs.items():
        if tp == "COMPONENT":
            comps[oid] = b
        elif tp == "ATTR" and b.get("parentId"):
            pid = b["parentId"]
            if b.get("key") == "Designator":
                des_attr[pid] = (idx, hdr, b)
            elif b.get("key") == "Footprint":
                comp_fp[pid] = b.get("value")

    # 4. Build obstacle grids from Gerber GTS + DRL + GKO + full decoded Footprints
    with zipfile.ZipFile(ZIP_PATH) as zf:
        gts_txt = zf.read("Gerber_TopSolderMaskLayer.GTS").decode("utf-8", errors="ignore")
        drl_pth = zf.read("Drill_PTH_Through.DRL").decode("utf-8", errors="ignore")
        drl_npth = zf.read("Drill_NPTH_Through.DRL").decode("utf-8", errors="ignore")

    obs_gts = draw_gerber_layer(gts_txt, inflate_mm=0.18)
    obs_gts_line = draw_gerber_layer(gts_txt, inflate_mm=0.15)
    img_drl = Image.fromarray((obs_gts.astype(np.uint8)) * 255)
    dr_drl = ImageDraw.Draw(img_drl)
    img_drl_ln = Image.fromarray((obs_gts_line.astype(np.uint8)) * 255)
    dr_drl_ln = ImageDraw.Draw(img_drl_ln)
    img_vias = Image.new("L", (GRID, GRID), 0)
    dr_vias = ImageDraw.Draw(img_vias)

    pth_drills = parse_drills(drl_pth)
    npth_drills = parse_drills(drl_npth)
    # Tented vias (hd < 0.50 mm in PTH) are covered by green solder mask -> soft penalty for text, NEVER block leaders
    for hx, hy, hd in pth_drills:
        ix, iy = mm2px(hx, hy)
        if hd < 0.50:
            rv = px_r(hd * 0.5 + 0.06)
            dr_vias.ellipse([ix - rv, iy - rv, ix + rv, iy + rv], fill=255)
        else:
            r_px = px_r(hd * 0.5 + 0.22)
            dr_drl.ellipse([ix - r_px, iy - r_px, ix + r_px, iy + r_px], fill=255)
            r_px_ln = px_r(hd * 0.5 + 0.16)
            dr_drl_ln.ellipse([ix - r_px_ln, iy - r_px_ln, ix + r_px_ln, iy + r_px_ln], fill=255)
    for hx, hy, hd in npth_drills:
        ix, iy = mm2px(hx, hy)
        r_px = px_r(hd * 0.5 + 0.22)
        dr_drl.ellipse([ix - r_px, iy - r_px, ix + r_px, iy + r_px], fill=255)
        r_px_ln = px_r(hd * 0.5 + 0.16)
        dr_drl_ln.ellipse([ix - r_px_ln, iy - r_px_ln, ix + r_px_ln, iy + r_px_ln], fill=255)

    for d_cur in (dr_drl, dr_drl_ln):
        d_cur.rectangle([0, 0, GRID - 1, px_r(0.40)], fill=255)
        d_cur.rectangle([0, GRID - 1 - px_r(0.40), GRID - 1, GRID - 1], fill=255)
        d_cur.rectangle([0, 0, px_r(0.40), GRID - 1], fill=255)
        d_cur.rectangle([GRID - 1 - px_r(0.40), 0, GRID - 1, GRID - 1], fill=255)
    obs_gts = np.array(img_drl) > 0
    obs_gts_line = np.array(img_drl_ln) > 0
    obs_vias_soft = np.array(img_vias) > 0

    obs = obs_gts.copy()
    obs_tall_body = np.zeros((GRID, GRID), dtype=bool)
    obs_cap_cans = np.zeros((GRID, GRID), dtype=bool)
    obs_text_boxes = np.zeros((GRID, GRID), dtype=bool)
    obs_leaders = np.zeros((GRID, GRID), dtype=bool)

    img_obs = Image.fromarray((obs.astype(np.uint8)) * 255)
    dr_obs = ImageDraw.Draw(img_obs)
    img_tall = Image.fromarray(np.zeros((GRID, GRID), dtype=np.uint8))
    dr_tall = ImageDraw.Draw(img_tall)
    img_caps = Image.fromarray(np.zeros((GRID, GRID), dtype=np.uint8))
    dr_caps = ImageDraw.Draw(img_caps)

    comp_info = {}
    for cid, cb in comps.items():
        if cid not in des_attr:
            continue
        des = des_attr[cid][2].get("value", "")
        fp_id = comp_fp.get(cid, "")
        cx, cy, ang = cb["x"], cb["y"], cb.get("angle", 0.0)
        bpts = []
        is_tp = des.startswith("TP")
        # True tall/bulky 3D components that leaders MUST NEVER cross:
        is_cap_can = (not is_tp) and des.startswith("C") and fp_id in ("4d8877511a0170a1", "6f433b1db6b22770")
        is_real_tall = (not is_tp) and (des[0] in ("L", "J") or des in ("F1401", "D1401") or is_cap_can)
        is_tall = (not is_tp) and (des[0] in ("L", "J", "F", "U", "Q") or des == "D1401" or is_cap_can)

        # Paint ALL embedded footprint L3 silkscreen (including CIRCLE, ARC, and nested FILL!)
        for ptype, pb in fp_l3.get(fp_id, []):
            if ptype in ("POLY", "FILL"):
                polylines, circles = decode_epcb_paths(pb.get("path", []))
                w_px = px_r((pb.get("width", 6) * MIL_TO_MM) + (0.22 if is_real_tall else 0.14))
                for pl in polylines:
                    wpts = [xform_pt(lx, ly, cx, cy, ang) for lx, ly in pl]
                    bpts.extend(wpts)
                    px_pts = [mm2px(*p) for p in wpts]
                    if ptype == "FILL" and len(px_pts) >= 3:
                        dr_obs.polygon(px_pts, fill=255)
                        if is_real_tall:
                            dr_tall.polygon(px_pts, fill=255)
                    elif len(px_pts) >= 2:
                        dr_obs.line(px_pts, fill=255, width=w_px)
                        if is_real_tall:
                            dr_tall.line(px_pts, fill=255, width=w_px)
                for lcx, lcy, lr in circles:
                    wx, wy = xform_pt(lcx, lcy, cx, cy, ang)
                    r_mm = lr * MIL_TO_MM
                    bpts.extend([(wx - r_mm, wy - r_mm), (wx + r_mm, wy + r_mm)])
                    ix, iy = mm2px(wx, wy)
                    # Mask ENTIRE solid circular capacitor body inside OBS + OBS_TALL_BODY + OBS_CAP_CANS!
                    r_solid = px_r(r_mm + 0.22)
                    dr_obs.ellipse([ix - r_solid, iy - r_solid, ix + r_solid, iy + r_solid], fill=255)
                    dr_tall.ellipse([ix - r_solid, iy - r_solid, ix + r_solid, iy + r_solid], fill=255)
                    r_can = px_r(r_mm)
                    dr_caps.ellipse([ix - r_can, iy - r_can, ix + r_can, iy + r_can], fill=255)
            elif ptype == "STRING":
                bx, by = xform_pt(pb.get("x", 0), pb.get("y", 0), cx, cy, ang)
                bpts.append((bx, by))
                tw, th = text_dims_mm(pb.get("text", "+"), pb.get("fontSize", 40), pb.get("strokeWidth", 6), int(round(ang + pb.get("angle", 0))) % 180)
                p0 = mm2px(bx - tw * 0.5 - 0.15, by + th * 0.5 + 0.15)
                p1 = mm2px(bx + tw * 0.5 + 0.15, by - th * 0.5 - 0.15)
                dr_obs.rectangle([min(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[0], p1[0]), max(p0[1], p1[1])], fill=255)

        pad_pts = []
        for pb in fp_pads.get(fp_id, []):
            px, py = xform_pt(pb.get("centerX", 0), pb.get("centerY", 0), cx, cy, ang)
            dp = pb.get("defaultPad") or {}
            pw = (dp.get("width", 20) * MIL_TO_MM) * 0.5
            ph = (dp.get("height", 20) * MIL_TO_MM) * 0.5
            pang = ang + (pb.get("padAngle") or 0)
            if abs(pang) % 180 == 90:
                pw, ph = ph, pw
            pad_pts.extend([(px - pw, py - ph), (px + pw, py + ph)])

        all_pts = bpts + pad_pts
        if not all_pts:
            bx, by = cx * MIL_TO_MM, cy * MIL_TO_MM
            all_pts = [(bx - 0.5, by - 0.5), (bx + 0.5, by + 0.5)]
        xs_c = [p[0] for p in all_pts]
        ys_c = [p[1] for p in all_pts]
        bb = (min(xs_c), min(ys_c), max(xs_c), max(ys_c))

        tall_rect = None
        if not is_tp:
            # For inductors L101..L601, mask true molded core body + actual GTS pads so corner pockets stay usable!
            if des.startswith("L") and des in ("L101", "L201", "L301", "L401", "L501", "L601"):
                hx_b, hy_b = (5.35, 5.85) if des in ("L101", "L201", "L301", "L401") else (6.95, 6.45)
                if abs(ang) % 180 == 90:
                    hx_b, hy_b = hy_b, hx_b
                bx_mm, by_mm = cx * MIL_TO_MM, cy * MIL_TO_MM
                t0 = mm2px(bx_mm - hx_b, by_mm + hy_b)
                t1 = mm2px(bx_mm + hx_b, by_mm - hy_b)
                dr_obs.rectangle([min(t0[0], t1[0]), min(t0[1], t1[1]), max(t0[0], t1[0]), max(t0[1], t1[1])], fill=255)
                dr_tall.rectangle([min(t0[0], t1[0]), min(t0[1], t1[1]), max(t0[0], t1[0]), max(t0[1], t1[1])], fill=255)
                tall_rect = (bx_mm - hx_b, by_mm - hy_b, bx_mm + hx_b, by_mm + hy_b)
                bb = (min(bb[0], tall_rect[0]), min(bb[1], tall_rect[1]), max(bb[2], tall_rect[2]), max(bb[3], tall_rect[3]))
            else:
                pad_m = 0.20 if is_real_tall else 0.04
                tl = mm2px(bb[0] - pad_m, bb[3] + pad_m)
                br = mm2px(bb[2] + pad_m, bb[1] - pad_m)
                dr_obs.rectangle([min(tl[0], br[0]), min(tl[1], br[1]), max(tl[0], br[0]), max(tl[1], br[1])], fill=255)
                if is_real_tall and not is_cap_can:
                    m_t = 0.16
                    t0 = mm2px(bb[0] - m_t, bb[3] + m_t)
                    t1 = mm2px(bb[2] + m_t, bb[1] - m_t)
                    dr_tall.rectangle([min(t0[0], t1[0]), min(t0[1], t1[1]), max(t0[0], t1[0]), max(t0[1], t1[1])], fill=255)
                    tall_rect = (bb[0] - m_t, bb[1] - m_t, bb[2] + m_t, bb[3] + m_t)

        comp_info[des] = {
            "cid": cid, "cx": cx * MIL_TO_MM, "cy": cy * MIL_TO_MM,
            "bbox": bb, "tall_rect": tall_rect, "area": (bb[2] - bb[0]) * (bb[3] - bb[1]),
            "is_tp": is_tp, "is_tall": is_tall, "is_real_tall": is_real_tall, "is_cap_can": is_cap_can,
        }

    obs = np.array(img_obs) > 0
    obs_tall_body = np.array(img_tall) > 0
    obs_cap_cans = np.array(img_caps) > 0

    def box_clear(x0: float, y0: float, x1: float, y1: float, mask: np.ndarray) -> bool:
        if x0 < 0.4 or y0 < 0.4 or x1 > 99.6 or y1 > 99.6:
            return False
        ix0, iy1 = mm2px(x0, y0)
        ix1, iy0 = mm2px(x1, y1)
        ix0, ix1 = max(0, min(ix0, ix1)), min(GRID - 1, max(ix0, ix1))
        iy0, iy1 = max(0, min(iy0, iy1)), min(GRID - 1, max(iy0, iy1))
        return not np.any(mask[iy0:iy1 + 1, ix0:ix1 + 1])

    def box_overlaps(x0: float, y0: float, x1: float, y1: float, mask: np.ndarray) -> bool:
        ix0, iy1 = mm2px(x0, y0)
        ix1, iy0 = mm2px(x1, y1)
        ix0, ix1 = max(0, min(ix0, ix1)), min(GRID - 1, max(ix0, ix1))
        iy0, iy1 = max(0, min(iy0, iy1)), min(GRID - 1, max(iy0, iy1))
        return bool(np.any(mask[iy0:iy1 + 1, ix0:ix1 + 1]))

    def mark_box(x0: float, y0: float, x1: float, y1: float, margin: float = 0.12):
        ix0, iy1 = mm2px(x0 - margin, y0 - margin)
        ix1, iy0 = mm2px(x1 + margin, y1 + margin)
        ix0, ix1 = max(0, min(ix0, ix1)), min(GRID - 1, max(ix0, ix1))
        iy0, iy1 = max(0, min(iy0, iy1)), min(GRID - 1, max(iy0, iy1))
        obs[iy0:iy1 + 1, ix0:ix1 + 1] = True
        obs_text_boxes[iy0:iy1 + 1, ix0:ix1 + 1] = True

    def mark_line(pts: list[tuple[float, float]], w_mm: float, margin: float = 0.10):
        w_px = max(1, px_r(w_mm + 2 * margin))
        for grid_arr in (obs, obs_leaders):
            tmp = Image.fromarray((grid_arr.astype(np.uint8)) * 255)
            ImageDraw.Draw(tmp).line([mm2px(*p) for p in pts], fill=255, width=w_px)
            grid_arr[:, :] = np.array(tmp) > 0

    # 5. Clean old Layer-3 stray objects & align board-level labels cleanly
    tp_box_ids = {"9a633b944b79f61c", "03de1eb02600e5b8", "8313cd55d48aab9e", "5130e9ae4f8b24d0"}
    removed_l3 = 0
    board_labels = []
    title_exists = False
    max_board_idx = start_board

    for (tp, oid), (idx, hdr, b) in list(active_recs.items()):
        max_board_idx = max(max_board_idx, idx)
        if tp in ("STRING", "POLY", "LINE", "ARC") and b.get("layerId") == 3:
            if oid == "965b2d885e294055":  # Remove JLCJLCJLCJLC placeholder
                lines[idx] = f"{lines[idx].split('||', 1)[0]}|||"
                removed_l3 += 1
            elif tp == "POLY" and oid in tp_box_ids:
                polylines, _ = decode_epcb_paths(b.get("path", []))
                for pl in polylines:
                    wpts = [(p[0] * MIL_TO_MM, p[1] * MIL_TO_MM) for p in pl]
                    if len(wpts) >= 2:
                        mark_line(wpts, b.get("width", 6) * MIL_TO_MM, margin=0.14)
            elif tp == "STRING":
                txt = b.get("text", "")
                is_tp_lbl = txt in ("G6", "G7", "G2", "G3", "-", "C1", "C2", "C3", "C4") and b.get("y", 0) > mm2mil(94.0)
                is_title = "FAST CHARGER" in txt.upper()
                if txt in ("G6", "G7", "G2", "G3", "-") and b.get("y", 0) > mm2mil(94.0):
                    b["fontSize"] = 31.5
                    b["strokeWidth"] = 6.0
                    b["y"] = mm2mil(94.45)  # Strictly aligned horizontal baseline
                    b["angle"] = 0
                elif txt in ("C1", "C2", "C3", "C4") and b.get("y", 0) > mm2mil(94.0):
                    b["fontSize"] = 32.0
                    b["strokeWidth"] = 6.0
                    b["y"] = mm2mil(96.35)
                    b["angle"] = 0
                elif is_title:
                    title_exists = True
                    b["text"] = "6-PORT 760W FAST CHARGER V2.0.2"
                    b["fontSize"] = 36.0
                    b["strokeWidth"] = 6.0
                    b["x"] = mm2mil(48.50)
                    b["y"] = mm2mil(98.65)
                    b["angle"] = 0
                elif txt in ("C1 140W", "C2 140W", "C3 140W", "C4 140W"):
                    b["fontSize"] = 32.0
                    b["strokeWidth"] = 6.0
                elif txt in ("A1 30W", "A2 30W"):
                    b["fontSize"] = 32.0
                    b["strokeWidth"] = 6.0
                elif txt in ("DC IN 31-32V", "IN 31.5V 60A MAX"):
                    b["text"] = "IN 31.5V 60A MAX"
                    b["fontSize"] = 32.0
                    b["strokeWidth"] = 6.0
                    b["y"] = mm2mil(41.20)
                elif txt == "FAN 12V":
                    b["fontSize"] = 32.0
                    b["strokeWidth"] = 6.0
                elif txt in ("+", "-"):
                    b["fontSize"] = max(36.0, float(b.get("fontSize", 36)))
                    b["strokeWidth"] = 6.0
                else:
                    b["fontSize"] = max(31.5, float(b.get("fontSize", 31.5)))
                    b["strokeWidth"] = max(6.0, float(b.get("strokeWidth", 6.0)))

                bx, by = b["x"] * MIL_TO_MM, b["y"] * MIL_TO_MM
                fsz, lw = float(b["fontSize"]), float(b["strokeWidth"])
                rot = int(round(b.get("angle", 0)))
                tw, th = text_dims_mm(b["text"], fsz, lw, rot)
                placed_ok = False
                if is_tp_lbl:
                    if box_clear(bx - tw * 0.5, by - th * 0.5, bx + tw * 0.5, by + th * 0.5, obs_gts | obs_text_boxes):
                        placed_ok = True
                elif is_title:
                    # Search top safe zone first, then bottom open zone
                    top_ys = [98.65, 98.50, 98.80, 98.35, 98.20, 98.95]
                    top_xs = [48.50 + d for d in (0, -2, 2, -4, 4, -6, 6, -8, 8, -10, 10, -12, 12, -14, 14)]
                    for ny in top_ys:
                        for nx in top_xs:
                            if box_clear(nx - tw * 0.5, ny - th * 0.5, nx + tw * 0.5, ny + th * 0.5, obs_gts | obs_text_boxes):
                                b["x"], b["y"] = mm2mil(nx), mm2mil(ny)
                                bx, by = nx, ny
                                placed_ok = True
                                break
                        if placed_ok:
                            break
                    if not placed_ok:
                        for ny in [2.2, 2.8, 3.4, 4.0, 1.6]:
                            for nx in [62.0 + d for d in (0, -2, 2, -4, 4, -6, 6, -8, 8, -10, 10)]:
                                if box_clear(nx - tw * 0.5, ny - th * 0.5, nx + tw * 0.5, ny + th * 0.5, obs):
                                    b["x"], b["y"] = mm2mil(nx), mm2mil(ny)
                                    bx, by = nx, ny
                                    placed_ok = True
                                    break
                            if placed_ok:
                                break
                else:
                    for r_step in [0.0] + [k * 0.25 for k in range(1, 20)]:
                        for dx, dy in ([(0, 0)] if r_step == 0 else [(r_step, 0), (-r_step, 0), (0, r_step), (0, -r_step)]):
                            nx, ny = bx + dx, by + dy
                            if box_clear(nx - tw * 0.5, ny - th * 0.5, nx + tw * 0.5, ny + th * 0.5, obs):
                                b["x"], b["y"] = mm2mil(nx), mm2mil(ny)
                                bx, by = nx, ny
                                placed_ok = True
                                break
                        if placed_ok:
                            break
                if placed_ok:
                    mark_box(bx - tw * 0.5, by - th * 0.5, bx + tw * 0.5, by + th * 0.5, margin=0.14)
                    hdr_s = lines[idx].split("||", 1)[0]
                    lines[idx] = f"{hdr_s}||{json.dumps(b, separators=(',', ':'), ensure_ascii=False)}|"
                    board_labels.append((b["text"], bx, by, tw, th))
                else:
                    lines[idx] = f"{lines[idx].split('||', 1)[0]}|||"
                    removed_l3 += 1
            else:
                lines[idx] = f"{lines[idx].split('||', 1)[0]}|||"
                removed_l3 += 1

    added_extra = []
    # Idempotently restore any essential board labels if earlier runs deleted them
    expected_board_labels = [
        ("6-PORT 760W FAST CHARGER V2.0.2", 48.50, 98.65, 36.0, 6.0, True),
        ("C3", 33.47, 96.35, 32.0, 6.0, False),
        ("G6", 35.50, 94.45, 31.5, 6.0, False),
        ("G2", 40.58, 94.45, 31.5, 6.0, False),
        ("IN 31.5V 60A MAX", 9.60, 41.50, 32.0, 6.0, False),
        ("A2 30W", 94.80, 24.10, 31.5, 6.0, False),
    ]
    for r_i, (txt_e, ex_mm, ey_mm, fsz_e, lw_e, is_t) in enumerate(expected_board_labels):
        already = any(
            t == txt_e and math.hypot(bx - ex_mm, by - ey_mm) < 3.0
            for t, bx, by, _, _ in board_labels
        )
        if already:
            continue
        tw, th = text_dims_mm(txt_e, fsz_e, lw_e, 0)
        tx, ty, placed_t = ex_mm, ey_mm, False
        if is_t:
            search_ys = [98.65, 98.50, 98.80, 98.35, 98.20, 98.95]
            search_xs = [48.50 + d for d in (0, -2, 2, -4, 4, -6, 6, -8, 8, -10, 10, -12, 12, -14, 14)]
            mask_chk = obs_gts | obs_text_boxes
        elif txt_e in ("C3", "G6", "G2", "A2 30W"):
            search_ys = [ey_mm] if txt_e != "A2 30W" else [24.10, 24.05, 24.15, 23.95, 23.80, 23.55]
            search_xs = [ex_mm + d for d in (0.0, -0.3, 0.3, -0.6, 0.6, -0.9, 0.9, -1.5, 1.5)]
            mask_chk = obs_gts | obs_text_boxes
        else:
            search_ys = [ey_mm + dy for dy in (0.0, 0.25, -0.25, 0.5, -0.5, 0.75, -0.75, 1.0, -1.0, 1.5, -1.5, -2.0, 2.0, -2.5, 2.5)]
            search_xs = [ex_mm + dx for dx in (0.0, 0.4, -0.4, 0.8, -0.8, 1.2, -1.2, 1.6, -1.6, 2.0, -2.0)]
            mask_chk = obs
        for ny in search_ys:
            for nx in search_xs:
                if box_clear(nx - tw * 0.5, ny - th * 0.5, nx + tw * 0.5, ny + th * 0.5, mask_chk):
                    tx, ty, placed_t = nx, ny, True
                    break
            if placed_t:
                break
        if not placed_t and is_t:
            for ny in [2.2, 2.8, 3.4, 4.0, 1.6]:
                for nx in [62.0 + d for d in (0, -2, 2, -4, 4, -6, 6, -8, 8, -10, 10)]:
                    if box_clear(nx - tw * 0.5, ny - th * 0.5, nx + tw * 0.5, ny + th * 0.5, obs):
                        tx, ty, placed_t = nx, ny, True
                        break
                if placed_t:
                    break
        if placed_t:
            mark_box(tx - tw * 0.5, ty - th * 0.5, tx + tw * 0.5, ty + th * 0.5, margin=0.14)
            shdr = {"type": "STRING", "ticket": alloc_ticket(), "id": f"v202silk_lbl_{r_i}_{uuid.uuid4().hex[:6]}"}
            sbody = {
                "partitionId": "", "groupId": 0, "layerId": 3, "x": mm2mil(tx), "y": mm2mil(ty),
                "text": txt_e, "fontFamily": "default", "fontSize": fsz_e, "strokeWidth": lw_e,
                "bold": 0, "italic": 0, "origin": "CENTER_MIDDLE", "angle": 0, "reverse": False,
                "expansion": 0, "mirror": False, "locked": False, "zIndex": -1, "specialColor": "#000000",
            }
            added_extra.append(f"{json.dumps(shdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(sbody, separators=(',', ':'), ensure_ascii=False)}|")
            board_labels.append((txt_e, tx, ty, tw, th))

    # Hide TP* designators
    for des, inf in comp_info.items():
        if inf["is_tp"]:
            idx, hdr, b = des_attr[inf["cid"]]
            b["valueVisible"] = False
            b["keyVisible"] = False
            lines[idx] = f"{lines[idx].split('||', 1)[0]}||{json.dumps(b, separators=(',', ':'), ensure_ascii=False)}|"

    # 6. Pure tight-adjacent placement ONLY (strictly >= 31.5 mil / 6.0 mil, zero leaders; hide if cramped)
    def tier_rank(des: str) -> tuple:
        inf = comp_info[des]
        is_t0 = des[0] in ("J", "F", "L", "D") or des.startswith("RT") or inf["is_cap_can"]
        is_t1 = des[0] in ("U", "Q")
        t = 0 if is_t0 else (1 if is_t1 else 2)
        return (t, inf["area"], des)

    bom_sorted = sorted([d for d, inf in comp_info.items() if not inf["is_tp"]], key=tier_rank)

    def bbox_edge_dist(b1: tuple[float, float, float, float], b2: tuple[float, float, float, float]) -> float:
        dx = max(0.0, b1[0] - b2[2], b2[0] - b1[2])
        dy = max(0.0, b1[1] - b2[3], b2[1] - b1[3])
        return math.hypot(dx, dy)

    def find_tight_adjacent(des: str):
        inf = comp_info[des]
        bb = inf["bbox"]
        bcx, bcy = 0.5 * (bb[0] + bb[2]), 0.5 * (bb[1] + bb[3])
        is_big = des[0] in ("J", "F", "L", "U", "Q") or des == "D1401" or inf["is_cap_can"]
        tiers = [(36.0, 6.0), (32.0, 6.0), (31.5, 6.0)] if is_big else [(32.0, 6.0), (31.5, 6.0)]

        r_max = 1.65
        gx0, gx1 = max(0.8, bb[0] - r_max), min(99.2, bb[2] + r_max)
        gy0, gy1 = max(0.8, bb[1] - r_max), min(93.6, bb[3] + r_max)
        xs = np.arange(round(gx0, 2), gx1 + 0.01, 0.14)
        ys = np.arange(round(gy0, 2), gy1 + 0.01, 0.14)

        cands = []
        for py in ys:
            for px in xs:
                d_own = dist_pt_to_bbox(px, py, bb)
                if d_own > r_max:
                    continue
                off_axis = min(abs(px - bcx), abs(py - bcy))
                cands.append((d_own + 0.14 * min(off_axis, 1.5), d_own, float(px), float(py), 0))
                cands.append((d_own + 0.55 + 0.14 * min(off_axis, 1.5), d_own, float(px), float(py), 90))
        cands.sort(key=lambda t: t[0])

        for fsz_mil, lw_mil in tiers:
            best_soft = None
            for base_sc, d_own, px, py, rot in cands:
                if best_soft is not None and base_sc >= best_soft[0]:
                    return best_soft[1]
                tw, th = text_dims_mm(des, fsz_mil, lw_mil, rot)
                tbox = (px - tw * 0.5, py - th * 0.5, px + tw * 0.5, py + th * 0.5)
                if bbox_edge_dist(tbox, bb) > 1.05:
                    continue
                if not box_clear(*tbox, obs):
                    continue
                ambig = False
                if d_own > 0.50:
                    for od, oinf in comp_info.items():
                        if od == des or oinf["is_tp"]:
                            continue
                        d_other = dist_pt_to_bbox(px, py, oinf["bbox"])
                        if d_other + 0.08 < d_own and d_other < 0.85:
                            ambig = True
                            break
                if ambig:
                    continue
                hits_via = box_overlaps(*tbox, obs_vias_soft)
                cand_tuple = (px, py, rot, fsz_mil, lw_mil, d_own, tbox)
                if not hits_via:
                    return cand_tuple
                sc_soft = base_sc + 0.35
                if best_soft is None or sc_soft < best_soft[0]:
                    best_soft = (sc_soft, cand_tuple)
            if best_soft is not None:
                return best_soft[1]
        return None

    placed_adjacent = 0
    hidden_cramped = []
    designator_results = []
    max_center_dist = 0.0

    for des in bom_sorted:
        idx, hdr, b = des_attr[comp_info[des]["cid"]]
        chosen = find_tight_adjacent(des)
        if chosen is not None:
            px, py, rot, fsz_mil, lw_mil, d_own, tbox = chosen
            mark_box(*tbox, margin=0.12)
            placed_adjacent += 1
            max_center_dist = max(max_center_dist, d_own)
            b["layerId"] = 3
            b["x"] = mm2mil(px)
            b["y"] = mm2mil(py)
            b["angle"] = rot
            b["origin"] = "CENTER_MIDDLE"
            b["fontSize"] = fsz_mil
            b["strokeWidth"] = lw_mil
            b["keyVisible"] = False
            b["valueVisible"] = True
            designator_results.append({
                "des": des, "x": round(px, 2), "y": round(py, 2), "rot": rot,
                "fsz_mil": fsz_mil, "lw_mil": lw_mil, "d_mm": round(d_own, 2), "leader": False,
            })
        else:
            b["keyVisible"] = False
            b["valueVisible"] = False
            hidden_cramped.append(des)
        lines[idx] = f"{lines[idx].split('||', 1)[0]}||{json.dumps(b, separators=(',', ':'), ensure_ascii=False)}|"

    # Write updated PCB2.epcb2
    out_lines = [ln for ln in lines if ln.strip() != ""]
    if added_extra:
        if out_lines and not out_lines[-1].endswith("|"):
            out_lines[-1] += "|"
        out_lines.extend(added_extra)
    if out_lines and out_lines[-1].endswith("|") and not out_lines[-1].endswith("|||"):
        out_lines[-1] = out_lines[-1][:-1]
    PCB_PATH.write_bytes("\n".join(out_lines).encode("utf-8"))

    # Render clean verification PNGs (including cap cans in orange-outline & board titles in green!)
    img_vis = Image.new("RGB", (GRID, GRID), (16, 20, 26))
    arr = np.array(img_vis)
    arr[obs] = (28, 42, 52)
    arr[obs_cap_cans] = (55, 48, 25)
    arr[obs_gts] = (140, 32, 32)
    img_vis = Image.fromarray(arr)
    dr_vis = ImageDraw.Draw(img_vis)
    for txt, bx, by, tw, th in board_labels:
        p0, p1 = mm2px(bx - tw * 0.5, by + th * 0.5), mm2px(bx + tw * 0.5, by - th * 0.5)
        dr_vis.rectangle([p0[0], p0[1], p1[0], p1[1]], outline=(110, 255, 140), width=2)
    for res_d in designator_results:
        tw, th = text_dims_mm(res_d["des"], res_d["fsz_mil"], res_d["lw_mil"], res_d["rot"])
        p0, p1 = mm2px(res_d["x"] - tw * 0.5, res_d["y"] + th * 0.5), mm2px(res_d["x"] + tw * 0.5, res_d["y"] - th * 0.5)
        col = (255, 215, 64) if not res_d["leader"] else (80, 230, 255)
        dr_vis.rectangle([p0[0], p0[1], p1[0], p1[1]], outline=col, width=2)
        dr_vis.text((p0[0] + 2, p0[1] + 1), res_d["des"], fill=col)
    for ln_e in added_extra:
        if '"type":"POLY"' in ln_e:
            pb = json.loads(ln_e.split("||", 1)[1][:-1])
            pls, _ = decode_epcb_paths(pb["path"])
            for pl in pls:
                dr_vis.line([mm2px(p[0] * MIL_TO_MM, p[1] * MIL_TO_MM) for p in pl], fill=(80, 230, 255), width=3)

    img_vis.resize((1200, 1200)).save(IMG_OVERVIEW)
    img_vis.crop((1000, 80, 1800, 640)).save(IMG_ZOOM_C1C2)
    img_vis.crop((40, 400, 800, 1240)).save(IMG_ZOOM_F1401)

    summary = {
        "total_bom_designators": sum(1 for inf in comp_info.values() if not inf["is_tp"]),
        "placed_adjacent": placed_adjacent,
        "hidden_cramped_count": len(hidden_cramped),
        "hidden_cramped": hidden_cramped,
        "hidden_big_parts": [d for d in hidden_cramped if d[0] in ("J", "F", "L", "U", "Q") or d == "D1401"],
        "removed_old_l3_count": removed_l3,
        "board_strings_kept_updated": len(board_labels),
        "leader_polylines_added": 0,
        "max_adjacent_center_dist_mm": round(max_center_dist, 2),
        "min_font_size_mil": min((r["fsz_mil"] for r in designator_results), default=0),
        "min_stroke_width_mil": min((r["lw_mil"] for r in designator_results), default=0),
        "horizontal_0deg_count": sum(1 for r in designator_results if r["rot"] == 0),
        "vertical_90deg_count": sum(1 for r in designator_results if r["rot"] == 90),
    }
    SUMMARY_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
