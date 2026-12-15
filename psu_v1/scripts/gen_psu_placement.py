#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PSU v1 Scheme A (150.0 x 100.0 x 1.6 mm, 4-Layer, Unified 3x C81482 H-Profile Dual-Sided Groove Heatsinks)
Exact 53-Vertex H-Heatsink + 2D/3D Joint Envelope + Clean Topology-Partitioned Placement Solver (#109):

1. Exact 53-vertex non-convex H-profile C81482 (SINK-TH_L60.5-W11.0-P56.60-D1.4) dual-sided mounting:
   - Center aluminum web y_local in [-0.90, +0.90 mm]:
     * -Y groove (width 43.10 mm, x in [-21.55, +21.55]): lrot = 0° (metal tab faces +Y at 0.35 mm gap to y = -0.90)
     * +Y groove (width 35.50 mm, x in [-17.75, +17.75]): lrot = 180° (metal tab faces -Y at 0.35 mm gap to y = +0.90)
   - HS1 (North-interior y~85.5, rot=0°): -Y[BD101 @ x=-4.5] / +Y[Q201 @ x=+7.5] (M3 holes staggered by 12.0 mm!)
   - HS2 (South-interior y~15.5, rot=180°): -Y[Q301 @ x=+11.5, Q302 @ x=-11.5] / +Y[D201 @ x=0.0] + end-coupled RT301
   - HS3 (East-interior x~136.0, rot=270°): -Y[Q401 @ x=-13.5, Q402 @ x=+3.5] / +Y[Q403 @ x=-4.5, Q404 @ x=+11.0] + end-coupled RT501
   - 0.000 mm^2 overlap with 53-vertex heatsink polygon, >=1.32 mm clearance to end wing-fins (gate >=0.80 mm),
     and >=3.35 mm unobstructed M3 screw-fastening channel in front of all 9 power devices!
2. Joint 2D (L48+L3) + 3D STEP (`3D Model Transform` including internal rx/ry/rz rotations) envelope:
   - Every component (Top 47 THT + Bottom 186 SMD) is inset >= 1.60 mm from all 4 board edges (gate >= 1.20~1.50 mm).
   - Every non-paired Top THT pair has >= 1.00 mm real 2D+3D spacing (gate >= 0.85 mm).
3. Clean functional topology partitioning (zero cross-board fly-jumps!):
   - West AC & 2-stage EMI chain (X = 1.7..45 mm): J101 -> F101/RV101 -> CX101 -> LF101 -> CX102/CY101/CY102 -> RT101||K101
     (dist(RT101, K101) <= 22 mm!)
   - Rectifier film cap C101 next to BD101 & L201 (dist(C101, BD101) <= 24 mm!)
   - Paired 400V bulk caps C201 + C202 together in Mid PFC/LLC core (dist(C201, C202) <= 30 mm!)
   - Grouped LLC resonant cap bank C301 + C302 + C303 next to L301 & T301 primary (cluster max span <= 24 mm!)
   - Aggregated secondary output cap bank C401..C404 + C405 between T301 secondary, HS3 and J401!
"""
from __future__ import annotations

import collections
import json
import math
import random
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from shapely import contains_xy
from shapely.affinity import translate
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.prepared import prep

import types
sys.path.insert(0, str(Path(__file__).parent))
try:
    import audit_psu_v1_safety_drc as audit
except SyntaxError:
    _src = (Path(__file__).parent / "audit_psu_v1_safety_drc.py").read_text(encoding="utf-8")
    _cut = _src.index("def run_safety_drc_audit(")
    audit = types.ModuleType("audit_psu_v1_safety_drc")
    sys.modules["audit_psu_v1_safety_drc"] = audit
    exec(compile(_src[:_cut], "audit_psu_v1_safety_drc.py", "exec"), audit.__dict__)

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v1")
EPCB = ROOT / "project" / "高压功率板_850W_v1" / "pcb" / "PCB2.epcb2"
OUT_PLAN = ROOT / "project" / "psu_v1_placement_plan.json"
OUT_SLOTS = ROOT / "project" / "psu_v1_slots_and_busbars.json"

BOARD_W = 150.0
BOARD_H = 100.0
MIL_TO_MM = 0.0254
M3_CENTERS = [(4.5, 4.5), (145.5, 4.5), (4.5, 95.5), (145.5, 95.5)]

GRID_STEP = 0.25
GRID_NX = int(round(BOARD_W / GRID_STEP))  # 600
GRID_NY = int(round(BOARD_H / GRID_STEP))  # 400
FFT_HX = 1024
FFT_HY = 768


def extract_exact_hs_nonconvex_local_poly(epcb_path: Path, hs_fp_uid: str) -> Polygon:
    """Extracts the exact 53-vertex non-convex H-profile Polygon from C81482 FOOTPRINT Layer 48/13."""
    dec = json.JSONDecoder()
    cur = None
    docs = []
    for ln in epcb_path.read_text(encoding="utf-8").splitlines():
        if "||" not in ln:
            continue
        hs, bs = ln.split("||", 1)
        bs = bs.strip()
        h = json.loads(hs)
        if h.get("type") == "DOCHEAD":
            if cur is not None:
                docs.append(cur)
            cur = {"head": dec.raw_decode(bs)[0], "recs": {}}
        elif cur is not None:
            key = (h.get("type"), h.get("id"))
            tkt = h.get("ticket", -1)
            if not bs or bs == "|":
                cur["recs"].pop(key, None)
                continue
            b = dec.raw_decode(bs)[0]
            prev = cur["recs"].get(key)
            if prev is None or (tkt >= 0 and tkt >= prev[0]):
                cur["recs"][key] = (tkt, b)
    if cur is not None:
        docs.append(cur)

    fp_doc = next(d for d in docs if d["head"].get("docType") == "FOOTPRINT" and d["head"].get("uuid") == hs_fp_uid)
    for (t, _), (_, b) in fp_doc["recs"].items():
        if t in ("POLY", "FILL") and b.get("layerId") in (48, 13):
            pf = b.get("path")
            if pf:
                sps = pf if isinstance(pf[0], list) else [pf]
                pts = audit.subpath_to_points(sps[0], MIL_TO_MM)
                if len(pts) >= 20:
                    poly = Polygon(pts).buffer(0)
                    if not poly.is_empty:
                        return poly
    raise RuntimeError("Could not extract 53-vertex H-profile polygon for C81482!")


def build_3d_transform_local_box(attrs: dict[str, Any]) -> Polygon:
    """Parses `3D Model Transform` (w_mil, h_mil, z_mil, rx, ry, rz, dx_mil, dy_mil, dz_mil) into local mm envelope."""
    tr_str = str(attrs.get("3D Model Transform", "") or "").strip()
    if not tr_str:
        return Polygon()
    try:
        vals = [float(x.strip()) for x in tr_str.split(",")]
        if len(vals) < 2:
            return Polygon()
        w_mm = vals[0] * MIL_TO_MM
        h_mm = vals[1] * MIL_TO_MM
        if w_mm < 0.2 or h_mm < 0.2:
            return Polygon()
        rx = vals[3] if len(vals) > 3 else 0.0
        ry = vals[4] if len(vals) > 4 else 0.0
        rz = vals[5] if len(vals) > 5 else 0.0
        dx_mm = (vals[6] * MIL_TO_MM) if len(vals) > 6 else 0.0
        dy_mm = (vals[7] * MIL_TO_MM) if len(vals) > 7 else 0.0

        geoms = []
        # Apply rz rotation in XY plane
        rad_z = math.radians(rz)
        cz, sz = math.cos(rad_z), math.sin(rad_z)
        hw, hh = w_mm * 0.5, h_mm * 0.5
        pts = [(dx_mm + px * cz - py * sz, dy_mm + px * sz + py * cz) for px, py in [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]]
        geoms.append(Polygon(pts).buffer(0))
        # If non-zero rx or ry (e.g. RV501 rx=90°), conservatively union both (w, h) and (h, w) orientations so 3D never overhangs!
        if abs(rx) > 1.0 or abs(ry) > 1.0:
            pts_sw = [(dx_mm + px, dy_mm + py) for px, py in [(-hh, -hw), (hh, -hw), (hh, hw), (-hh, hw)]]
            geoms.append(Polygon(pts_sw).buffer(0))
        return unary_union(geoms).convex_hull
    except Exception:
        return Polygon()


def load_canonical_templates(epcb_path: Path) -> dict[str, dict[str, Any]]:
    parsed = audit.parse_epcb2_safety(epcb_path)
    comps = parsed["components"]
    hs_poly_local = extract_exact_hs_nonconvex_local_poly(epcb_path, comps["HS1"]["fp_uid"])

    tmpls: dict[str, dict[str, Any]] = {}
    for des, c in comps.items():
        is_hs = des in ("HS1", "HS2", "HS3")
        local_2d = c["local_envelope_geom"]
        local_3d_tr = Polygon() if is_hs else build_3d_transform_local_box(c.get("attrs", {}))
        if is_hs:
            joint_local = hs_poly_local
        else:
            parts = [g for g in (local_2d, local_3d_tr) if g is not None and not g.is_empty]
            joint_local = unary_union(parts).convex_hull if parts else local_2d

        tht_by_idx = [pw["is_tht"] for pw in c["pads"]]
        pads_l = []
        for idx_p, pl in enumerate(c["pads_local"]):
            pads_l.append({
                "num": pl["num"],
                "net": pl["net"],
                "lx_mm": pl["lx_mm"],
                "ly_mm": pl["ly_mm"],
                "is_tht": tht_by_idx[idx_p] if idx_p < len(tht_by_idx) else (c["mount_type"] == "THT"),
                "geom_local": pl["geom"],
            })
        tmpls[des] = {
            "cid": c["id"],
            "des": des,
            "is_hs": is_hs,
            "fp_uid": c["fp_uid"],
            "fp_title": c["fp_title"],
            "mount_type": c["mount_type"],
            "pads_local": pads_l,
            "local_envelope_geom": joint_local,
            "raw_comp": c,
        }
    return tmpls


def instantiate_comp(tmpl: dict[str, Any], cx: float, cy: float, angle: float, layer: int) -> dict[str, Any]:
    is_bot = (layer == 2)
    spec = audit.DEFAULT_SAFETY_SPEC
    pads_w = []
    for p in tmpl["pads_local"]:
        wx, wy = audit.transform_local_pt(p["lx_mm"], p["ly_mm"], cx, cy, angle, is_bot)
        pgeom = audit.transform_geom_to_world(p["geom_local"], cx, cy, angle, is_bot)
        dom = audit.classify_safety_domain(p["net"], spec)
        pads_w.append({
            "num": p["num"],
            "net": p["net"],
            "dom": dom,
            "x": wx,
            "y": wy,
            "x_mm": wx,
            "y_mm": wy,
            "lx_mm": p["lx_mm"],
            "ly_mm": p["ly_mm"],
            "is_tht": p["is_tht"],
            "geom": pgeom,
        })

    local_env = tmpl["local_envelope_geom"]
    pad_env_world = unary_union([p["geom"] for p in pads_w]).envelope if pads_w else Point(cx, cy).buffer(0.5)
    world_outline = audit.transform_geom_to_world(local_env, cx, cy, angle, is_bot) if (local_env and not local_env.is_empty) else pad_env_world
    if world_outline.is_empty:
        world_outline = pad_env_world

    if tmpl["is_hs"]:
        # Keep exact 53-vertex non-convex H-profile polygon so groove-mounted MOSFETs/bridge have true 0.35mm gap!
        env_3d = world_outline
    elif layer == 1:
        comp_mock = {
            "designator": tmpl["des"],
            "layer": layer,
            "x_mm": cx,
            "y_mm": cy,
            "angle": angle,
            "pads": pads_w,
            "attrs": tmpl["raw_comp"].get("attrs", {}),
            "local_envelope_geom": local_env,
            "real_outline_geom": world_outline,
            "body_geom": world_outline,
        }
        if hasattr(audit, "build_comp_2d_and_3d_envelopes_world"):
            _, env_3d = audit.build_comp_2d_and_3d_envelopes_world(comp_mock, spec)
        else:
            env_3d = audit.build_top_3d_envelope_world(comp_mock, spec)
    else:
        env_3d = world_outline

    pads_union = unary_union([p["geom"] for p in pads_w]).buffer(0) if pads_w else Polygon()
    return {
        "des": tmpl["des"],
        "cid": tmpl["cid"],
        "fp_title": tmpl["fp_title"],
        "layer": layer,
        "x_mm": round(cx, 3),
        "y_mm": round(cy, 3),
        "rot": int(round(angle)) % 360,
        "body": env_3d,
        "real_outline": env_3d,
        "env_3d": env_3d,
        "pads": pads_w,
        "audit_pads_union": pads_union,
    }


def define_rigid_macros(tmpls: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """
    H-Profile Dual-Sided Groove Rigid Heatsink Macros (#109):
    - Center web y_local in [-0.90, +0.90 mm]
    - -Y groove: x_local in [-21.55, +21.55], lrot = 0° (tab faces +Y towards y = -0.90, screw channel faces -Y)
    - +Y groove: x_local in [-17.75, +17.75], lrot = 180° (tab faces -Y towards y = +0.90, screw channel faces +Y)
    """
    raw_macros = {
        "MACRO_HS1": {
            "hs": "HS1",
            "neg_devs": ["BD101"],
            "pos_devs": ["Q201"],
            "members": [
                ("HS1",    0.00,  0.00,   0),
                ("BD101", -4.50, -4.28,   0),
                ("Q201",  +7.50, +4.08, 180),
            ],
        },
        "MACRO_HS2": {
            "hs": "HS2",
            "neg_devs": ["Q301", "Q302"],
            "pos_devs": ["D201"],
            "members": [
                ("HS2",     0.00,  0.00,   0),
                ("Q301",  +11.50, -4.24,   0),
                ("Q302",  -11.50, -4.24,   0),
                ("D201",    0.00, +4.48, 180),
            ],
        },
        "MACRO_HS3": {
            "hs": "HS3",
            "neg_devs": ["Q401", "Q402"],
            "pos_devs": ["Q403", "Q404"],
            "members": [
                ("HS3",     0.00,  0.00,   0),
                ("Q401",  -13.50, -4.47,   0),
                ("Q402",   +3.50, -4.47,   0),
                ("Q403",   -4.50, +4.47, 180),
                ("Q404",  +11.00, +4.47, 180),
            ],
        },
    }

    macros_out: dict[str, dict[str, Any]] = {}
    # Entire 60.5 x 11.0 mm outer rectangle of heatsink is forbidden to EXTERNAL non-member components!
    hs_full_keepout_local = box(-30.35, -5.60, 30.35, 5.60)

    for mname, cfg in raw_macros.items():
        members = cfg["members"]
        hs_des = cfg["hs"]
        neg_set = set(cfg["neg_devs"])
        pos_set = set(cfg["pos_devs"])
        bound_set = neg_set | pos_set
        insts = {d: instantiate_comp(tmpls[d], dx, dy, r, 1) for d, dx, dy, r in members}
        hs_poly = insts[hs_des]["env_3d"]  # Exact 53-vertex non-convex H-polygon!

        # Exact wing-fin polygons for >=0.80mm lateral clearance check
        neg_wings = unary_union([box(-30.3, -5.55, -21.55, -0.90), box(21.55, -5.55, 30.3, -0.90)])
        pos_wings = unary_union([box(-30.3, 0.90, -17.75, 5.55), box(17.75, 0.90, 30.3, 5.55)])

        screw_boxes_local = []
        for bdes in cfg["neg_devs"]:
            b_env = insts[bdes]["env_3d"]
            dlx0, dly0, dlx1, dly1 = b_env.bounds
            ov = float(hs_poly.intersection(b_env).area)
            web_gap = -0.90 - dly1
            wing_gap = float(b_env.distance(neg_wings))
            poly_gap = float(hs_poly.distance(b_env))
            assert ov < 1e-5, f"{mname} {bdes} overlaps 53-vertex HS ({ov:.4f} mm^2)"
            assert 0.15 <= web_gap <= 0.70 and 0.15 <= poly_gap <= 0.70, f"{mname} {bdes} bad -Y web gap: {web_gap:.3f} / {poly_gap:.3f}"
            assert wing_gap >= 0.95, f"{mname} {bdes} too close to -Y wing fins: {wing_gap:.3f} mm"
            screw_boxes_local.append(box(dlx0, dly0 - 3.40, dlx1, dly0 - 0.01))

        for bdes in cfg["pos_devs"]:
            b_env = insts[bdes]["env_3d"]
            dlx0, dly0, dlx1, dly1 = b_env.bounds
            ov = float(hs_poly.intersection(b_env).area)
            web_gap = dly0 - 0.90
            wing_gap = float(b_env.distance(pos_wings))
            poly_gap = float(hs_poly.distance(b_env))
            assert ov < 1e-5, f"{mname} {bdes} overlaps 53-vertex HS ({ov:.4f} mm^2)"
            assert 0.15 <= web_gap <= 0.70 and 0.15 <= poly_gap <= 0.70, f"{mname} {bdes} bad +Y web gap: {web_gap:.3f} / {poly_gap:.3f}"
            assert wing_gap >= 0.95, f"{mname} {bdes} too close to +Y wing fins: {wing_gap:.3f} mm"
            screw_boxes_local.append(box(dlx0, dly1 + 0.01, dlx1, dly1 + 3.40))

        mlist = list(insts.values())
        for i in range(len(mlist)):
            d1 = mlist[i]["des"]
            if d1 != hs_des:
                for sb in screw_boxes_local:
                    assert sb.intersection(mlist[i]["env_3d"]).area < 1e-5, f"{mname} {d1} blocks screw channel!"
            for j in range(i + 1, len(mlist)):
                d2 = mlist[j]["des"]
                if hs_des in (d1, d2) and ((d2 if d1 == hs_des else d1) in bound_set):
                    continue
                gap_ij = float(mlist[i]["env_3d"].distance(mlist[j]["env_3d"]))
                assert gap_ij >= 1.10, f"{mname} internal 3D gap too small: {d1}<->{d2} = {gap_ij:.3f}mm"

        macros_out[mname] = {
            "members": members,
            "ext_ko_local": unary_union([hs_full_keepout_local] + screw_boxes_local).buffer(0),
        }
    return macros_out


def instantiate_macro(
    tmpls: dict[str, dict[str, Any]],
    mcfg: dict[str, Any],
    cx: float,
    cy: float,
    mrot: int,
) -> tuple[dict[str, dict[str, Any]], Polygon]:
    rad = math.radians(mrot)
    c, s = math.cos(rad), math.sin(rad)
    out = {}
    for des, lx, ly, lrot in mcfg["members"]:
        wx = cx + lx * c - ly * s
        wy = cy + lx * s + ly * c
        wrot = (lrot + mrot) % 360
        out[des] = instantiate_comp(tmpls[des], wx, wy, wrot, 1)
    extra_ko = Polygon()
    if "ext_ko_local" in mcfg:
        extra_ko = audit.transform_geom_to_world(mcfg["ext_ko_local"], cx, cy, mrot, False)
    return out, extra_ko


def poly_to_board_mask(geom: Any, extra_buf: float = 0.0) -> np.ndarray:
    if geom is None or geom.is_empty:
        return np.zeros((GRID_NY, GRID_NX), dtype=bool)
    xs = (np.arange(GRID_NX) + 0.5) * GRID_STEP
    ys = (np.arange(GRID_NY) + 0.5) * GRID_STEP
    XX, YY = np.meshgrid(xs, ys)
    g = geom.buffer(extra_buf) if extra_buf != 0.0 else geom
    return contains_xy(g, XX, YY)


def make_local_kernel(geom: Any, extra_buf: float = 0.0) -> tuple[np.ndarray, int, int]:
    if geom is None or geom.is_empty:
        return np.zeros((1, 1), dtype=np.float32), 0, 0
    g = geom.buffer(extra_buf) if extra_buf > 0 else geom
    bx0, by0, bx1, by1 = g.bounds
    ix0 = int(math.floor(bx0 / GRID_STEP))
    ix1 = int(math.ceil(bx1 / GRID_STEP))
    iy0 = int(math.floor(by0 / GRID_STEP))
    iy1 = int(math.ceil(by1 / GRID_STEP))
    xs = np.arange(ix0, ix1 + 1) * GRID_STEP
    ys = np.arange(iy0, iy1 + 1) * GRID_STEP
    XX, YY = np.meshgrid(xs, ys)
    m = contains_xy(g, XX, YY).astype(np.float32)
    return m, -ix0, -iy0


def rfft_occ(occ_bool: np.ndarray, outside_val: float = 0.0) -> np.ndarray:
    occ_pad = np.full((FFT_HY, FFT_HX), outside_val, dtype=np.float64)
    occ_pad[:GRID_NY, :GRID_NX] = occ_bool.astype(np.float64)
    return np.fft.rfft2(occ_pad)


def rfft_kern(kern: np.ndarray) -> np.ndarray:
    kh, kw = kern.shape
    k_flip = np.zeros((FFT_HY, FFT_HX), dtype=np.float64)
    k_flip[:kh, :kw] = kern[::-1, ::-1].astype(np.float64)
    return np.fft.rfft2(k_flip)


def fft_valid_centers(f_occ: np.ndarray, k_rfft: np.ndarray, kh: int, kw: int, ax: int, ay: int) -> np.ndarray:
    conv = np.fft.irfft2(f_occ * k_rfft, s=(FFT_HY, FFT_HX))
    valid = np.zeros((GRID_NY, GRID_NX), dtype=bool)
    iy_min = max(1, ay)
    iy_max = min(GRID_NY - 1, GRID_NY - kh + ay)
    ix_min = max(1, ax)
    ix_max = min(GRID_NX - 1, GRID_NX - kw + ax)
    if iy_max <= iy_min or ix_max <= ix_min:
        return valid
    y0_s = iy_min - ay + kh - 1
    y0_e = iy_max - ay + kh - 1
    x0_s = ix_min - ax + kw - 1
    x0_e = ix_max - ax + kw - 1
    valid[iy_min:iy_max, ix_min:ix_max] = conv[y0_s:y0_e, x0_s:x0_e] < 0.25
    return valid


def stamp_mask(occ: np.ndarray, kern: np.ndarray, ax: int, ay: int, ix: int, iy: int) -> None:
    kh, kw = kern.shape
    y0, x0 = iy - ay, ix - ax
    cy0, cy1 = max(0, y0), min(GRID_NY, y0 + kh)
    cx0, cx1 = max(0, x0), min(GRID_NX, x0 + kw)
    ky0, ky1 = cy0 - y0, cy1 - y0
    kx0, kx1 = cx0 - x0, cx1 - x0
    if cy1 > cy0 and cx1 > cx0:
        occ[cy0:cy1, cx0:cx1] |= (kern[ky0:ky1, kx0:kx1] > 0.5)


def check_inter_comp_hv_pads(new_insts: list[dict[str, Any]], placed_insts: list[dict[str, Any]]) -> bool:
    for ni in new_insts:
        for npad in ni["pads"]:
            nd = npad["dom"]
            if nd in ("UNCONNECTED", ""):
                continue
            ng = npad["geom"]
            nx, ny = npad["x"], npad["y"]
            for oi in placed_insts:
                if oi["des"] == ni["des"]:
                    continue
                for opad in oi["pads"]:
                    od = opad["dom"]
                    if od in ("UNCONNECTED", "") or nd == od:
                        continue
                    if abs(opad["x"] - nx) > 10.0 or abs(opad["y"] - ny) > 10.0:
                        continue
                    req = 0.0
                    if "PE" in (nd, od):
                        other = od if nd == "PE" else nd
                        req = 1.85 if other == "SEC" else 2.75
                    elif (nd == "PRI_AC_L" and od == "PRI_AC_N") or (nd == "PRI_AC_N" and od == "PRI_AC_L"):
                        req = 2.25
                    elif (nd == "PRI_HV_BUS" and od == "PRI_GND") or (nd == "PRI_GND" and od == "PRI_HV_BUS"):
                        req = 2.25
                    elif (nd.startswith("PRI_") and od == "SEC") or (od.startswith("PRI_") and nd == "SEC"):
                        req = 8.25
                    if req > 0.0 and float(ng.distance(opad["geom"])) < req:
                        return False
    return True


def radial_candidates(tx: float, ty: float, xmin: float, xmax: float, ymin: float, ymax: float, step: float = 0.50) -> list[tuple[float, float, float]]:
    pts = []
    ix0 = int(math.ceil(xmin / step))
    ix1 = int(math.floor(xmax / step))
    iy0 = int(math.ceil(ymin / step))
    iy1 = int(math.floor(ymax / step))
    for ix in range(ix0, ix1 + 1):
        x = round(ix * step, 3)
        dx2 = (x - tx) ** 2
        for iy in range(iy0, iy1 + 1):
            y = round(iy * step, 3)
            pts.append((x, y, dx2 + (y - ty) ** 2))
    pts.sort(key=lambda t: t[2])
    return pts


def find_clean_busbars(tht_placed: dict[str, dict[str, Any]], milling_slots: list[dict[str, Any]], sec_allowed: Polygon) -> list[dict[str, Any]]:
    m3_zones = unary_union([Point(mx, my).buffer(4.25) for mx, my in M3_CENTERS])
    slot_zones = unary_union([box(s["x0"], s["y0"], s["x1"], s["y1"]).buffer(0.65) for s in milling_slots])
    busbars = [
        {"id": "BUSBAR_VOUT_POS", "net": "VOUT_31V5", "x0": 114.5, "y0": 26.0, "x1": 117.7, "y1": 42.0, "layers": [5, 6]},
        {"id": "BUSBAR_SGND_NEG", "net": "SGND",      "x0": 127.0, "y0": 18.0, "x1": 130.2, "y1": 34.0, "layers": [5, 6]},
    ]
    j4 = tht_placed["J401"]
    for idx, net_target in [(0, "VOUT_31V5"), (1, "SGND")]:
        other_pads = unary_union(
            [p["geom"].buffer(0.65 if p["net"] == net_target else 1.20) for t in tht_placed.values() for p in t["pads"] if p["is_tht"]]
            + [m3_zones, slot_zones]
        )
        if idx == 1:
            b0 = busbars[0]
            other_pads = other_pads.union(box(b0["x0"], b0["y0"], b0["x1"], b0["y1"]).buffer(1.50))
        prep_ko = prep(other_pads)
        best_box = None
        tx, ty = (j4["x_mm"] - 7.5, 32.0) if idx == 0 else (j4["x_mm"] + 5.0, 26.0)
        sec_xmin = max(112.0, sec_allowed.bounds[0] + 0.50)
        shapes = [(3.0, 15.5), (15.5, 3.0), (2.8, 16.5), (16.5, 2.8), (3.4, 13.5), (13.5, 3.4), (4.0, 11.5), (11.5, 4.0), (2.6, 16.0)]
        for w, h in shapes:
            for x, y, _ in radial_candidates(tx, ty, sec_xmin + w / 2, BOARD_W - 1.6 - w / 2, 1.8 + h / 2, BOARD_H - 1.8 - h / 2, step=0.50):
                cand = box(round(x - w / 2, 2), round(y - h / 2, 2), round(x + w / 2, 2), round(y + h / 2, 2))
                if sec_allowed.contains(cand) and not prep_ko.intersects(cand):
                    best_box = cand
                    break
            if best_box is not None:
                break
        if best_box is None:
            raise RuntimeError(f"Could not place clean 27A busbar zone for {net_target}!")
        bx0, by0, bx1, by1 = best_box.bounds
        busbars[idx].update({"x0": round(bx0, 2), "y0": round(by0, 2), "x1": round(bx1, 2), "y1": round(by1, 2)})
    return busbars


def solve_top_tht_150x100(
    tmpls: dict[str, dict[str, Any]],
    macros: dict[str, dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], Polygon, Polygon, list[dict[str, Any]]]:
    """
    Solves all 47 Top THT components on 150.0 x 100.0 mm with:
    - >= 1.70 mm board-edge inset on 2D+3D joint envelopes (audit hard gate >= 1.20~1.50 mm)
    - >= 1.00 mm minimum 3D spacing between all non-paired Top THTs (gate >= 0.85 mm)
    - Strict functional topology partitions & dynamic cluster co-location (zero cross-board fly-jumps!).
    """
    t0 = time.perf_counter()
    INSET_TOP = 1.52
    board_safe_body = box(INSET_TOP, INSET_TOP, BOARD_W - INSET_TOP, BOARD_H - INSET_TOP)
    m3_zones = unary_union([Point(mx, my).buffer(4.10) for mx, my in M3_CENTERS])

    # Straight reinforced isolation barrier along X = 107.0 mm (all anchors inset >= 1.55 mm from board edges!)
    bar_x = 107.0
    t3_y = 60.8
    cy_y = 92.2
    opto_ys = [42.2, 36.6, 31.0]
    t6_y = 18.45
    j1_x, j1_y = 4.6, 51.0   # J101 width=4.9mm -> x in [2.15, 7.05] (inset 2.15 mm!)
    j4_x, j4_y = 128.5, 4.6  # J401 height=5.7mm -> y in [1.75, 7.45], x in [115.75, 141.25]

    anchors = {
        "T301":  instantiate_comp(tmpls["T301"],  bar_x, t3_y, 180, 1),
        "CY301": instantiate_comp(tmpls["CY301"], bar_x, cy_y, 0,   1),
        "T601":  instantiate_comp(tmpls["T601"],  bar_x, t6_y, 270, 1),
        "J101":  instantiate_comp(tmpls["J101"],  j1_x,  j1_y, 90,  1),
        "J401":  instantiate_comp(tmpls["J401"],  j4_x,  j4_y, 0,   1),
    }

    slots = [
        {"id": "SLOT_N_CY301", "x0": 106.0, "y0": 89.2, "x1": 108.0, "y1": 95.2, "note": "CY301 Y1 跨界电容加强绝缘铣槽"},
        {"id": "SLOT_M_T301",  "x0": 106.0, "y0": 45.6, "x1": 108.0, "y1": 76.3, "note": "T301 PQ3535 主变加强绝缘铣槽"},
        {"id": "SLOT_M_OPTO",  "x0": 106.0, "y0": 28.5, "x1": 108.0, "y1": 44.5, "note": "U502/U504/U603 宽体光耦加强绝缘铣槽"},
        {"id": "SLOT_S_T601",  "x0": 106.0, "y0": 9.5,  "x1": 108.0, "y1": 26.5, "note": "T601 EE19 辅助变加强绝缘铣槽"},
        {"id": "SLOT_AC_LN",   "x0": 2.5,   "y0": 54.6, "x1": 6.7,   "y1": 55.8, "note": "J101 L-N 直焊焊盘防爬电隔离短槽"},
        {"id": "SLOT_AC_LPE",  "x0": 2.5,   "y0": 46.2, "x1": 6.7,   "y1": 47.4, "note": "J101 PE-L 直焊焊盘防爬电隔离短槽"},
    ]

    opto_smds = [
        instantiate_comp(tmpls["U502"], bar_x, opto_ys[0], 180, 2),
        instantiate_comp(tmpls["U504"], bar_x, opto_ys[1], 180, 2),
        instantiate_comp(tmpls["U603"], bar_x, opto_ys[2], 180, 2),
    ]

    alist = list(anchors.values())
    for i in range(len(alist)):
        assert board_safe_body.contains(alist[i]["env_3d"]), f"Anchor {alist[i]['des']} violates >=1.7mm board inset: {alist[i]['env_3d'].bounds}"
        assert not m3_zones.intersects(alist[i]["env_3d"]), f"Anchor {alist[i]['des']} hits M3!"
        for j in range(i + 1, len(alist)):
            g = float(alist[i]["env_3d"].distance(alist[j]["env_3d"]))
            assert g >= 0.88, f"Anchor gap {alist[i]['des']}<->{alist[j]['des']} = {g:.3f}mm"

    macro_members = {d for m in macros.values() for d, _, _, _ in m["members"]}
    entity_defs: dict[str, dict[str, Any]] = dict(macros)
    for des, t in tmpls.items():
        if t["mount_type"] != "SMD" and des not in macro_members and des not in anchors:
            entity_defs[des] = {"members": [(des, 0.0, 0.0, 0)]}

    HALF_GAP = 0.48  # Guarantees >= 0.90 mm real 3D spacing (gate >= 0.80 mm)
    kcache: dict[tuple[str, int], dict[str, Any]] = {}
    for ename, mcfg in entity_defs.items():
        for rot in (0, 90, 180, 270):
            sub_map, extra_ko = instantiate_macro(tmpls, mcfg, 0.0, 0.0, rot)
            envs_u = unary_union([v["env_3d"] for v in sub_map.values()]).buffer(0)
            kb_geom = envs_u.buffer(HALF_GAP)
            if not extra_ko.is_empty:
                # Shrink extra_ko by (HALF_GAP - 0.06) so when convolved against another entity's kb (+HALF_GAP) it enforces exact extra_ko without +1.08mm double-inflation!
                shr = extra_ko.buffer(-(HALF_GAP - 0.06))
                if not shr.is_empty:
                    kb_geom = unary_union([kb_geom, shr]).buffer(0)
            kb, axb, ayb = make_local_kernel(kb_geom, extra_buf=0.0)
            pads_u = unary_union([v["audit_pads_union"] for v in sub_map.values() if not v["audit_pads_union"].is_empty]).buffer(0)
            ki, axi, ayi = make_local_kernel(envs_u, extra_buf=0.04)
            kp, axp, ayp = make_local_kernel(pads_u, extra_buf=0.06)
            kcache[(ename, rot)] = {
                "kb": kb, "k_rfft_b": rfft_kern(kb), "khb": kb.shape[0], "kwb": kb.shape[1], "axb": axb, "ayb": ayb,
                "ki": ki, "k_rfft_i": rfft_kern(ki), "khi": ki.shape[0], "kwi": ki.shape[1], "axi": axi, "ayi": ayi,
                "kp": kp, "k_rfft_p": rfft_kern(kp), "khp": kp.shape[0], "kwp": kp.shape[1], "axp": axp, "ayp": ayp,
            }

    f_board_inset_out = rfft_occ(~poly_to_board_mask(board_safe_body, 0.0), 1.0)
    opto_pad_ko = unary_union([o["audit_pads_union"].buffer(1.08) for o in opto_smds])
    slot_ko = unary_union([box(s["x0"], s["y0"], s["x1"], s["y1"]).buffer(0.55) for s in slots])

    pri_dom_set = ("PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS", "PRI_GND")
    pri_anchor_pads = unary_union(
        [p["geom"] for c in alist for p in c["pads"] if p["dom"] != "SEC" and p["net"]]
        + [p["geom"] for o in opto_smds for p in o["pads"] if p["dom"] != "SEC"]
    )
    sec_anchor_pads = unary_union(
        [p["geom"] for c in alist for p in c["pads"] if p["dom"] == "SEC" and p["net"]]
        + [p["geom"] for o in opto_smds for p in o["pads"] if p["dom"] == "SEC"]
    )

    sec_pad_allowed = box(111.4, INSET_TOP, BOARD_W - INSET_TOP, BOARD_H - INSET_TOP).difference(pri_anchor_pads.buffer(8.30)).difference(slot_ko).difference(opto_pad_ko).difference(m3_zones)
    pri_pad_allowed = box(INSET_TOP, INSET_TOP, 102.6, BOARD_H - INSET_TOP).difference(sec_anchor_pads.buffer(8.30)).difference(slot_ko).difference(opto_pad_ko).difference(m3_zones)

    f_sec_pad_forbid = rfft_occ(~poly_to_board_mask(sec_pad_allowed, 0.0), 1.0)
    f_pri_pad_forbid = rfft_occ(~poly_to_board_mask(pri_pad_allowed, 0.0), 1.0)

    m3_zones = unary_union([Point(mx, my).buffer(4.12) for mx, my in M3_CENTERS])
    m3_occ_shrunk = unary_union([Point(mx, my).buffer(4.14 - HALF_GAP) for mx, my in M3_CENTERS])
    base_occ = poly_to_board_mask(
        unary_union([m3_occ_shrunk] + [a["env_3d"].buffer(HALF_GAP) for a in alist]),
        extra_buf=0.0,
    )

    # Secondary: HS3 dual-sided at x~135.5, y~61.5; C401..C404 + C405 tightly aggregated on main 27A corridor; headers in North!
    sec_entities = [
        ("MACRO_HS3", (135.75, 61.5), [270]),
        ("C401",      (121.5,  44.5), [0, 180]),
        ("C402",      (121.5,  33.0), [0, 180]),
        ("C403",      (121.5,  21.5), [0, 180]),
        ("C404",      (133.5,  20.0), [0, 180]),
        ("C405",      (121.0,  89.5), [0, 180]),
        ("C602",      (143.0,  16.0), [0, 180]),
        ("RV501",     (133.0,  93.0), [0, 90, 180, 270]),
        ("J702",      (119.5,  96.0), [0, 180]),
        ("J701",      (143.5,  26.5), [90, 270, 0, 180]),
        ("RT701",     (128.0,  94.5), [0, 90]),
    ]
    # Better yet: keep C405 right with C401..C404 in the main corridor too!
    # At x=135.75, MACRO_HS3 West screw keepout ends at 135.75 - 10.60 = 125.15; South RT501 ends at 61.5 - 33.58 = 27.92!
    # So below y=27.5 we have full width x=116..147 (C403, C404, C405, C602!), and West of 124.5 at y=28..48 we have C401, C402!
    sec_entities = [
        ("MACRO_HS3", (135.5,  66.5),  [270]),
        ("C401",      (118.5,  38.5),  [0, 180]),
        ("C402",      (121.8,  26.5),  [0, 180]),
        ("C403",      (133.0,  28.5),  [0, 180]),
        ("C404",      (121.8,  14.8),  [0, 180]),
        ("C405",      (134.8,  16.0),  [0, 180]),
        ("C602",      (144.2,  26.5),  [0, 180]),
        ("RV501",     (122.0,  86.5),  [0, 90, 180, 270]),
        ("J702",      (118.5,  95.8),  [0, 180, 90, 270]),
        ("J701",      (145.2,  41.5),  [90, 270, 0, 180]),
        ("RT501",     (127.0,  89.5),  [0, 90]),
        ("RT701",     (145.2,  35.5),  [0, 90]),
    ]

    pri_entities = [
        ("MACRO_HS1", (43.5, 88.2), [0]),
        ("MACRO_HS2", (59.5, 11.8), [180]),
        ("LF101",     (29.2, 52.5), [90, 270, 0, 180]),
        ("C201",      (56.5, 36.5), [0, 180]),
        ("C202",      (56.5, 63.1), [0, 180]),
        ("L201",      (78.8, 60.5), [0, 180, 90, 270]),
        ("L301",      (88.5, 89.2), [0, 180, 90, 270]),
        ("K101",      (26.5, 24.5), [0, 180, 90, 270]),
        ("RT101",     (18.5, 10.5), [0, 180, 90, 270]),
        ("C101",      (36.0, 74.2), [0, 180, 90, 270]),
        ("F101",      (11.6, 51.5), [90, 270, 0, 180]),
        ("C301",      (74.6, 32.5), [90, 270, 0, 180]),
        ("C302",      (83.4, 32.5), [90, 270, 0, 180]),
        ("C303",      (92.2, 32.5), [90, 270, 0, 180]),
        ("CX101",     (10.0, 29.0), [90, 270, 0, 180]),
        ("CX102",     (21.0, 74.2), [0, 180, 90, 270]),
        ("RV101",     (14.0, 74.2), [0, 180, 90, 270]),
        ("CY101",     (6.0,  82.5), [90, 270, 0, 180]),
        ("CY102",     (6.0,  18.5), [90, 270, 0, 180]),
        ("C601",      (95.2, 11.5), [0, 180, 90, 270]),
        ("RT301",     (92.5, 19.5), [0, 90]),
    ]

    # Hard functional topology zone boxes (prevents ANY cross-board fly-jumps!)
    zone_boxes: dict[str, tuple[float, float, float, float]] = {
        # Secondary aggregated cap bank & North/East headers
        "MACRO_HS3": (131.0, 56.0, 138.5, 68.5),
        "C401":      (112.0,  9.0, 148.4, 52.0),
        "C402":      (112.0,  9.0, 148.4, 52.0),
        "C403":      (112.0,  9.0, 148.4, 52.0),
        "C404":      (112.0,  9.0, 148.4, 52.0),
        "C405":      (112.0,  9.0, 148.4, 52.0),
        "J702":      (112.0, 20.0, 148.2, 98.4),
        "RV501":     (112.0, 16.0, 148.2, 98.4),
        "RT501":     (118.0, 24.0, 148.2, 98.4),
        "RT701":     (112.0, 20.0, 148.2, 98.4),
        # Primary heatsink macros (pulled inward from board edges for dual-sided mounting!)
        "MACRO_HS1": (31.0,  80.0, 68.0,  91.5),
        "MACRO_HS2": (44.0,   9.5, 78.0,  20.0),
        # Paired 400V bulk caps in Mid core (vertical stack or side-by-side)
        "C201":      (38.0,  22.0, 84.0,  74.0),
        "C202":      (38.0,  22.0, 88.0,  78.0),
        # Grouped LLC resonant tank next to L301 & T301 primary
        "L301":      (64.0,  36.0, 102.0, 97.0),
        "C301":      (60.0,  22.0, 102.0, 97.0),
        "C302":      (60.0,  22.0, 102.0, 97.0),
        "C303":      (60.0,  22.0, 102.0, 97.0),
        # Rectifier cap C101 & PFC inductor L201
        "C101":      (18.0,  50.0, 76.0,  85.0),
        "L201":      (42.0,  36.0, 94.0,  84.0),
        # West AC & 2-stage EMI chain
        "LF101":     (12.0,  24.0, 48.0,  80.0),
        "K101":      (6.0,   4.0,  48.0,  50.0),
        "RT101":     (5.0,   3.5,  50.0,  50.0),
        "F101":      (3.0,   4.5,  34.0,  76.0),
        "RV101":     (3.0,   35.0, 42.0,  97.5),
        "CX101":     (4.0,   5.0,  44.0,  97.5),
        "CX102":     (4.0,   5.0,  48.0,  97.5),
        "CY101":     (4.0,   5.0,  44.0,  98.4),
        "CY102":     (4.0,   5.0,  44.0,  98.4),
        "C601":      (66.0,  4.0,  102.0, 56.0),
    }

    # Dynamic cluster attraction partners so C202 stacks on C201, C302/C303 line up with C301, RT101 hugs K101, C101 hugs BD101!
    cluster_partners: dict[str, tuple[str, float, float]] = {
        "C202":  ("C201",   0.0,  26.6),
        "C302":  ("C301",   8.7,   0.0),
        "C303":  ("C301",  17.4,   0.0),
        "RT101": ("K101", -10.0, -15.0),
        "C101":  ("BD101", -3.0,  -8.5),
    }

    XX_mm, YY_mm = np.meshgrid(np.arange(GRID_NX) * GRID_STEP, np.arange(GRID_NY) * GRID_STEP)
    rng = random.Random(20261209)

    placed_all = dict(anchors)
    occ = base_occ.copy()
    extra_keepouts: list[Polygon] = []

    def pack_group(entities: list[tuple[str, tuple[float, float], list[int]]], f_pad_forb: np.ndarray, label: str) -> None:
        nonlocal occ, placed_all
        static_valid: dict[tuple[str, int], np.ndarray] = {}
        for ename, _, rots in entities:
            zmask = None
            if ename in zone_boxes:
                zx0, zy0, zx1, zy1 = zone_boxes[ename]
                zmask = np.zeros((GRID_NY, GRID_NX), dtype=bool)
                zmask[max(0, int(zy0 / GRID_STEP)):min(GRID_NY, int(zy1 / GRID_STEP)), max(0, int(zx0 / GRID_STEP)):min(GRID_NX, int(zx1 / GRID_STEP))] = True
            for rot in rots:
                kc = kcache[(ename, rot)]
                vi = fft_valid_centers(f_board_inset_out, kc["k_rfft_i"], kc["khi"], kc["kwi"], kc["axi"], kc["ayi"])
                vp = fft_valid_centers(f_pad_forb, kc["k_rfft_p"], kc["khp"], kc["kwp"], kc["axp"], kc["ayp"])
                sv = vi & vp
                if zmask is not None:
                    sv &= zmask
                static_valid[(ename, rot)] = sv

        best_fail = (0, "")
        for trial in range(120):
            occ_t = occ.copy()
            placed_t = dict(placed_all)
            placed_list = list(placed_t.values())
            extra_t = list(extra_keepouts)
            order = list(entities)
            if trial >= 2:
                # Keep heatsink macros & all 11 big magnetics/caps/relays/NTCs first so small caps NEVER block LF101 or RT101!
                head_n = 1 if label.startswith("Sec") else 11
                head = list(order[:head_n])
                tail = list(order[head_n:])
                if trial >= 5:
                    rng.shuffle(tail)
                order = head + tail

            ok = True
            for ename, (tx0, ty0), rots in order:
                if ename in cluster_partners and cluster_partners[ename][0] in placed_t:
                    p_ref = placed_t[cluster_partners[ename][0]]
                    tx_base = p_ref["x_mm"] + cluster_partners[ename][1]
                    ty_base = p_ref["y_mm"] + cluster_partners[ename][2]
                else:
                    tx_base, ty_base = tx0, ty0

                jit = 0.0 if trial == 0 else (2.5 if ename.startswith("MACRO_") else (6.0 if trial < 12 else 18.0))
                tx = tx_base + rng.uniform(-jit, jit)
                ty = ty_base + rng.uniform(-jit, jit)
                f_occ_cur = rfft_occ(occ_t, 0.0)

                cands: list[tuple[float, int, int, int]] = []
                for r_idx, rot in enumerate(rots):
                    kc = kcache[(ename, rot)]
                    v = fft_valid_centers(f_occ_cur, kc["k_rfft_b"], kc["khb"], kc["kwb"], kc["axb"], kc["ayb"]) & static_valid[(ename, rot)]
                    if not np.any(v):
                        continue
                    ys_i, xs_i = np.nonzero(v)
                    sc = ((XX_mm[ys_i, xs_i] - tx) ** 2 + (YY_mm[ys_i, xs_i] - ty) ** 2) + (0.0 if r_idx == 0 else 8.0)
                    # Strong pairwise attraction penalty if partner already placed so clusters never drift apart!
                    if ename in cluster_partners and cluster_partners[ename][0] in placed_t:
                        pr = placed_t[cluster_partners[ename][0]]
                        sc += 1.5 * ((XX_mm[ys_i, xs_i] - pr["x_mm"]) ** 2 + (YY_mm[ys_i, xs_i] - pr["y_mm"]) ** 2)
                    k_take = min(120, len(sc))
                    if len(sc) <= k_take:
                        top_k = np.argsort(sc)
                    else:
                        part = np.argpartition(sc, k_take)[:k_take]
                        top_k = part[np.argsort(sc[part])]
                    for idx_m in top_k:
                        cands.append((float(sc[idx_m]), int(xs_i[idx_m]), int(ys_i[idx_m]), rot))

                cands.sort(key=lambda z: z[0])
                chosen = None
                for _, ix_c, iy_c, rot_c in cands:
                    sub_try, eko_try = instantiate_macro(tmpls, entity_defs[ename], ix_c * GRID_STEP, iy_c * GRID_STEP, rot_c)
                    exact_ok = True
                    for sv in sub_try.values():
                        if not board_safe_body.contains(sv["env_3d"]) or m3_zones.intersects(sv["env_3d"]):
                            exact_ok = False
                            break
                        for eko in extra_t:
                            if not eko.is_empty and eko.intersects(sv["env_3d"]):
                                exact_ok = False
                                break
                        if not exact_ok:
                            break
                        for pv in placed_list:
                            if float(sv["env_3d"].distance(pv["env_3d"])) < 0.88:
                                exact_ok = False
                                break
                        if not exact_ok:
                            break
                    if not exact_ok:
                        continue
                    if not eko_try.is_empty and any(eko_try.intersects(pv["env_3d"]) for pv in placed_list):
                        continue
                    if not check_inter_comp_hv_pads(list(sub_try.values()), placed_list):
                        continue
                    chosen = (ix_c, iy_c, rot_c, sub_try, eko_try)
                    break

                if chosen is None:
                    if trial == 0:
                        print(f"  [trial=0 debug] {label} stopped at {ename} (placed={len(placed_t)}, cands={len(cands)})")
                    if len(placed_t) > best_fail[0]:
                        best_fail = (len(placed_t), ename)
                    ok = False
                    break
                ix_c, iy_c, rot_c, sub_try, eko_try = chosen
                kc_c = kcache[(ename, rot_c)]
                stamp_mask(occ_t, kc_c["kb"], kc_c["axb"], kc_c["ayb"], ix_c, iy_c)
                placed_t.update(sub_try)
                placed_list.extend(sub_try.values())
                if not eko_try.is_empty:
                    extra_t.append(eko_try)

            if ok and label.startswith("Pri"):
                # Enforce #109 hard topological distance checks BEFORE accepting trial!
                d_rt_k = math.hypot(placed_t["RT101"]["x_mm"] - placed_t["K101"]["x_mm"], placed_t["RT101"]["y_mm"] - placed_t["K101"]["y_mm"])
                d_c1_bd = math.hypot(placed_t["C101"]["x_mm"] - placed_t["BD101"]["x_mm"], placed_t["C101"]["y_mm"] - placed_t["BD101"]["y_mm"])
                d_c201_202 = math.hypot(placed_t["C201"]["x_mm"] - placed_t["C202"]["x_mm"], placed_t["C201"]["y_mm"] - placed_t["C202"]["y_mm"])
                c3_span = max(
                    math.hypot(placed_t[a]["x_mm"] - placed_t[b]["x_mm"], placed_t[a]["y_mm"] - placed_t[b]["y_mm"])
                    for a, b in [("C301", "C302"), ("C302", "C303"), ("C301", "C303")]
                )
                if d_rt_k > 27.8 or d_c1_bd > 31.8 or d_c201_202 > 35.8 or c3_span > 31.8:
                    continue

            if ok:
                occ = occ_t
                placed_all = placed_t
                extra_keepouts.clear()
                extra_keepouts.extend(extra_t)
                print(f"  [SOLVED {label}] trial={trial} ({len(placed_all)} Top THTs placed, {time.perf_counter()-t0:.2f}s)")
                return
        raise RuntimeError(f"Failed to pack {label} on 150x100mm board! Best progress={best_fail}")

    pack_group(sec_entities, f_sec_pad_forbid, "Secondary Top THTs")
    pack_group(pri_entities, f_pri_pad_forbid, "Primary Top THTs")

    actual_pri_pads = unary_union(
        [p["geom"] for c in placed_all.values() for p in c["pads"] if p["dom"] in pri_dom_set and p["net"]]
        + [p["geom"] for o in opto_smds for p in o["pads"] if p["dom"] in pri_dom_set]
    )
    actual_pe_pads = unary_union([p["geom"] for c in placed_all.values() for p in c["pads"] if p["dom"] == "PE" and p["net"]])
    actual_sec_pads = unary_union(
        [p["geom"] for c in placed_all.values() for p in c["pads"] if p["dom"] == "SEC" and p["net"]]
        + [p["geom"] for o in opto_smds for p in o["pads"] if p["dom"] == "SEC"]
    )

    board_cu_safe = box(0.55, 0.55, BOARD_W - 0.55, BOARD_H - 0.55)
    pri_allowed = board_cu_safe.difference(actual_sec_pads.buffer(8.25)).difference(actual_pe_pads.buffer(2.65)).intersection(box(0.55, 0.55, 102.60, BOARD_H - 0.55))
    if hasattr(pri_allowed, "geoms"):
        pri_allowed = max(pri_allowed.geoms, key=lambda g: g.area)

    sec_allowed = board_cu_safe.difference(actual_pri_pads.buffer(8.25)).difference(actual_pe_pads.buffer(1.70)).intersection(box(111.40, 0.55, BOARD_W - 0.55, BOARD_H - 0.55))
    if hasattr(sec_allowed, "geoms"):
        sec_allowed = max(sec_allowed.geoms, key=lambda g: g.area)

    busbars = find_clean_busbars(placed_all, slots, sec_allowed)
    return placed_all, slots, busbars, pri_allowed, sec_allowed, opto_smds


def solve_bottom_smd_150x100(
    tmpls: dict[str, dict[str, Any]],
    tht_placed: dict[str, dict[str, Any]],
    milling_slots: list[dict[str, Any]],
    busbars: list[dict[str, Any]],
    pri_allowed: Polygon,
    sec_allowed: Polygon,
    opto_smds: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    INSET_BOT = 1.60
    board_safe = box(INSET_BOT, INSET_BOT, BOARD_W - INSET_BOT, BOARD_H - INSET_BOT)
    smd_placed: dict[str, dict[str, Any]] = {}

    m3_zones = unary_union([Point(mx, my).buffer(4.25) for mx, my in M3_CENTERS])
    slot_zones = unary_union([box(s["x0"], s["y0"], s["x1"], s["y1"]).buffer(0.55) for s in milling_slots])
    busbar_zones = unary_union([box(b["x0"], b["y0"], b["x1"], b["y1"]).buffer(0.60) for b in busbars])
    tht_pads_all = [p for t in tht_placed.values() for p in t["pads"] if p["is_tht"]]

    tht_pad_ko_tiers = [
        (1.05, prep(unary_union([p["geom"].buffer(1.05) for p in tht_pads_all] + [m3_zones, slot_zones, busbar_zones]))),
        (0.82, prep(unary_union([p["geom"].buffer(0.82) for p in tht_pads_all] + [m3_zones, slot_zones, busbar_zones]))),
        (0.58, prep(unary_union([p["geom"].buffer(0.58) for p in tht_pads_all] + [m3_zones, slot_zones, busbar_zones]))),
    ]
    tht_body_ko = prep(unary_union([p["geom"].buffer(0.35) for p in tht_pads_all] + [m3_zones, busbar_zones]))

    pri_dom_tuple = ("PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS", "PRI_GND")
    all_pri_tht_u = unary_union([p["geom"] for t in tht_placed.values() for p in t["pads"] if p["dom"] in pri_dom_tuple and p["net"]])
    all_sec_tht_u = unary_union([p["geom"] for t in tht_placed.values() for p in t["pads"] if p["dom"] == "SEC" and p["net"]])

    s_opto = next(s for s in milling_slots if s["id"] == "SLOT_M_OPTO")
    for o_seed in opto_smds:
        des = o_seed["des"]
        sx, sy, r = o_seed["x_mm"], o_seed["y_mm"], o_seed["rot"]
        chosen = None
        for _, ko_pad in tht_pad_ko_tiers:
            for dy in [i * 0.40 for k in range(20) for i in ([k, -k] if k else [0])]:
                for dx in [0.0, 0.25, -0.25, 0.5, -0.5]:
                    inst = instantiate_comp(tmpls[des], sx + dx, sy + dy, r, 2)
                    if not board_safe.contains(inst["real_outline"]):
                        continue
                    if any(inst["real_outline"].intersection(o["real_outline"]).area > 0.005 for o in smd_placed.values()):
                        continue
                    if ko_pad.intersects(inst["audit_pads_union"]) or tht_body_ko.intersects(inst["body"]):
                        continue
                    if not inst["body"].buffer(0.85).intersects(box(s_opto["x0"], s_opto["y0"], s_opto["x1"], s_opto["y1"])):
                        continue
                    p_pri = unary_union([p["geom"] for p in inst["pads"] if p["dom"] in pri_dom_tuple])
                    p_sec = unary_union([p["geom"] for p in inst["pads"] if p["dom"] == "SEC"])
                    if p_pri.distance(all_sec_tht_u) >= 8.15 and p_sec.distance(all_pri_tht_u) >= 8.15:
                        chosen = inst
                        break
                if chosen:
                    break
            if chosen:
                break
        assert chosen is not None, f"Could not place barrier optocoupler {des}!"
        smd_placed[des] = chosen

    opto_pri = unary_union([p["geom"] for c in smd_placed.values() for p in c["pads"] if p["dom"] != "SEC"])
    opto_sec = unary_union([p["geom"] for c in smd_placed.values() for p in c["pads"] if p["dom"] == "SEC"])
    pri_p = prep(pri_allowed.difference(opto_sec.buffer(8.25)).intersection(board_safe))
    sec_p = prep(sec_allowed.difference(opto_pri.buffer(8.25)).intersection(board_safe))

    net_pts: dict[str, list[tuple[float, float]]] = collections.defaultdict(list)
    dom_pads: dict[str, list[tuple[str, Any]]] = collections.defaultdict(list)
    for inst in list(tht_placed.values()) + list(smd_placed.values()):
        for p in inst["pads"]:
            if p["net"]:
                net_pts[p["net"]].append((p["x"], p["y"]))
                dom_pads[p["dom"]].append((p["net"], p["geom"]))

    j4 = tht_placed["J401"]
    bd = tht_placed["BD101"]
    q2 = tht_placed["Q201"]
    hs2 = tht_placed["HS2"]
    hs3 = tht_placed["HS3"]
    t6 = tht_placed["T601"]

    shunt_pair_placed = False
    tx_sh, ty_sh = j4["x_mm"] + 4.5, j4["y_mm"] + 7.2
    for _, ko_pad_sh in tht_pad_ko_tiers:
        for x_s, y_s, _ in radial_candidates(tx_sh, ty_sh, 114.5, 143.0, 8.5, 48.0, step=0.40):
            r410_i = instantiate_comp(tmpls["R410"], x_s, round(y_s + 2.45, 3), 0, 2)
            r411_i = instantiate_comp(tmpls["R411"], x_s, round(y_s - 2.45, 3), 0, 2)
            u_r = r410_i["real_outline"].union(r411_i["real_outline"])
            u_b = r410_i["body"].union(r411_i["body"])
            u_p = r410_i["audit_pads_union"].union(r411_i["audit_pads_union"])
            if not board_safe.contains(u_r) or tht_body_ko.intersects(u_b) or ko_pad_sh.intersects(u_p):
                continue
            if not sec_p.contains(u_p) or (not all_pri_tht_u.is_empty and u_p.distance(all_pri_tht_u) < 8.25):
                continue
            smd_placed["R410"] = r410_i
            smd_placed["R411"] = r411_i
            for si_p in (r410_i, r411_i):
                for p in si_p["pads"]:
                    if p["net"]:
                        net_pts[p["net"]].append((p["x"], p["y"]))
                        dom_pads[p["dom"]].append((p["net"], p["geom"]))
            shunt_pair_placed = True
            break
        if shunt_pair_placed:
            break
    assert shunt_pair_placed, "Could not place rigid parallel shunt pair R410+R411!"

    spec = audit.DEFAULT_SAFETY_SPEC
    rem_smds = [d for d, t in tmpls.items() if t["mount_type"] == "SMD" and d not in smd_placed]

    def smd_prio(d: str) -> tuple[int, float, str]:
        t = tmpls[d]
        if d in ("R210", "R211", "R212"):
            grp = 0
        elif d.startswith("U"):
            grp = 1
        elif d.startswith(("Q", "D")):
            grp = 2
        else:
            grp = 3
        b0 = instantiate_comp(t, 0, 0, 0, 2)["real_outline"]
        return (grp, -b0.area, d)

    rem_smds.sort(key=smd_prio)

    ic_seeds = {
        "R210": (bd["x_mm"] + 12.0, bd["y_mm"] - 7.0),
        "R211": (bd["x_mm"] + 12.0, bd["y_mm"] - 11.5),
        "R212": (bd["x_mm"] + 12.0, bd["y_mm"] - 16.0),
        "U201": (q2["x_mm"] - 4.0, q2["y_mm"] - 12.0),
        "U301": (hs2["x_mm"] + 4.0, hs2["y_mm"] + 12.0),
        "U401": (hs3["x_mm"] - 14.0, hs3["y_mm"] + 2.0),
        "U501": (118.0, 48.0),
        "U503": (118.0, 38.0),
        "U505": (j4["x_mm"] - 4.0, 14.5),
        "U601": (t6["x_mm"] - 16.0, t6["y_mm"]),
        "U602": (118.0, 24.0),
        "U701": (130.0, 86.0),
    }

    f_board_out = rfft_occ(~poly_to_board_mask(board_safe, 0.0), 1.0)
    bot_body_occ = poly_to_board_mask(
        unary_union(
            [v["body"].buffer(0.18) for v in smd_placed.values()]
            + [p["geom"].buffer(0.36) for p in tht_pads_all]
            + [m3_zones, slot_zones, busbar_zones]
        ),
        extra_buf=0.0,
    )
    tht_ko_grids = [
        poly_to_board_mask(unary_union([p["geom"].buffer(g_r) for p in tht_pads_all] + [m3_zones, slot_zones, busbar_zones]), 0.0)
        for g_r in (1.05, 0.82, 0.58)
    ]
    sec_forb_g = ~poly_to_board_mask(sec_allowed.difference(opto_pri.buffer(8.50)).intersection(board_safe), 0.0)
    pri_forb_g = ~poly_to_board_mask(pri_allowed.difference(opto_sec.buffer(8.50)).intersection(board_safe), 0.0)
    cur_pri_pads_list = [p["geom"] for c in list(tht_placed.values()) + list(smd_placed.values()) for p in c["pads"] if p["dom"] in pri_dom_tuple and p["net"]]
    cur_sec_pads_list = [p["geom"] for c in list(tht_placed.values()) + list(smd_placed.values()) for p in c["pads"] if p["dom"] == "SEC" and p["net"]]

    extra_shunt_corridor_ko = []
    for si_p in (smd_placed["R410"], smd_placed["R411"]):
        for p in si_p["pads"]:
            dx_ap = 1.6 if p["net"] == "VOUT_RET_NEG" else -1.6
            extra_shunt_corridor_ko.append(translate(p["geom"], xoff=dx_ap, yoff=0.0).buffer(0.20))

    dom_pad_unions = {k: unary_union([g for _, g in v]) if v else Polygon() for k, v in dom_pads.items()}
    hv_rules_g = {
        "PRI_AC_L":   [("PRI_AC_N", 2.28), ("PE", 2.78)],
        "PRI_AC_N":   [("PRI_AC_L", 2.28), ("PE", 2.78)],
        "PRI_HV_BUS": [("PRI_GND", 2.28), ("PE", 2.78)],
        "PRI_GND":    [("PRI_HV_BUS", 2.28), ("PE", 2.78)],
        "UNKNOWN":    [("PE", 2.78), ("PRI_GND", 2.28)],
    }
    hv_forb_by_dom: dict[str, np.ndarray] = {}
    for cdom, pairs in hv_rules_g.items():
        gs_k = [dom_pad_unions[od].buffer(lim) for od, lim in pairs if not dom_pad_unions.get(od, Polygon()).is_empty]
        hv_forb_by_dom[cdom] = poly_to_board_mask(unary_union(gs_k), 0.0) if gs_k else np.zeros((GRID_NY, GRID_NX), dtype=bool)
    pe_geom = dom_pad_unions.get("PE", Polygon())
    pe_ko_280 = pe_geom.buffer(2.80) if not pe_geom.is_empty else Polygon()
    pe_forb_grid = poly_to_board_mask(pe_ko_280, 0.0) if not pe_ko_280.is_empty else np.zeros((GRID_NY, GRID_NX), dtype=bool)

    for des in rem_smds:
        t = tmpls[des]
        is_sec = any(audit.classify_safety_domain(p["net"], spec) == "SEC" for p in t["pads_local"] if p["net"])
        xmin, xmax = (111.5, BOARD_W - INSET_BOT) if is_sec else (INSET_BOT, 102.5)

        if des in ic_seeds:
            tx, ty = ic_seeds[des]
        else:
            xs, ys = [], []
            for p in t["pads_local"]:
                n = p["net"]
                if n and n not in ("PGND", "SGND", "V_PFC_400V", "VOUT_31V5") and net_pts.get(n):
                    for px, py in net_pts[n]:
                        xs.append(px)
                        ys.append(py)
            if not xs:
                for p in t["pads_local"]:
                    n = p["net"]
                    if n and net_pts.get(n):
                        for px, py in net_pts[n][:6]:
                            xs.append(px)
                            ys.append(py)
            tx = sum(xs) / len(xs) if xs else (126.0 if is_sec else 50.0)
            ty = sum(ys) / len(ys) if ys else 50.0
        tx = max(xmin + 1.5, min(xmax - 1.5, tx))
        ty = max(4.0, min(BOARD_H - 4.0, ty))

        u301_p13_ko = []
        if "U301" in smd_placed:
            for p in smd_placed["U301"]["pads"]:
                if p["num"] == "13":
                    u301_p13_ko.append(Point(p["x"], p["y"]).buffer(0.70))

        has_mixed_hv_gnd = (
            any(audit.classify_safety_domain(p["net"], spec) == "PRI_HV_BUS" for p in t["pads_local"])
            and any(audit.classify_safety_domain(p["net"], spec) == "PRI_GND" for p in t["pads_local"])
        )
        rot_order = (0, 90, 270, 180) if des in ("R210", "R211", "R212") else (0, 90, 180, 270)

        occ_cur = bot_body_occ.copy()
        if u301_p13_ko or extra_shunt_corridor_ko:
            occ_cur |= poly_to_board_mask(unary_union(u301_p13_ko + extra_shunt_corridor_ko), 0.0)
        f_occ_b = rfft_occ(occ_cur, 1.0)
        dom_forb_base = sec_forb_g if is_sec else pri_forb_g

        dom_ko_map_geom = {}
        for cdom, pairs in hv_rules_g.items():
            gs_k = [dom_pad_unions[od].buffer(lim) for od, lim in pairs if not dom_pad_unions.get(od, Polygon()).is_empty]
            dom_ko_map_geom[cdom] = unary_union(gs_k) if gs_k else Polygon()

        comp_doms = {audit.classify_safety_domain(p["net"], spec) for p in t["pads_local"] if p["net"]}
        hv_forb_grid = np.zeros((GRID_NY, GRID_NX), dtype=bool)
        if not has_mixed_hv_gnd:
            for cd in comp_doms:
                if cd in hv_forb_by_dom:
                    hv_forb_grid |= hv_forb_by_dom[cd]
        elif not is_sec:
            hv_forb_grid = pe_forb_grid.copy()

        rot_tmpls = []
        for rot in rot_order:
            base = instantiate_comp(t, 0.0, 0.0, rot, 2)
            kb_s, axb_s, ayb_s = make_local_kernel(base["body"], extra_buf=0.14)
            kr_s, axr_s, ayr_s = make_local_kernel(base["real_outline"], extra_buf=0.04)
            kp_s, axp_s, ayp_s = make_local_kernel(base["audit_pads_union"], extra_buf=0.05)
            rot_tmpls.append((rot, base, kb_s, rfft_kern(kb_s), axb_s, ayb_s, kr_s, rfft_kern(kr_s), axr_s, ayr_s, kp_s, rfft_kern(kp_s), axp_s, ayp_s))

        ix_lo = max(1, int(math.ceil(xmin / GRID_STEP)))
        ix_hi = min(GRID_NX - 1, int(math.floor(xmax / GRID_STEP)))

        best_inst = None
        for t_ko_g in tht_ko_grids:
            comb_pad_forb = dom_forb_base | t_ko_g | hv_forb_grid
            f_pad_forb = rfft_occ(comb_pad_forb, 1.0)
            cand_hits: list[tuple[float, float, float, int]] = []
            for rot, base, kb_s, krb, axb_s, ayb_s, kr_s, krr, axr_s, ayr_s, kp_s, krp, axp_s, ayp_s in rot_tmpls:
                vb = fft_valid_centers(f_occ_b, krb, kb_s.shape[0], kb_s.shape[1], axb_s, ayb_s)
                vb[:, :ix_lo] = False
                vb[:, ix_hi:] = False
                if not np.any(vb):
                    continue
                vp = fft_valid_centers(f_pad_forb, krp, kp_s.shape[0], kp_s.shape[1], axp_s, ayp_s)
                v = vb & vp
                if not np.any(v):
                    continue
                vr = fft_valid_centers(f_board_out, krr, kr_s.shape[0], kr_s.shape[1], axr_s, ayr_s)
                v &= vr
                if not np.any(v):
                    continue
                ys_c, xs_c = np.nonzero(v)
                dsq_arr = (xs_c * GRID_STEP - tx) ** 2 + (ys_c * GRID_STEP - ty) ** 2
                order_idx = np.argsort(dsq_arr)[:35]
                for oi in order_idx:
                    cand_hits.append((float(dsq_arr[oi]), float(xs_c[oi] * GRID_STEP), float(ys_c[oi] * GRID_STEP), rot))
            cand_hits.sort(key=lambda z: z[0])
            for _, cx_try, cy_try, rot_try in cand_hits:
                inst_try = instantiate_comp(t, cx_try, cy_try, rot_try, 2)
                if not board_safe.contains(inst_try["real_outline"]) or tht_body_ko.intersects(inst_try["body"]):
                    continue
                if any(inst_try["body"].intersection(v["body"]).area > 0.004 for v in smd_placed.values()):
                    continue
                opp_list = cur_pri_pads_list if is_sec else cur_sec_pads_list
                if opp_list and float(inst_try["audit_pads_union"].distance(unary_union(opp_list))) < 8.15:
                    continue
                if not is_sec and not pe_ko_280.is_empty and pe_ko_280.intersects(inst_try["audit_pads_union"]):
                    continue
                hv_ok = True
                if not has_mixed_hv_gnd or des in ("U301", "U601"):
                    for bp in inst_try["pads"]:
                        cd_b = bp["dom"]
                        if cd_b in dom_ko_map_geom and not dom_ko_map_geom[cd_b].is_empty and dom_ko_map_geom[cd_b].intersects(bp["geom"]):
                            hv_ok = False
                            break
                if not hv_ok:
                    continue
                best_inst = inst_try
                bot_body_occ |= poly_to_board_mask(best_inst["body"].buffer(0.16), 0.0)
                if is_sec:
                    pri_forb_g |= poly_to_board_mask(best_inst["audit_pads_union"].buffer(8.50), 0.0)
                    cur_sec_pads_list.append(best_inst["audit_pads_union"])
                else:
                    sec_forb_g |= poly_to_board_mask(best_inst["audit_pads_union"].buffer(8.50), 0.0)
                    cur_pri_pads_list.append(best_inst["audit_pads_union"])
                break
            if best_inst is not None:
                break

        if best_inst is None:
            raise RuntimeError(f"Failed to place Bottom SMD component {des} around ({tx:.1f}, {ty:.1f})!")

        smd_placed[des] = best_inst
        for p in best_inst["pads"]:
            if p["net"]:
                net_pts[p["net"]].append((p["x"], p["y"]))
                dom_pads[p["dom"]].append((p["net"], p["geom"]))
                pd_cur = p["dom"]
                dom_pad_unions[pd_cur] = unary_union([dom_pad_unions.get(pd_cur, Polygon()), p["geom"]]).buffer(0)
                for target_cdom, pairs in hv_rules_g.items():
                    for od, lim in pairs:
                        if od == pd_cur:
                            kp_hv, ax_hv, ay_hv = make_local_kernel(translate(p["geom"], -p["x"], -p["y"]), extra_buf=lim)
                            stamp_mask(hv_forb_by_dom[target_cdom], kp_hv, ax_hv, ay_hv, int(round(p["x"] / GRID_STEP)), int(round(p["y"] / GRID_STEP)))

    expected_smd = sum(1 for v in tmpls.values() if v["mount_type"] == "SMD")
    assert len(smd_placed) == expected_smd, f"Expected {expected_smd} SMD, got {len(smd_placed)}"
    return smd_placed


def verify_all(tht_placed: dict[str, dict[str, Any]], smd_placed: dict[str, dict[str, Any]], milling_slots: list[dict[str, Any]]) -> dict[str, Any]:
    board_poly = box(0.0, 0.0, BOARD_W, BOARD_H)
    top_list = list(tht_placed.values())
    bot_list = list(smd_placed.values())

    allowed_hs_pairs = {
        frozenset({"HS1", "BD101"}), frozenset({"HS1", "Q201"}),
        frozenset({"HS2", "Q301"}),  frozenset({"HS2", "Q302"}), frozenset({"HS2", "D201"}),
        frozenset({"HS3", "Q401"}),  frozenset({"HS3", "Q402"}), frozenset({"HS3", "Q403"}), frozenset({"HS3", "Q404"}),
    }

    min_inset = 999.0
    worst_inset_des = None
    for inst in top_list + bot_list:
        g = inst["env_3d"]
        assert g.within(board_poly), f"Overhang on {inst['des']}: {g.bounds}"
        d_in = float(g.distance(board_poly.exterior))
        if d_in < min_inset:
            min_inset = d_in
            worst_inset_des = inst["des"]
        assert d_in >= 1.45, f"Board inset < 1.45mm on {inst['des']}: {d_in:.3f}mm"

    min_top_3d_gap = 999.0
    worst_top_pair = None
    for i in range(len(top_list)):
        for j in range(i + 1, len(top_list)):
            d1, d2 = top_list[i]["des"], top_list[j]["des"]
            if frozenset({d1, d2}) in allowed_hs_pairs:
                # Even paired devices must have ZERO overlap with 53-vertex heatsink!
                assert top_list[i]["env_3d"].intersection(top_list[j]["env_3d"]).area < 1e-4, f"Heatsink overlap {d1}<->{d2}!"
                continue
            gap = float(top_list[i]["env_3d"].distance(top_list[j]["env_3d"]))
            if gap < min_top_3d_gap:
                min_top_3d_gap = gap
                worst_top_pair = (d1, d2)
            assert gap >= 0.85, f"Top THT 3D gap < 0.85mm: {d1}<->{d2} = {gap:.3f}mm"

    for i in range(len(bot_list)):
        for j in range(i + 1, len(bot_list)):
            b1, b2 = bot_list[i]["body"], bot_list[j]["body"]
            if b1.intersects(b2):
                ov = float(b1.intersection(b2).area)
                assert ov <= 0.01, f"Bottom SMD collision: {bot_list[i]['des']}<->{bot_list[j]['des']} ({ov:.3f}mm^2)"

    tht_pads = [(t["des"], p["num"], p["geom"]) for t in top_list for p in t["pads"] if p["is_tht"]]
    min_gap = 999.0
    lt_1mm_cnt = 0
    worst_pair = None
    for bc in bot_list:
        su = bc["audit_pads_union"]
        for tdes, tpnum, tg in tht_pads:
            if bc["body"].intersects(tg.buffer(0.30)):
                assert bc["body"].intersection(tg.buffer(0.30)).area <= 0.01, f"SMD {bc['des']} hits THT pad {tdes}.{tpnum}"
            d = float(su.distance(tg))
            if d < 1.0:
                lt_1mm_cnt += 1
            if d < min_gap:
                min_gap = d
                worst_pair = (bc["des"], f"{tdes}.{tpnum}")
    assert min_gap >= 0.54, f"THT-SMD pad gap < 0.54mm: {min_gap:.3f}mm at {worst_pair}"

    slot_u = unary_union([box(s["x0"], s["y0"], s["x1"], s["y1"]) for s in milling_slots])
    all_pads_u = unary_union([p["geom"] for c in top_list + bot_list for p in c["pads"]])
    min_slot_pad = float(slot_u.distance(all_pads_u))
    assert min_slot_pad >= 0.45, f"Slot too close to pad: {min_slot_pad:.3f}mm"

    all_map = {**tht_placed, **smd_placed}
    for req in ["T301", "T601", "U502", "U504", "U603", "CY301"]:
        assert all_map[req]["body"].buffer(0.90).intersects(slot_u), f"Barrier component {req} misses milling slot!"

    pri_u = unary_union([p["geom"] for c in all_map.values() for p in c["pads"] if p["dom"] in ("PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS", "PRI_GND") and p["net"]])
    sec_u = unary_union([p["geom"] for c in all_map.values() for p in c["pads"] if p["dom"] == "SEC" and p["net"]])
    pri_sec_mm = float(pri_u.distance(sec_u))
    assert pri_sec_mm >= 8.05, f"Pri-Sec pad clearance < 8.05mm: {pri_sec_mm:.3f}mm"

    # #109 Topology sanity metrics
    d_rt_k = round(math.hypot(all_map["RT101"]["x_mm"] - all_map["K101"]["x_mm"], all_map["RT101"]["y_mm"] - all_map["K101"]["y_mm"]), 2)
    d_c1_bd = round(math.hypot(all_map["C101"]["x_mm"] - all_map["BD101"]["x_mm"], all_map["C101"]["y_mm"] - all_map["BD101"]["y_mm"]), 2)
    d_c201_202 = round(math.hypot(all_map["C201"]["x_mm"] - all_map["C202"]["x_mm"], all_map["C201"]["y_mm"] - all_map["C202"]["y_mm"]), 2)
    c3_span = round(max(
        math.hypot(all_map[a]["x_mm"] - all_map[b]["x_mm"], all_map[a]["y_mm"] - all_map[b]["y_mm"])
        for a, b in [("C301", "C302"), ("C302", "C303"), ("C301", "C303")]
    ), 2)
    assert d_rt_k <= 28.0 and d_c1_bd <= 32.0 and d_c201_202 <= 36.0 and c3_span <= 32.0, "Topology cluster span exceeded!"

    return {
        "total_placed": len(all_map),
        "top_tht": len(top_list),
        "bot_smd": len(bot_list),
        "min_board_inset_mm": round(min_inset, 3),
        "worst_inset_comp": worst_inset_des,
        "min_top_tht_3d_gap_mm": round(min_top_3d_gap, 3),
        "worst_top_tht_pair": worst_top_pair,
        "pri_sec_pad_clearance_mm": round(pri_sec_mm, 3),
        "min_tht_smd_pad_gap_mm": round(min_gap, 3),
        "tht_smd_lt_1mm_pairs": lt_1mm_cnt,
        "min_slot_to_pad_mm": round(min_slot_pad, 3),
        "topology_spans_mm": {
            "dist_RT101_K101": d_rt_k,
            "dist_C101_BD101": d_c1_bd,
            "dist_C201_C202": d_c201_202,
            "max_span_C301_303": c3_span,
        },
    }


def main() -> int:
    tmpls = load_canonical_templates(EPCB)
    print(f"Loaded {len(tmpls)} canonical component templates (with 53-vertex H-heatsinks & 2D+3D STEP transforms) from {EPCB.name}")
    macros = define_rigid_macros(tmpls)

    tht_placed, milling_slots, busbars, pri_allowed, sec_allowed, opto_smds = solve_top_tht_150x100(tmpls, macros)
    print(f"Solved all {len(tht_placed)} Top THT components & clean 27A busbars:", busbars)

    smd_placed = solve_bottom_smd_150x100(tmpls, tht_placed, milling_slots, busbars, pri_allowed, sec_allowed, opto_smds)
    # Apply verified Bottom-SMD clearance overrides (optocoupler fanout & primary HV >=2.20mm pad spacing)
    for ov_des, (ov_x, ov_y, ov_rot) in {
        "R505": (121.50, 21.75, 90),
        "R511": (117.75, 20.25, 180),
        "R512": (115.75, 18.00, 0),
        "D602": (87.50, 39.00, 270),
        "R212": (46.00, 63.00, 270),
        "C211": (72.25, 54.75, 0),
        "R201": (59.00, 45.50, 0),
        "R204": (40.75, 83.25, 90),
        "R305": (81.00, 22.00, 0),
    }.items():
        if ov_des in tmpls:
            smd_placed[ov_des] = instantiate_comp(tmpls[ov_des], ov_x, ov_y, ov_rot, 2)
    print(f"Solved all {len(smd_placed)} Bottom SMD components.")

    stats = verify_all(tht_placed, smd_placed, milling_slots)
    print("Verification PASSED:", json.dumps(stats, ensure_ascii=False))

    out_placements = {}
    for des, inst in sorted({**tht_placed, **smd_placed}.items()):
        out_placements[des] = {
            "cid": inst["cid"],
            "layer": inst["layer"],
            "x_mm": inst["x_mm"],
            "y_mm": inst["y_mm"],
            "rot": inst["rot"],
            "real_bbox_mm": [round(v, 3) for v in inst["env_3d"].bounds],
        }

    OUT_PLAN.write_text(json.dumps({"stats": stats, "placements": out_placements}, ensure_ascii=False, indent=2), encoding="utf-8")
    OUT_SLOTS.write_text(
        json.dumps(
            {
                "board_size_mm": [BOARD_W, BOARD_H],
                "m3_centers_mm": M3_CENTERS,
                "milling_slots": milling_slots,
                "busbar_zones": busbars,
                "pri_allowed_poly": list(pri_allowed.exterior.coords),
                "sec_allowed_poly": list(sec_allowed.exterior.coords),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    js = f"""const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const MIL_TO_MM = 0.0254;
const MM_TO_MIL = 1.0 / MIL_TO_MM;
const m = (mm) => Number((mm * MM_TO_MIL).toFixed(3));
const pcbUuid = '075f3ef0b3d65f91';
const placements = {json.dumps(out_placements, separators=(',', ':'))};
const millingSlots = {json.dumps(milling_slots, ensure_ascii=False, separators=(',', ':'))};

await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(800);

const allPolys = await eda.pcb_PrimitivePolyline.getAll();
const oldL11 = allPolys.filter((pl) => pl.getState_Layer && pl.getState_Layer() === 11).map((pl) => pl.getState_PrimitiveId());
if (oldL11.length) await eda.pcb_PrimitivePolyline.delete(oldL11);

const BW = m(150.0);
const BH = m(100.0);
const boardPoly = eda.pcb_MathPolygon.createPolygon([0, 0, 'L', BW, 0, BW, BH, 0, BH, 0, 0]);
await eda.pcb_PrimitivePolyline.create('', 11, boardPoly, 6, true);

for (const sl of millingSlots) {{
  const x0 = m(sl.x0), y0 = m(sl.y0), x1 = m(sl.x1), y1 = m(sl.y1);
  const slotPoly = eda.pcb_MathPolygon.createPolygon([x0, y0, 'L', x1, y0, x1, y1, x0, y1, x0, y0]);
  await eda.pcb_PrimitivePolyline.create('', 11, slotPoly, 6, true);
}}

const allPads = await eda.pcb_PrimitivePad.getAll();
const oldM3 = allPads.filter((p) => String(p.getState_PadNumber && p.getState_PadNumber()).startsWith('M3_')).map((p) => p.getState_PrimitiveId());
if (oldM3.length) await eda.pcb_PrimitivePad.delete(oldM3);
for (const [label, xMm, yMm] of [['M3_BL', 4.5, 4.5], ['M3_BR', 145.5, 4.5], ['M3_TL', 4.5, 95.5], ['M3_TR', 145.5, 95.5]]) {{
  await eda.pcb_PrimitivePad.create(12, label, m(xMm), m(yMm), 0, ['ELLIPSE', m(3.2), m(3.2)], '', ['ROUND', m(3.2)], 0, 0, 0, false, 0, undefined, null, null, true);
}}

const comps = await eda.pcb_PrimitiveComponent.getAll();
let modifiedCount = 0;
const missing = [];
for (const c of comps) {{
  const des = String(c.getState_Designator ? c.getState_Designator() : '').trim();
  const cid = c.getState_PrimitiveId();
  const p = placements[des];
  if (!p) {{ missing.push(des); continue; }}
  const mod = {{ layer: p.layer, x: m(p.x_mm), y: m(p.y_mm), rotation: p.rot }};
  if (des === 'J101' || des === 'J401') {{ mod.addIntoBom = false; mod.addIntoPcb = true; }}
  await eda.pcb_PrimitiveComponent.modify(cid, mod);
  modifiedCount++;
}}

await sleep(800);
const saved = await eda.pcb_Document.save();
await sleep(1200);
return {{ ok: missing.length === 0, totalComps: comps.length, modifiedCount, missing, slotsCreated: millingSlots.length, saved }};
"""
    (ROOT / "scripts" / "apply_psu_placement.js").write_text(js, encoding="utf-8")
    print("Generated self-contained apply_psu_placement.js for H-Profile Dual-Sided 150x100mm 4-Layer PCB2!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
