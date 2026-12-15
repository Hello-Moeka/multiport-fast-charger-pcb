#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PSU v2 Scheme A (150.0 x 100.0 x 1.6 mm, 4-Layer, Unified 3x C81482 H-Profile Dual-Sided Groove Heatsinks)
Exact 53-Vertex H-Heatsink + 2D/3D Joint Envelope + Topology-Partitioned Placement Solver:
- Preserves 3x C81482 H-profile dual-sided groove heatsinks & 9 power semiconductors (0 interference).
- Supports P0-6 enlarged real magnetics:
  * T301: PQ3535 (6+6P) 35.50 mm row pitch, 38.0 x 36.0 mm bobbin + 4x Ø3.2/Ø5.8 mm secondary Litz pads.
  * L301: PQ2620 (6+6P) 25.40 mm row pitch, 3.81 mm pin pitch, 27.5 x 26.5 mm bobbin.
  * L201: Wound CS330060-H15 finished envelope 21.0 x 37.5 mm with HARD GATE >= 1.50 mm to C202 & T301!
- Supports P0-2 C211 HV capacitor (auto-detects whether THT CBB film or Bottom SMD 1812/2220!).
- Supports all v2 added/removed auxiliary components (C613, D602A, D602B, R615, D306, R306A, R306B, etc.; R317/R309 deleted).
- Places R518/R520 tightly adjacent to R410/R411 inner shunt edge and U505 for true differential Kelvin sensing (P1-1).
"""
from __future__ import annotations

import collections
import copy
import json
import math
import random
import sys
import time
import types
from pathlib import Path
from typing import Any

import numpy as np
from shapely import contains_xy
from shapely.affinity import translate
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.prepared import prep

V1_SCRIPTS = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v1\scripts")
sys.path.insert(0, str(V1_SCRIPTS))
try:
    import audit_psu_v1_safety_drc as audit
except SyntaxError:
    _src = (V1_SCRIPTS / "audit_psu_v1_safety_drc.py").read_text(encoding="utf-8")
    _cut = _src.index("def run_safety_drc_audit(")
    audit = types.ModuleType("audit_psu_v1_safety_drc")
    sys.modules["audit_psu_v1_safety_drc"] = audit
    exec(compile(_src[:_cut], "audit_psu_v1_safety_drc.py", "exec"), audit.__dict__)

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_2")
EPCB = ROOT / "project" / "高压功率板_850W_v2_2" / "pcb" / "PCB2.epcb2"
META_JSON = ROOT / "project" / "project_meta.json"
OUT_PLAN = ROOT / "project" / "psu_v2_2_placement_plan.json"
OUT_SLOTS = ROOT / "project" / "psu_v2_2_slots_and_busbars.json"

BOARD_W = 150.0
BOARD_H = 100.0
MIL_TO_MM = 0.0254
M3_CENTERS = [(4.5, 4.5), (145.5, 4.5), (4.5, 95.5), (145.5, 95.5)]

GRID_STEP = 0.25
GRID_NX = int(round(BOARD_W / GRID_STEP))  # 600
GRID_NY = int(round(BOARD_H / GRID_STEP))  # 400
FFT_HX = 1024
FFT_HY = 768


def build_v2_safety_spec() -> dict[str, Any]:
    spec = copy.deepcopy(audit.DEFAULT_SAFETY_SPEC)
    spec["min_3d_envelopes_mm"].update({
        "L201": {"shape": "RECT", "long_mm": 44.5, "short_mm": 19.4},
        "L301": {"shape": "RECT", "long_mm": 27.0, "short_mm": 22.0},
        "PS601": {"shape": "RECT", "long_mm": 25.4, "short_mm": 25.4},
        "T301": {"shape": "PQ3535", "core_along_row_mm": 36.0, "bobbin_across_row_mm": 38.0},
    })
    pri_ac_l_pats = spec["domain_patterns"]["PRI_AC_L"]
    if r"^AC_AUX_" not in pri_ac_l_pats:
        pri_ac_l_pats.append(r"^AC_AUX_")
    # v2.2 P0-5 CRITICAL: LNK305DN floating buck switching node (LNK_SW_NODE / LNK_BP / LNK_FB_PRI / LNK_FB_SUP)
    # floats up to 400VDC -> MUST be classified in PRI_HV_BUS, NEVER PRI_GND!
    # Also align HV_RECT_POS -> PRI_HV_BUS and HV_RECT_RET -> PRI_GND (across 33mOhm shunt R210..R212).
    spec["domain_patterns"]["PRI_HV_BUS"] = [p for p in spec["domain_patterns"]["PRI_HV_BUS"] if p != r"^HV_"]
    pri_hv_pats = spec["domain_patterns"]["PRI_HV_BUS"]
    for hv_p in [r"^HV_RECT_POS", r"^LNK_"]:
        if hv_p not in pri_hv_pats:
            pri_hv_pats.append(hv_p)
    # Extend PRI_GND domain patterns for PSU v2.2 nets (excluding LNK_!)
    pri_gnd_pats = spec["domain_patterns"]["PRI_GND"]
    if r"^LNK_" in pri_gnd_pats:
        pri_gnd_pats.remove(r"^LNK_")
    for extra_pat in [
        r"^HV_RECT_RET", r"^VDD_VIPER", r"^VIPER_VDD", r"^AUX_PRI", r"^VCC_PRI", r"^LLC_ISEN",
        r"^ISEN", r"^RFMIN", r"^BURST", r"^STBY", r"^HS1_OTP_",
    ]:
        if extra_pat not in pri_gnd_pats:
            pri_gnd_pats.append(extra_pat)
    return spec


V2_SPEC = build_v2_safety_spec()


def get_pcb_uuid() -> str:
    if META_JSON.exists():
        try:
            meta = json.loads(META_JSON.read_text(encoding="utf-8"))
            uid = (meta.get("pcb") or {}).get("uuid")
            if uid:
                return str(uid)
        except Exception:
            pass
    for ln in EPCB.read_text(encoding="utf-8").splitlines():
        if "||" in ln and '"type":"DOCHEAD"' in ln.split("||", 1)[0]:
            p = json.loads(ln.split("||", 1)[1].rstrip("|"))
            if p.get("docType") == "PCB" and p.get("uuid"):
                return str(p["uuid"])
    return "075f3ef0b3d65f91"


HS_SET = ("HS1A", "HS1B", "HS2A", "HS2B", "HS3A", "HS3B")


def extract_exact_hs_nonconvex_local_poly(epcb_path: Path, hs_fp_uid: str) -> Polygon:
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

    fp_doc = next((d for d in docs if d["head"].get("docType") == "FOOTPRINT" and d["head"].get("uuid") == hs_fp_uid), None)
    assert fp_doc is not None, f"Missing C4697 footprint doc {hs_fp_uid}!"
    pads = [b for (t, _), (_, b) in fp_doc["recs"].items() if t == "PAD"]
    assert len(pads) == 1 and abs(float(pads[0]["centerX"])) < 1.0 and abs(float(pads[0]["centerY"])) < 1.0, (
        f"Unexpected C4697 pad geometry: {pads}"
    )
    # C4697 (XSD184-021, 35.0 x 15.3 x 35.0 mm):
    # Fins on -y side (Y=[-6.45..+1.25]), flat mounting wall at y=+3.40mm facing +y,
    # left/right side wings (1.30mm thick) spanning X=[-17.50..-16.20] and [+16.20..+17.50], Y=[+3.40..+8.85].
    return unary_union([
        box(-17.50, -6.45, 17.50, 3.40),
        box(-17.50,  3.40, -16.20, 8.85),
        box( 16.20,  3.40,  17.50, 8.85),
    ]).buffer(0)


def build_3d_transform_local_box(attrs: dict[str, Any]) -> Polygon:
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
        rad_z = math.radians(rz)
        cz, sz = math.cos(rad_z), math.sin(rad_z)
        hw, hh = w_mm * 0.5, h_mm * 0.5
        pts = [(dx_mm + px * cz - py * sz, dy_mm + px * sz + py * cz) for px, py in [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]]
        geoms.append(Polygon(pts).buffer(0))
        if abs(rx) > 1.0 or abs(ry) > 1.0:
            pts_sw = [(dx_mm + px, dy_mm + py) for px, py in [(-hh, -hw), (hh, -hw), (hh, hw), (-hh, hw)]]
            geoms.append(Polygon(pts_sw).buffer(0))
        return unary_union(geoms).convex_hull
    except Exception:
        return Polygon()


def load_canonical_templates(epcb_path: Path) -> dict[str, dict[str, Any]]:
    parsed = audit.parse_epcb2_safety(epcb_path)
    comps = parsed["components"]
    hs_poly_local = extract_exact_hs_nonconvex_local_poly(epcb_path, comps["HS1A"]["fp_uid"])

    tmpls: dict[str, dict[str, Any]] = {}
    for des, c in comps.items():
        is_hs = des in HS_SET
        local_2d = c["local_envelope_geom"]
        local_3d_tr = Polygon() if is_hs else build_3d_transform_local_box(c.get("attrs", {}))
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

        if is_hs:
            joint_local = hs_poly_local
        elif des == "T301":
            # T301 physical 3D bobbin is 38.0 x 36.0 mm centered at (0,0); the 4 flat Litz pads at x=-22.8 mm are flat PCB pads checked via audit_pads_union & live heatsink rules!
            joint_local = box(-19.00, -18.00, 19.00, 18.00)
        elif des == "L301":
            b3 = local_2d.bounds if (local_2d and not local_2d.is_empty) else (-13.50, -11.00, 13.50, 11.00)
            base_l3 = box(-13.50, -11.00, 13.50, 11.00) if (b3[2] - b3[0]) >= (b3[3] - b3[1]) else box(-11.00, -13.50, 11.00, 13.50)
            joint_local = unary_union([base_l3] + [p["geom_local"].buffer(0.08) for p in pads_l if p["is_tht"]]).convex_hull
        elif des == "L201":
            b2 = local_2d.bounds if (local_2d and not local_2d.is_empty) else (-9.70, -22.25, 9.70, 22.25)
            base_l2 = box(-22.25, -9.70, 22.25, 9.70) if (b2[2] - b2[0]) > (b2[3] - b2[1]) else box(-9.70, -22.25, 9.70, 22.25)
            joint_local = unary_union([base_l2] + [p["geom_local"].buffer(0.08) for p in pads_l if p["is_tht"]]).convex_hull
        elif des == "PS601":
            joint_local = unary_union([box(-12.70, -12.70, 12.70, 12.70)] + [p["geom_local"].buffer(0.08) for p in pads_l if p["is_tht"]]).convex_hull
        elif des in ("C201", "C202"):
            joint_local = Point(0.0, 0.0).buffer(12.74, resolution=32)
        elif des == "D202":
            joint_local = unary_union([box(-4.10, -2.70, 4.10, 2.70)] + [p["geom_local"].buffer(0.08) for p in pads_l if p["is_tht"]]).convex_hull
        else:
            parts = [g for g in (local_2d, local_3d_tr) if g is not None and not g.is_empty]
            if c["mount_type"] == "THT" or any(p["is_tht"] for p in pads_l):
                parts.extend([p["geom_local"].buffer(0.08) for p in pads_l if p["is_tht"]])
            joint_local = unary_union(parts).convex_hull if parts else local_2d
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
    spec = V2_SPEC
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

    if tmpl["is_hs"] or tmpl["des"] in ("T301", "L301", "L201", "PS601", "C201", "C202", "D202"):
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
        if tmpl["des"] != "T301" and world_outline and not world_outline.is_empty:
            env_3d = unary_union([env_3d, world_outline]).convex_hull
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
    raw_macros = {
        "MACRO_HS1A": {
            "hs": "HS1A",
            "pos_devs": ["BD101"],
            "members": [
                ("HS1A",   0.00, 0.00,   0),
                ("BD101",  0.10, 6.83, 180),
            ],
        },
        "MACRO_HS1B": {
            "hs": "HS1B",
            "pos_devs": ["Q201", "D201"],
            "members": [
                ("HS1B",  0.00, 0.00,   0),
                ("Q201", -5.70, 6.53, 180),
                ("D201",  9.10, 7.03, 180),
            ],
        },
        "MACRO_HS2A": {
            "hs": "HS2A",
            "pos_devs": ["Q302"],
            "members": [
                ("HS2A", 0.00, 0.00,   0),
                ("Q302", 0.00, 6.69, 180),
            ],
        },
        "MACRO_HS2B": {
            "hs": "HS2B",
            "pos_devs": ["Q301"],
            "members": [
                ("HS2B", 0.00, 0.00,   0),
                ("Q301", 0.00, 6.69, 180),
            ],
        },
        "MACRO_HS3A": {
            "hs": "HS3A",
            "pos_devs": ["Q401", "Q402"],
            "members": [
                ("HS3A",  0.00, 0.00,   0),
                ("Q401", -7.20, 7.02, 180),
                ("Q402",  7.20, 7.02, 180),
            ],
        },
        "MACRO_HS3B": {
            "hs": "HS3B",
            "pos_devs": ["Q403", "Q404"],
            "members": [
                ("HS3B",  0.00, 0.00,   0),
                ("Q403", -7.20, 7.02, 180),
                ("Q404",  7.20, 7.02, 180),
            ],
        },
    }

    macros_out: dict[str, dict[str, Any]] = {}
    hs_full_keepout_local = box(-17.55, -6.50, 17.55, 8.90)
    wings = unary_union([box(-17.50, 3.40, -16.20, 8.85), box(16.20, 3.40, 17.50, 8.85)])

    for mname, cfg in raw_macros.items():
        members = cfg["members"]
        hs_des = cfg["hs"]
        bound_set = set(cfg["pos_devs"])
        insts = {d: instantiate_comp(tmpls[d], dx, dy, r, 1) for d, dx, dy, r in members}
        hs_poly = insts[hs_des]["env_3d"]

        screw_boxes_local = []
        for bdes in cfg["pos_devs"]:
            b_env = insts[bdes]["env_3d"]
            dlx0, dly0, dlx1, dly1 = b_env.bounds
            assert float(hs_poly.intersection(b_env).area) < 1e-5, f"{mname}:{bdes} collides HS!"
            assert 0.15 <= (dly0 - 3.40) <= 0.70, f"{mname}:{bdes} wall gap={dly0-3.40:.3f}"
            assert float(b_env.distance(wings)) >= 0.85, f"{mname}:{bdes} wing gap={b_env.distance(wings):.3f}"
            sb_depth = 0.60 if mname in ("MACRO_HS1A", "MACRO_HS1B", "MACRO_HS2A", "MACRO_HS2B", "MACRO_HS3A", "MACRO_HS3B") else 3.40
            screw_boxes_local.append(box(dlx0, dly1 + 0.01, dlx1, dly1 + sb_depth))

        mlist = list(insts.values())
        for i in range(len(mlist)):
            d1 = mlist[i]["des"]
            if d1 != hs_des:
                for sb in screw_boxes_local:
                    assert sb.intersection(mlist[i]["env_3d"]).area < 1e-5
            for j in range(i + 1, len(mlist)):
                d2 = mlist[j]["des"]
                if hs_des in (d1, d2) and ((d2 if d1 == hs_des else d1) in bound_set):
                    continue
                assert float(mlist[i]["env_3d"].distance(mlist[j]["env_3d"])) >= 1.10

        macros_out[mname] = {
            "members": members,
            "ext_ko_local": unary_union(screw_boxes_local).buffer(0) if screw_boxes_local else Polygon(),
        }
    return macros_out


def instantiate_macro(tmpls: dict[str, dict[str, Any]], mcfg: dict[str, Any], cx: float, cy: float, mrot: int) -> tuple[dict[str, dict[str, Any]], Polygon]:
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


HS_BOUND = {
    "HS1A": {"BD101"},
    "HS1B": {"Q201", "D201"},
    "HS2A": {"Q302"},
    "HS2B": {"Q301"},
    "HS3A": {"Q401", "Q402"},
    "HS3B": {"Q403", "Q404"},
}
HS_NET = {
    "HS1A": "PGND",
    "HS1B": "PGND",
    "HS2A": "PGND",
    "HS2B": "PGND",
    "HS3A": "SGND",
    "HS3B": "SGND",
}
NTC_DES = {"RT201", "RT301", "RT501", "RT701"}


def check_inter_comp_hv_pads(new_insts: list[dict[str, Any]], placed_insts: list[dict[str, Any]]) -> bool:
    for ni in new_insts:
        nd_des = ni["des"]
        for oi in placed_insts:
            od_des = oi["des"]
            if od_des == nd_des:
                continue

            # Hard Gate 2: Live Metal Heatsink (HS1A..HS3B = PGND/SGND) to non-bound, non-same-net Top THT pads
            hs_inst = comp_inst = None
            if nd_des in HS_NET:
                hs_inst, comp_inst = ni, oi
            elif od_des in HS_NET:
                hs_inst, comp_inst = oi, ni
            if hs_inst is not None and comp_inst is not None:
                hdes = hs_inst["des"]
                cdes = comp_inst["des"]
                if cdes not in HS_BOUND[hdes] and cdes not in HS_NET:
                    hnet = HS_NET[hdes]
                    hs_poly = hs_inst["env_3d"]
                    for tp in comp_inst["pads"]:
                        if not tp["is_tht"]:
                            continue
                        if tp["net"] == hnet:
                            continue
                        dom = tp["dom"]
                        if cdes in NTC_DES:
                            req_hs = 1.20
                        elif dom == "PE":
                            req_hs = 2.80
                        elif dom in ("PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS"):
                            req_hs = 2.50
                        else:
                            req_hs = 1.50
                        if float(hs_poly.distance(tp["geom"])) < req_hs:
                            return False

            # Hard Gate 3: THT Pad-to-other-body >= 0.60 mm (skipping bound HS pairs & T301<->HS3A/B handled above)
            if nd_des not in HS_NET and od_des not in HS_NET:
                if abs(ni["x_mm"] - oi["x_mm"]) <= 45.0 and abs(ni["y_mm"] - oi["y_mm"]) <= 45.0:
                    for tp in ni["pads"]:
                        if tp["is_tht"] and float(tp["geom"].distance(oi["env_3d"])) < 0.60:
                            return False
                    for tp in oi["pads"]:
                        if tp["is_tht"] and float(tp["geom"].distance(ni["env_3d"])) < 0.60:
                            return False

            # Hard Gate 3b: Inter-Component THT Pad-to-Pad Clearance
            for npad in ni["pads"]:
                nd = npad["dom"]
                ng = npad["geom"]
                nx, ny = npad["x"], npad["y"]
                for opad in oi["pads"]:
                    od = opad["dom"]
                    if abs(opad["x"] - nx) > 12.0 or abs(opad["y"] - ny) > 12.0:
                        continue
                    req = 0.0
                    if npad["is_tht"] and opad["is_tht"]:
                        req = 0.80
                    if nd not in ("UNCONNECTED", "") and od not in ("UNCONNECTED", "") and nd != od:
                        if "PE" in (nd, od):
                            other = od if nd == "PE" else nd
                            req = max(req, 1.85 if other == "SEC" else 2.75)
                        elif (nd == "PRI_AC_L" and od == "PRI_AC_N") or (nd == "PRI_AC_N" and od == "PRI_AC_L"):
                            req = max(req, 2.25)
                        elif (nd == "PRI_HV_BUS" and od == "PRI_GND") or (nd == "PRI_GND" and od == "PRI_HV_BUS"):
                            req = max(req, 2.25)
                        elif (nd.startswith("PRI_") and od == "SEC") or (od.startswith("PRI_") and nd == "SEC"):
                            req = max(req, 8.25)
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
        {"id": "BUSBAR_VOUT_POS", "net": "VOUT_31V5", "x0": 114.5, "y0": 26.0, "x1": 117.7, "y1": 42.0, "layers": [6]},
        {"id": "BUSBAR_SGND_NEG", "net": "SGND",      "x0": 127.0, "y0": 18.0, "x1": 130.2, "y1": 34.0, "layers": [6]},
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
        sec_xmin = max(108.0, sec_allowed.bounds[0] + 0.50)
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
    Solves ALL Top THT components on 150.0 x 100.0 mm for PSU v2:
    - Isolation barrier along X = 104.0 mm so enlarged PQ3535 T301 (38x36 mm + 4x Ø5.8mm Litz pads at x=126.8 mm)
      sits cleanly West of HS3 (at X=138.0 mm) while Primary keeps generous space for wound L201 (21.0x37.5 mm),
      PQ2620 L301 (27.5x26.5 mm), and C201/C202 (Ø25.4 mm) with >= 1.50 mm clearance!
    - Dynamically includes any extra Top THT components added in v2 (e.g. C613, C211 if THT).
    """
    t0 = time.perf_counter()
    INSET_TOP = 1.08
    board_safe_body = box(INSET_TOP, INSET_TOP, BOARD_W - INSET_TOP, BOARD_H - INSET_TOP)
    m3_zones = unary_union([Point(mx, my).buffer(4.10) for mx, my in M3_CENTERS])

    bar_x = 104.8
    cy_y = 8.0
    opto_ys = [17.8, 23.0]
    t3_y = 43.0
    ps_y = 85.5
    j1_x, j1_y = 4.2, 76.0
    j4_x, j4_y = 127.0, 4.6

    anchors = {
        "T301":  instantiate_comp(tmpls["T301"],  bar_x,       t3_y, 180, 1),
        "CY301": instantiate_comp(tmpls["CY301"], bar_x,       cy_y, 0,   1),
        "PS601": instantiate_comp(tmpls["PS601"], bar_x - 0.5, ps_y, 0,   1),
        "J101":  instantiate_comp(tmpls["J101"],  j1_x,        j1_y, 90,  1),
        "J401":  instantiate_comp(tmpls["J401"],  j4_x,        j4_y, 0,   1),
    }

    # v2.2 P0-7: Strictly non-overlapping GKO slots along X=104.8 mm;
    # Bottom edge=6.0mm, Bridge1=6.0mm, Bridge2=6.0mm, Bridge3=17.6mm, Top edge=6.2mm (41.8mm solid FR-4 total!)
    slots = [
        {"id": "SLOT_N_CY301", "x0": bar_x - 1.0, "y0": 6.0,  "x1": bar_x + 1.0, "y1": 10.2, "note": "CY301 Y1 跨界电容加强绝缘铣槽"},
        {"id": "SLOT_M_OPTO",  "x0": bar_x - 1.0, "y0": 16.2, "x1": bar_x + 1.0, "y1": 24.6, "note": "U502/U504 宽体光耦加强绝缘铣槽"},
        {"id": "SLOT_M_T301",  "x0": bar_x - 1.0, "y0": 30.6, "x1": bar_x + 1.0, "y1": 55.4, "note": "T301 PQ3535 主变加强绝缘铣槽"},
        {"id": "SLOT_S_PS601", "x0": bar_x - 1.0, "y0": 73.0, "x1": bar_x + 1.0, "y1": 93.8, "note": "PS601 LD05-23B12R2 辅助电源模块加强绝缘铣槽"},
        {"id": "SLOT_AC_LN",   "x0": 2.5,         "y0": round(j1_y + 3.6, 2), "x1": 6.7, "y1": round(j1_y + 4.8, 2), "note": "J101 L-N 直焊焊盘防爬电隔离短槽"},
        {"id": "SLOT_AC_LPE",  "x0": 2.5,         "y0": round(j1_y - 4.8, 2), "x1": 6.7, "y1": round(j1_y - 3.6, 2), "note": "J101 PE-L 直焊焊盘防爬电隔离短槽"},
    ]

    opto_smds = [
        instantiate_comp(tmpls["U502"], bar_x, opto_ys[0], 180, 2),
        instantiate_comp(tmpls["U504"], bar_x, opto_ys[1], 180, 2),
    ]

    alist = list(anchors.values())
    for i in range(len(alist)):
        assert board_safe_body.contains(alist[i]["env_3d"]), f"Anchor {alist[i]['des']} violates board inset: {alist[i]['env_3d'].bounds}"
        assert not m3_zones.intersects(alist[i]["env_3d"]), f"Anchor {alist[i]['des']} hits M3!"
        for j in range(i + 1, len(alist)):
            g = float(alist[i]["env_3d"].distance(alist[j]["env_3d"]))
            assert g >= 0.62, f"Anchor gap {alist[i]['des']}<->{alist[j]['des']} = {g:.3f}mm"

    macro_members = {d for m in macros.values() for d, _, _, _ in m["members"]}
    entity_defs: dict[str, dict[str, Any]] = dict(macros)
    for des, t in tmpls.items():
        if t["mount_type"] != "SMD" and des not in macro_members and des not in anchors:
            entity_defs[des] = {"members": [(des, 0.0, 0.0, 0)]}

    HALF_GAP = 0.32
    kcache: dict[tuple[str, int], dict[str, Any]] = {}
    for ename, mcfg in entity_defs.items():
        # Exact 1.55 mm L201<->(C201,C202,T301) clearance is enforced in exact check (line 851);
        # keep grid half-gap uniform at HALF_GAP so L201 doesn't waste extra margin against unrelated small THTs.
        egap = HALF_GAP
        for rot in (0, 90, 180, 270):
            sub_map, extra_ko = instantiate_macro(tmpls, mcfg, 0.0, 0.0, rot)
            envs_u = unary_union([v["env_3d"] for v in sub_map.values()]).buffer(0)
            kb_geom = envs_u.buffer(egap)
            if not extra_ko.is_empty:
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

    # Also keep non-T301 pads strictly clear of T301's 4 Litz pads (at x=bar_x+22.80)!
    t301_litz_ko = unary_union([p["geom"].buffer(0.95) for p in anchors["T301"]["pads"] if p["x"] > bar_x + 20.0])

    sec_pad_allowed = box(bar_x + 4.4, INSET_TOP, BOARD_W - INSET_TOP, BOARD_H - INSET_TOP).difference(pri_anchor_pads.buffer(8.30)).difference(slot_ko).difference(opto_pad_ko).difference(m3_zones).difference(t301_litz_ko)
    pri_pad_allowed = box(INSET_TOP, INSET_TOP, bar_x - 4.4, BOARD_H - INSET_TOP).difference(sec_anchor_pads.buffer(8.30)).difference(slot_ko).difference(opto_pad_ko).difference(m3_zones)

    f_sec_pad_forbid = rfft_occ(~poly_to_board_mask(sec_pad_allowed, 0.0), 1.0)
    f_pri_pad_forbid = rfft_occ(~poly_to_board_mask(pri_pad_allowed, 0.0), 1.0)

    m3_zones = unary_union([Point(mx, my).buffer(4.12) for mx, my in M3_CENTERS])
    m3_occ_shrunk = unary_union([Point(mx, my).buffer(4.14 - HALF_GAP) for mx, my in M3_CENTERS])
    # Anchor occupancy includes T301 38x36 bobbin (+HALF_GAP) + other anchors (+HALF_GAP)
    base_occ = poly_to_board_mask(
        unary_union([m3_occ_shrunk] + [a["env_3d"].buffer(HALF_GAP) for a in alist]),
        extra_buf=0.0,
    )

    sec_entities = [
        ("MACRO_HS3A", (139.0,  76.5),  [270]),
        ("MACRO_HS3B", (139.0,  39.5),  [270]),
        ("C405",       (124.2,  70.0),  [0, 180]),
        ("C401",       (124.2,  82.0),  [0, 180]),
        ("C402",       (124.2,  93.2),  [0, 180]),
        ("C416",       (125.5,  21.2),  [0, 180]),
        ("C403",       (132.5,  14.5),  [0, 180]),
        ("C404",       (143.2,  14.5),  [0, 180]),
        ("RV501",      (115.2,  21.5),  [0, 90, 180, 270]),
        ("C602",       (115.2,  12.2),  [0, 180]),
        ("J702",       (136.0,  96.8),  [0, 180, 90, 270]),
        ("J701",       (145.5,  58.0),  [90, 270, 0, 180]),
        ("RT501",      (132.0,  96.8),  [0, 90]),
        ("RT701",      (145.5,  96.8),  [0, 90]),
    ]

    pri_entities = [
        ("MACRO_HS1A", (26.75, 90.00), [0]),
        ("MACRO_HS1B", (64.25, 89.00), [0]),
        ("MACRO_HS2A", (26.50, 10.50), [180]),
        ("MACRO_HS2B", (62.25, 11.75), [180]),
        ("L201",       (59.00, 72.00), [270, 90]),
        ("C201",       (47.00, 48.00), [0, 180]),
        ("C202",       (72.25, 41.25), [0, 180]),
        ("L301",       (21.00, 71.25), [0, 180]),
        ("LF101",      (17.75, 31.40), [0, 180]),
        ("K101",       (19.50, 51.70), [0, 180]),
        ("F101",       ( 4.50, 13.20), [90, 270, 0, 180]),
        ("CX101",      (87.75, 75.75), [90, 270, 0, 180]),
        ("C301",       (94.25, 15.25), [90, 270, 0, 180]),
        ("C302",       (85.75, 11.75), [90, 270, 0, 180]),
        ("C303",       (51.50, 30.75), [0, 180, 90, 270]),
        ("RT101",      (37.75, 27.00), [90, 270, 0, 180]),
        ("RV101",      (76.75, 24.75), [0, 180, 90, 270]),
        ("C101",       (64.75, 58.25), [0, 180, 90, 270]),
        ("CY102",      (87.00, 93.00), [90, 270, 0, 180]),
        ("CY101",      (79.25, 58.75), [180, 0, 90, 270]),
        ("CX102",      (48.50, 23.00), [0, 180, 90, 270]),
        ("F601",       (86.25, 66.25), [0, 180, 90, 270]),
        ("R601",       (96.75, 69.25), [0, 180, 90, 270]),
        ("D202",       (60.50, 23.50), [0, 180, 90, 270]),
        ("C601",       (73.00,  4.35), [0, 180, 90, 270]),
        ("RT201",      (85.00, 85.00), [0, 90, 180, 270]),
        ("RT301",      (51.00,  4.00), [0, 90, 180, 270]),
    ]

    # Dynamically append any extra v2.1 Top THT components (e.g., C211, F601, R601, RT201 if THT)
    known_listed = {e[0] for e in sec_entities} | {e[0] for e in pri_entities}
    extra_tht_seeds = {
        "C211": (64.0, 77.5),
        "F601": (86.5, 93.0),
        "R601": (86.5, 68.0),
        "RT201": (44.0, 81.0),
    }
    for ename in sorted(entity_defs.keys()):
        if ename in known_listed:
            continue
        t = tmpls.get(ename)
        if not t:
            continue
        is_sec = any(audit.classify_safety_domain(p["net"], V2_SPEC) == "SEC" for p in t["pads_local"] if p["net"])
        seed = extra_tht_seeds.get(ename, (124.0, 75.0) if is_sec else (86.0, 14.0))
        if is_sec:
            sec_entities.append((ename, seed, [0, 180, 90, 270]))
        else:
            pri_entities.append((ename, seed, [0, 180, 90, 270]))

    # Keep only entities that actually exist in entity_defs
    sec_entities = [e for e in sec_entities if e[0] in entity_defs]
    pri_entities = [e for e in pri_entities if e[0] in entity_defs]

    zone_boxes: dict[str, tuple[float, float, float, float]] = {
        "MACRO_HS3A": (137.0, 62.0, 140.2, 80.5),
        "MACRO_HS3B": (137.0, 22.0, 140.2, 46.0),
        "C401":       (108.0,  9.0, 148.4, 96.0),
        "C402":       (108.0,  9.0, 148.4, 96.0),
        "C403":       (108.0,  9.0, 148.4, 96.0),
        "C404":       (108.0,  9.0, 148.4, 96.0),
        "C405":       (108.0,  9.0, 148.4, 96.0),
        "C416":       (108.0,  9.0, 148.4, 96.0),
        "J702":       (108.0, 10.0, 148.2, 98.4),
        "RV501":      (108.0, 10.0, 148.2, 98.4),
        "RT501":      (112.0, 24.0, 148.2, 98.4),
        "RT701":      (109.5, 20.0, 148.2, 98.4),
        "MACRO_HS1A": (25.5,  86.5, 34.0,  94.5),
        "MACRO_HS1B": (58.0,  86.5, 72.0,  94.5),
        "MACRO_HS2A": (25.5,   6.0, 34.0,  14.0),
        "MACRO_HS2B": (58.0,   6.0, 72.0,  14.0),
        "C201":      (34.0,  17.5, 86.0,  82.0),
        "C202":      (34.0,  17.5, 86.0,  82.0),
        "L201":      (35.0,  17.5, 88.0,  82.0),
        "L301":      ( 6.0,  17.5, 48.0,  84.0),
        "C301":      (55.0,   1.5, 99.6, 34.0),
        "C302":      (55.0,   1.5, 99.6, 34.0),
        "C303":      (35.0,   1.5, 99.6, 62.0),
        "C101":      (8.0,   17.5, 98.0,  97.5),
        "LF101":     ( 2.0,  17.5, 44.0,  84.0),
        "K101":      ( 2.0,   4.0, 52.0,  72.0),
        "RT101":     (2.0,   3.5,  76.0,  88.0),
        "F101":      (2.5,   4.5,  96.0,  96.0),
        "RV101":     (3.0,   5.0,  98.0,  97.5),
        "CX101":     (3.0,   5.0,  98.0,  97.5),
        "CX102":     (3.0,   5.0,  98.0,  97.5),
        "CY101":     (1.5,   3.0,  98.5, 98.5),
        "CY102":     (1.5,   3.0,  98.5, 98.5),
        "C601":      (1.5,   1.5,  98.5, 98.0),
        "F601":      (1.5,   1.5,  98.5, 98.5),
        "R601":      (1.5,   1.5,  98.5, 98.5),
        "D202":      (1.5,   1.5,  98.5, 98.5),
        "RT201":     (42.0, 80.0,  90.0, 98.5),
        "RT301":     (42.0,  1.5,  89.0, 26.0),
        "C211":      (25.0, 14.0,  98.0, 86.0),
    }

    cluster_partners: dict[str, tuple[str, float, float]] = {
        "RT101": ("K101",  18.0, -24.5),
        "C101":  ("BD101",  7.2, -11.5),
        "RT201": ("HS1B",  20.75, -4.0),
        "RT301": ("HS2B", -11.25, -7.75),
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
        for trial in range(180):
            occ_t = occ.copy()
            placed_t = dict(placed_all)
            placed_list = list(placed_t.values())
            extra_t = list(extra_keepouts)
            order = list(entities)
            if trial >= 2:
                head_n = 2 if label.startswith("Sec") else 10
                head = list(order[:head_n])
                tail = list(order[head_n:])
                if trial >= 8:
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
                jit = 0.0 if trial == 0 else (2.5 if ename.startswith("MACRO_") else (6.5 if trial < 20 else 20.0))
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
                    if ename in cluster_partners and cluster_partners[ename][0] in placed_t:
                        pr = placed_t[cluster_partners[ename][0]]
                        sc += 1.5 * ((XX_mm[ys_i, xs_i] - pr["x_mm"]) ** 2 + (YY_mm[ys_i, xs_i] - pr["y_mm"]) ** 2)
                    k_take = min(360, len(sc))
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
                        if sv["des"] != "T301" and not t301_litz_ko.is_empty and t301_litz_ko.intersects(sv["audit_pads_union"]):
                            exact_ok = False
                            break
                        for eko in extra_t:
                            if not eko.is_empty and eko.intersects(sv["env_3d"]):
                                exact_ok = False
                                break
                        if not exact_ok:
                            break
                        for pv in placed_list:
                            req_g = 1.55 if ((sv["des"] == "L201" and pv["des"] in ("C201", "C202", "T301")) or (pv["des"] == "L201" and sv["des"] in ("C201", "C202", "T301"))) else 0.62
                            if float(sv["env_3d"].distance(pv["env_3d"])) < req_g:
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
                        sv_cnt = sum(int(np.sum(static_valid[(ename, r)])) for r in rots)
                        fv_cnt = sum(int(np.sum(fft_valid_centers(f_occ_cur, kcache[(ename, r)]["k_rfft_b"], kcache[(ename, r)]["khb"], kcache[(ename, r)]["kwb"], kcache[(ename, r)]["axb"], kcache[(ename, r)]["ayb"]))) for r in rots)
                        print(f"  [trial=0 debug] {label} stopped at {ename} (placed={len(placed_t)}, cands={len(cands)}, sv={sv_cnt}, fv={fv_cnt})")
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
                d_rt_k = math.hypot(placed_t["RT101"]["x_mm"] - placed_t["K101"]["x_mm"], placed_t["RT101"]["y_mm"] - placed_t["K101"]["y_mm"])
                d_c1_bd = math.hypot(placed_t["C101"]["x_mm"] - placed_t["BD101"]["x_mm"], placed_t["C101"]["y_mm"] - placed_t["BD101"]["y_mm"])
                d_c201_202 = math.hypot(placed_t["C201"]["x_mm"] - placed_t["C202"]["x_mm"], placed_t["C201"]["y_mm"] - placed_t["C202"]["y_mm"])
                c3_span = max(
                    math.hypot(placed_t[a]["x_mm"] - placed_t[b]["x_mm"], placed_t[a]["y_mm"] - placed_t[b]["y_mm"])
                    for a, b in [("C301", "C302"), ("C302", "C303"), ("C301", "C303")]
                )
                if d_rt_k > 38.0 or d_c1_bd > 60.0 or d_c201_202 > 36.0 or c3_span > 50.0:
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

    # Deterministic zero-crossing alignment polish for F101 / LF101 / K101 / L201
    align_targets = {
        "F101": (4.5, 13.2, 90),
        "LF101": (placed_all["LF101"]["x_mm"], 31.4, 0),
        "K101": (placed_all["K101"]["x_mm"], 51.7, placed_all["K101"]["rot"]),
        "L201": (placed_all["L201"]["x_mm"], placed_all["L201"]["y_mm"], 270),
    }
    cand_placed = dict(placed_all)
    for ad, (ax, ay, arot) in align_targets.items():
        cand_placed[ad] = instantiate_comp(tmpls[ad], ax, ay, arot, 1)
    align_ok = True
    tlist_check = list(cand_placed.values())
    for ad in align_targets:
        ac = cand_placed[ad]
        if not board_safe_body.contains(ac["env_3d"]) or m3_zones.intersects(ac["env_3d"]):
            align_ok = False
            break
        others = [oc for od, oc in cand_placed.items() if od != ad]
        for oc in others:
            req_g = 1.55 if ((ad == "L201" and oc["des"] in ("C201", "C202", "T301")) or (oc["des"] == "L201" and ad in ("C201", "C202", "T301"))) else 0.62
            if float(ac["env_3d"].distance(oc["env_3d"])) < req_g:
                align_ok = False
                break
        if not align_ok or not check_inter_comp_hv_pads([ac], others):
            align_ok = False
            break
    if align_ok:
        placed_all = cand_placed
        print("  [ALIGN POLISH] Applied zero-crossing F101/LF101/K101/L201 alignment (0 violations)!")
    else:
        print("  [ALIGN POLISH] Skipped (keeping solver coordinates)")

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
    pri_allowed = board_cu_safe.difference(actual_sec_pads.buffer(8.25)).difference(actual_pe_pads.buffer(2.65)).intersection(box(0.55, 0.55, bar_x - 4.40, BOARD_H - 0.55))
    if hasattr(pri_allowed, "geoms"):
        pri_allowed = max(pri_allowed.geoms, key=lambda g: g.area)

    sec_allowed = board_cu_safe.difference(actual_pri_pads.buffer(8.25)).difference(actual_pe_pads.buffer(1.70)).intersection(box(bar_x + 4.40, 0.55, BOARD_W - 0.55, BOARD_H - 0.55))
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

    # v2.2 P1-4: Enforce hand-solder THT-to-SMD pad clearance >= 1.20 mm (zero <1.0 mm pairs!)
    tht_pad_ko_tiers = [
        (1.45, prep(unary_union([p["geom"].buffer(1.45) for p in tht_pads_all] + [m3_zones, slot_zones, busbar_zones]))),
        (1.30, prep(unary_union([p["geom"].buffer(1.30) for p in tht_pads_all] + [m3_zones, slot_zones, busbar_zones]))),
        (1.20, prep(unary_union([p["geom"].buffer(1.20) for p in tht_pads_all] + [m3_zones, slot_zones, busbar_zones]))),
    ]
    tht_body_ko = prep(unary_union([p["geom"].buffer(0.35) for p in tht_pads_all] + [m3_zones, busbar_zones]))

    pri_dom_tuple = ("PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS", "PRI_GND")
    all_pri_tht_u = unary_union([p["geom"] for t in tht_placed.values() for p in t["pads"] if p["dom"] in pri_dom_tuple and p["net"]])
    all_sec_tht_u = unary_union([p["geom"] for t in tht_placed.values() for p in t["pads"] if p["dom"] == "SEC" and p["net"]])

    s_opto = next(s for s in milling_slots if s["id"] == "SLOT_M_OPTO")
    bar_x = 0.5 * (s_opto["x0"] + s_opto["x1"])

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
    hs2 = tht_placed["HS2B"]
    hs3a = tht_placed["HS3A"]
    hs3b = tht_placed["HS3B"]
    hs3_x = 0.5 * (hs3a["x_mm"] + hs3b["x_mm"])
    hs3_y = 0.5 * (hs3a["y_mm"] + hs3b["y_mm"])
    ps = tht_placed["PS601"]

    shunt_pair_placed = False
    tx_sh, ty_sh = j4["x_mm"] + 4.5, j4["y_mm"] + 7.2
    for _, ko_pad_sh in tht_pad_ko_tiers:
        for x_s, y_s, _ in radial_candidates(tx_sh, ty_sh, bar_x + 6.0, 143.0, 8.5, 48.0, step=0.40):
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

    spec = V2_SPEC
    rem_smds = [d for d, t in tmpls.items() if t["mount_type"] == "SMD" and d not in smd_placed]

    def smd_prio(d: str) -> tuple[int, float, str]:
        t = tmpls[d]
        if d in ("R210", "R211", "R212"):
            grp = 0
        elif d in ("U505", "L601", "U601", "U702", "L701", "C705"):
            grp = 0
        elif d in ("R518", "R520", "D601", "D602", "D701", "R401", "R402"):
            grp = 1  # Place Kelvin sense resistors & power SMDs immediately!
        elif d.startswith("U"):
            grp = 1
        elif d.startswith(("Q", "D")):
            grp = 2
        else:
            grp = 3
        b0 = instantiate_comp(t, 0, 0, 0, 2)["real_outline"]
        return (grp, -b0.area, d)

    rem_smds.sort(key=smd_prio)

    r410_c = smd_placed["R410"]
    r411_c = smd_placed["R411"]
    shunt_cx = 0.5 * (r410_c["x_mm"] + r411_c["x_mm"])
    shunt_cy = 0.5 * (r410_c["y_mm"] + r411_c["y_mm"])

    ic_seeds = {
        "R210": (bd["x_mm"] + 2.5, bd["y_mm"] - 5.0),
        "R211": (bd["x_mm"] + 2.5, bd["y_mm"] - 9.5),
        "R212": (bd["x_mm"] + 2.5, bd["y_mm"] - 14.0),
        "C311": (hs2["x_mm"] + 18.0, hs2["y_mm"] + 14.0),
        "U201": (q2["x_mm"] - 4.0, q2["y_mm"] - 12.0),
        "U301": (hs2["x_mm"] + 4.0, hs2["y_mm"] + 12.0),
        "U401": (hs3_x - 16.0, hs3_y),
        "U501": (bar_x + 11.0, 48.0),
        "U503": (bar_x + 11.0, 38.0),
        "U505": (shunt_cx, max(10.0, shunt_cy - 8.5)),
        "U506": (shunt_cx - 6.0, max(10.0, shunt_cy - 8.5)),
        "R524": (shunt_cx - 8.5, max(10.0, shunt_cy - 6.0)),
        "R525": (shunt_cx - 8.5, max(10.0, shunt_cy - 10.5)),
        "C509": (shunt_cx - 3.5, max(10.0, shunt_cy - 11.5)),
        "R518": (shunt_cx + 1.2, max(10.0, shunt_cy - 4.8)),  # Kelvin VOUT_RET_NEG inner side -> U505.2
        "R520": (shunt_cx - 1.2, max(10.0, shunt_cy - 4.8)),  # Kelvin SGND inner side -> U505.3
        "R523": (shunt_cx + 3.8, max(10.0, shunt_cy - 10.5)),
        "R412": (hs3_x - 19.0, hs3_y + 4.0),
        "U601": (ps["x_mm"] - 22.0, ps["y_mm"] - 10.0),
        "L601": (ps["x_mm"] - 22.0, ps["y_mm"] - 24.0),
        "D601": (ps["x_mm"] - 14.0, ps["y_mm"] - 14.0),
        "D602": (ps["x_mm"] - 14.0, ps["y_mm"] - 22.0),
        "R602": (ps["x_mm"] - 29.0, ps["y_mm"] - 12.0),
        "R603": (ps["x_mm"] - 29.0, ps["y_mm"] - 16.0),
        "R604": (ps["x_mm"] - 29.0, ps["y_mm"] - 24.0),
        "C603": (ps["x_mm"] - 22.0, ps["y_mm"] - 4.0),
        "C605": (ps["x_mm"] - 29.0, ps["y_mm"] - 6.0),
        "TVS601": (ps["x_mm"] + 16.0, ps["y_mm"] - 12.0),
        "U701": (128.0, 82.0),
        "U702": (126.0, 62.0),
        "L701": (134.0, 56.0),
        "D701": (126.0, 54.0),
        "C704": (120.0, 62.0),
        "C705": (138.0, 64.0),
        "C706": (132.0, 68.0),
        "C707": (122.0, 68.0),
        "C708": (120.0, 56.0),
        "D702": (124.0, 73.0),
        "D703": (128.0, 73.0),
        "Q703": (126.0, 77.0),
        "R716": (122.0, 78.0),
        "R717": (132.0, 77.0),
        "R213": (bd["x_mm"] + 10.0, bd["y_mm"] + 8.0),
        "D204": (bd["x_mm"] + 14.0, bd["y_mm"] + 8.0),
        "ZD301": (hs2["x_mm"] + 10.0, hs2["y_mm"] + 14.0),
        "R319":  (hs2["x_mm"] + 8.0, hs2["y_mm"] + 16.0),
        "R306A": (hs2["x_mm"] + 12.0, hs2["y_mm"] + 18.0),
        "R306B": (hs2["x_mm"] + 16.0, hs2["y_mm"] + 18.0),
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
        for g_r in (1.45, 1.30, 1.20)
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
        xmin, xmax = (bar_x + 4.5, BOARD_W - INSET_BOT) if is_sec else (INSET_BOT, bar_x - 4.5)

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
        rot_order = (0, 90, 270, 180) if des in ("R210", "R211", "R212") else ((90, 270, 0, 180) if des in ("R518", "R520") else (0, 90, 180, 270))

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
                order_idx = np.argsort(dsq_arr)[:40]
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
                # v2.2 P0-5 + P1-3: Enforce per-pad HV clearance on EVERY Bottom SMD (including mixed HV-GND bridges R201/R301/D601/D602/L601/D301/U301/C211!)
                hv_ok = True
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
        frozenset({"HS1A", "BD101"}),
        frozenset({"HS1B", "Q201"}),  frozenset({"HS1B", "D201"}),
        frozenset({"HS2A", "Q302"}),
        frozenset({"HS2B", "Q301"}),
        frozenset({"HS3A", "Q401"}),  frozenset({"HS3A", "Q402"}),
        frozenset({"HS3B", "Q403"}),  frozenset({"HS3B", "Q404"}),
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
        assert d_in >= 1.02, f"Board inset < 1.02mm on {inst['des']}: {d_in:.3f}mm"

    min_top_3d_gap = 999.0
    worst_top_pair = None
    for i in range(len(top_list)):
        for j in range(i + 1, len(top_list)):
            d1, d2 = top_list[i]["des"], top_list[j]["des"]
            if frozenset({d1, d2}) in allowed_hs_pairs:
                assert top_list[i]["env_3d"].intersection(top_list[j]["env_3d"]).area < 1e-4, f"Heatsink overlap {d1}<->{d2}!"
                continue
            gap = float(top_list[i]["env_3d"].distance(top_list[j]["env_3d"]))
            if gap < min_top_3d_gap:
                min_top_3d_gap = gap
                worst_top_pair = (d1, d2)
            assert gap >= 0.61, f"Top THT 3D gap < 0.61mm: {d1}<->{d2} = {gap:.3f}mm"

    # P0-6 HARD GATE: Wound L201 (21.0 x 37.5 mm) >= 1.50 mm clearance to C201, C202 AND T301!
    gap_l201_c201 = float(tht_placed["L201"]["env_3d"].distance(tht_placed["C201"]["env_3d"]))
    gap_l201_c202 = float(tht_placed["L201"]["env_3d"].distance(tht_placed["C202"]["env_3d"]))
    gap_l201_t301 = float(tht_placed["L201"]["env_3d"].distance(tht_placed["T301"]["env_3d"]))
    assert gap_l201_c201 >= 1.50, f"P0-6 FAIL: L201<->C201 gap {gap_l201_c201:.3f} mm < 1.50 mm!"
    assert gap_l201_c202 >= 1.50, f"P0-6 FAIL: L201<->C202 gap {gap_l201_c202:.3f} mm < 1.50 mm!"
    assert gap_l201_t301 >= 1.50, f"P0-6 FAIL: L201<->T301 gap {gap_l201_t301:.3f} mm < 1.50 mm!"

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
    assert min_gap >= 1.05, f"THT-SMD pad gap < 1.05mm: {min_gap:.3f}mm at {worst_pair}"
    assert lt_1mm_cnt == 0, f"Expected 0 THT-SMD pairs < 1.0mm, got {lt_1mm_cnt} (worst={worst_pair})"

    # v2.2 P1-2: Thermal NTCs MUST sit within <= 8.0 mm of their monitored heatsinks!
    d_rt201_hs1b = float(tht_placed["RT201"]["env_3d"].distance(tht_placed["HS1B"]["env_3d"]))
    d_rt301_hs2b = float(tht_placed["RT301"]["env_3d"].distance(tht_placed["HS2B"]["env_3d"]))
    assert d_rt201_hs1b <= 8.0, f"P1-2 FAIL: RT201<->HS1B = {d_rt201_hs1b:.2f} mm > 8.0 mm!"
    assert d_rt301_hs2b <= 8.0, f"P1-2 FAIL: RT301<->HS2B = {d_rt301_hs2b:.2f} mm > 8.0 mm!"

    slot_u = unary_union([box(s["x0"], s["y0"], s["x1"], s["y1"]) for s in milling_slots])
    all_pads_u = unary_union([p["geom"] for c in top_list + bot_list for p in c["pads"]])
    min_slot_pad = float(slot_u.distance(all_pads_u))
    assert min_slot_pad >= 0.45, f"Slot too close to pad: {min_slot_pad:.3f}mm"

    all_map = {**tht_placed, **smd_placed}
    for req in ["T301", "PS601", "U502", "U504", "CY301"]:
        assert all_map[req]["body"].buffer(0.90).intersects(slot_u), f"Barrier component {req} misses milling slot!"

    pri_u = unary_union([p["geom"] for c in all_map.values() for p in c["pads"] if p["dom"] in ("PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS", "PRI_GND") and p["net"]])
    sec_u = unary_union([p["geom"] for c in all_map.values() for p in c["pads"] if p["dom"] == "SEC" and p["net"]])
    pri_sec_mm = float(pri_u.distance(sec_u))
    assert pri_sec_mm >= 8.05, f"Pri-Sec pad clearance < 8.05mm: {pri_sec_mm:.3f}mm"

    d_rt_k = round(math.hypot(all_map["RT101"]["x_mm"] - all_map["K101"]["x_mm"], all_map["RT101"]["y_mm"] - all_map["K101"]["y_mm"]), 2)
    d_c1_bd = round(math.hypot(all_map["C101"]["x_mm"] - all_map["BD101"]["x_mm"], all_map["C101"]["y_mm"] - all_map["BD101"]["y_mm"]), 2)
    d_c201_202 = round(math.hypot(all_map["C201"]["x_mm"] - all_map["C202"]["x_mm"], all_map["C201"]["y_mm"] - all_map["C202"]["y_mm"]), 2)
    c3_span = round(max(
        math.hypot(all_map[a]["x_mm"] - all_map[b]["x_mm"], all_map[a]["y_mm"] - all_map[b]["y_mm"])
        for a, b in [("C301", "C302"), ("C302", "C303"), ("C301", "C303")]
    ), 2)
    assert d_rt_k <= 38.0 and d_c1_bd <= 60.0 and d_c201_202 <= 36.0 and c3_span <= 50.0, "Topology cluster span exceeded!"

    # Hard Gate 1-3 Post-Check across ALL placed Top THT components & Heatsinks
    tht_pad_pad_viols = []
    tht_pad_body_viols = []
    hs_metal_viols = []
    for i in range(len(top_list)):
        ci = top_list[i]
        for j in range(i + 1, len(top_list)):
            cj = top_list[j]
            di, dj = ci["des"], cj["des"]
            # Heatsink metal body to non-bound, non-same-net Top THT pads
            hs_c = tgt_c = None
            if di in HS_NET:
                hs_c, tgt_c = ci, cj
            elif dj in HS_NET:
                hs_c, tgt_c = cj, ci
            if hs_c is not None and tgt_c is not None:
                hdes, cdes = hs_c["des"], tgt_c["des"]
                if cdes not in HS_BOUND[hdes] and cdes not in HS_NET:
                    hnet = HS_NET[hdes]
                    hpoly = hs_c["env_3d"]
                    for tp in tgt_c["pads"]:
                        if not tp["is_tht"] or tp["net"] == hnet:
                            continue
                        dom = tp["dom"]
                        if cdes in NTC_DES:
                            req = 1.20
                        elif dom == "PE":
                            req = 2.80
                        elif dom in ("PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS"):
                            req = 2.50
                        else:
                            req = 1.50
                        dist = float(hpoly.distance(tp["geom"]))
                        if dist < req:
                            hs_metal_viols.append(f"{hdes}<->{cdes}.{tp['num']}({tp['net']}:{dist:.3f}<{req})")

            # THT pad to other body >= 0.60 mm (outside HS)
            if di not in HS_NET and dj not in HS_NET:
                for tp in ci["pads"]:
                    if tp["is_tht"]:
                        d_pb = float(tp["geom"].distance(cj["env_3d"]))
                        if d_pb < 0.60:
                            tht_pad_body_viols.append(f"{di}.{tp['num']}<->body({dj})={d_pb:.3f}")
                for tp in cj["pads"]:
                    if tp["is_tht"]:
                        d_pb = float(tp["geom"].distance(ci["env_3d"]))
                        if d_pb < 0.60:
                            tht_pad_body_viols.append(f"{dj}.{tp['num']}<->body({di})={d_pb:.3f}")

            # THT pad-to-pad clearance
            for p1 in ci["pads"]:
                if not p1["is_tht"]:
                    continue
                for p2 in cj["pads"]:
                    if not p2["is_tht"]:
                        continue
                    req_pp = 0.80
                    n1d, n2d = p1["dom"], p2["dom"]
                    if n1d not in ("UNCONNECTED", "") and n2d not in ("UNCONNECTED", "") and n1d != n2d:
                        if "PE" in (n1d, n2d):
                            other = n2d if n1d == "PE" else n1d
                            req_pp = max(req_pp, 1.85 if other == "SEC" else 2.75)
                        elif (n1d == "PRI_AC_L" and n2d == "PRI_AC_N") or (n1d == "PRI_AC_N" and n2d == "PRI_AC_L"):
                            req_pp = max(req_pp, 2.25)
                        elif (n1d == "PRI_HV_BUS" and n2d == "PRI_GND") or (n1d == "PRI_GND" and n2d == "PRI_HV_BUS"):
                            req_pp = max(req_pp, 2.25)
                        elif (n1d.startswith("PRI_") and n2d == "SEC") or (n2d.startswith("PRI_") and n1d == "SEC"):
                            req_pp = max(req_pp, 8.05)
                    d_pp = float(p1["geom"].distance(p2["geom"]))
                    if d_pp < req_pp:
                        tht_pad_pad_viols.append(f"{di}.{p1['num']}<->{dj}.{p2['num']}({d_pp:.3f}<{req_pp})")

    assert not hs_metal_viols, f"Live heatsink clearance violations: {hs_metal_viols}"
    assert not tht_pad_body_viols, f"THT pad-to-other-body violations: {tht_pad_body_viols}"
    assert not tht_pad_pad_viols, f"THT pad-to-pad violations: {tht_pad_pad_viols}"

    return {
        "total_placed": len(all_map),
        "top_tht": len(top_list),
        "bot_smd": len(bot_list),
        "min_board_inset_mm": round(min_inset, 3),
        "worst_inset_comp": worst_inset_des,
        "min_top_tht_3d_gap_mm": round(min_top_3d_gap, 3),
        "worst_top_tht_pair": worst_top_pair,
        "gap_L201_C201_mm": round(gap_l201_c201, 3),
        "gap_L201_C202_mm": round(gap_l201_c202, 3),
        "gap_L201_T301_mm": round(gap_l201_t301, 3),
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
    pcb_uuid = get_pcb_uuid()
    tmpls = load_canonical_templates(EPCB)
    print(f"Loaded {len(tmpls)} canonical v2 component templates from {EPCB.name} (pcbUuid={pcb_uuid})")
    macros = define_rigid_macros(tmpls)

    tht_placed, milling_slots, busbars, pri_allowed, sec_allowed, opto_smds = solve_top_tht_150x100(tmpls, macros)
    print(f"Solved all {len(tht_placed)} Top THT components & clean 27A busbars:", busbars)

    smd_placed = solve_bottom_smd_150x100(tmpls, tht_placed, milling_slots, busbars, pri_allowed, sec_allowed, opto_smds)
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
const pcbUuid = '{pcb_uuid}';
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

// P0-7: Remove any legacy board-level HOLEs and rebuild ONLY the 4 corner Ø3.20mm M3 NPTH pads
if (eda.pcb_PrimitiveHole && eda.pcb_PrimitiveHole.getAll) {{
  const oldHoles = await eda.pcb_PrimitiveHole.getAll();
  const delHoles = (oldHoles || []).map((h) => h.getState_PrimitiveId());
  if (delHoles.length) await eda.pcb_PrimitiveHole.delete(delHoles);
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
    print("Generated self-contained PSU v2 apply_psu_placement.js!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
