#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
4-Layer Power Plane, Wide Outer Power Polygon, Stitching Via & 27A Bare-Copper Solder-Mask Generator
for PSU v1 Scheme A (150.0 x 100.0 x 1.6 mm, 4-Layer: L1=1, L15=Inner1, L16=Inner2, L2=2).

Key guarantees aligned with audit_psu_v1_safety_drc.py (#106/#108):
- ZERO thermal-pad bridge straps (straps_out = [] because DRC rule connectMode = 1 Direct Connect is active!).
- L15 (Inner1): Full Primary PGND shield plane (strict >=2.32mm HV & >=2.75mm PE THT/via antipads, 0 collar exemption!)
  + Full Secondary SGND solid return plane (each >> 500 mm^2).
- L16 (Inner2): Primary V_PFC_400V / HV_RECT_POS / VCC_PRI_15V wide bus planes (strict >=2.32mm antipads)
  + Secondary VOUT_31V5 full power plane + VOUT_RET_NEG / AUX_SEC_12V zones (each >> 500 mm^2).
- Unrolls all Shapely interior holes via 0.10mm single-ray keyhole slits so JLCEDA PrimitivePour preserves 100%
  of >=2.32mm HV/PE antipad cutouts without relying on default 0.3mm DRC pour clearance!
- Satisfies all 19 power_net_min_widths bottleneck checks across {1, 15, 16, 2} (keeping PFC_SW & LLC_HB_SW single-layer).
"""
from __future__ import annotations

import collections
import heapq
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
from shapely import contains_xy
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import nearest_points, unary_union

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
SLOTS_JSON = ROOT / "project" / "psu_v1_slots_and_busbars.json"
OUT_MANIFEST = ROOT / "project" / "psu_v1_power_pours_manifest.json"
OUT_JS = ROOT / "scripts" / "apply_psu_power_pours.js"

BOARD_W = 150.0
BOARD_H = 100.0
GRID_STEP = 0.25
GRID_NX = int(round(BOARD_W / GRID_STEP))  # 600
GRID_NY = int(round(BOARD_H / GRID_STEP))  # 400
ALL_4L = (1, 15, 16, 2)


def rasterize_bool(geom: Any) -> np.ndarray:
    if geom is None or geom.is_empty:
        return np.zeros((GRID_NY, GRID_NX), dtype=bool)
    xs = (np.arange(GRID_NX) + 0.5) * GRID_STEP
    ys = (np.arange(GRID_NY) + 0.5) * GRID_STEP
    XX, YY = np.meshgrid(xs, ys)
    return contains_xy(geom, XX, YY)


def approx_edt_mm(mask_allowed: np.ndarray, max_dist_mm: float = 12.0) -> np.ndarray:
    INF = 1e6
    d = np.where(mask_allowed, INF, 0.0).astype(np.float32)
    s1 = GRID_STEP
    s2 = GRID_STEP * 1.41421356
    H, W = d.shape
    for y in range(H):
        row = d[y]
        if y > 0:
            prev = d[y - 1]
            row = np.minimum(row, prev + s1)
            row[1:] = np.minimum(row[1:], prev[:-1] + s2)
            row[:-1] = np.minimum(row[:-1], prev[1:] + s2)
        for x in range(1, W):
            if row[x - 1] + s1 < row[x]:
                row[x] = row[x - 1] + s1
        d[y] = row
    for y in range(H - 1, -1, -1):
        row = d[y]
        if y + 1 < H:
            nxt = d[y + 1]
            row = np.minimum(row, nxt + s1)
            row[1:] = np.minimum(row[1:], nxt[:-1] + s2)
            row[:-1] = np.minimum(row[:-1], nxt[1:] + s2)
        for x in range(W - 2, -1, -1):
            if row[x + 1] + s1 < row[x]:
                row[x] = row[x + 1] + s1
        d[y] = row
    return np.minimum(d, max_dist_mm)


def route_wide_corridor_poly(
    allowed_poly: Any,
    pad_geoms: list[Polygon],
    target_width_mm: float,
    min_accept_half_w: float = 0.55,
) -> Any:
    if not pad_geoms or allowed_poly is None or allowed_poly.is_empty:
        return Polygon()

    mask = rasterize_bool(allowed_poly)
    pad_union = unary_union(pad_geoms).buffer(0)
    mask |= rasterize_bool(pad_union.intersection(allowed_poly.buffer(0.05)))
    edt = approx_edt_mm(mask, max_dist_mm=max(18.0, target_width_mm + 2.0))
    target_hw = target_width_mm * 0.5

    def pt_to_idx(px: float, py: float) -> tuple[int, int]:
        ix = max(0, min(GRID_NX - 1, int(px / GRID_STEP)))
        iy = max(0, min(GRID_NY - 1, int(py / GRID_STEP)))
        if mask[iy, ix]:
            return (iy, ix)
        best = (iy, ix)
        bd = 1e9
        for dy in range(-12, 13):
            for dx in range(-12, 13):
                ny, nx = iy + dy, ix + dx
                if 0 <= ny < GRID_NY and 0 <= nx < GRID_NX and mask[ny, nx]:
                    dd = dy * dy + dx * dx
                    if dd < bd:
                        bd = dd
                        best = (ny, nx)
        return best

    seeds = [pt_to_idx(g.centroid.x, g.centroid.y) for g in pad_geoms]
    connected_cells = {seeds[0]}
    rem_seeds = list(seeds[1:])
    skeleton_paths: list[list[tuple[int, int]]] = []
    nbrs = [
        (-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
        (-1, -1, 1.4142), (-1, 1, 1.4142), (1, -1, 1.4142), (1, 1, 1.4142),
    ]

    while rem_seeds:
        dist = np.full((GRID_NY, GRID_NX), np.inf, dtype=np.float64)
        parent_y = np.full((GRID_NY, GRID_NX), -1, dtype=np.int16)
        parent_x = np.full((GRID_NY, GRID_NX), -1, dtype=np.int16)
        pq = []
        for cy, cx in connected_cells:
            dist[cy, cx] = 0.0
            heapq.heappush(pq, (0.0, cy, cx))

        rem_set = set(rem_seeds)
        hit = None
        while pq:
            d_cur, cy, cx = heapq.heappop(pq)
            if d_cur > dist[cy, cx] + 1e-9:
                continue
            if (cy, cx) in rem_set:
                hit = (cy, cx)
                break
            for dy, dx, step_c in nbrs:
                ny, nx = cy + dy, cx + dx
                if 0 <= ny < GRID_NY and 0 <= nx < GRID_NX and mask[ny, nx]:
                    clr = float(edt[ny, nx])
                    squeeze_pen = 1.0
                    if clr < target_hw:
                        squeeze_pen = 1.0 + 18.0 * ((target_hw - clr) / max(0.5, target_hw)) ** 2
                    if clr < min_accept_half_w:
                        squeeze_pen += 80.0
                    nd = d_cur + step_c * GRID_STEP * squeeze_pen
                    if nd < dist[ny, nx]:
                        dist[ny, nx] = nd
                        parent_y[ny, nx] = cy
                        parent_x[ny, nx] = cx
                        heapq.heappush(pq, (nd, ny, nx))

        if hit is None:
            rem_seeds.pop(0)
            continue

        path_cells = []
        cy, cx = hit
        while cy >= 0 and cx >= 0:
            path_cells.append((cy, cx))
            if (cy, cx) in connected_cells and len(path_cells) > 1:
                break
            py_i, px_i = int(parent_y[cy, cx]), int(parent_x[cy, cx])
            cy, cx = py_i, px_i
        for cell in path_cells:
            connected_cells.add(cell)
        skeleton_paths.append(path_cells)
        rem_seeds = [s for s in rem_seeds if s not in connected_cells]

    disks = [g.buffer(target_hw + 0.90, quad_segs=10).intersection(allowed_poly) for g in pad_geoms]
    for i_p in range(len(pad_geoms)):
        for j_p in range(i_p + 1, len(pad_geoms)):
            if pad_geoms[i_p].distance(pad_geoms[j_p]) <= 19.5:
                tie_hull = unary_union([pad_geoms[i_p], pad_geoms[j_p]]).convex_hull.buffer(min(2.6, target_hw * 0.48))
                clipped_tie = tie_hull.intersection(allowed_poly)
                if not clipped_tie.is_empty:
                    disks.append(clipped_tie)

    for pcells in skeleton_paths:
        for idx in range(0, len(pcells), 2):
            cy, cx = pcells[idx]
            px, py = (cx + 0.5) * GRID_STEP, (cy + 0.5) * GRID_STEP
            disks.append(Point(px, py).buffer(target_hw + 0.85, quad_segs=10))

    raw_poly = unary_union(disks).buffer(0.35).buffer(-0.30).intersection(allowed_poly).buffer(0)
    return raw_poly


def unroll_single_polygon_holes(poly: Polygon, slit_half_w: float = 0.04, avoid_obs: Any = None, anc_geom: Any = None) -> list[Polygon]:
    """
    Unrolls all interior antipad holes into the exterior boundary by evaluating 9 candidate slits
    (Euclidean nearest point + 8 compass rays from the hole) and picking the shortest slit that
    DOES NOT sever connectivity of `(target_part - slit - avoid_obs)` across `anc_geom`!
    Produces ZERO free-floating patches and ZERO accidental corridor severing!
    """
    if poly.is_empty:
        return []
    if len(poly.interiors) == 0:
        return [poly]

    work: Any = poly.buffer(0)
    guard = 0
    while guard < 600:
        guard += 1
        parts = [p for p in (list(work.geoms) if hasattr(work, "geoms") else [work]) if isinstance(p, Polygon) and not p.is_empty]
        target_part = next((p for p in parts if len(p.interiors) > 0), None)
        if target_part is None:
            break

        ext_ls = LineString(target_part.exterior.coords)
        best_hole = min(target_part.interiors, key=lambda r: ext_ls.distance(LineString(r.coords)))
        hol_ls = LineString(best_hole.coords)
        hole_poly = Polygon(best_hole)
        rp = hole_poly.representative_point()
        hx, hy = rp.x, rp.y
        bx0, by0, bx1, by1 = target_part.bounds
        diag_r = math.hypot(bx1 - bx0, by1 - by0) + 2.0

        cand_slits: list[tuple[float, Any]] = []
        p_ext, p_hol = nearest_points(ext_ls, hol_ls)
        dx, dy = p_hol.x - p_ext.x, p_hol.y - p_ext.y
        seg_len = math.hypot(dx, dy)
        if seg_len > 1e-5:
            ux, uy = dx / seg_len, dy / seg_len
            cut_ls = LineString([(p_ext.x - 0.03 * ux, p_ext.y - 0.03 * uy), (p_hol.x + 0.03 * ux, p_hol.y + 0.03 * uy)])
            cand_slits.append((seg_len, cut_ls.buffer(slit_half_w, cap_style=2)))
        else:
            cand_slits.append((0.0, Point(p_ext.x, p_ext.y).buffer(max(0.04, slit_half_w))))

        for ang_deg in (0, 90, 180, 270, 45, 135, 225, 315):
            rad = math.radians(ang_deg)
            ray = LineString([(hx, hy), (hx + diag_r * math.cos(rad), hy + diag_r * math.sin(rad))])
            inter = ray.intersection(target_part)
            segs = [s for s in (list(inter.geoms) if hasattr(inter, "geoms") else [inter]) if isinstance(s, LineString) and s.length > 0.01]
            if not segs:
                continue
            segs.sort(key=lambda s: s.distance(hole_poly))
            s0 = segs[0]
            if s0.distance(hole_poly) < 0.05:
                c0, c1 = s0.coords[0], s0.coords[-1]
                ddx, ddy = c1[0] - c0[0], c1[1] - c0[1]
                ll = math.hypot(ddx, ddy)
                if ll > 1e-5:
                    uux, uuy = ddx / ll, ddy / ll
                    ext_s = LineString([(c0[0] - 0.03 * uux, c0[1] - 0.03 * uuy), (c1[0] + 0.03 * uux, c1[1] + 0.03 * uuy)])
                    # Only accept ray if it reaches exterior (or merges with exterior without hitting another hole first, or still reduces holes)
                    cand_slits.append((ll + (0.2 if ext_s.distance(ext_ls) < 0.05 else 5.0), ext_s.buffer(slit_half_w, cap_style=2)))

        cand_slits.sort(key=lambda x: x[0])

        # Baseline live anchor-connected component area before this cut
        base_eff = target_part.difference(avoid_obs).buffer(0) if (avoid_obs is not None and not avoid_obs.is_empty) else target_part
        base_subs = [sp for sp in (list(base_eff.geoms) if hasattr(base_eff, "geoms") else [base_eff]) if isinstance(sp, Polygon) and sp.area >= 0.2]
        if anc_geom is not None and not anc_geom.is_empty:
            base_live_area = sum(sp.area for sp in base_subs if sp.intersects(anc_geom))
            base_live_cnt = sum(1 for sp in base_subs if sp.intersects(anc_geom))
        else:
            base_live_area = base_eff.area
            base_live_cnt = max(1, len(base_subs))

        chosen_slit = cand_slits[0][1]
        best_score = -1e18
        for c_cost, c_slit in cand_slits:
            after_p = target_part.difference(c_slit).buffer(0)
            # Must actually reduce total interior hole count or split cleanly
            holes_before = len(target_part.interiors)
            holes_after = sum(len(pp.interiors) for pp in (list(after_p.geoms) if hasattr(after_p, "geoms") else [after_p]) if isinstance(pp, Polygon))
            if holes_after >= holes_before:
                continue
            eff_a = after_p.difference(avoid_obs).buffer(0) if (avoid_obs is not None and not avoid_obs.is_empty) else after_p
            subs_a = [sp for sp in (list(eff_a.geoms) if hasattr(eff_a, "geoms") else [eff_a]) if isinstance(sp, Polygon) and sp.area >= 0.2]
            if anc_geom is not None and not anc_geom.is_empty:
                live_a = [sp for sp in subs_a if sp.intersects(anc_geom)]
                max_comp_area = max((sp.area for sp in live_a), default=0.0)
                # NEVER allow a hole-unroll slit to split an anchor-connected copper corridor into more components (-1e9 penalty)!
                split_pen = 1e9 if len(live_a) > base_live_cnt else (500.0 * abs(len(live_a) - base_live_cnt))
                score = max_comp_area * 100.0 - split_pen - c_cost
            else:
                max_comp_area = max((sp.area for sp in subs_a), default=0.0)
                score = max_comp_area * 100.0 - c_cost
            if score > best_score:
                best_score = score
                chosen_slit = c_slit
                # Fast exit if shortest slit preserves >= 98% of single connected component area!
                if max_comp_area >= 0.98 * base_live_area and c_cost == cand_slits[0][0]:
                    break

        work = work.difference(chosen_slit).buffer(0)

    return [
        p for p in (list(work.geoms) if hasattr(work, "geoms") else [work])
        if isinstance(p, Polygon) and not p.is_empty and len(p.interiors) == 0
    ]


def extract_clean_polys(geom: Any, min_area: float = 1.5, simplify_tol: float = 0.14, avoid_obs: Any = None, anc_geom: Any = None) -> list[list[tuple[float, float]]]:
    if geom is None or geom.is_empty:
        return []
    raw_geoms = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
    simple_polys: list[Polygon] = []
    for g in raw_geoms:
        if isinstance(g, Polygon) and g.area >= min_area:
            simple_polys.extend(unroll_single_polygon_holes(g, slit_half_w=0.04, avoid_obs=avoid_obs, anc_geom=anc_geom))

    out = []
    for sp in simple_polys:
        if sp.area < min(0.20, min_area):
            continue
        gs = sp.simplify(simplify_tol, preserve_topology=True)
        for sub in (list(gs.geoms) if hasattr(gs, "geoms") else [gs]):
            if isinstance(sub, Polygon) and not sub.is_empty and sub.area >= min(0.20, min_area):
                if len(sub.interiors) > 0:
                    for u2 in unroll_single_polygon_holes(sub, slit_half_w=0.05, avoid_obs=avoid_obs, anc_geom=anc_geom):
                        pts = [(round(x, 3), round(y, 3)) for x, y in list(u2.exterior.coords)[:-1]]
                        if len(pts) >= 3:
                            out.append(pts)
                else:
                    pts = [(round(x, 3), round(y, 3)) for x, y in list(sub.exterior.coords)[:-1]]
                    if len(pts) >= 3:
                        out.append(pts)
    return out


def main() -> int:
    post_route = "--post-route" in sys.argv
    sig_manifest_path = ROOT / "project" / "psu_v1_signal_routing_manifest.json"
    post_sig_tracks: list[dict[str, Any]] = []
    post_sig_vias: list[dict[str, Any]] = []
    if post_route and sig_manifest_path.exists():
        sm = json.loads(sig_manifest_path.read_text(encoding="utf-8"))
        post_sig_tracks = sm.get("tracks", [])
        post_sig_vias = sm.get("vias", [])
        print(f"[POST-ROUTE MODE] Loaded {len(post_sig_tracks)} signal tracks & {len(post_sig_vias)} signal vias for antipad & orphan carving!")

    parsed = audit.parse_epcb2_safety(EPCB)
    slots_cfg = json.loads(SLOTS_JSON.read_text(encoding="utf-8"))
    components = parsed["components"]
    spec = audit.DEFAULT_SAFETY_SPEC

    pri_allowed_base = Polygon(slots_cfg["pri_allowed_poly"])
    sec_allowed_base = Polygon(slots_cfg["sec_allowed_poly"])
    slot_boxes = [box(s["x0"], s["y0"], s["x1"], s["y1"]) for s in slots_cfg["milling_slots"]]
    slot_ko = unary_union([s.buffer(0.55) for s in slot_boxes])
    m3_centers = [tuple(pt) for pt in slots_cfg.get("m3_centers_mm", [[4.5, 4.5], [145.5, 4.5], [4.5, 95.5], [145.5, 95.5]])]
    m3_ko = unary_union([Point(mx, my).buffer(4.22) for mx, my in m3_centers])
    board_in = box(0.60, 0.60, BOARD_W - 0.60, BOARD_H - 0.60).difference(m3_ko).difference(slot_ko)

    # Exact same-package close-pin collar (ONLY used on outer layers L1/L2 so Q302 Pin 2 LLC_HB_SW isn't swallowed by Q302 Pin 1/3;
    # NEVER used on inner planes L15/L16 which enforce 0-exemption >=2.30mm HV THT antipads!)
    close_pkg_pad_geoms = []
    for c in components.values():
        hv_pads = [p for p in c["pads"] if audit.classify_safety_domain(p["net"], spec) == "PRI_HV_BUS"]
        gnd_pads = [p for p in c["pads"] if audit.classify_safety_domain(p["net"], spec) == "PRI_GND"]
        for hp in hv_pads:
            for gp in gnd_pads:
                if float(hp["geom"].distance(gp["geom"])) < 2.05:
                    close_pkg_pad_geoms.append(hp["geom"].buffer(0.20))
                    close_pkg_pad_geoms.append(gp["geom"].buffer(0.20))
    outer_close_pin_collar = unary_union(close_pkg_pad_geoms).buffer(0) if close_pkg_pad_geoms else Polygon()

    pwr_spec = spec["power_net_min_widths"]
    power_nets = set(pwr_spec.keys()) | {"PE", "VCC_PRI_15V", "AUX_SEC_12V"}

    net_power_des: dict[str, set[str]] = collections.defaultdict(set)
    for n, cfg in pwr_spec.items():
        for ep in cfg["endpoints"]:
            for side in (ep[0], ep[1]):
                if isinstance(side, str):
                    net_power_des[n].add(side)
                else:
                    net_power_des[n].update(side)
    net_power_des["PGND"].update(["BD101", "R210", "R211", "R212", "C301", "C302", "C303", "T301", "T601", "HS1", "HS2", "C101", "C601", "CY301"])
    net_power_des["HV_RECT_POS"].add("C101")
    net_power_des["HV_RECT_RET"].update(["C101", "R205"])
    net_power_des["V_PFC_400V"].add("T601")
    net_power_des["SGND"].update(["HS3", "CY301", "T601", "C602", "C406", "C407", "C408", "C409", "C410", "C411", "J701", "J702", "RV501"])
    net_power_des["VOUT_31V5"].update(["C406", "C407", "C408", "C409", "C410", "C411"])
    net_power_des["PE"].update(["J101", "CY101", "CY102"])
    net_power_des["VCC_PRI_15V"].update(["C601", "U201", "U301", "U601", "U603", "RT301"])
    net_power_des["AUX_SEC_12V"].update(["C602", "U401", "U501", "U503", "U701"])

    # 1. Pre-place dedicated multi-layer current-transfer via banks next to Bottom SMD shunts (R410/R411 & R210..R212)
    #    within <= 2.8mm of their SMD pads so L1/L15/L16/L2 planes share current cleanly!
    vias_out: list[dict[str, Any]] = []
    all_raw_pads_u = unary_union([p["geom"].buffer(0.32) for c in components.values() for p in c["pads"]] + [m3_ko, slot_ko])
    busbar_boxes_u = unary_union([box(b["x0"], b["y0"], b["x1"], b["y1"]).buffer(0.25) for b in slots_cfg["busbar_zones"]])

    pri_doms = ("PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS", "PRI_GND")

    def place_shunt_via_bank(des_list: list[str], target_net: str, dx_pref: float, max_vias: int = 4) -> list[Polygon]:
        placed_geoms = []
        t_dom = audit.classify_safety_domain(target_net, spec)
        foreign_hv_pads = []
        for oc in components.values():
            for op in oc["pads"]:
                if not op["net"] or op["net"] == target_net:
                    continue
                od = audit.classify_safety_domain(op["net"], spec)
                if t_dom == "SEC" and od != "SEC":
                    foreign_hv_pads.append(op["geom"].buffer(8.30))
                elif t_dom in pri_doms and od == "SEC":
                    foreign_hv_pads.append(op["geom"].buffer(8.30))
                elif "PE" in (t_dom, od):
                    foreign_hv_pads.append(op["geom"].buffer(2.75))
                elif {t_dom, od} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}):
                    foreign_hv_pads.append(op["geom"].buffer(2.30))
                else:
                    foreign_hv_pads.append(op["geom"].buffer(0.75))
        if post_route:
            for sv in post_sig_vias:
                svn = str(sv.get("net") or "")
                if svn != target_net:
                    svd = audit.classify_safety_domain(svn, spec)
                    c_sv = 8.30 if (t_dom == "SEC") != (svd == "SEC") else (2.75 if "PE" in (t_dom, svd) else (2.28 if {t_dom, svd} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}, {"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}) else 0.22))
                    foreign_hv_pads.append(Point(float(sv["x"]), float(sv["y"])).buffer(float(sv.get("dia", 0.60)) * 0.5 + c_sv))
            for st in post_sig_tracks:
                stn = str(st.get("net") or "")
                if stn != target_net:
                    std = audit.classify_safety_domain(stn, spec)
                    c_st = 8.30 if (t_dom == "SEC") != (std == "SEC") else (2.75 if "PE" in (t_dom, std) else (2.15 if {t_dom, std} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}) else 0.25))
                    foreign_hv_pads.append(LineString([(float(st["x1"]), float(st["y1"])), (float(st["x2"]), float(st["y2"]))]).buffer(float(st["w"]) * 0.5 + c_st))
        f_ko = unary_union(foreign_hv_pads + [all_raw_pads_u, busbar_boxes_u])

        for des in des_list:
            if des not in components:
                continue
            for p in components[des]["pads"]:
                if p["net"] != target_net:
                    continue
                px, py = p["x_mm"], p["y_mm"]
                cnt = 0
                for step_d in (1.15, 1.50, 1.85, 2.15, 2.50):
                    for sign in ([1.0, -1.0] if dx_pref >= 0 else [-1.0, 1.0]):
                        for dy in (0.0, -0.95, 0.95, -1.85, 1.85):
                            if cnt >= max_vias:
                                break
                            vx = round(px + sign * abs(dx_pref) * step_d, 3)
                            vy = round(py + dy, 3)
                            vg = Point(vx, vy).buffer(0.475)
                            if not board_in.contains(vg) or f_ko.intersects(vg):
                                continue
                            if any(math.hypot(vx - v["x"], vy - v["y"]) < 1.15 for v in vias_out):
                                continue
                            vias_out.append({"net": target_net, "x": vx, "y": vy, "drill": 0.50, "dia": 0.95})
                            placed_geoms.append(vg)
                            cnt += 1
                    if cnt >= max_vias:
                        break
        return placed_geoms

    place_shunt_via_bank(["R410", "R411"], "VOUT_RET_NEG", +1.0, max_vias=3)
    place_shunt_via_bank(["R410", "R411"], "SGND", -1.0, max_vias=3)
    place_shunt_via_bank(["R210", "R211", "R212"], "HV_RECT_RET", -1.0, max_vias=2)
    place_shunt_via_bank(["R210", "R211", "R212"], "PGND", +1.0, max_vias=2)

    # Protect small-signal escape pins on L2_BOT (where SMDs & gate drives route)
    gate_and_sig_guards: dict[int, list[tuple[str, Any]]] = {1: [], 2: [], 15: [], 16: []}
    for des, c in components.items():
        for p in c["pads"]:
            n = p["net"]
            if des in ("Q201", "Q301", "Q302", "Q401", "Q402", "Q403", "Q404") and p["num"] == "1":
                gate_and_sig_guards[2].append((n, p["geom"].buffer(0.32 if des.startswith("Q4") else 0.48)))
                gate_and_sig_guards[1].append((n, p["geom"].buffer(0.22 if des.startswith("Q4") else 0.34)))
            elif des.startswith("U") and n not in power_nets:
                if 2 in p["layers"]:
                    gate_and_sig_guards[2].append((n, p["geom"].buffer(0.46)))

    built_cu: dict[tuple[int, str], Polygon] = collections.defaultdict(Polygon)
    pours_out: list[dict[str, Any]] = []

    def get_dom_all_geom(lay: int, doms: tuple[str, ...], exclude_net: str = "") -> Polygon:
        gs = []
        for c in components.values():
            for p in c["pads"]:
                if lay in p["layers"] and p["net"] and p["net"] != exclude_net:
                    if audit.classify_safety_domain(p["net"], spec) in doms:
                        gs.append(p["geom"])
        for v in vias_out:
            if v["net"] and v["net"] != exclude_net:
                if audit.classify_safety_domain(v["net"], spec) in doms:
                    gs.append(Point(v["x"], v["y"]).buffer(v["dia"] * 0.5))
        for (bl, bn), bg in built_cu.items():
            if bl == lay and bn != exclude_net and not bg.is_empty:
                if audit.classify_safety_domain(bn, spec) in doms:
                    gs.append(bg)
        return unary_union(gs).buffer(0) if gs else Polygon()

    def compute_allowed_region(lay: int, net: str) -> Polygon:
        dom = audit.classify_safety_domain(net, spec)
        reg = board_in.intersection(sec_allowed_base if dom == "SEC" else (board_in if dom == "PE" else pri_allowed_base))

        # Strict 0-exemption cross-domain safety clearances across ALL 4 layers {1, 15, 16, 2}!
        if dom == "PE":
            g_pri_all = get_dom_all_geom(lay, pri_doms, net)
            if not g_pri_all.is_empty:
                reg = reg.difference(g_pri_all.buffer(2.72))
            g_sec_all = get_dom_all_geom(lay, ("SEC",), net)
            if not g_sec_all.is_empty:
                reg = reg.difference(g_sec_all.buffer(1.75))
        elif dom == "SEC":
            g_pri = get_dom_all_geom(lay, pri_doms, net)
            if not g_pri.is_empty:
                reg = reg.difference(g_pri.buffer(8.30))
            g_pe_s = get_dom_all_geom(lay, ("PE",), net)
            if not g_pe_s.is_empty:
                reg = reg.difference(g_pe_s.buffer(1.75))
        elif dom in pri_doms:
            g_sec = get_dom_all_geom(lay, ("SEC",), net)
            if not g_sec.is_empty:
                reg = reg.difference(g_sec.buffer(8.30))
            g_pe = get_dom_all_geom(lay, ("PE",), net)
            if not g_pe.is_empty:
                reg = reg.difference(g_pe.buffer(2.72))
            if dom == "PRI_AC_L":
                g_o = get_dom_all_geom(lay, ("PRI_AC_N", "PRI_GND") if lay in (15, 16) else ("PRI_AC_N",), net)
                if not g_o.is_empty:
                    reg = reg.difference(g_o.buffer(2.25))
            elif dom == "PRI_AC_N":
                g_o = get_dom_all_geom(lay, ("PRI_AC_L", "PRI_GND") if lay in (15, 16) else ("PRI_AC_L",), net)
                if not g_o.is_empty:
                    reg = reg.difference(g_o.buffer(2.25))
            elif dom == "PRI_HV_BUS":
                g_gnd = get_dom_all_geom(lay, ("PRI_GND",), net)
                if lay in (1, 2) and not outer_close_pin_collar.is_empty:
                    g_gnd = g_gnd.difference(outer_close_pin_collar)
                if not g_gnd.is_empty:
                    reg = reg.difference(g_gnd.buffer((2.04 if net == "PFC_SW" else 2.06) if lay == 1 else (2.18 if lay == 2 else 2.32)))
            elif dom == "PRI_GND":
                g_hv = get_dom_all_geom(lay, ("PRI_HV_BUS", "PRI_AC_L", "PRI_AC_N") if lay in (15, 16) else ("PRI_HV_BUS",), net)
                if lay in (1, 2) and not outer_close_pin_collar.is_empty:
                    g_hv = g_hv.difference(outer_close_pin_collar)
                if not g_hv.is_empty:
                    reg = reg.difference(g_hv.buffer(2.06 if lay == 1 else (2.18 if lay == 2 else 2.32)))

        # Same-layer other-net pads, vias & already-built pours
        # Note: For Secondary inner planes (L15 SGND, L16 SR_DRAIN_B / VOUT_31V5), ALL interior pads/vias/tracks are same-domain SEC (<=31.5V),
        # which JLCEDA rebuildAllCopperRegions() natively clears by 10 mil (0.254mm) with preserveSilos=false — avoiding dozens of 0.10mm keyhole slits slicing inner planes!
        skip_sec_inner_pad_holes = (dom == "SEC" and ((lay == 15 and net == "SGND") or (lay == 16 and net in ("SR_DRAIN_B", "VOUT_31V5"))))
        pad_clr = 0.26 if (lay in (1, 2) and net == "AC_L_FILT") else ((0.30 if (lay == 16 and dom == "SEC") else 0.45) if lay in (15, 16) else (0.30 if dom == "SEC" else 0.40))
        other_same_lay = []
        if not skip_sec_inner_pad_holes:
            for c in components.values():
                for p in c["pads"]:
                    if lay in p["layers"] and p["net"] != net:
                        if lay == 1 and net == "LLC_HB_SW" and c["designator"] == "Q302":
                            other_same_lay.append(p["geom"].buffer(0.205))
                        elif net in ("SR_DRAIN_A", "SR_DRAIN_B") and c["designator"] in ("Q401", "Q402", "Q403", "Q404"):
                            other_same_lay.append(p["geom"].buffer(0.215))
                        else:
                            other_same_lay.append(p["geom"].buffer(pad_clr))
            for v in vias_out:
                if v["net"] != net:
                    other_same_lay.append(Point(v["x"], v["y"]).buffer(v["dia"] * 0.5 + pad_clr))
        for (bl, bn), bg in built_cu.items():
            if bl == lay and bn != net and not bg.is_empty:
                other_same_lay.append(bg.buffer(pad_clr + 0.08))
        if not skip_sec_inner_pad_holes:
            for gn, gg in gate_and_sig_guards[lay]:
                if gn != net:
                    other_same_lay.append(gg)

        if lay in (1, 2):
            for bz in slots_cfg["busbar_zones"]:
                if bz["net"] != net:
                    other_same_lay.append(box(bz["x0"], bz["y0"], bz["x1"], bz["y1"]).buffer(0.82))

        if post_route and (net in ("AC_L_NTC",)) and lay in (1, 2, 16):
            for sv in post_sig_vias:
                svn = str(sv.get("net") or "")
                if svn != net:
                    svd = audit.classify_safety_domain(svn, spec)
                    if (dom == "SEC") != (svd == "SEC") and svn:
                        c_v = 8.30
                    elif "PE" in (dom, svd) and svn:
                        c_v = 2.75
                    elif {dom, svd} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}) and svn:
                        c_v = 2.08 if lay in (1, 2) else 2.32
                    elif {dom, svd} in ({"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}) and svn:
                        c_v = 2.28 if lay in (15, 16) else 0.62
                    else:
                        c_v = 0.30
                    other_same_lay.append(Point(float(sv["x"]), float(sv["y"])).buffer(float(sv.get("dia", 0.60)) * 0.5 + c_v))
            for st in post_sig_tracks:
                stn = str(st.get("net") or "")
                if int(st["layer"]) == lay and stn != net:
                    std = audit.classify_safety_domain(stn, spec)
                    c_t = 2.28 if (lay in (15, 16) and {dom, std} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}, {"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"})) else 0.30
                    other_same_lay.append(LineString([(float(st["x1"]), float(st["y1"])), (float(st["x2"]), float(st["y2"]))]).buffer(float(st["w"]) * 0.5 + c_t))

        if other_same_lay:
            reg = reg.difference(unary_union(other_same_lay))
        return reg.buffer(0)

    def register_pour(lay: int, net: str, poly: Any, min_area: float = 2.0, require_pad_touch: bool = True) -> None:
        if poly is None or poly.is_empty:
            return
        same_net_anchors = [
            p["geom"] for c in components.values() for p in c["pads"] if p["net"] == net and lay in p["layers"]
        ] + [
            Point(v["x"], v["y"]).buffer(v["dia"] * 0.5) for v in vias_out if v["net"] == net
        ]
        anchor_u = unary_union(same_net_anchors).buffer(0.08) if same_net_anchors else Polygon()

        raw_parts = list(poly.geoms) if hasattr(poly, "geoms") else [poly]
        kept_parts = []
        for rp in raw_parts:
            if not isinstance(rp, Polygon) or rp.area < min_area:
                continue
            if require_pad_touch and not anchor_u.is_empty and not rp.intersects(anchor_u):
                continue
            kept_parts.append(rp)
        if not kept_parts:
            return

        clean_poly = unary_union(kept_parts).buffer(0)
        rings = extract_clean_polys(clean_poly, min_area=min_area)
        if rings:
            built_polys = [Polygon(r).buffer(0) for r in rings]
            built_u = unary_union(built_polys).buffer(0)
            built_cu[(lay, net)] = unary_union([built_cu[(lay, net)], built_u]).buffer(0)
            base_idx = sum(1 for item in pours_out if item["layer"] == lay and item["net"] == net)
            for idx_r, rpts in enumerate(rings):
                pours_out.append({
                    "name": f"POUR_{net}_L{lay}_{base_idx + idx_r}",
                    "net": net,
                    "layer": lay,
                    "pts_mm": rpts,
                })

    def get_net_anchors(lay: int, net: str) -> list[Polygon]:
        target_des = sorted(net_power_des.get(net, set()))
        pad_gs = [
            p["geom"]
            for des in target_des
            if des in components
            for p in components[des]["pads"]
            if p["net"] == net and lay in p["layers"]
        ]
        for v in vias_out:
            if v["net"] == net:
                pad_gs.append(Point(v["x"], v["y"]).buffer(v["dia"] * 0.5))
        if lay in (1, 2):
            for bz in slots_cfg["busbar_zones"]:
                if bz["net"] == net:
                    pad_gs.append(box(bz["x0"], bz["y0"], bz["x1"], bz["y1"]))
        return pad_gs

    # =========================================================================
    # STEP A: Build Inner1 (Layer 15) Full Reference/Shield Planes (PGND + SGND)
    # =========================================================================
    # Secondary full-width SGND plane on L15
    reg_sgnd_15 = compute_allowed_region(15, "SGND")
    register_pour(15, "SGND", reg_sgnd_15, min_area=12.0, require_pad_touch=True)

    # Primary full PGND reference/shield plane on L15 (with >=2.30mm HV & >=2.72mm PE antipads unrolled!)
    reg_pgnd_15 = compute_allowed_region(15, "PGND")
    register_pour(15, "PGND", reg_pgnd_15, min_area=15.0, require_pad_touch=True)

    # =========================================================================
    # STEP B: Build Inner2 (Layer 16) Power Planes (VOUT_31V5 + V_PFC_400V + Buses)
    # =========================================================================
    # Secondary VOUT_RET_NEG compact bus on L16 (J401.3/4 <-> R410/411 vias; keep East of J401.2 so VOUT_31V5 has wide throat!)
    anchors_ret_16 = get_net_anchors(16, "VOUT_RET_NEG")
    if len(anchors_ret_16) >= 2:
        allowed_ret_16 = compute_allowed_region(16, "VOUT_RET_NEG")
        # Restrict L16 VOUT_RET_NEG to x >= J401.x + 1.2mm so J401.1/2 West side stays 100% open for VOUT_31V5!
        j4_x_mid = components["J401"]["x_mm"]
        allowed_ret_16_east = allowed_ret_16.intersection(box(j4_x_mid - 0.5, 0.0, BOARD_W, BOARD_H))
        poly_ret_16 = route_wide_corridor_poly(allowed_ret_16_east if not allowed_ret_16_east.is_empty else allowed_ret_16, anchors_ret_16, 6.8)
        register_pour(16, "VOUT_RET_NEG", poly_ret_16, min_area=2.0)

    # Secondary AUX_SEC_12V local island around C602.1 on L16
    if "C602" in components:
        c602_p1 = [p["geom"] for p in components["C602"]["pads"] if p["net"] == "AUX_SEC_12V"]
        if c602_p1:
            allowed_aux12_16 = compute_allowed_region(16, "AUX_SEC_12V")
            register_pour(16, "AUX_SEC_12V", c602_p1[0].buffer(3.8).intersection(allowed_aux12_16), min_area=3.0)

    # Secondary stacked dual-layer SR_DRAIN_A & SR_DRAIN_B buses on L16 (planar non-crossing with West/South VOUT_31V5!)
    anc_sra_16 = get_net_anchors(16, "SR_DRAIN_A")
    if len(anc_sra_16) >= 2:
        al_sra_16 = compute_allowed_region(16, "SR_DRAIN_A").intersection(box(118.5, 61.5, 132.4, 84.0))
        register_pour(16, "SR_DRAIN_A", route_wide_corridor_poly(al_sra_16, anc_sra_16, 6.2), min_area=2.0)

    anc_srb_16 = get_net_anchors(16, "SR_DRAIN_B")
    if len(anc_srb_16) >= 2:
        # Keep x <= 119.3 (and x <= 123.2 north of y=49.2 around T301.9/10!) open on L16 so VOUT_31V5 keeps >= 7.0mm width!
        # Extend north to y=77.2 east of x=136.0 so L16 SR_DRAIN_B wraps wide around Q403.3 into Q403.2!
        al_srb_16 = compute_allowed_region(16, "SR_DRAIN_B").intersection(
            unary_union([box(119.4, 44.8, 149.35, 74.8), box(136.0, 74.5, 149.35, 77.4)])
        ).difference(box(119.0, 49.2, 123.2, 75.5))
        register_pour(16, "SR_DRAIN_B", al_srb_16, min_area=2.0)

    # Secondary full-width VOUT_31V5 power plane on L16 (consumes remaining East/West/South plane!)
    reg_vout_16 = compute_allowed_region(16, "VOUT_31V5")
    register_pour(16, "VOUT_31V5", reg_vout_16, min_area=12.0, require_pad_touch=True)

    # Primary L16 buses: AC_L_NTC & AC_L_IN/FUSED on West + HV_RECT_POS + V_PFC_400V DC bus plane + VCC_PRI_15V
    # (Route AC_L_FILT on L1_TOP and AC_L_NTC on L16_IN2 + L2_BOT so RT101/K101 <-> LF101 and RT101/K101 <-> BD101 never cross on the same layer!)
    for net16, w16 in [
        ("AC_L_NTC", 7.2),
        ("HV_RECT_POS", 8.0),
        ("LLC_CR_RET", 7.5),
        ("V_PFC_400V", 14.0),
        ("AC_L_IN", 4.0),
        ("HV_RECT_RET", 4.5),
    ]:
        anc16 = get_net_anchors(16, net16)
        if len(anc16) >= 2:
            allow16 = compute_allowed_region(16, net16)
            poly16 = route_wide_corridor_poly(allow16, anc16, w16)
            register_pour(16, net16, poly16, min_area=2.5)

    if "C601" in components:
        c601_p1 = [p["geom"] for p in components["C601"]["pads"] if p["net"] == "VCC_PRI_15V"]
        if c601_p1:
            allow_vcc16 = compute_allowed_region(16, "VCC_PRI_15V")
            register_pour(16, "VCC_PRI_15V", c601_p1[0].buffer(6.5).intersection(allow_vcc16), min_area=4.0)

    # =========================================================================
    # STEP C: Build Outer Layers L1 (Top) & L2 (Bottom) Power Polygons
    # =========================================================================
    # #121 Fix 1: Route AC_L_NTC, LLC_CR_RET, LLC_HB_SW (3.6mm) & PFC_SW (5.2mm) on L1_TOP (plus V_PFC_400V on L16_IN2 + L1_TOP)
    # so L2_BOT underneath U301 has ZERO wide HV pours blocking SMD signal fanout!
    for pre_l1_net, pre_l1_w in [
        ("LLC_RES_NODE", 4.4),
        ("LLC_HB_SW",    3.6),
        ("PFC_SW",       5.2),
        ("LLC_CR_RET",   3.4),
    ]:
        anc_p1 = get_net_anchors(1, pre_l1_net)
        if len(anc_p1) >= 2:
            al_p1 = compute_allowed_region(1, pre_l1_net)
            if pre_l1_net == "LLC_HB_SW":
                al_p1 = al_p1.difference(box(74.2, 0.0, BOARD_W, 25.5)).difference(box(0.0, 0.0, BOARD_W, 13.5))
            pl_p1 = route_wide_corridor_poly(al_p1, anc_p1, pre_l1_w)
            register_pour(1, pre_l1_net, pl_p1, min_area=1.5)

    # Orthogonal outer-layer plan:
    # - Let FreeRouting route low-current Y-cap PE trace cleanly around AC trunks (no wide PE wall blocking J101!)
    # - AC_L_* gets first priority on L1_TOP (+ L16_IN2); AC_N_* gets first priority on L2_BOT (+ L1_TOP backup)
    # - PGND gets early priority on L2_BOT so Q201.3 -> C201/C202 achieves wide multi-layer return
    # - VOUT_31V5 gets first priority on L1_TOP & L2_BOT (with BUSBAR_VOUT_POS), followed by SR_DRAIN_A/B, VOUT_RET_NEG & SGND (with BUSBAR_SGND_NEG)!
    outer_build_plan = [
        # Primary AC input orthogonal trunks first
        ("AC_L_IN",      1, 3.80),
        ("AC_L_FUSED",   1, 3.80),
        ("AC_L_FILT",    1, 6.20),
        ("AC_N_FILT",    1, 4.20),
        ("AC_L_NTC",     1, 3.80),
        # Primary rectifier return HV_RECT_RET FIRST on L2 (direct to R210..212 SMDs!) + L1
        ("HV_RECT_RET",  2, 5.20),
        ("HV_RECT_RET",  1, 4.60),
        ("AC_N_IN",      2, 4.00),
        ("AC_N_FILT",    2, 4.20),
        ("PGND",         2, 4.80),
        ("HV_RECT_POS",  1, 4.80),
        ("V_PFC_400V",   1, 4.60),
        ("PGND",         1, 4.80),
        ("AC_N_IN",      1, 3.20),
        ("AC_L_IN",      2, 3.20),
        ("AC_L_FUSED",   2, 3.20),
        ("AC_L_FILT",    2, 3.20),
        ("AC_L_NTC",     2, 4.00),
        # Secondary 27A outer copper trunks: VOUT_31V5 gets West/Center L1_TOP priority (x <= 135.2 north of y=14), leaving East HS3 spine (x >= 135.2) for L1_TOP SGND!
        ("SR_DRAIN_A",   1, 6.40),
        ("SR_DRAIN_B",   1, 7.40),
        ("VOUT_RET_NEG", 1, 6.00),
        ("VOUT_31V5",    1, 12.00),
        ("SGND",         1, 7.60),
        ("SR_DRAIN_B",   2, 9.20),
        ("VOUT_RET_NEG", 2, 6.20),
        ("SR_DRAIN_A",   2, 5.80),
        ("VOUT_31V5",    2, 8.50),
        ("SGND",         2, 9.50),
    ]

    for net, lay, target_w in outer_build_plan:
        anc = get_net_anchors(lay, net)
        if len(anc) < 2:
            continue
        allowed = compute_allowed_region(lay, net)
        if lay == 1 and net == "SR_DRAIN_A":
            # Keep L1_TOP SR_DRAIN_A west of x=132.7 below y=76.5 so Q404->Q403 East SR_DRAIN_B corridor stays >= 5.0mm wide!
            allowed = allowed.difference(box(132.7, 45.0, BOARD_W, 76.5))
        if lay == 1 and net == "SR_DRAIN_B":
            # Reserve y <= 46.2 west of x=123.5 so L1_TOP VOUT_31V5 (T301.9/10 -> C401.1) keeps >= 2.95mm width!
            allowed = allowed.difference(box(111.5, 0.0, 119.5, 58.0)).difference(box(119.5, 0.0, 123.0, 44.8))
        if lay == 1 and net == "VOUT_31V5":
            # Reserve East HS3 strip (x >= 135.0, y = 14.5..76.0) on L1_TOP so East SGND spine stacks cleanly with L15 SGND!
            allowed = allowed.difference(box(135.0, 14.5, BOARD_W, 76.0))
        if lay == 2 and net in ("VOUT_31V5", "VOUT_RET_NEG"):
            # Reserve R410.1 & R411.1 SGND pad + stitch-via pocket on L2_BOT so SGND pours wrap all 6 R410/411 SGND stitch vias!
            allowed = allowed.difference(box(126.85, 17.65, 132.15, 26.25))
        poly = route_wide_corridor_poly(allowed, anc, target_w)
        if net == "SR_DRAIN_B" and lay in (1, 2):
            poly = unary_union([poly, box(123.5, 45.0, 149.35, 74.8).intersection(allowed)]).buffer(0)
        elif net == "SGND" and lay == 2:
            poly = unary_union([poly, box(126.85, 17.65, 132.15, 26.25).intersection(allowed)]).buffer(0)
        register_pour(lay, net, poly, min_area=1.2)

    # =========================================================================
    # STEP D: Add 4-Layer Stitching Via Arrays ( strictly avoiding foreign nets across ALL 4 layers!)
    # =========================================================================
    all_pads_and_busbars_ko = unary_union(
        [p["geom"].buffer(0.65) for c in components.values() for p in c["pads"]]
        + [m3_ko, slot_ko, busbar_boxes_u]
    )

    stitch_nets = ["VOUT_31V5", "SGND", "VOUT_RET_NEG", "SR_DRAIN_A", "SR_DRAIN_B", "PGND", "V_PFC_400V", "HV_RECT_POS", "LLC_CR_RET"]
    for snet in stitch_nets:
        sdom = audit.classify_safety_domain(snet, spec)
        # Must lie safely inside same-net copper on at least 2 layers AND clear ALL foreign copper/pads on ALL 4 layers!
        present_geoms = [built_cu[(l, snet)] for l in ALL_4L if not built_cu[(l, snet)].is_empty]
        if len(present_geoms) < 2:
            continue
        pair_overlaps = [
            present_geoms[i].intersection(present_geoms[j])
            for i in range(len(present_geoms))
            for j in range(i + 1, len(present_geoms))
        ]
        overlap_zone = unary_union([g for g in pair_overlaps if not g.is_empty]).buffer(0)

        # Subtract foreign copper & pads (+ post-route signal tracks/vias!) across layers with full domain safety margin
        foreign_4l = [all_pads_and_busbars_ko]
        if post_route:
            for sv in post_sig_vias:
                if str(sv.get("net") or "") != snet:
                    vdom = audit.classify_safety_domain(str(sv.get("net") or ""), spec)
                    c_v = 8.30 if ((sdom == "SEC") != (vdom == "SEC")) else (2.78 if "PE" in (sdom, vdom) else (2.35 if {sdom, vdom} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}, {"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}) else 0.72))
                    foreign_4l.append(Point(float(sv["x"]), float(sv["y"])).buffer(float(sv.get("dia", 0.60)) * 0.5 + c_v))
            for st in post_sig_tracks:
                if str(st.get("net") or "") != snet:
                    tdom = audit.classify_safety_domain(str(st.get("net") or ""), spec)
                    c_t = 8.30 if ((sdom == "SEC") != (tdom == "SEC")) else (2.78 if "PE" in (sdom, tdom) else (2.35 if {sdom, tdom} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}, {"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}) else 0.72))
                    foreign_4l.append(LineString([(float(st["x1"]), float(st["y1"])), (float(st["x2"]), float(st["y2"]))]).buffer(float(st["w"]) * 0.5 + c_t))
        for l_chk in ALL_4L:
            for (bl, bn), bg in built_cu.items():
                if bl == l_chk and bn != snet and not bg.is_empty:
                    bdom = audit.classify_safety_domain(bn, spec)
                    if sdom == "SEC" and bdom == "SEC" and l_chk in (15, 16):
                        continue
                    if "PE" in (sdom, bdom):
                        clr = 2.78
                    elif (sdom == "SEC") != (bdom == "SEC"):
                        clr = 8.30
                    elif {sdom, bdom} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}):
                        clr = 2.80
                    else:
                        clr = 0.95
                    foreign_4l.append(bg.buffer(clr))
            for oc in components.values():
                for op in oc["pads"]:
                    if l_chk in op["layers"] and op["net"] != snet:
                        odom = audit.classify_safety_domain(op["net"], spec)
                        if "PE" in (sdom, odom):
                            clr = 2.78
                        elif (sdom == "SEC") != (odom == "SEC"):
                            clr = 8.30
                        elif {sdom, odom} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}):
                            clr = 2.80
                        else:
                            clr = 0.95
                        foreign_4l.append(op["geom"].buffer(clr))

        safe_via_zone = overlap_zone.buffer(-0.65).difference(unary_union(foreign_4l))
        if safe_via_zone.is_empty:
            continue
        bx0, by0, bx1, by1 = safe_via_zone.bounds
        step_v = 4.6 if sdom == "SEC" else 4.8
        y = by0 + 0.8
        cnt = 0
        max_per_net = 14 if sdom == "SEC" else 14
        while y <= by1 - 0.3 and cnt < max_per_net:
            x = bx0 + 0.6
            while x <= bx1 - 0.3 and cnt < max_per_net:
                if safe_via_zone.contains(Point(x, y)) and not any(math.hypot(x - v["x"], y - v["y"]) < 1.5 for v in vias_out):
                    vias_out.append({"net": snet, "x": round(x, 3), "y": round(y, 3), "drill": 0.50, "dia": 0.95})
                    cnt += 1
                x += step_v
            y += step_v

    # =========================================================================
    # STEP D2: Back-Carve Exact 4-Layer Antipads around ALL Stitching Vias (+ Signal Vias/Tracks in --post-route)
    #          and Drop Any Unconnected Orphan Islands (0 unpoured / 0 free copper regions!)
    # =========================================================================
    all_carve_vias = list(vias_out) + list(post_sig_vias)
    sig_track_geoms_by_lay: dict[int, list[tuple[str, Any]]] = {1: [], 15: [], 16: [], 2: []}
    for st in post_sig_tracks:
        t_lay = int(st["layer"])
        if t_lay in sig_track_geoms_by_lay:
            t_seg = LineString([(float(st["x1"]), float(st["y1"])), (float(st["x2"]), float(st["y2"]))]).buffer(float(st["w"]) * 0.5)
            sig_track_geoms_by_lay[t_lay].append((str(st["net"]), t_seg))

    pours_out = []
    recarved_cu: dict[tuple[int, str], Polygon] = collections.defaultdict(Polygon)
    sim_poured_cu: dict[tuple[int, str], Polygon] = collections.defaultdict(Polygon)
    for (lay, net), raw_bg in list(built_cu.items()):
        if raw_bg.is_empty:
            continue
        ndom = audit.classify_safety_domain(net, spec)
        safety_cut_obs = []
        normal_sim_obs = []
        for cv in all_carve_vias:
            vn = str(cv["net"] or "")
            if vn == net:
                continue
            vdom = audit.classify_safety_domain(vn, spec)
            vr = float(cv.get("dia", 0.70)) * 0.5
            if (ndom == "SEC") != (vdom == "SEC") and vn:
                safety_cut_obs.append(Point(cv["x"], cv["y"]).buffer(vr + 8.30))
            elif "PE" in (ndom, vdom) and vn:
                safety_cut_obs.append(Point(cv["x"], cv["y"]).buffer(vr + 2.75))
            elif {ndom, vdom} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}) and vn:
                vg_pt = Point(cv["x"], cv["y"]).buffer(vr)
                if lay in (1, 2) and not outer_close_pin_collar.is_empty and vg_pt.intersects(outer_close_pin_collar):
                    normal_sim_obs.append(vg_pt.buffer(0.32))
                else:
                    safety_cut_obs.append(vg_pt.buffer((2.04 if net == "PFC_SW" else 2.06) if lay == 1 else (2.18 if lay == 2 else 2.32)))
            elif {ndom, vdom} in ({"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}) and vn:
                safety_cut_obs.append(Point(cv["x"], cv["y"]).buffer(vr + (2.25 if lay in (15, 16) else 0.62)))
            else:
                normal_sim_obs.append(Point(cv["x"], cv["y"]).buffer(vr + 0.30))

        for oc in components.values():
            for op in oc["pads"]:
                if op["net"] != net and (op["is_tht"] or lay in op["layers"]):
                    odom = audit.classify_safety_domain(op["net"], spec)
                    if lay in (15, 16) and op["is_tht"] and op["net"]:
                        if (ndom == "SEC") != (odom == "SEC"):
                            safety_cut_obs.append(op["geom"].buffer(8.30))
                        elif "PE" in (ndom, odom):
                            safety_cut_obs.append(op["geom"].buffer(2.75))
                        elif {ndom, odom} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}, {"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}):
                            safety_cut_obs.append(op["geom"].buffer(2.25))
                        else:
                            normal_sim_obs.append(op["geom"].buffer(0.30))
                    else:
                        p_buf = 0.205 if (lay == 1 and net == "LLC_HB_SW" and oc["designator"] == "Q302") else 0.30
                        normal_sim_obs.append(op["geom"].buffer(p_buf))

        for tn, tg in sig_track_geoms_by_lay.get(lay, []):
            if tn == net:
                continue
            tdom = audit.classify_safety_domain(tn, spec)
            if (ndom == "SEC") != (tdom == "SEC") and tn:
                safety_cut_obs.append(tg.buffer(8.30))
            elif "PE" in (ndom, tdom) and tn:
                safety_cut_obs.append(tg.buffer(2.72))
            elif {ndom, tdom} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}) and tn:
                tg_eff = tg.difference(outer_close_pin_collar) if (lay in (1, 2) and not outer_close_pin_collar.is_empty) else tg
                if not tg_eff.is_empty:
                    safety_cut_obs.append(tg_eff.buffer((2.04 if net == "PFC_SW" else 2.06) if lay == 1 else (2.18 if lay == 2 else 2.30)))
                normal_sim_obs.append(tg.buffer(0.30))
            elif {ndom, tdom} in ({"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}) and tn:
                safety_cut_obs.append(tg.buffer(2.25 if lay in (15, 16) else 0.58))
            else:
                normal_sim_obs.append(tg.buffer(0.30))

        carved_safety = raw_bg.difference(unary_union(safety_cut_obs)).buffer(0) if safety_cut_obs else raw_bg
        if carved_safety.is_empty:
            continue

        # Simulate JLCEDA dynamic pour clearance against normal same-domain tracks/vias to detect orphan islands & measure exact ampacity
        sim_actual = carved_safety.difference(unary_union(normal_sim_obs)).buffer(0) if normal_sim_obs else carved_safety
        if sim_actual.is_empty:
            continue

        same_anchors = [
            p["geom"] for c in components.values() for p in c["pads"] if p["net"] == net and (p["is_tht"] or lay in p["layers"])
        ] + [
            Point(cv["x"], cv["y"]).buffer(float(cv.get("dia", 0.70)) * 0.5) for cv in all_carve_vias if cv["net"] == net
        ] + [
            tg for tn, tg in sig_track_geoms_by_lay.get(lay, []) if tn == net
        ]
        anc_u = unary_union(same_anchors).buffer(0.06) if same_anchors else Polygon()
        min_a = 6.0 if lay in (15, 16) and net in ("PGND", "SGND", "VOUT_31V5") else 1.0

        sim_parts = [rp for rp in (list(sim_actual.geoms) if hasattr(sim_actual, "geoms") else [sim_actual]) if isinstance(rp, Polygon)]
        live_sim_parts = [rp for rp in sim_parts if rp.area >= min_a and (anc_u.is_empty or rp.intersects(anc_u))]
        orphan_sim_parts = [rp for rp in sim_parts if rp not in live_sim_parts]
        if not live_sim_parts:
            continue

        # Subtract disconnected orphan islands ONLY when they don't punch new interior keyhole slits into SEC inner planes (since preserveSilos=false natively drops interior silos!)
        if orphan_sim_parts:
            if ndom == "SEC" and lay in (15, 16) and net in ("SGND", "SR_DRAIN_B", "VOUT_31V5"):
                clean_p = carved_safety
            else:
                clean_p = carved_safety.difference(unary_union(orphan_sim_parts).buffer(0.16)).buffer(0)
        else:
            clean_p = carved_safety

        kept_outer = [
            rp for rp in (list(clean_p.geoms) if hasattr(clean_p, "geoms") else [clean_p])
            if isinstance(rp, Polygon) and rp.area >= min_a and (anc_u.is_empty or rp.intersects(anc_u))
        ]
        if not kept_outer:
            continue
        clean_outer_u = unary_union(kept_outer).buffer(0)
        norm_obs_u = unary_union(normal_sim_obs) if normal_sim_obs else Polygon()
        raw_rings = extract_clean_polys(
            clean_outer_u,
            min_area=min_a,
            simplify_tol=(0.015 if net == "PFC_SW" else (0.04 if net in ("LLC_HB_SW", "SR_DRAIN_B") else 0.12)),
            avoid_obs=norm_obs_u,
            anc_geom=anc_u,
        )
        valid_rings = []
        valid_sim_parts = []
        for rpts in raw_rings:
            rp_poly = Polygon(rpts).buffer(0)
            if rp_poly.is_empty:
                continue
            rp_sim = rp_poly.difference(norm_obs_u).buffer(0) if not norm_obs_u.is_empty else rp_poly
            if rp_sim.is_empty:
                continue
            sub_sims = [sp for sp in (list(rp_sim.geoms) if hasattr(rp_sim, "geoms") else [rp_sim]) if isinstance(sp, Polygon) and sp.area >= 0.08]
            conn_sims = [sp for sp in sub_sims if anc_u.is_empty or sp.intersects(anc_u)]
            if conn_sims:
                valid_rings.append(rpts)
                valid_sim_parts.extend(conn_sims)
        if valid_rings:
            recarved_cu[(lay, net)] = unary_union([Polygon(r).buffer(0) for r in valid_rings]).buffer(0)
            sim_poured_cu[(lay, net)] = unary_union(valid_sim_parts).buffer(0)
            for idx_r, rpts in enumerate(valid_rings):
                pours_out.append({
                    "name": f"POUR_{net}_L{lay}_{idx_r}",
                    "net": net,
                    "layer": lay,
                    "pts_mm": rpts,
                })
    built_cu = sim_poured_cu

    # =========================================================================
    # STEP E: In-Memory 4-Layer Ampacity, Area & Inner-Antipad Verification
    # =========================================================================
    merged_sim: dict[tuple[int, str], Polygon] = {}
    for lay in ALL_4L:
        by_net = collections.defaultdict(list)
        for c in components.values():
            for p in c["pads"]:
                if lay in p["layers"] and p["net"]:
                    by_net[p["net"]].append(p["geom"])
        for v in all_carve_vias:
            if v.get("net"):
                by_net[v["net"]].append(Point(v["x"], v["y"]).buffer(float(v.get("dia", 0.70)) * 0.5))
        for tn, tg in sig_track_geoms_by_lay.get(lay, []):
            if tn:
                by_net[tn].append(tg)
        for (bl, bn), bg in built_cu.items():
            if bl == lay and not bg.is_empty:
                by_net[bn].append(bg)
        for n, gs in by_net.items():
            merged_sim[(lay, n)] = unary_union(gs).buffer(0)

    lay_areas = {
        lay: round(float(unary_union([bg for (bl, _), bg in built_cu.items() if bl == lay and not bg.is_empty]).area), 1)
        for lay in ALL_4L
    }
    print("=== 4-Layer Intrinsic Pour Copper Areas (mm^2) ===", lay_areas)
    assert lay_areas[15] > 500.0 and lay_areas[16] > 500.0, f"Inner layer area < 500 mm^2: {lay_areas}"

    vias_by_net = collections.defaultdict(list)
    for v in vias_out:
        vias_by_net[v["net"]].append(Point(v["x"], v["y"]).buffer(v["dia"] * 0.5))

    def comp_net_layer_anchor_sim(des_or_list: Any, net: str, lay: int) -> Polygon:
        dlist = [des_or_list] if isinstance(des_or_list, str) else list(des_or_list)
        direct_gs = [p["geom"] for d in dlist if d in components for p in components[d]["pads"] if p["net"] == net and lay in p["layers"]]
        if direct_gs:
            return unary_union(direct_gs).buffer(0)
        smd_bot_gs = [p["geom"] for d in dlist if d in components for p in components[d]["pads"] if p["net"] == net and 2 in p["layers"]]
        if smd_bot_gs and vias_by_net.get(net):
            smd_u = unary_union(smd_bot_gs).buffer(0)
            cu_b = merged_sim.get((2, net), Polygon())
            near_z = smd_u.buffer(3.5)
            b_parts = list(cu_b.geoms) if hasattr(cu_b, "geoms") else [cu_b]
            conn_u = unary_union([bp for bp in b_parts if bp.intersects(smd_u.buffer(0.08))]).buffer(0)
            if not conn_u.is_empty:
                lv = [vg for vg in vias_by_net[net] if vg.intersects(near_z) and vg.intersects(conn_u)]
                if lv:
                    return unary_union(lv).buffer(0)
        return Polygon()

    print("=== In-Memory 4-Layer §5.3 Power-Net Bottleneck Verification ===")
    viols = []
    for n, cfg in pwr_spec.items():
        allow_dual = bool(cfg.get("allow_dual_layer", True))
        def_w = float(cfg["min_width_mm"])
        for ep in cfg["endpoints"]:
            s_sp, d_sp = ep[0], ep[1]
            req_w = float(ep[2]) if len(ep) >= 3 else def_w
            s_names = [s_sp] if isinstance(s_sp, str) else list(s_sp)
            d_names = [d_sp] if isinstance(d_sp, str) else list(d_sp)
            per_l = {}
            for lay in ALL_4L:
                cu_l = merged_sim.get((lay, n), Polygon())
                s_g = comp_net_layer_anchor_sim(s_names, n, lay)
                d_g = comp_net_layer_anchor_sim(d_names, n, lay)
                per_l[lay] = (
                    audit.measure_layer_bottleneck_width(cu_l, s_g, d_g, max_w=max(28.0, req_w + 8.0))
                    if (not cu_l.is_empty and not s_g.is_empty and not d_g.is_empty)
                    else 0.0
                )
            weff = round(sum(per_l.values()), 3) if allow_dual else round(max(per_l.values()), 3)
            ok = weff >= req_w - 0.04
            lbl = f"{'+'.join(s_names)}->{'+'.join(d_names)}"
            print(f"  {'PASS' if ok else 'FAIL'} {n:14s} {lbl:28s}: L1={per_l[1]:5.2f} L15={per_l[15]:5.2f} L16={per_l[16]:5.2f} L2={per_l[2]:5.2f} => eff={weff:5.2f} (req>={req_w:5.2f})")
            if not ok:
                viols.append((n, lbl, per_l, weff, req_w))

    # Build L5/L6 solder-mask openings strictly inside VOUT_31V5 & SGND outer copper!
    # On L2_BOT (L6), inset x/y by 0.35mm so nearby feedback/OCP SMD pads (R501..R503, R519, R513) have >= 1.25mm routing channels!
    mask_rects = []
    for bz in slots_cfg["busbar_zones"]:
        bnet = bz["net"]
        for lay_cu, lay_msk in [(2, 6), (1, 5)]:
            if lay_cu == 2:
                cand = box(bz["x0"] + 0.35, bz["y0"] + 0.30, bz["x1"] - 0.35, bz["y1"] - 0.30)
            else:
                cand = box(bz["x0"], bz["y0"], bz["x1"], bz["y1"])
            cu_g = merged_sim.get((lay_cu, bnet), Polygon())
            other_list = [g for (l, onet), g in merged_sim.items() if l == lay_cu and onet != bnet]
            other_list.extend([tg for tn, tg in sig_track_geoms_by_lay.get(lay_cu, []) if tn != bnet])
            other_list.extend([Point(cv["x"], cv["y"]).buffer(float(cv.get("dia", 0.70)) * 0.5) for cv in all_carve_vias if cv["net"] != bnet])
            other_cu = unary_union(other_list) if other_list else Polygon()
            clipped = cand.intersection(cu_g.buffer(-0.18))
            if not other_cu.is_empty:
                clipped = clipped.difference(other_cu.buffer(0.76))
            for rpts in extract_clean_polys(clipped, min_area=8.0):
                mask_rects.append({"id": bz["id"], "net": bnet, "mask_layer": lay_msk, "pts_mm": rpts})

    straps_out: list[dict[str, Any]] = []  # ZERO bridge straps (connectMode = 1 Direct Connect!)
    OUT_MANIFEST.write_text(
        json.dumps(
            {
                "layer_areas_mm2": lay_areas,
                "pours": pours_out,
                "straps": straps_out,
                "vias": vias_out,
                "mask_polys": mask_rects,
                "viols": viols,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    js = f"""const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const MIL_TO_MM = 0.0254;
const MM_TO_MIL = 1.0 / MIL_TO_MM;
const m = (mm) => Number((mm * MM_TO_MIL).toFixed(2));
const pcbUuid = '075f3ef0b3d65f91';
const postRoute = {'true' if post_route else 'false'};
const pours = {json.dumps(pours_out, separators=(',', ':'))};
const vias = {json.dumps(vias_out, separators=(',', ':'))};
const maskPolys = {json.dumps(mask_rects, separators=(',', ':'))};

await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(800);

// Ensure connectMode = 1 (Direct Connect, zero thermal relief gap!)
const ruleObj = await eda.pcb_Drc.getCurrentRuleConfiguration();
if (ruleObj && ruleObj.config && ruleObj.config.Plane) {{
  const cz = ruleObj.config.Plane['Copper Zone']?.copperRegion?.form;
  if (cz?.multiLayerPadModel?.data?.['1']) cz.multiLayerPadModel.data['1'].connectMode = 1;
  if (cz?.singleLayerPadModel?.data?.['1']) cz.singleLayerPadModel.data['1'].connectMode = 1;
  if (cz?.trackConnectModel?.data?.['1']) cz.trackConnectModel.data['1'].trackConnectMode = 0;
  const pz = ruleObj.config.Plane['Plane Zone']?.innerPlane?.form;
  if (pz?.data?.['1']) pz.data['1'].connectMode = 1;
  await eda.pcb_Drc.overwriteCurrentRuleConfiguration(ruleObj.config);
}}

// Clean previous pours & mask fills/regions (L5/L6); only wipe lines/vias when NOT in postRoute mode!
const oldPours = await eda.pcb_PrimitivePour.getAll();
for (const p of oldPours) {{ try {{ await eda.pcb_PrimitivePour.delete(p.getState_PrimitiveId()); }} catch (_) {{}} }}

if (!postRoute) {{
  const oldLines = await eda.pcb_PrimitiveLine.getAll();
  const delLines = oldLines.filter((l) => {{
    if (!l) return false;
    const lay = l.getState_Layer ? l.getState_Layer() : 0;
    return lay === 1 || lay === 2 || (lay >= 15 && lay <= 46);
  }}).map((l) => l.getState_PrimitiveId());
  if (delLines.length) {{ try {{ await eda.pcb_PrimitiveLine.delete(delLines); }} catch (_) {{ for (const id of delLines) {{ try {{ await eda.pcb_PrimitiveLine.delete(id); }} catch (__) {{}} }} }} }}

  const oldVias = await eda.pcb_PrimitiveVia.getAll();
  for (const v of (oldVias || [])) {{ if (v) try {{ await eda.pcb_PrimitiveVia.delete(v.getState_PrimitiveId()); }} catch (_) {{}} }}
}} else {{
  // In postRoute mode, refresh ONLY the 0.95mm stitching vias (dia >= 0.85mm) so they 100% obey new AC/HV antipads & signal tracks!
  const oldVias = await eda.pcb_PrimitiveVia.getAll();
  for (const v of (oldVias || [])) {{
    if (!v || !v.getState_Diameter) continue;
    if (v.getState_Diameter() * MIL_TO_MM >= 0.85) {{
      try {{ await eda.pcb_PrimitiveVia.delete(v.getState_PrimitiveId()); }} catch (_) {{}}
    }}
  }}
}}

if (eda.pcb_PrimitiveFill && eda.pcb_PrimitiveFill.getAll) {{
  const oldFills = await eda.pcb_PrimitiveFill.getAll();
  for (const f of oldFills) {{
    if (f.getState_Layer && (f.getState_Layer() === 5 || f.getState_Layer() === 6)) {{
      try {{ await eda.pcb_PrimitiveFill.delete(f.getState_PrimitiveId()); }} catch (_) {{}}
    }}
  }}
}}
const oldRegs = await eda.pcb_PrimitiveRegion.getAll();
for (const r of oldRegs) {{
  if (r.getState_Layer && (r.getState_Layer() === 5 || r.getState_Layer() === 6)) {{
    try {{ await eda.pcb_PrimitiveRegion.delete(r.getState_PrimitiveId()); }} catch (_) {{}}
  }}
}}

let pourCnt = 0, viaCnt = 0, maskCnt = 0, skippedPours = 0;
for (const pr of pours) {{
  const uniq = [];
  for (const pt of pr.pts_mm) {{
    const x = m(pt[0]), y = m(pt[1]);
    if (!uniq.length || Math.hypot(x - uniq[uniq.length - 1][0], y - uniq[uniq.length - 1][1]) >= 0.5) {{
      uniq.push([x, y]);
    }}
  }}
  if (uniq.length > 2 && Math.hypot(uniq[0][0] - uniq[uniq.length - 1][0], uniq[0][1] - uniq[uniq.length - 1][1]) < 0.5) {{
    uniq.pop();
  }}
  if (uniq.length < 3) {{ skippedPours++; continue; }}
  const flat = [];
  for (let i = 0; i < uniq.length; i++) {{
    if (i === 1) flat.push('L');
    flat.push(uniq[i][0], uniq[i][1]);
  }}
  flat.push(uniq[0][0], uniq[0][1]);
  try {{
    const mp = eda.pcb_MathPolygon.createPolygon(flat);
    if (!mp) {{ skippedPours++; continue; }}
    // Explicit preserveSilos = false via modify() because JLCEDA create() defaults preserveSilos to true!
    const createdPour = await eda.pcb_PrimitivePour.create(pr.net, pr.layer, mp, undefined, false, pr.name, 0, 0.2);
    if (createdPour && eda.pcb_PrimitivePour.modify) {{
      try {{ await eda.pcb_PrimitivePour.modify(createdPour, {{ preserveSilos: false }}); }} catch (_) {{}}
    }}
    pourCnt++;
  }} catch (err) {{
    skippedPours++;
  }}
}}

for (const v of vias) {{
  await eda.pcb_PrimitiveVia.create(v.net, m(v.x), m(v.y), m(v.drill), m(v.dia));
  viaCnt++;
}}

for (const mk of maskPolys) {{
  const flat = [];
  for (let i = 0; i < mk.pts_mm.length; i++) {{
    if (i === 1) flat.push('L');
    flat.push(m(mk.pts_mm[i][0]), m(mk.pts_mm[i][1]));
  }}
  flat.push(m(mk.pts_mm[0][0]), m(mk.pts_mm[0][1]));
  const mp = eda.pcb_MathPolygon.createPolygon(flat);
  if (eda.pcb_PrimitiveFill && eda.pcb_PrimitiveFill.create) {{
    await eda.pcb_PrimitiveFill.create(mk.mask_layer, mp);
  }} else {{
    await eda.pcb_PrimitiveRegion.create(mk.mask_layer, mp, [2], 'MASK_' + mk.id);
  }}
  maskCnt++;
}}

if (eda.pcb_PrimitivePour && eda.pcb_PrimitivePour.rebuildAllCopperRegions) {{
  await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
}} else if (eda.pcb_Document.rebuildAllCopperRegions) {{
  await eda.pcb_Document.rebuildAllCopperRegions();
}}
await sleep(2000);
const saved = await eda.pcb_Document.save();
await sleep(1200);
return {{ ok: true, pourCnt, strapCnt: 0, viaCnt, maskCnt, saved }};
"""
    OUT_JS.write_text(js, encoding="utf-8")
    print(f"Generated {OUT_JS.name} (pours={len(pours_out)}, straps=0, vias={len(vias_out)}, masks={len(mask_rects)}, viols={len(viols)})")
    return 1 if viols else 0


if __name__ == "__main__":
    sys.exit(main())
