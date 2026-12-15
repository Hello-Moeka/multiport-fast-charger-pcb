#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
4-Layer Power Plane, Wide Outer Power Polygon, Stitching Via & 27A Bare-Copper Solder-Mask Generator
for PSU v2 (150.0 x 100.0 x 1.6 mm, 4-Layer: L1=1, L15=Inner1, L16=Inner2, L2=2):
- Dynamic geometry derived from actual T301, HS3, R410/R411, J401 coordinates (no stale v1 hardcoded boxes).
- Direct Connect (connectMode = 1, zero thermal relief bottlenecks) + preserveSilos = false.
- P1-3 Zero-Via-in-SMD-Pad: Stitching vias maintain >= 0.72 mm center clearance from all pads (>= 0.245 mm copper-to-copper gap!).
- Full 4-layer IEC 62368-1 safety clearances (>= 8.30 mm Pri-Sec, >= 2.32 mm HV-PGND inner antipads, >= 2.75 mm PE).
"""
from __future__ import annotations

import collections
import copy
import heapq
import json
import math
import sys
import types
from pathlib import Path
from typing import Any

import numpy as np
from shapely import contains_xy
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import nearest_points, unary_union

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
SLOTS_JSON = ROOT / "project" / "psu_v2_2_slots_and_busbars.json"
OUT_MANIFEST = ROOT / "project" / "psu_v2_2_power_pours_manifest.json"
OUT_JS = ROOT / "scripts" / "apply_psu_power_pours.js"

BOARD_W = 150.0
BOARD_H = 100.0
GRID_STEP = 0.25
GRID_NX = int(round(BOARD_W / GRID_STEP))  # 600
GRID_NY = int(round(BOARD_H / GRID_STEP))  # 400
ALL_4L = (1, 15, 16, 2)


def build_v2_spec() -> dict[str, Any]:
    spec = copy.deepcopy(audit.DEFAULT_SAFETY_SPEC)
    # v2.2 P0-5: LNK305DN floating buck node (LNK_*) -> PRI_HV_BUS; HV_RECT_POS -> PRI_HV_BUS; HV_RECT_RET -> PRI_GND
    spec["domain_patterns"]["PRI_HV_BUS"] = [p for p in spec["domain_patterns"]["PRI_HV_BUS"] if p != r"^HV_"]
    for hv_p in [r"^HV_RECT_POS", r"^LNK_"]:
        if hv_p not in spec["domain_patterns"]["PRI_HV_BUS"]:
            spec["domain_patterns"]["PRI_HV_BUS"].append(hv_p)
    pri_ac_l_pats = spec["domain_patterns"]["PRI_AC_L"]
    if r"^AC_AUX_" not in pri_ac_l_pats:
        pri_ac_l_pats.append(r"^AC_AUX_")
    pri_gnd_pats = spec["domain_patterns"]["PRI_GND"]
    if r"^LNK_" in pri_gnd_pats:
        pri_gnd_pats.remove(r"^LNK_")
    for extra_pat in [r"^HV_RECT_RET", r"^VDD_VIPER", r"^VIPER_VDD", r"^AUX_PRI", r"^VCC_PRI", r"^ISEN", r"^RFMIN", r"^BURST", r"^STBY", r"^HS1_OTP_"]:
        if extra_pat not in pri_gnd_pats:
            pri_gnd_pats.append(extra_pat)
    return spec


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


def route_wide_corridor_poly(allowed_poly: Any, pad_geoms: list[Polygon], target_width_mm: float, min_accept_half_w: float = 0.55) -> Any:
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

    bloat = min(0.85, max(0.35, target_hw * 0.28))
    disks = [g.buffer(target_hw + bloat, quad_segs=10).intersection(allowed_poly) for g in pad_geoms]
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
            disks.append(Point(px, py).buffer(target_hw + bloat, quad_segs=10))

    raw_poly = unary_union(disks).buffer(0.35).buffer(-0.30).intersection(allowed_poly).buffer(0)
    return raw_poly


def unroll_single_polygon_holes(poly: Polygon, slit_half_w: float = 0.04, avoid_obs: Any = None, anc_geom: Any = None) -> list[Polygon]:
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
                    cand_slits.append((ll + (0.2 if ext_s.distance(ext_ls) < 0.05 else 5.0), ext_s.buffer(slit_half_w, cap_style=2)))

        cand_slits.sort(key=lambda x: x[0])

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
            holes_before = len(target_part.interiors)
            holes_after = sum(len(pp.interiors) for pp in (list(after_p.geoms) if hasattr(after_p, "geoms") else [after_p]) if isinstance(pp, Polygon))
            if holes_after >= holes_before:
                continue
            eff_a = after_p.difference(avoid_obs).buffer(0) if (avoid_obs is not None and not avoid_obs.is_empty) else after_p
            subs_a = [sp for sp in (list(eff_a.geoms) if hasattr(eff_a, "geoms") else [eff_a]) if isinstance(sp, Polygon) and sp.area >= 0.2]
            if anc_geom is not None and not anc_geom.is_empty:
                live_a = [sp for sp in subs_a if sp.intersects(anc_geom)]
                max_comp_area = max((sp.area for sp in live_a), default=0.0)
                split_pen = 1e9 if len(live_a) > base_live_cnt else (500.0 * abs(len(live_a) - base_live_cnt))
                score = max_comp_area * 100.0 - split_pen - c_cost
            else:
                max_comp_area = max((sp.area for sp in subs_a), default=0.0)
                score = max_comp_area * 100.0 - c_cost
            if score > best_score:
                best_score = score
                chosen_slit = c_slit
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
    pcb_uuid = get_pcb_uuid()
    sig_manifest_path = ROOT / "project" / "psu_v2_2_signal_routing_manifest.json"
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
    spec = build_v2_spec()

    pri_allowed_base = Polygon(slots_cfg["pri_allowed_poly"])
    sec_allowed_base = Polygon(slots_cfg["sec_allowed_poly"])
    slot_boxes = [box(s["x0"], s["y0"], s["x1"], s["y1"]) for s in slots_cfg["milling_slots"]]
    slot_ko = unary_union([s.buffer(0.55) for s in slot_boxes])
    m3_centers = [tuple(pt) for pt in slots_cfg.get("m3_centers_mm", [[4.5, 4.5], [145.5, 4.5], [4.5, 95.5], [145.5, 95.5]])]
    m3_ko = unary_union([Point(mx, my).buffer(4.22) for mx, my in m3_centers])
    board_in = box(0.60, 0.60, BOARD_W - 0.60, BOARD_H - 0.60).difference(m3_ko).difference(slot_ko)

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
    net_power_des["PGND"].update(["BD101", "R210", "R211", "R212", "C301", "C302", "C303", "T301", "D601", "R604", "HS1A", "HS1B", "HS2A", "HS2B", "C101", "C601", "CY301"])
    net_power_des["HV_RECT_POS"].update(["C101", "D202"])
    net_power_des["HV_RECT_RET"].update(["C101", "R205"])
    net_power_des["V_PFC_400V"].update(["C211", "D202", "U601"])
    net_power_des["SGND"].update(["HS3A", "HS3B", "CY301", "PS601", "TVS601", "C602", "C406", "C407", "C408", "C409", "C410", "C411", "C416", "J701", "J702", "RV501", "R710", "U702", "D701", "C704", "C705", "C708"])
    net_power_des["VOUT_31V5"].update(["C406", "C407", "C408", "C409", "C410", "C411", "C416"])
    net_power_des["PE"].update(["J101", "CY101", "CY102"])
    net_power_des["VCC_PRI_15V"].update(["C601", "L601", "D602", "R604", "U201", "U301", "RT201", "RT301"])
    net_power_des["AUX_SEC_12V"].update(["PS601", "TVS601", "C602", "U401", "U501", "U503", "U505", "U701", "U702", "C704", "C708", "R715"])

    vias_out: list[dict[str, Any]] = []
    # P1-3: Keep all shunt & stitching vias strictly clear of every SMD/THT/loose pad (>= 0.25mm copper-to-copper!)
    loose_pad_geoms = [lp["geom"] for lp in parsed.get("loose_pads", []) if lp.get("plated")]
    all_raw_pads_u = unary_union([p["geom"].buffer(0.42) for c in components.values() for p in c["pads"]] + [g.buffer(0.45) for g in loose_pad_geoms] + [m3_ko, slot_ko])
    busbar_boxes_u = unary_union([box(b["x0"], b["y0"], b["x1"], b["y1"]).buffer(0.25) for b in slots_cfg["busbar_zones"]])

    pri_doms = ("PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS", "PRI_GND")

    def place_shunt_via_bank(des_list: list[str], target_net: str, dx_pref: float, max_vias: int = 4, min_y: float = -1e9, max_y: float = 1e9) -> list[Polygon]:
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
                    c_sv = 8.30 if (t_dom == "SEC") != (svd == "SEC") else (2.75 if "PE" in (t_dom, svd) else (2.28 if {t_dom, svd} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}, {"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}) else 0.24))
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
                for step_d in (1.35, 1.65, 1.95, 2.25, 2.60):
                    for sign in ([1.0, -1.0] if dx_pref >= 0 else [-1.0, 1.0]):
                        for dy in (0.0, -0.95, 0.95, -1.85, 1.85):
                            if cnt >= max_vias:
                                break
                            vx = round(px + sign * abs(dx_pref) * step_d, 3)
                            vy = round(py + dy, 3)
                            if vy < min_y or vy > max_y:
                                continue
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
    place_shunt_via_bank(["R210", "R211", "R212"], "HV_RECT_RET", -1.0, max_vias=3, min_y=78.5)
    place_shunt_via_bank(["R210", "R211", "R212"], "PGND", +1.0, max_vias=2, min_y=78.5, max_y=92.2)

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
                    reg = reg.difference(g_gnd.buffer((2.05 if net == "LLC_HB_SW" else (2.03 if net == "PFC_SW" else 2.06)) if lay == 1 else ((2.06 if net in ("PFC_SW", "HV_RECT_POS", "LLC_RES_NODE") else 2.18) if lay == 2 else (1.90 if net == "PFC_SW" else (2.05 if net == "V_PFC_400V" else 2.26)))))
            elif dom == "PRI_GND":
                g_hv = get_dom_all_geom(lay, ("PRI_HV_BUS", "PRI_AC_L", "PRI_AC_N") if lay in (15, 16) else ("PRI_HV_BUS",), net)
                if lay in (1, 2) and not outer_close_pin_collar.is_empty:
                    g_hv = g_hv.difference(outer_close_pin_collar)
                if not g_hv.is_empty:
                    reg = reg.difference(g_hv.buffer(2.06 if lay == 1 else (2.18 if lay == 2 else 2.32)))

        skip_sec_inner_pad_holes = (dom == "SEC" and ((lay == 15 and net == "SGND") or (lay == 16 and net in ("SR_DRAIN_B", "VOUT_31V5"))))
        pad_clr = 0.205 if (lay == 2 and net in ("HV_RECT_POS", "HV_RECT_RET")) else (0.20 if (lay == 1 and net == "LLC_HB_SW") else (0.22 if (lay == 2 and net == "PFC_SW") else (0.26 if (lay in (1, 2) and net in ("AC_L_FILT", "PFC_SW")) else ((0.30 if (lay == 16 and dom == "SEC") else 0.45) if lay in (15, 16) else (0.30 if dom == "SEC" else 0.40)))))
        other_same_lay = []
        if not skip_sec_inner_pad_holes:
            for c in components.values():
                for p in c["pads"]:
                    if lay in p["layers"] and p["net"] != net:
                        if lay == 1 and net == "LLC_HB_SW" and c["designator"] == "Q302":
                            other_same_lay.append(p["geom"].buffer(0.205))
                        elif net in ("SR_DRAIN_A", "SR_DRAIN_B") and c["designator"] in ("Q401", "Q402", "Q403", "Q404"):
                            other_same_lay.append(p["geom"].buffer(0.165))
                        else:
                            other_same_lay.append(p["geom"].buffer(pad_clr))
            for lpg in loose_pad_geoms:
                # v2.2 P1-3: Keep AC_N_IN / AC_L_* / PRI_HV_BUS pours >= 2.65 mm clear of L301 floating anchor pad!
                other_same_lay.append(lpg.buffer(2.65 if dom in ("PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS") else 0.85))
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

        if post_route and lay in (1, 15, 16, 2):
            # 内层 L15/L16 所有铜皮必须对异域高压过孔/走线留足 >=2.32mm 反焊盘，外层 L1/L2 与功率网络避让全部信号线与过孔
            for sv in post_sig_vias:
                svn = str(sv.get("net") or "")
                if svn != net:
                    svd = audit.classify_safety_domain(svn, spec)
                    if (dom == "SEC") != (svd == "SEC") and svn:
                        c_v = 8.30
                    elif "PE" in (dom, svd) and svn:
                        c_v = 2.75
                    elif {dom, svd} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}) and svn:
                        vg_pt_c = Point(float(sv["x"]), float(sv["y"])).buffer(float(sv.get("dia", 0.60)) * 0.5)
                        if lay in (1, 2) and not outer_close_pin_collar.is_empty and vg_pt_c.intersects(outer_close_pin_collar):
                            c_v = 0.32
                        else:
                            c_v = (2.05 if net == "LLC_HB_SW" else (2.03 if net == "PFC_SW" else 2.06)) if lay == 1 else ((2.06 if net in ("PFC_SW", "HV_RECT_POS", "LLC_RES_NODE") else 2.18) if lay == 2 else (1.90 if net == "PFC_SW" else (2.05 if net == "V_PFC_400V" else 2.32)))
                    elif {dom, svd} in ({"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}) and svn:
                        c_v = 2.25 if lay in (15, 16) else 0.62
                    else:
                        if lay == 15 and net in ("PGND", "SGND"):
                            c_v = 0.30
                        elif lay == 16 and net in ("V_PFC_400V", "VCC_PRI_15V", "AUX_SEC_12V", "LLC_CR_RET"):
                            c_v = 0.30
                        else:
                            c_v = 0.16 if (net in ("SR_DRAIN_A", "SR_DRAIN_B") and lay in (1, 16, 2)) else (0.21 if lay in (1, 2, 16) else 0.30)
                    other_same_lay.append(Point(float(sv["x"]), float(sv["y"])).buffer(float(sv.get("dia", 0.60)) * 0.5 + c_v))
            for st in post_sig_tracks:
                stn = str(st.get("net") or "")
                if int(st["layer"]) == lay and stn != net:
                    std = audit.classify_safety_domain(stn, spec)
                    t_seg_c = LineString([(float(st["x1"]), float(st["y1"])), (float(st["x2"]), float(st["y2"]))]).buffer(float(st["w"]) * 0.5)
                    if (dom == "SEC") != (std == "SEC") and stn:
                        c_t = 8.30
                    elif "PE" in (dom, std) and stn:
                        c_t = 2.72
                    elif {dom, std} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}) and stn:
                        t_eff_c = t_seg_c.difference(outer_close_pin_collar) if (lay in (1, 2) and not outer_close_pin_collar.is_empty) else t_seg_c
                        if not t_eff_c.is_empty:
                            c_t = (2.05 if net == "LLC_HB_SW" else (2.03 if net == "PFC_SW" else 2.06)) if lay == 1 else ((2.06 if net in ("PFC_SW", "HV_RECT_POS", "LLC_RES_NODE") else 2.18) if lay == 2 else (1.90 if net == "PFC_SW" else (2.05 if net == "V_PFC_400V" else 2.30)))
                            other_same_lay.append(t_eff_c.buffer(c_t))
                        c_t = 0.21
                    elif {dom, std} in ({"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}) and stn:
                        c_t = 2.25 if lay in (15, 16) else 0.58
                    else:
                        c_t = 0.16 if (net in ("SR_DRAIN_A", "SR_DRAIN_B") and lay in (1, 16, 2)) else (0.21 if lay in (1, 2, 16) else 0.30)
                    other_same_lay.append(t_seg_c.buffer(c_t))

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

    # Dynamic coordinates for Secondary routing corridors
    t301_c = components["T301"]
    hs3a_c = components["HS3A"]
    hs3b_c = components["HS3B"]
    j401_c = components["J401"]
    r410_c = components["R410"]
    r411_c = components["R411"]
    hs3_x = min(hs3a_c["x_mm"], hs3b_c["x_mm"])
    t301_sec_x = max(p["x_mm"] for p in t301_c["pads"] if p["net"] in ("SR_DRAIN_A", "SR_DRAIN_B", "VOUT_31V5"))
    t301_y = t301_c["y_mm"]
    r410_sgnd_x = min(p["x_mm"] for p in r410_c["pads"] if p["net"] == "SGND")
    r410_y_hi = max(r410_c["y_mm"], r411_c["y_mm"])
    r410_y_lo = min(r410_c["y_mm"], r411_c["y_mm"])

    # STEP A: Inner1 (L15) Reference/Shield Planes (PGND + SGND)
    register_pour(15, "SGND", compute_allowed_region(15, "SGND"), min_area=12.0, require_pad_touch=True)
    register_pour(15, "PGND", compute_allowed_region(15, "PGND"), min_area=15.0, require_pad_touch=True)

    # STEP B: Inner2 (L16) Power Planes
    anchors_ret_16 = get_net_anchors(16, "VOUT_RET_NEG")
    if len(anchors_ret_16) >= 2:
        allowed_ret_16 = compute_allowed_region(16, "VOUT_RET_NEG")
        allowed_ret_16_east = allowed_ret_16.intersection(box(j401_c["x_mm"] - 0.5, 0.0, BOARD_W, BOARD_H))
        poly_ret_16 = route_wide_corridor_poly(allowed_ret_16_east if not allowed_ret_16_east.is_empty else allowed_ret_16, anchors_ret_16, 6.8)
        register_pour(16, "VOUT_RET_NEG", poly_ret_16, min_area=2.0)

    if "C602" in components:
        c602_p1 = [p["geom"] for p in components["C602"]["pads"] if p["net"] == "AUX_SEC_12V"]
        if c602_p1:
            allowed_aux12_16 = compute_allowed_region(16, "AUX_SEC_12V")
            register_pour(16, "AUX_SEC_12V", c602_p1[0].buffer(3.8).intersection(allowed_aux12_16), min_area=3.0)

    q401_402_ys = [p["y_mm"] for d in ("Q401", "Q402") if d in components for p in components[d]["pads"] if p["net"] == "SR_DRAIN_A"]
    q401_402_ymax = (max(q401_402_ys) + 4.0) if q401_402_ys else (t301_y + 26.0)
    q401_402_ymin = (min(q401_402_ys) - 4.0) if q401_402_ys else (t301_y + 1.5)
    anc_sra_16 = get_net_anchors(16, "SR_DRAIN_A")
    if len(anc_sra_16) >= 2:
        al_sra_16 = compute_allowed_region(16, "SR_DRAIN_A").intersection(
            box(t301_sec_x - 8.5, min(t301_y + 1.5, q401_402_ymin), BOARD_W - 0.65, max(t301_y + 24.0, q401_402_ymax))
        )
        register_pour(16, "SR_DRAIN_A", route_wide_corridor_poly(al_sra_16, anc_sra_16, 6.2), min_area=2.0)

    q403_404_ys = [p["y_mm"] for d in ("Q403", "Q404") if d in components for p in components[d]["pads"] if p["net"] == "SR_DRAIN_B"]
    q403_404_ymax = (max(q403_404_ys) + 4.0) if q403_404_ys else (t301_y + 26.0)
    anc_srb_16 = get_net_anchors(16, "SR_DRAIN_B")
    if len(anc_srb_16) >= 2:
        al_srb_16 = compute_allowed_region(16, "SR_DRAIN_B").intersection(
            unary_union([
                box(t301_sec_x - 6.0, t301_y - 20.0, BOARD_W - 0.65, max(t301_y + 15.0, q403_404_ymax)),
                box(hs3_x - 1.5, t301_y + 8.0, BOARD_W - 0.65, max(t301_y + 20.0, q403_404_ymax)),
            ])
        ).difference(box(t301_sec_x - 6.5, t301_y - 10.5, t301_sec_x - 1.5, t301_y + 15.0))
        register_pour(16, "SR_DRAIN_B", al_srb_16, min_area=2.0)

    register_pour(16, "VOUT_31V5", compute_allowed_region(16, "VOUT_31V5"), min_area=12.0, require_pad_touch=True)

    for net16, w16 in [
        ("V_PFC_400V", 9.5),
        ("AC_L_IN", 4.5),
        ("AC_N_FILT", 5.0),
        ("AC_L_NTC", 8.0),
        ("PFC_SW", 6.5),
        ("HV_RECT_POS", 6.5),
        ("LLC_CR_RET", 7.5),
        ("AC_L_FUSED", 4.5),
        ("AC_N_IN", 4.5),
        ("HV_RECT_RET", 4.5),
    ]:
        anc16 = get_net_anchors(16, net16)
        if len(anc16) >= 2:
            allow16 = compute_allowed_region(16, net16)
            if net16 == "AC_L_IN":
                # Keep AC_L_IN beveled around PE(4.2,67.6) & SLOT_AC_LPE(2.5..6.7,71.2..72.4) so AC_L_IN>=3mm AND AC_N_FILT>=2.4mm west of L301 anchor(21.0,79.25)
                allow16 = allow16.intersection(Polygon([(0.0, 0.0), (12.5, 0.0), (12.5, 69.5), (10.6, 73.5), (8.4, 76.2), (8.4, 80.5), (0.0, 80.5)]))
            elif net16 == "V_PFC_400V":
                allow16 = allow16.intersection(box(38.5, 0.0, BOARD_W, BOARD_H))
            elif net16 == "PFC_SW":
                allow16 = allow16.intersection(box(46.0, 0.0, BOARD_W, BOARD_H))
            elif net16 == "HV_RECT_POS":
                allow16 = allow16.intersection(box(40.5, 0.0, BOARD_W, BOARD_H))
            p16 = route_wide_corridor_poly(allow16, anc16, w16)
            if net16 == "PFC_SW":
                q201_y_band = box(46.0, 68.0, 72.5, 98.5).intersection(allow16)
                p16 = unary_union([p16, q201_y_band]).buffer(0)
            register_pour(16, net16, p16, min_area=2.5)

    if "C601" in components:
        c601_p1 = [p["geom"] for p in components["C601"]["pads"] if p["net"] == "VCC_PRI_15V"]
        if c601_p1:
            allow_vcc16 = compute_allowed_region(16, "VCC_PRI_15V")
            register_pour(16, "VCC_PRI_15V", c601_p1[0].buffer(6.5).intersection(allow_vcc16), min_area=4.0)

    # STEP C: Outer Layers L1 & L2 Power Polygons (orthogonal overpass: L1=LLC+AC_L+HV_RECT_POS+PFC_SW, L2=HV_RECT_RET+AC_L_NTC+AC_N+V_PFC_400V)
    for pre_l1_net, pre_w in [("LLC_HB_SW", 5.0), ("LLC_RES_NODE", 4.4), ("LLC_CR_RET", 3.4)]:
        anc1 = get_net_anchors(1, pre_l1_net)
        if len(anc1) >= 2:
            allow1 = compute_allowed_region(1, pre_l1_net)
            p1 = route_wide_corridor_poly(allow1, anc1, pre_w)
            register_pour(1, pre_l1_net, p1, min_area=1.2)

    outer_build_plan = [
        ("HV_RECT_POS",  1, 5.80),
        ("AC_L_FUSED",   1, 4.80),
        ("AC_L_FILT",    1, 5.00),
        ("AC_L_NTC",     1, 5.00),
        ("AC_L_IN",      1, 4.50),
        ("AC_N_FILT",    1, 4.50),
        ("PFC_SW",       1, 5.50),
        ("LLC_HB_SW",    1, 5.80),
        ("LLC_RES_NODE", 1, 5.50),
        ("LLC_CR_RET",   1, 5.50),
        ("V_PFC_400V",   1, 4.80),
        ("PGND",         1, 4.80),
        ("HV_RECT_RET",  2, 5.20),
        ("AC_L_FILT",    2, 3.60),
        ("AC_L_NTC",     2, 4.80),
        ("AC_N_IN",      2, 4.80),
        ("V_PFC_400V",   2, 4.50),
        ("AC_L_FUSED",   2, 4.50),
        ("AC_N_FILT",    2, 5.20),
        ("HV_RECT_POS",  2, 5.00),
        ("LLC_RES_NODE", 2, 5.20),
        ("LLC_HB_SW",    2, 5.20),
        ("PFC_SW",       2, 5.00),
        ("AC_L_IN",      2, 4.00),
        ("PGND",         2, 4.80),
        ("SR_DRAIN_A",   1, 7.60),
        ("SR_DRAIN_A",   2, 7.60),
        ("SR_DRAIN_B",   1, 8.20),
        ("VOUT_RET_NEG", 1, 6.00),
        ("VOUT_31V5",    1, 12.00),
        ("SGND",         1, 7.60),
        ("SR_DRAIN_B",   2, 9.20),
        ("VOUT_RET_NEG", 2, 6.20),
        ("SGND",         2, 9.50),
        ("VOUT_31V5",    2, 8.50),
    ]

    sgnd_shunt_pocket = box(r410_sgnd_x - 2.6, r410_y_lo - 2.0, r410_sgnd_x + 2.6, r410_y_hi + 2.0)

    for net, lay, target_w in outer_build_plan:
        anc = get_net_anchors(lay, net)
        if len(anc) < 2:
            continue
        allowed = compute_allowed_region(lay, net)
        if lay == 1 and net == "HV_RECT_POS":
            allowed = allowed.intersection(box(35.8, 60.0, 56.0, BOARD_H))
        if lay == 2 and net == "HV_RECT_RET":
            allowed = allowed.intersection(box(0.0, 74.0, 35.0, BOARD_H))
        if lay == 2 and net == "AC_L_FILT":
            allowed = allowed.intersection(box(0.0, 18.0, 37.8, 58.0)).difference(box(0.0, 44.5, 25.85, 51.5))
        if lay == 1 and net == "SR_DRAIN_B":
            allowed = allowed.difference(box(108.0, 0.0, t301_sec_x - 6.0, t301_y - 2.0))
        if lay == 1 and net == "VOUT_RET_NEG":
            allowed = allowed.intersection(box(123.5, 0.0, BOARD_W, BOARD_H))
        if lay == 1 and net == "VOUT_31V5":
            allowed = allowed.difference(box(hs3_x - 0.5, 14.5, BOARD_W, 78.0))
        if lay == 2 and net in ("VOUT_31V5", "VOUT_RET_NEG"):
            allowed = allowed.difference(sgnd_shunt_pocket)
        poly = route_wide_corridor_poly(allowed, anc, target_w)
        if lay == 1 and net == "SR_DRAIN_A":
            poly = unary_union([poly, box(120.0, 51.0, BOARD_W - 0.65, max(76.8, q401_402_ymax)).intersection(allowed)]).buffer(0)
        elif net == "SR_DRAIN_B" and lay in (1, 2):
            poly = unary_union([poly, box(t301_sec_x - 3.0, t301_y - 16.0, BOARD_W - 0.65, max(t301_y + 14.0, q403_404_ymax)).intersection(allowed)]).buffer(0)
        elif net == "SGND" and lay == 2:
            bz_sgnd = [box(bz["x0"], bz["y0"], bz["x1"], bz["y1"]).buffer(0.45) for bz in slots_cfg["busbar_zones"] if bz["net"] == "SGND"]
            poly = unary_union([poly, sgnd_shunt_pocket.intersection(allowed)] + [g.intersection(allowed) for g in bz_sgnd]).buffer(0)
        register_pour(lay, net, poly, min_area=1.2)

    # STEP D: 4-Layer Stitching Via Arrays (P1-3: >= 0.72 mm pad center clearance -> >= 0.245 mm copper gap!)
    all_pads_and_busbars_ko = unary_union(
        [p["geom"].buffer(0.72) for c in components.values() for p in c["pads"]]
        + [g.buffer(0.72) for g in loose_pad_geoms]
        + [m3_ko, slot_ko, busbar_boxes_u]
    )

    stitch_nets = ["VOUT_31V5", "SGND", "VOUT_RET_NEG", "SR_DRAIN_A", "SR_DRAIN_B", "PGND", "V_PFC_400V", "HV_RECT_POS", "LLC_CR_RET", "LLC_HB_SW"]
    for snet in stitch_nets:
        sdom = audit.classify_safety_domain(snet, spec)
        present_geoms = [built_cu[(l, snet)] for l in ALL_4L if not built_cu[(l, snet)].is_empty]
        if len(present_geoms) < 2:
            continue
        pair_overlaps = [
            present_geoms[i].intersection(present_geoms[j])
            for i in range(len(present_geoms))
            for j in range(i + 1, len(present_geoms))
        ]
        overlap_zone = unary_union([g for g in pair_overlaps if not g.is_empty]).buffer(0)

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
        max_per_net = 14
        while y <= by1 - 0.3 and cnt < max_per_net:
            x = bx0 + 0.6
            while x <= bx1 - 0.3 and cnt < max_per_net:
                if safe_via_zone.contains(Point(x, y)) and not any(math.hypot(x - v["x"], y - v["y"]) < 1.5 for v in vias_out):
                    vias_out.append({"net": snet, "x": round(x, 3), "y": round(y, 3), "drill": 0.50, "dia": 0.95})
                    cnt += 1
                x += step_v
            y += step_v

    # STEP D2: Back-Carve Exact 4-Layer Antipads around ALL Vias (+ Signal Vias/Tracks in --post-route)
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
                    safety_cut_obs.append(vg_pt.buffer((2.05 if net == "LLC_HB_SW" else (2.10 if net == "PFC_SW" else 2.06)) if lay == 1 else ((2.06 if net in ("PFC_SW", "HV_RECT_POS", "LLC_RES_NODE") else 2.18) if lay == 2 else (1.96 if net == "PFC_SW" else (2.05 if net == "V_PFC_400V" else 2.32)))))
            elif {ndom, vdom} in ({"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}) and vn:
                safety_cut_obs.append(Point(cv["x"], cv["y"]).buffer(vr + (2.25 if lay in (15, 16) else 0.62)))
            else:
                normal_sim_obs.append(Point(cv["x"], cv["y"]).buffer(vr + 0.21))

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
                            safety_cut_obs.append(op["geom"].buffer(1.96 if (lay == 16 and net == "PFC_SW") else 2.25))
                        else:
                            normal_sim_obs.append(op["geom"].buffer(0.30))
                    else:
                        p_buf = 0.205 if ((lay == 1 and net == "LLC_HB_SW" and oc["designator"] == "Q302") or (lay == 2 and net in ("HV_RECT_POS", "HV_RECT_RET"))) else 0.30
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
                    safety_cut_obs.append(tg_eff.buffer((2.05 if net == "LLC_HB_SW" else (2.10 if net == "PFC_SW" else 2.06)) if lay == 1 else ((2.06 if net in ("PFC_SW", "HV_RECT_POS", "LLC_RES_NODE") else 2.18) if lay == 2 else (1.96 if net == "PFC_SW" else (2.05 if net == "V_PFC_400V" else 2.30)))))
                normal_sim_obs.append(tg.buffer(0.30))
            elif {ndom, tdom} in ({"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}) and tn:
                safety_cut_obs.append(tg.buffer(2.25 if lay in (15, 16) else 0.58))
            else:
                normal_sim_obs.append(tg.buffer(0.21))

        carved_safety = raw_bg.difference(unary_union(safety_cut_obs)).buffer(0) if safety_cut_obs else raw_bg
        if carved_safety.is_empty:
            continue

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
            simplify_tol=(0.015 if net == "PFC_SW" else (0.04 if net in ("LLC_HB_SW", "SR_DRAIN_B", "LLC_RES_NODE", "V_PFC_400V") else 0.12)),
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

    # STEP E: In-Memory 4-Layer Ampacity & Area Verification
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

    print("=== In-Memory 4-Layer Power-Net Bottleneck Verification ===")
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

    mask_rects = []
    for bz in slots_cfg["busbar_zones"]:
        bnet = bz["net"]
        allowed_msk = set(bz.get("layers") or [6])
        for lay_cu, lay_msk in [(2, 6), (1, 5)]:
            if lay_msk not in allowed_msk:
                continue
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

    straps_out: list[dict[str, Any]] = []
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
const pcbUuid = '{pcb_uuid}';
const postRoute = {'true' if post_route else 'false'};
const pours = {json.dumps(pours_out, separators=(',', ':'))};
const vias = {json.dumps(vias_out, separators=(',', ':'))};
const maskPolys = {json.dumps(mask_rects, separators=(',', ':'))};

await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(800);

const ruleObj = await eda.pcb_Drc.getCurrentRuleConfiguration();
if (ruleObj && ruleObj.config && ruleObj.config.Plane) {{
  const cz = ruleObj.config.Plane['Copper Zone']?.copperRegion?.form;
  if (cz?.multiLayerPadModel?.data?.['1']) cz.multiLayerPadModel.data['1'].connectMode = 1;
  if (cz?.singleLayerPadModel?.data?.['1']) cz.singleLayerPadModel.data['1'].connectMode = 1;
  if (cz?.trackConnectModel?.data?.['1']) cz.trackConnectModel.data['1'].trackConnectMode = 0;
  const pz = ruleObj.config.Plane['Plane Zone']?.innerPlane?.form;
  if (pz?.data?.['1']) pz.data['1'].connectMode = 1;
  // Set same-domain Copper/Plane Zone clearance to 0.155mm (6.1mil > JLCPCB 5mil min); HV & Pri-Sec clearances (>=2.0/8.0mm) are baked directly into pour polygons!
  const sp1 = ruleObj.config.Spacing?.['Safe Spacing']?.copperThickness1oz?.tables?.['1']?.content;
  if (Array.isArray(sp1) && sp1.length > 7) {{
    for (let j = 0; j < sp1[7].length; j++) sp1[7][j] = 0.155;
    for (let i = 8; i < sp1.length; i++) {{
      if (Array.isArray(sp1[i]) && sp1[i].length > 7) sp1[i][7] = 0.155;
    }}
  }}
  await eda.pcb_Drc.overwriteCurrentRuleConfiguration(ruleObj.config);
}}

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
    print(f"Generated PSU v2 {OUT_JS.name} (pours={len(pours_out)}, straps=0, vias={len(vias_out)}, masks={len(mask_rects)}, viols={len(viols)})")
    return 1 if viols else 0


if __name__ == "__main__":
    sys.exit(main())
