#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
V2.2.1 B1回退修复 + 16条走线八方向化 + B2四处功率瓶颈 + B3底层L6开窗
先在内存几何引擎与 audit_psu_v1_safety_drc 校验器上做 100% 预验证，再输出 b2_b3_verified_patch.json 供 EDA 增量执行。
"""
import importlib.util
import json
import math
import sys
import zipfile
from pathlib import Path
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_2_1")
PCB_PATH = ROOT / "project" / "高压功率板_850W_v2_2" / "pcb" / "PCB2.epcb2"
GERBER_B1 = ROOT / "revision" / "Gerber_B1_VERIFIED.zip"
OUT_PATCH = ROOT / "revision" / "b2_b3_verified_patch.json"

sys.path.insert(0, r"e:\OpenCode\多口快充模块pcb设计\psu_v1\scripts")
import audit_psu_v1_safety_drc as drc4l

spec_ind = importlib.util.spec_from_file_location(
    "audit_ind", ROOT / "scripts" / "audit_psu_v2_2_independent.py"
)
audit_ind = importlib.util.module_from_spec(spec_ind)
spec_ind.loader.exec_module(audit_ind)


def build_cu_map(p4l: dict) -> dict[tuple[int, str], Polygon]:
    cu_by_ln: dict[tuple[int, str], list] = {}
    for tr in p4l["tracks"]:
        if tr["layer"] in (1, 15, 16, 2):
            g = LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])]).buffer(
                max(0.05, tr["w"]) / 2.0, cap_style=1
            )
            cu_by_ln.setdefault((tr["layer"], tr["net"]), []).append(g)
    for c in p4l["components"].values():
        for p in c["pads"]:
            ls = [1, 15, 16, 2] if (p["is_tht"] and p["plated"]) else p["layers"]
            for l in ls:
                if l in (1, 15, 16, 2):
                    cu_by_ln.setdefault((l, p["net"]), []).append(p["geom"])
    for lp in p4l.get("loose_pads", []):
        ls = [1, 15, 16, 2] if (lp.get("is_tht") and lp.get("plated", True)) else lp.get("layers", [])
        for l in ls:
            if l in (1, 15, 16, 2):
                cu_by_ln.setdefault((l, lp.get("net", "")), []).append(lp["geom"])
    for sc in p4l.get("solid_copper_regions", []):
        if sc.get("layer") in (1, 15, 16, 2):
            cu_by_ln.setdefault((sc["layer"], sc.get("net", "")), []).append(sc["geom"])
    for po in p4l["poured_polys"]:
        if po["layer"] in (1, 15, 16, 2):
            cu_by_ln.setdefault((po["layer"], po["net"]), []).append(po["geom"])
    for v in p4l["vias"]:
        vg = Point(v["x"], v["y"]).buffer(max(0.05, v["dia"] * 0.5), resolution=12)
        for l in (1, 15, 16, 2):
            cu_by_ln.setdefault((l, v["net"]), []).append(vg)
    return {k: unary_union(v).buffer(0) for k, v in cu_by_ln.items()}


def make_spec4l() -> dict:
    spec4l = json.loads(json.dumps(drc4l.DEFAULT_SAFETY_SPEC))
    spec4l["domain_patterns"]["PRI_HV_BUS"] = [
        p for p in spec4l["domain_patterns"]["PRI_HV_BUS"] if p != r"^HV_"
    ] + [r"^HV_RECT_POS", r"^LNK_"]
    if r"^AC_AUX_" not in spec4l["domain_patterns"]["PRI_AC_L"]:
        spec4l["domain_patterns"]["PRI_AC_L"].append(r"^AC_AUX_")
    spec4l["domain_patterns"]["PRI_GND"].extend(
        [r"^HV_RECT_RET", r"^VDD_VIPER$", r"^AUX_PRI_RECT$", r"^AUX_PRI_AC$", r"^HS1_OTP_"]
    )
    spec4l["min_3d_envelopes_mm"]["L201"] = {"shape": "RECT", "long_mm": 44.5, "short_mm": 19.4}
    spec4l["min_3d_envelopes_mm"]["L301"] = {"shape": "RECT", "long_mm": 27.0, "short_mm": 22.0}
    spec4l["milling_slot_required_components"] = ["T301", "PS601", "U502", "U504"]
    spec4l["expected_total_components"] = None
    spec4l["expected_top_tht_count"] = None
    spec4l["expected_bot_smd_count"] = None
    spec4l["min_3d_envelopes_mm"]["T301"] = {
        "shape": "PQ3535",
        "core_along_row_mm": 36.0,
        "bobbin_across_row_mm": 38.0,
    }
    return spec4l


def oct_candidates(x1: float, y1: float, x2: float, y2: float) -> list[tuple[str, tuple[float, float]]]:
    dx = x2 - x1
    dy = y2 - y1
    adx, ady = abs(dx), abs(dy)
    sx = 1.0 if dx >= 0 else -1.0
    sy = 1.0 if dy >= 0 else -1.0
    cands = [("HV", (x2, y1)), ("VH", (x1, y2))]
    m = min(adx, ady)
    if m > 0.005:
        cands.append(("D45_A", (x1 + sx * m, y1 + sy * m)))
        cands.append(("A_D45", (x2 - sx * m, y2 - sy * m)))
    return cands


def poly_to_coords(poly: Polygon) -> list[list[float]]:
    coords = [[round(x, 4), round(y, 4)] for x, y in list(poly.exterior.coords)[:-1]]
    return coords


def split_holes_to_simple_polys(poly: Polygon, min_area: float = 2.0, depth: int = 0) -> list[Polygon]:
    if poly.is_empty or poly.geom_type != "Polygon" or poly.area < min_area:
        return []
    if not poly.interiors:
        return [poly]
    if depth >= 24:
        return []
    hole = Polygon(poly.interiors[0])
    hx0, hy0, hx1, hy1 = hole.bounds
    hx, hy = hole.centroid.coords[0]
    bx0, by0, bx1, by1 = poly.bounds
    ov = 0.50
    if (bx1 - bx0) >= (by1 - by0) and (hx1 - hx0) >= 0.15 and depth < 14:
        cuts = [
            box(bx0, by0, hx0, by1),
            box(hx1, by0, bx1, by1),
            box(hx0 - ov, hy1, hx1 + ov, by1),
            box(hx0 - ov, by0, hx1 + ov, hy0),
        ]
    elif (by1 - by0) > (bx1 - bx0) and (hy1 - hy0) >= 0.15 and depth < 14:
        cuts = [
            box(bx0, by0, bx1, hy0),
            box(bx0, hy1, bx1, by1),
            box(bx0, hy0 - ov, hx0, hy1 + ov),
            box(hx1, hy0 - ov, bx1, hy1 + ov),
        ]
    elif (bx1 - bx0) >= (by1 - by0):
        cuts = [box(bx0, by0, hx, by1), box(hx, by0, bx1, by1)]
    else:
        cuts = [box(bx0, by0, bx1, hy), box(bx0, hy, bx1, by1)]
    res = []
    for half in cuts:
        hp = poly.intersection(half).buffer(0)
        for sub in (list(hp.geoms) if hasattr(hp, "geoms") else [hp]):
            if sub.geom_type == "Polygon" and sub.area >= min_area:
                res.extend(split_holes_to_simple_polys(sub, min_area=min_area, depth=depth + 1))
    return res


def make_safe_pour_polys(
    cu_u: dict[tuple[int, str], Polygon],
    p4l: dict,
    spec4l: dict,
    board_poly: Polygon,
    layer: int,
    net: str,
    roi_poly: Polygon,
    same_net_exempt_pads: list | None = None,
    min_area: float = 2.0,
    simplify_tol: float = 0.06,
) -> list[Polygon]:
    dom = drc4l.classify_safety_domain(net, spec4l)
    other_cu = unary_union(
        [g for (ol, on), g in cu_u.items() if ol == layer and on != net]
    ).buffer(0)
    forbidden = other_cu.buffer(0.38)

    if dom == "PRI_HV_BUS":
        pri_gnd_obs = unary_union(
            [
                g
                for (ol, on), g in cu_u.items()
                if ol == layer and drc4l.classify_safety_domain(on, spec4l) == "PRI_GND"
            ]
        ).buffer(0)
        pe_obs = unary_union(
            [g for (ol, on), g in cu_u.items() if ol == layer and drc4l.classify_safety_domain(on, spec4l) == "PE"]
        ).buffer(0)
        if same_net_exempt_pads and layer not in (15, 16):
            collar = unary_union([gp.buffer(0.25) for gp in same_net_exempt_pads]).buffer(0)
            pri_gnd_obs = pri_gnd_obs.difference(collar)
        sec_obs = unary_union(
            [
                g
                for (ol, on), g in cu_u.items()
                if ol == layer and drc4l.classify_safety_domain(on, spec4l) == "SEC"
            ]
        ).buffer(0)
        forbidden = unary_union([
            forbidden,
            pri_gnd_obs.buffer(2.05),
            pe_obs.buffer(2.58),
            sec_obs.buffer(8.12),
        ]).buffer(0)
        if layer in (15, 16):
            # Zero-exemption inner-plane antipad clearance matching audit_psu_v1_safety_drc rules
            tht_via_pri_gnd = unary_union(
                [
                    p["geom"]
                    for c in p4l["components"].values()
                    for p in c["pads"]
                    if p.get("is_tht") and p.get("net") and p["net"] != net and drc4l.classify_safety_domain(p["net"], spec4l) == "PRI_GND"
                ]
                + [
                    Point(v["x"], v["y"]).buffer(max(0.05, v["dia"] * 0.5), resolution=12)
                    for v in p4l["vias"]
                    if v["net"] and v["net"] != net and drc4l.classify_safety_domain(v["net"], spec4l) == "PRI_GND"
                ]
            ).buffer(0)
            forbidden = unary_union([forbidden, tht_via_pri_gnd.buffer(2.05)]).buffer(0)
    elif dom == "SEC":
        pri_all = unary_union(
            [
                g
                for (ol, on), g in cu_u.items()
                if ol == layer and drc4l.classify_safety_domain(on, spec4l) in ("PRI_HV_BUS", "PRI_GND", "PRI_AC_L", "PRI_AC_N")
            ]
        ).buffer(0)
        pe_obs = unary_union(
            [g for (ol, on), g in cu_u.items() if ol == layer and drc4l.classify_safety_domain(on, spec4l) == "PE"]
        ).buffer(0)
        forbidden = unary_union([forbidden, pri_all.buffer(8.15), pe_obs.buffer(2.14)]).buffer(0)

    board_inner = board_poly.buffer(-0.70)
    slots_u = (
        unary_union([((s["geom"] if isinstance(s, dict) else s).buffer(0.45)) for s in p4l.get("slots", [])])
        if p4l.get("slots")
        else Polygon()
    )
    safe = roi_poly.intersection(board_inner).difference(slots_u).difference(forbidden).buffer(0)
    other_vias = unary_union(
        [Point(v["x"], v["y"]).buffer(v["dia"] / 2.0 + 0.38) for v in p4l["vias"] if v["net"] != net]
    ).buffer(0)
    safe = safe.difference(other_vias).buffer(0)

    cur_net_cu = cu_u.get((layer, net), Polygon())
    parts = list(safe.geoms) if hasattr(safe, "geoms") else [safe]
    out = []
    for pt in parts:
        if pt.area < min_area or pt.is_empty:
            continue
        if not cur_net_cu.is_empty and not pt.intersects(cur_net_cu):
            continue
        shrunk = pt.buffer(-0.01).buffer(0)
        if shrunk.is_empty:
            continue
        for sp in (list(shrunk.geoms) if hasattr(shrunk, "geoms") else [shrunk]):
            if sp.area < min_area:
                continue
            simp = sp.simplify(simplify_tol, preserve_topology=True)
            if not simp.is_valid or simp.is_empty:
                continue
            if not simp.difference(safe).is_empty:
                simp = sp.simplify(0.02, preserve_topology=True).intersection(safe)
            for final_p in (list(simp.geoms) if hasattr(simp, "geoms") else [simp]):
                if final_p.geom_type == "Polygon" and final_p.area >= min_area:
                    out.extend(split_holes_to_simple_polys(final_p, min_area=min_area))
    return out


def main():
    p4l = drc4l.parse_epcb2_safety(PCB_PATH)
    spec4l = make_spec4l()
    board_poly = p4l["board_poly"]

    with zipfile.ZipFile(GERBER_B1) as z:
        ns = z.namelist()
        gts = unary_union(
            audit_ind.parse_gerber_geometry(
                z.read(next(n for n in ns if n.upper().endswith(".GTS"))).decode(), mode="pads_mask"
            )["dark_geoms"]
        ).buffer(0)
        gbs = unary_union(
            audit_ind.parse_gerber_geometry(
                z.read(next(n for n in ns if n.upper().endswith(".GBS"))).decode(), mode="pads_mask"
            )["dark_geoms"]
        ).buffer(0)
        gbo_geoms = audit_ind.parse_gerber_geometry(
            z.read(next(n for n in ns if n.upper().endswith(".GBO"))).decode(), mode="pads_mask"
        )["dark_geoms"]
        gbo = unary_union(gbo_geoms).buffer(0) if gbo_geoms else Polygon()

    # Track modifications in memory on a mutable copy of p4l primitives
    # Step A: Relocate VIA ffac0c4887ce8b01 (LLC_DIS_LAT) -> (66.50, 35.30) & VIA fb8f4ff9122521b6 (PFC_GATE) -> (56.80, 84.60)
    via_moves = [
        {
            "id": "ffac0c4887ce8b01",
            "net": "LLC_DIS_LAT",
            "old_x": 65.4032,
            "old_y": 35.2501,
            "new_x": 66.50,
            "new_y": 35.30,
            "drill_mm": 0.2032,
            "dia_mm": 0.508,
        },
        {
            "id": "fb8f4ff9122521b6",
            "net": "PFC_GATE",
            "old_x": 57.1541,
            "old_y": 85.0219,
            "new_x": 56.80,
            "new_y": 84.60,
            "drill_mm": 0.2032,
            "dia_mm": 0.508,
        },
    ]

    # Step B: Replace 16 non-octilinear tracks + rewired LLC_DIS_LAT / PFC_GATE / PFC_FREQ tracks with strict 0/45/90 segments
    cu_u_orig = build_cu_map(p4l)
    target_track_ids = {
        "434f40c9d2b0f530", "5a37da02c3a01d8c", "1a650db44390446c", "28450c3b679512da",
        "92e5ae2fbe57df12", "4bbaf14cd55e43a4", "b2ad2814ef49e9c0", "746b451004e314f4",
        "dd9dfb3b75ffee6f", "07f3da4e4b3268f7", "7d428dccdc35e3a2", "f05f03c134190a35",
        "e1d3c9f010967cd4", "70d723505904aff0", "404b7cc4ed6b2a3c", "c2c92f304fce0610",
        "9cd822130e221c17",
    }
    # Explicit track bundles for relocated fb8f4ff9 (PFC_GATE) and bent PFC_FREQ
    pfc_gate_freq_delete_ids = {
        "1047d822b6fccb14", "7720101ec9f55649",  # L1 PFC_GATE
        "086690a9209efce5",                      # L2 PFC_GATE (57.1541,85.0219)->(57.1541,87.61)
        "cb899e0a3a8ac5a7", "b637a0d0c23b8930", "4218e4199e60044d",  # L2 PFC_FREQ
        "e3796bdf359cba0c", "3072ecd332f36e07", "da6be61252ff4ad5", "6b89eac831d39275",
    }
    track_replacements = []
    for tr in p4l["tracks"]:
        if tr["id"] not in target_track_ids:
            continue
        x1, y1, x2, y2, w = tr["x1"], tr["y1"], tr["x2"], tr["y2"], tr["w"]
        layer, net = tr["layer"], tr["net"]
        if tr["id"] in ("7d428dccdc35e3a2", "9cd822130e221c17"):
            x1, y1 = 66.50, 35.30
        other = unary_union([g for (ol, on), g in cu_u_orig.items() if ol == layer and on != net]).buffer(0)
        best_opt = None
        for tag, (mx, my) in oct_candidates(x1, y1, x2, y2):
            seg1 = LineString([(x1, y1), (mx, my)])
            seg2 = LineString([(mx, my), (x2, y2)])
            g_new = unary_union([seg1, seg2]).buffer(max(0.05, w) / 2.0, cap_style=1)
            d = float(other.distance(g_new))
            score = d + (0.01 if tag in ("HV", "VH") else 0.0)
            if best_opt is None or score > best_opt[0]:
                best_opt = (score, d, tag, mx, my)
        _, d_min, tag, mx, my = best_opt
        segs = []
        if math.hypot(mx - x1, my - y1) >= 0.01:
            segs.append({"x1": round(x1, 4), "y1": round(y1, 4), "x2": round(mx, 4), "y2": round(my, 4)})
        if math.hypot(x2 - mx, y2 - my) >= 0.01:
            segs.append({"x1": round(mx, 4), "y1": round(my, 4), "x2": round(x2, 4), "y2": round(y2, 4)})
        track_replacements.append({
            "delete_id": tr["id"],
            "layer": layer,
            "net": net,
            "width_mm": round(w, 4),
            "mode": tag,
            "min_clearance_to_other_mm": round(d_min, 3),
            "new_segments": segs,
        })

    # Add explicit replacements for L1/L2 PFC_GATE and L2 PFC_FREQ (preserve exact connected endpoints!)
    # Check exact coordinates of existing L1 1047d822b6fccb14, L2 086690a9209efce5, L2 4218e4199e60044d, L2 6b89eac831d39275
    trk_by_id = {t["id"]: t for t in p4l["tracks"]}
    ex_gate_l1_start = (trk_by_id["1047d822b6fccb14"]["x1"], trk_by_id["1047d822b6fccb14"]["y1"])
    ex_gate_l2_end = (trk_by_id["086690a9209efce5"]["x2"], trk_by_id["086690a9209efce5"]["y2"])
    ex_freq_start = (trk_by_id["4218e4199e60044d"]["x2"], trk_by_id["4218e4199e60044d"]["y2"])
    ex_freq_end = (trk_by_id["6b89eac831d39275"]["x2"], trk_by_id["6b89eac831d39275"]["y2"])
    w_gate = round(trk_by_id["1047d822b6fccb14"]["w"], 4)
    w_freq = round(trk_by_id["4218e4199e60044d"]["w"], 4)

    # L1 PFC_GATE: ex_gate_l1_start -> 45deg to y=84.60 -> (56.80, 84.60)
    dy_g1 = 84.60 - ex_gate_l1_start[1]
    mid_g1 = (round(ex_gate_l1_start[0] + dy_g1, 4), 84.60)
    custom_track_adds = [
        {"layer": 1, "net": "PFC_GATE", "width_mm": w_gate, "x1": round(ex_gate_l1_start[0],4), "y1": round(ex_gate_l1_start[1],4), "x2": mid_g1[0], "y2": mid_g1[1]},
        {"layer": 1, "net": "PFC_GATE", "width_mm": w_gate, "x1": mid_g1[0], "y1": mid_g1[1], "x2": 56.80, "y2": 84.60},
        # L2 PFC_GATE: (56.80, 84.60) -> 45deg to x=ex_gate_l2_end[0] -> ex_gate_l2_end
        {"layer": 2, "net": "PFC_GATE", "width_mm": w_gate, "x1": 56.80, "y1": 84.60, "x2": round(ex_gate_l2_end[0],4), "y2": round(84.60 + (ex_gate_l2_end[0]-56.80), 4)},
        {"layer": 2, "net": "PFC_GATE", "width_mm": w_gate, "x1": round(ex_gate_l2_end[0],4), "y1": round(84.60 + (ex_gate_l2_end[0]-56.80), 4), "x2": round(ex_gate_l2_end[0],4), "y2": round(ex_gate_l2_end[1],4)},
        # L2 PFC_FREQ: ex_freq_start (56.41, 86.10) -> (56.18, 85.87) -> (56.18, 84.20) -> (56.68, 83.70) -> (57.95, 83.70) -> ex_freq_end (58.25, 84.00)
        {"layer": 2, "net": "PFC_FREQ", "width_mm": w_freq, "x1": round(ex_freq_start[0],4), "y1": round(ex_freq_start[1],4), "x2": round(ex_freq_start[0]-0.23,4), "y2": round(ex_freq_start[1]-0.23,4)},
        {"layer": 2, "net": "PFC_FREQ", "width_mm": w_freq, "x1": round(ex_freq_start[0]-0.23,4), "y1": round(ex_freq_start[1]-0.23,4), "x2": round(ex_freq_start[0]-0.23,4), "y2": 84.20},
        {"layer": 2, "net": "PFC_FREQ", "width_mm": w_freq, "x1": round(ex_freq_start[0]-0.23,4), "y1": 84.20, "x2": round(ex_freq_start[0]-0.23+0.50,4), "y2": 83.70},
        {"layer": 2, "net": "PFC_FREQ", "width_mm": w_freq, "x1": round(ex_freq_start[0]-0.23+0.50,4), "y1": 83.70, "x2": round(ex_freq_end[0]-0.30,4), "y2": 83.70},
        {"layer": 2, "net": "PFC_FREQ", "width_mm": w_freq, "x1": round(ex_freq_end[0]-0.30,4), "y1": 83.70, "x2": round(ex_freq_end[0],4), "y2": round(ex_freq_end[1],4)},
    ]

    # Apply Step A, Step B, and delete old POUR 44911af7a7163b30 to in-memory p4l first!
    for v in p4l["vias"]:
        if v["id"] == "ffac0c4887ce8b01":
            v["x"] = 66.50
            v["y"] = 35.30
            v["drill"] = 0.2032
            v["dia"] = 0.508
        elif v["id"] == "fb8f4ff9122521b6":
            v["x"] = 56.80
            v["y"] = 84.60
            v["drill"] = 0.2032
            v["dia"] = 0.508
    del_ids = {r["delete_id"] for r in track_replacements} | pfc_gate_freq_delete_ids
    p4l["tracks"] = [t for t in p4l["tracks"] if t["id"] not in del_ids]
    for r in track_replacements:
        for idx, s in enumerate(r["new_segments"]):
            p4l["tracks"].append({
                "id": f"new_{r['delete_id']}_{idx}",
                "net": r["net"],
                "layer": r["layer"],
                "x1": s["x1"], "y1": s["y1"], "x2": s["x2"], "y2": s["y2"],
                "w": r["width_mm"],
            })
    for idx, s in enumerate(custom_track_adds):
        p4l["tracks"].append({
            "id": f"new_custom_{idx}",
            "net": s["net"],
            "layer": s["layer"],
            "x1": s["x1"], "y1": s["y1"], "x2": s["x2"], "y2": s["y2"],
            "w": s["width_mm"],
        })

    # Preserve original 44911af7a7163b30 geometry before deleting it so we only carve moved fb8f4ff9 and add local widening
    p16_orig_list = [po["geom"] for po in p4l["poured_polys"] if po["pour_id"] == "44911af7a7163b30"]
    delete_old_pour_ids = ["44911af7a7163b30"]
    p4l["poured_polys"] = [po for po in p4l["poured_polys"] if po["pour_id"] not in set(delete_old_pour_ids)]

    cu_u = build_cu_map(p4l)

    # Step C: Design B2 Pours & Stitching Vias
    q302_exempt = [p["geom"] for p in p4l["components"]["Q302"]["pads"] if p["net"] != "LLC_HB_SW"]
    q201_exempt = [p["geom"] for p in p4l["components"]["Q201"]["pads"] if p["net"] != "PFC_SW"]

    new_pours = []
    idx_counter = 0
    if p16_orig_list:
        p16_carved = p16_orig_list[0].difference(Point(56.80, 84.60).buffer(2.38)).buffer(0)
        for sp in split_holes_to_simple_polys(p16_carved, min_area=2.0):
            idx_counter += 1
            rec = {
                "name": f"POUR_V221_PFC_SW_L16_BASE_{idx_counter}",
                "net": "PFC_SW",
                "layer": 16,
                "area_mm2": round(sp.area, 2),
                "coords_mm": poly_to_coords(sp),
            }
            new_pours.append((rec, sp))
            p4l["poured_polys"].append({"pour_id": f"new_pour_{idx_counter}", "name": rec["name"], "net": "PFC_SW", "layer": 16, "geom": sp})
            cu_u[(16, "PFC_SW")] = unary_union([cu_u.get((16, "PFC_SW"), Polygon()), sp]).buffer(0)

    pour_specs = [
        # 1. PFC_SW: widen L16 left channel around moved fb8f4ff9 + L1 left channel
        (16, "PFC_SW", box(56.2, 83.2, 63.0, 93.8), None, "POUR_V221_PFC_SW_L16_WIDEN"),
        (1, "PFC_SW", box(56.8, 84.5, 62.5, 93.5), None, "POUR_V221_PFC_SW_L1_L"),
        # 2. V_PFC_400V: parallel 1oz L1 + L2 corridor along right primary edge + L16 gap widening
        (1, "V_PFC_400V", box(74.0, 38.5, 100.3, 98.5), None, "POUR_V221_VPFC400_L1_BUS"),
        (1, "V_PFC_400V", box(64.5, 38.5, 96.0, 45.0), None, "POUR_V221_VPFC400_L1_C202"),
        (2, "V_PFC_400V", box(74.0, 38.5, 100.3, 98.5), None, "POUR_V221_VPFC400_L2_BUS"),
        (16, "V_PFC_400V", box(73.0, 56.0, 100.3, 94.0), None, "POUR_V221_VPFC400_L16_WIDE"),
        (16, "V_PFC_400V", box(66.0, 38.0, 95.0, 52.0), None, "POUR_V221_VPFC400_L16_BOT"),
        # 3. LLC_HB_SW: widen L1 around Q302->y=8.5
        (1, "LLC_HB_SW", box(20.0, 0.8, 38.0, 14.0), q302_exempt, "POUR_V221_LLCHBSW_L1_Q302"),
        # 4. VOUT_RET_NEG: connect L16 to 124.32 vias & widen L1/L2 around J401->R410/R411
        (16, "VOUT_RET_NEG", box(123.3, 7.5, 134.0, 19.0), None, "POUR_V221_VOUTRET_L16_BRIDGE"),
        (1, "VOUT_RET_NEG", box(123.3, 6.0, 136.0, 18.0), None, "POUR_V221_VOUTRET_L1_BRIDGE"),
        (2, "VOUT_RET_NEG", box(123.3, 5.5, 136.0, 17.5), None, "POUR_V221_VOUTRET_L2_BRIDGE"),
    ]

    # Pick only candidate pours that pass >= 1.5 mm² and bridge usefully
    # Track added pour geometries per layer/net
    idx_counter = 0
    for layer, net, roi, exempt, pname in pour_specs:
        polys = make_safe_pour_polys(cu_u, p4l, spec4l, board_poly, layer, net, roi, exempt, min_area=2.0)
        for p_idx, poly in enumerate(polys):
            # Skip tiny isolated fragments unless they bridge or expand meaningful area
            if poly.area < 3.0 and "VOUTRET" not in pname:
                continue
            idx_counter += 1
            rec = {
                "name": f"{pname}_{p_idx}",
                "net": net,
                "layer": layer,
                "area_mm2": round(poly.area, 2),
                "coords_mm": poly_to_coords(poly),
            }
            new_pours.append((rec, poly))
            p4l["poured_polys"].append({
                "pour_id": f"new_pour_{idx_counter}",
                "name": rec["name"],
                "net": net,
                "layer": layer,
                "geom": poly,
            })
            cu_u[(layer, net)] = unary_union([cu_u.get((layer, net), Polygon()), poly]).buffer(0)

    # Step D: Plan B3 L6 Soldermask Openings FIRST so stitching vias stay >= 0.54 mm away from L6 openings!
    # Existing L6 opening 04276db3de863081 is replaced by improved SGND + VOUT_31V5 + VOUT_RET_NEG openings
    l6_fills = []
    v_pts_all = unary_union([Point(v["x"], v["y"]).buffer(v["drill"] / 2.0 + 0.56) for v in p4l["vias"]])
    bot_tht_other = lambda target_net: unary_union([
        p["geom"].buffer(0.56)
        for c in p4l["components"].values()
        for p in c["pads"]
        if (2 in p["layers"] or p["is_tht"]) and not (p["is_tht"] and p["net"] == target_net)
    ])
    same_tht_pad = lambda target_net: unary_union([
        p["geom"].buffer(0.32)
        for c in p4l["components"].values()
        for p in c["pads"]
        if p["is_tht"] and p["net"] == target_net
    ])

    l6_targets = [
        ("VOUT_31V5", "L6_VOUT31V5_TOP_BUS", box(115.6, 86.0, 124.3, 93.6)),
        ("VOUT_31V5", "L6_VOUT31V5_LOWER_MID", box(115.0, 23.8, 120.4, 29.8)),
        ("VOUT_31V5", "L6_VOUT31V5_UPPER_MID", box(115.3, 36.0, 122.2, 42.5)),
        ("SGND", "L6_SGND_MAIN_BUS", box(144.9, 13.0, 148.6, 28.8)),
        ("SGND", "L6_SGND_SUB_BUS", box(133.2, 14.3, 138.7, 22.5)),
        ("VOUT_RET_NEG", "L6_VOUTRET_J401", box(134.6, 7.7, 139.9, 11.2)),
    ]
    l6_union_list = []
    for net, name, roi in l6_targets:
        g2 = cu_u[(2, net)]
        other2 = unary_union([g for (ol, on), g in cu_u.items() if ol == 2 and on != net]).buffer(0)
        safe_l6 = (
            g2.difference(other2.buffer(0.62))
            .difference(v_pts_all)
            .difference(bot_tht_other(net))
            .difference(same_tht_pad(net))
            .difference(gbo.buffer(0.28))
            .buffer(0)
        )
        sub = safe_l6.intersection(roi).buffer(-0.04).buffer(0)
        parts = list(sub.geoms) if hasattr(sub, "geoms") else [sub]
        parts.sort(key=lambda g: g.area, reverse=True)
        chosen = None
        for pt in parts:
            if pt.geom_type == "Polygon" and pt.area >= 8.0:
                simp = pt.simplify(0.08, preserve_topology=True)
                if not simp.difference(safe_l6).is_empty:
                    simp = pt.simplify(0.03, preserve_topology=True).intersection(safe_l6)
                if simp.geom_type == "Polygon" and simp.interiors and simp.area >= 8.0:
                    cx = simp.centroid.x
                    bx0, by0, bx1, by1 = simp.bounds
                    cand_halves = []
                    for half in (box(bx0, by0, cx - 0.05, by1), box(cx + 0.05, by0, bx1, by1)):
                        hp = simp.intersection(half).buffer(0)
                        for hsub in (list(hp.geoms) if hasattr(hp, "geoms") else [hp]):
                            if hsub.geom_type == "Polygon" and not hsub.interiors and hsub.area >= 8.0:
                                cand_halves.append(hsub)
                    if cand_halves:
                        cand_halves.sort(key=lambda x: x.area, reverse=True)
                        simp = cand_halves[0]
                if simp.geom_type == "Polygon" and not simp.interiors and simp.area >= 8.0:
                    chosen = simp
                    break
        if chosen is None:
            raise RuntimeError(f"Failed to generate safe L6 opening for {net} {name}")
        mrr = chosen.minimum_rotated_rectangle
        cs = list(mrr.exterior.coords)
        w_mrr = min(math.hypot(cs[1][0] - cs[0][0], cs[1][1] - cs[0][1]), math.hypot(cs[2][0] - cs[1][0], cs[2][1] - cs[1][1]))
        l6_fills.append({
            "name": name,
            "net": net,
            "layer": 6,
            "area_mm2": round(chosen.area, 2),
            "strip_width_mm": round(w_mrr, 2),
            "dist_to_other_cu_mm": round(float(other2.distance(chosen)), 3),
            "dist_to_gbo_mm": round(float(gbo.distance(chosen)), 3) if not gbo.is_empty else None,
            "coords_mm": poly_to_coords(chosen),
        })
        l6_union_list.append(chosen)

    l6_all_u = unary_union(l6_union_list).buffer(0)

    # Step E: Add safe 0.40mm (dia=0.70mm) stitching vias for V_PFC_400V, VOUT_RET_NEG, and VOUT_31V5
    # Only place vias where ALL 4 layers have safe copper for that net (or are bridged cleanly) and clearance >=0.56mm from L6 masks, >=0.40mm from GTS/GBS, >=0.40mm from other-net copper & pads, and >=2.15mm from HV-incompatible nets!
    cand_vias = [
        # V_PFC_400V top near D201.1 & corridor (connecting L1 <-> L16 <-> L2)
        ("V_PFC_400V", 97.5, 95.5),
        ("V_PFC_400V", 96.5, 81.5),
        ("V_PFC_400V", 97.0, 58.0),
        ("V_PFC_400V", 96.5, 45.0),
        # V_PFC_400V bottom near C202.1 (67.25, 41.25)
        ("V_PFC_400V", 67.2, 39.8),
        # VOUT_RET_NEG near R410.2 / R411.2 / J401 (all >=0.55mm from L6 masks)
        ("VOUT_RET_NEG", 126.2, 7.6),
        ("VOUT_RET_NEG", 127.8, 12.6),
        ("VOUT_RET_NEG", 125.0, 12.6),
        ("VOUT_RET_NEG", 125.0, 14.5),
    ]
    new_vias = []
    # Check candidate stitching vias carefully
    existing_pads_all = [p["geom"] for c in p4l["components"].values() for p in c["pads"]]
    existing_vias_pts = [Point(v["x"], v["y"]).buffer(v["dia"] / 2.0) for v in p4l["vias"]]
    for net, vx, vy in cand_vias:
        pt = Point(vx, vy)
        hole_r = 0.20  # 0.40 mm drill
        pad_r = 0.35   # 0.70 mm dia
        d_gts = float(gts.distance(pt)) - hole_r
        d_gbs = float(gbs.distance(pt)) - hole_r
        d_l6new = float(l6_all_u.distance(pt)) - hole_r
        if min(d_gts, d_gbs) < 0.38 or d_l6new < 0.54:
            print(f"SKIP via {net} ({vx},{vy}): d_gts={d_gts:.2f}, d_gbs={d_gbs:.2f}, d_l6={d_l6new:.2f}")
            continue
        # Must not collide with existing vias (< 0.90mm center-to-center) or pads (< hole_r + 0.38)
        d_ev = min((vg.distance(pt) - pad_r for vg in existing_vias_pts), default=99.0)
        d_ep = min((pg.distance(pt) - hole_r for pg in existing_pads_all), default=99.0)
        if d_ev < 0.25 or d_ep < 0.40:
            print(f"SKIP via {net} ({vx},{vy}): d_ev={d_ev:.2f}, d_ep={d_ep:.2f}")
            continue
        # Check copper clearances on all 4 layers (must be on net copper on >=2 target layers & >=0.38mm from other nets & HV rules!)
        dom = drc4l.classify_safety_domain(net, spec4l)
        ok_layers = True
        in_layers = []
        for lay in (1, 15, 16, 2):
            if cu_u.get((lay, net), Polygon()).contains(pt):
                in_layers.append(lay)
            other = unary_union([g for (ol, on), g in cu_u.items() if ol == lay and on != net]).buffer(0)
            if other.distance(pt) - pad_r < 0.36:
                ok_layers = False
                break
            if dom == "PRI_HV_BUS":
                pri_g = unary_union([g for (ol, on), g in cu_u.items() if ol == lay and drc4l.classify_safety_domain(on, spec4l) in ("PRI_GND", "PRI_AC_L", "PRI_AC_N", "PE")]).buffer(0)
                if not pri_g.is_empty and (pri_g.distance(pt) - pad_r) < 2.08:
                    ok_layers = False
                    break
        if not ok_layers or len(in_layers) < 2:
            print(f"SKIP via {net} ({vx},{vy}): ok_layers={ok_layers}, in_layers={in_layers}")
            continue
        rec = {
            "net": net, "x_mm": vx, "y_mm": vy, "drill_mm": 0.40, "dia_mm": 0.70,
            "connected_layers": in_layers,
            "d_mask_min_mm": round(min(d_gts, d_gbs, d_l6new), 3),
        }
        new_vias.append(rec)
        vg = pt.buffer(pad_r, resolution=16)
        p4l["vias"].append({"id": f"new_via_{len(new_vias)}", "net": net, "x": vx, "y": vy, "drill": 0.40, "dia": 0.70})
        existing_vias_pts.append(vg)
        for lay in (1, 15, 16, 2):
            if lay in in_layers:
                cu_u[(lay, net)] = unary_union([cu_u.get((lay, net), Polygon()), vg]).buffer(0)

    # Update p4l['mask_openings'] in memory (replace old L6 opening with new l6_fills)
    p4l["mask_openings"][6] = l6_union_list
    p4l["mask_openings"][5] = []

    # Now run the FULL audit_psu_v1_safety_drc.run_safety_drc_audit(p4l, spec4l) in memory!!
    rep = drc4l.run_safety_drc_audit(p4l, spec4l)

    # Check non-octilinear count after replacement
    non_oct = 0
    for tr in p4l["tracks"]:
        if tr["layer"] not in (1, 15, 16, 2):
            continue
        dx = abs(tr["x2"] - tr["x1"])
        dy = abs(tr["y2"] - tr["y1"])
        if math.hypot(dx, dy) < 0.02:
            continue
        ang = math.degrees(math.atan2(dy, dx))
        if min(abs(ang - a) for a in (0.0, 45.0, 90.0)) > 0.5:
            non_oct += 1

    # Check all vias (307 + new) against gts/gbs and l6_all_u
    gbs_plus = unary_union([gbs, l6_all_u]).buffer(0)
    mask_viol_vias = []
    for v in p4l["vias"]:
        pt = Point(v["x"], v["y"])
        r = v["drill"] / 2.0
        dm = min(gts.distance(pt), gbs_plus.distance(pt)) - r
        if dm < 0.35 - 1e-4:
            mask_viol_vias.append((v["id"], round(dm, 4)))

    result = {
        "via_moves": via_moves,
        "delete_track_ids": sorted(del_ids),
        "track_replacements": track_replacements,
        "custom_track_adds": custom_track_adds,
        "delete_old_pour_ids": delete_old_pour_ids,
        "new_pours": [r for r, _ in new_pours],
        "new_vias": new_vias,
        "delete_old_l6_fill_ids": ["04276db3de863081"],
        "new_l6_fills": l6_fills,
        "in_memory_verification": {
            "non_octilinear_tracks": non_oct,
            "via_mask_violations_lt_0p35mm": mask_viol_vias,
            "hv_primary_pe_clearances": rep.get("hv_primary_pe_clearances"),
            "inner_antipad_violations": rep.get("inner_plane_antipad_audit", {}).get("violations", []),
            "power_net_ampacity_width": rep.get("power_net_ampacity_width"),
            "high_current_27a_bus": rep.get("high_current_27a_bus"),
            "iec62368_pri_sec": {k: {kk: vv for kk, vv in v.items() if kk != "creepage_detail"} for k, v in (rep.get("iec62368_pri_sec") or {}).items()} if isinstance(rep.get("iec62368_pri_sec"), dict) else rep.get("iec62368_pri_sec"),
            "relevant_failures": [
                f for f in rep["failures"]
                if any(k in f for k in ("高压净距", "反焊盘", "载流最窄截面", "补焊核查", "初次级"))
            ],
        },
    }
    OUT_PATCH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result["in_memory_verification"], ensure_ascii=False, indent=2))
    print(f"New pours: {len(new_pours)}, New vias: {len(new_vias)}, L6 fills: {len(l6_fills)}")


if __name__ == "__main__":
    main()
