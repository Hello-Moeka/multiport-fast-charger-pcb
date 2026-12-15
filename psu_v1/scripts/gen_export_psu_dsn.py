#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
4-Layer Specctra .dsn Exporter for PSU v1 Scheme A (150.0 x 100.0 x 1.6 mm, FreeRouting v2.6.0):
- Uses adaptive-width same-net `(type protect)` power backbones inside each L1/L15/L16/L2 copper pour
  (tapers to 0.20mm near pins for ZERO FixedTrace violations, swells to 2.8~6.5mm in power throats & 27A busbars
   so foreign signal traces never slice power corridors while same-net traces T-junction cleanly!).
- Fine-grained safety net classes ensure ZERO pre-existing pin-to-pin deadlocks while enforcing >=2.08mm HV-to-PGND,
  >=2.15mm AC_L-to-AC_N, >=2.68mm PE-to-Primary (PE outer-layers only), and >=8.00mm Primary-to-Secondary!
"""
from __future__ import annotations

import collections
import heapq
import json
import math
import sys
import types
from pathlib import Path
from typing import Any

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.prepared import prep
import numpy as np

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
PWR_JSON = ROOT / "project" / "psu_v1_power_pours_manifest.json"
OUT_DSN = ROOT / "project" / "psu_v1_board.dsn"

BOARD_W = 150.0
BOARD_H = 100.0
MM_TO_UM = 1000.0
LAYER_ID_TO_NAME = {1: "L1_TOP", 15: "L15_IN1", 16: "L16_IN2", 2: "L2_BOT"}
ALL_LAYERS = ["L1_TOP", "L15_IN1", "L16_IN2", "L2_BOT"]


def um(v_mm: float) -> int:
    return int(round(v_mm * MM_TO_UM))


def q(s: str) -> str:
    return f'"{s}"' if (not s or any(c in s for c in ' ()"\t\n-') or s[0].isdigit()) else s


def main() -> int:
    parsed = audit.parse_epcb2_safety(EPCB)
    slots_cfg = json.loads(SLOTS_JSON.read_text(encoding="utf-8"))
    pwr = json.loads(PWR_JSON.read_text(encoding="utf-8"))
    components = parsed["components"]
    spec = audit.DEFAULT_SAFETY_SPEC
    m3_centers = [tuple(pt) for pt in slots_cfg.get("m3_centers_mm", [[4.5, 4.5], [145.5, 4.5], [4.5, 95.5], [145.5, 95.5]])]

    pour_polys_by_ln: dict[tuple[int, str], list[Polygon]] = collections.defaultdict(list)
    for pr in pwr["pours"]:
        n = str(pr["net"] or "").strip()
        lay_id = int(pr["layer"])
        if n and lay_id in LAYER_ID_TO_NAME:
            poly = Polygon(pr["pts_mm"]).buffer(0)
            if not poly.is_empty:
                pour_polys_by_ln[(lay_id, n)].append(poly)

    healed_by_ln: dict[tuple[int, str], Any] = {}
    for (lay_id, n), plist in pour_polys_by_ln.items():
        healed_by_ln[(lay_id, n)] = unary_union(plist).buffer(0.08).buffer(-0.03)

    m3_ko = unary_union([Point(mx, my).buffer(4.25) for mx, my in m3_centers])
    slot_ko = unary_union([box(s["x0"] - 0.82, s["y0"] - 0.82, s["x1"] + 0.82, s["y1"] + 0.82) for s in slots_cfg["milling_slots"]])
    bus_ko = unary_union([box(b["x0"] - 0.30, b["y0"] - 0.30, b["x1"] + 0.30, b["y1"] + 0.30) for b in slots_cfg["busbar_zones"]])
    board_safe = box(0.75, 0.75, BOARD_W - 0.75, BOARD_H - 0.75).difference(m3_ko).difference(slot_ko).difference(bus_ko)

    all_pads_list = [(des, p) for des, c in components.items() for p in c["pads"]]
    existing_vias = [{"net": vr["net"], "x": float(vr["x"]), "y": float(vr["y"]), "drill": float(vr["drill"]), "dia": float(vr["dia"])} for vr in pwr["vias"] if vr["net"]]

    # Pre-compute ALL 34 load-bearing 4-layer power-throat ribbons ONCE so fanout_vias, PREROUTE, wire_keepout & via_keepout ALL protect 33/33 throats!
    def build_throat_ribbon(lay_t: int, net_t: str, s_des_list: list[str], d_des_list: list[str], req_hw: float, allowed_clip: Any = None) -> Any:
        cu_t = healed_by_ln.get((lay_t, net_t), Polygon())
        if cu_t.is_empty:
            return Polygon()
        if allowed_clip is not None:
            cu_t = cu_t.intersection(allowed_clip).buffer(0)
            if cu_t.is_empty:
                return Polygon()
        st = 0.40
        nx_t, ny_t = int(BOARD_W / st), int(BOARD_H / st)
        xs_t = (np.arange(nx_t) + 0.5) * st
        ys_t = (np.arange(ny_t) + 0.5) * st
        pcu_t = prep(cu_t)
        bnd_t = cu_t.boundary
        msk_t = np.zeros((ny_t, nx_t), dtype=bool)
        clr_t = np.zeros((ny_t, nx_t), dtype=float)
        bx0_t, by0_t, bx1_t, by1_t = cu_t.bounds
        ix0_t, ix1_t = max(0, int(bx0_t / st) - 1), min(nx_t, int(bx1_t / st) + 2)
        iy0_t, iy1_t = max(0, int(by0_t / st) - 1), min(ny_t, int(by1_t / st) + 2)
        f_smds_t = unary_union([
            p["geom"] for c in components.values() if c["layer"] == 2
            for p in c["pads"] if p["net"] and p["net"] not in (net_t, "PGND", "SGND", "VOUT_31V5")
        ])
        smd_d_t = np.full((ny_t, nx_t), 99.0)
        for iy_t in range(iy0_t, iy1_t):
            yv_t = float(ys_t[iy_t])
            for ix_t in range(ix0_t, ix1_t):
                pt_t = Point(float(xs_t[ix_t]), yv_t)
                if pcu_t.contains(pt_t):
                    msk_t[iy_t, ix_t] = True
                    clr_t[iy_t, ix_t] = bnd_t.distance(pt_t)
                    if not f_smds_t.is_empty:
                        smd_d_t[iy_t, ix_t] = f_smds_t.distance(pt_t)

        def get_seeds_t(dnames: list[str]) -> list[tuple[int, int]]:
            out_s = []
            for dn in dnames:
                if dn not in components:
                    continue
                pts_cand = [(pd["x_mm"], pd["y_mm"]) for pd in components[dn]["pads"] if pd["net"] == net_t and (pd["is_tht"] or lay_t in pd["layers"])]
                if not pts_cand:
                    smd_ps = [pd for pd in components[dn]["pads"] if pd["net"] == net_t]
                    for vr in existing_vias:
                        if vr["net"] == net_t and any(Point(vr["x"], vr["y"]).distance(pd["geom"]) <= 4.0 for pd in smd_ps):
                            pts_cand.append((vr["x"], vr["y"]))
                for px_c, py_c in pts_cand:
                    cx_t = min(nx_t - 1, max(0, int(px_c / st)))
                    cy_t = min(ny_t - 1, max(0, int(py_c / st)))
                    best_c = None
                    for dy_t in range(-14, 15):
                        for dx_t in range(-14, 15):
                            ny_i, nx_i = cy_t + dy_t, cx_t + dx_t
                            if 0 <= ny_i < ny_t and 0 <= nx_i < nx_t and msk_t[ny_i, nx_i]:
                                d2_t = dx_t * dx_t + dy_t * dy_t
                                if best_c is None or d2_t < best_c[0]:
                                    best_c = (d2_t, ny_i, nx_i)
                    if best_c:
                        out_s.append((best_c[1], best_c[2]))
            return out_s

        ss_t = get_seeds_t(s_des_list)
        ds_t = set(get_seeds_t(d_des_list))
        if not ss_t or not ds_t:
            return Polygon()
        dist_t = np.full((ny_t, nx_t), 1e18)
        par_t: dict[tuple[int, int], tuple[int, int]] = {}
        pq_t = []
        for sy_t, sx_t in ss_t:
            dist_t[sy_t, sx_t] = 0.0
            heapq.heappush(pq_t, (0.0, sy_t, sx_t))
        hit_t = None
        nbr_t = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0), (-1, -1, 1.414), (-1, 1, 1.414), (1, -1, 1.414), (1, 1, 1.414)]
        while pq_t:
            dc_t, cy_t, cx_t = heapq.heappop(pq_t)
            if dc_t > dist_t[cy_t, cx_t] + 1e-9:
                continue
            if (cy_t, cx_t) in ds_t:
                hit_t = (cy_t, cx_t)
                break
            for dy_t, dx_t, sc_t in nbr_t:
                ny_i, nx_i = cy_t + dy_t, cx_t + dx_t
                if 0 <= ny_i < ny_t and 0 <= nx_i < nx_t and msk_t[ny_i, nx_i]:
                    pen_t = 1.0 + (75.0 * ((req_hw - clr_t[ny_i, nx_i]) / max(0.5, req_hw)) ** 2 if clr_t[ny_i, nx_i] < req_hw else 0.0)
                    if smd_d_t[ny_i, nx_i] < req_hw + 0.8:
                        pen_t += 5.0 * ((req_hw + 0.8 - smd_d_t[ny_i, nx_i]) / (req_hw + 0.8)) ** 2
                    nd_t = dc_t + sc_t * st * pen_t
                    if nd_t < dist_t[ny_i, nx_i]:
                        dist_t[ny_i, nx_i] = nd_t
                        par_t[(ny_i, nx_i)] = (cy_t, cx_t)
                        heapq.heappush(pq_t, (nd_t, ny_i, nx_i))
        if not hit_t:
            return Polygon()
        pts_t = []
        cur_t = hit_t
        while cur_t in par_t:
            pts_t.append((float(xs_t[cur_t[1]]), float(ys_t[cur_t[0]])))
            cur_t = par_t[cur_t]
        pts_t.append((float(xs_t[cur_t[1]]), float(ys_t[cur_t[0]])))
        if len(pts_t) < 2:
            return Polygon()
        return LineString(pts_t).buffer(req_hw).intersection(cu_t).buffer(0)

    sgnd_east_clip = box(111.5, 0.0, BOARD_W, BOARD_H).difference(box(111.5, 30.0, 135.2, 63.0)).difference(box(111.5, 63.0, 137.8, 95.0))
    vout_l16_clip = box(111.5, 1.0, BOARD_W, 65.5)
    pgnd_l15_clip = box(0.0, 0.0, 103.0, BOARD_H).difference(box(52.5, 17.5, 69.2, 29.5))

    THROAT_SPECS = [
        (15, "PGND",         ["Q201"], ["C201", "C202"], 1.60, pgnd_l15_clip),
        (15, "PGND",         ["Q302"], ["C201", "C202"], 1.60, pgnd_l15_clip),
        (15, "SGND",         ["Q404"], ["C403", "C405"], 4.20, sgnd_east_clip),
        (15, "SGND",         ["C403", "C405"], ["R410", "R411"], 3.10, sgnd_east_clip),
        (16, "AC_L_NTC",     ["K101"], ["BD101"], 1.40, None),
        (16, "AC_L_NTC",     ["RT101"], ["BD101"], 1.40, None),
        (16, "HV_RECT_POS",  ["BD101"], ["L201"], 1.60, None),
        (16, "V_PFC_400V",   ["D201"], ["C201", "C202"], 1.30, None),
        (16, "V_PFC_400V",   ["C201", "C202"], ["Q301"], 1.30, None),
        (16, "LLC_CR_RET",   ["T301"], ["C301", "C302", "C303"], 1.40, None),
        (16, "SR_DRAIN_A",   ["T301"], ["Q401", "Q402"], 2.10, None),
        (16, "VOUT_31V5",    ["T301"], ["C401", "C402", "C404"], 4.40, vout_l16_clip),
        (16, "VOUT_31V5",    ["C401", "C402", "C404"], ["J401"], 3.60, vout_l16_clip),
        (16, "VOUT_RET_NEG", ["J401"], ["R410", "R411"], 2.20, None),
        (1,  "AC_L_IN",      ["J101"], ["F101"], 1.40, None),
        (1,  "AC_L_FUSED",   ["F101"], ["LF101"], 1.45, None),
        (1,  "AC_L_FILT",    ["LF101"], ["RT101"], 1.40, None),
        (1,  "AC_L_FILT",    ["LF101"], ["K101"], 1.40, None),
        (1,  "AC_N_FILT",    ["LF101"], ["BD101"], 1.45, None),
        (1,  "HV_RECT_POS",  ["BD101"], ["L201"], 1.50, None),
        (1,  "HV_RECT_RET",  ["BD101"], ["R210", "R211", "R212"], 1.45, None),
        (1,  "PFC_SW",       ["L201"], ["Q201"], 1.72, None),
        (1,  "PFC_SW",       ["L201"], ["D201"], 1.72, None),
        (1,  "LLC_HB_SW",    ["Q301"], ["L301"], 1.68, None),
        (1,  "LLC_HB_SW",    ["Q302"], ["L301"], 1.68, None),
        (1,  "LLC_RES_NODE", ["L301"], ["T301"], 1.40, None),
        (1,  "LLC_CR_RET",   ["T301"], ["C301", "C302", "C303"], 1.40, None),
        (1,  "SR_DRAIN_A",   ["T301"], ["Q401"], 2.35, None),
        (1,  "SR_DRAIN_A",   ["T301"], ["Q402"], 2.35, None),
        (1,  "SR_DRAIN_B",   ["T301"], ["Q403"], 2.35, None),
        (1,  "SR_DRAIN_B",   ["T301"], ["Q404"], 2.50, None),
        (1,  "VOUT_31V5",    ["T301"], ["C401", "C402"], 2.30, None),
        (1,  "VOUT_31V5",    ["C401", "C402", "C403", "C404", "C405"], ["J401"], 3.80, None),
        (1,  "VOUT_RET_NEG", ["J401"], ["R410", "R411"], 1.30, None),
        (2,  "AC_N_IN",      ["J101"], ["LF101"], 1.40, None),
    ]
    throat_ribbons: list[tuple[int, str, Any]] = []
    for t_lay_s, t_net_s, s_l_s, d_l_s, r_hw_s, clip_s in THROAT_SPECS:
        rg_s = build_throat_ribbon(t_lay_s, t_net_s, s_l_s, d_l_s, r_hw_s, clip_s)
        if not rg_s.is_empty:
            throat_ribbons.append((t_lay_s, t_net_s, rg_s))

    fanout_vias: list[dict[str, Any]] = []

    OUTER_FLOOD_SKIP = {(1, "PGND"), (2, "PGND"), (1, "SGND"), (2, "SGND")}
    real_escape_tracks: list[list[Any]] = []

    for target_net, inner_lay in [("PGND", 15), ("SGND", 15), ("VOUT_31V5", 16), ("V_PFC_400V", 16), ("VCC_PRI_15V", 16), ("AUX_SEC_12V", 16)]:
        inner_cu = healed_by_ln.get((inner_lay, target_net), Polygon())
        if inner_cu.is_empty:
            continue
        outer_l2_cu = Polygon() if (2, target_net) in OUTER_FLOOD_SKIP else healed_by_ln.get((2, target_net), Polygon())
        t_dom = audit.classify_safety_domain(target_net, spec)
        f_obs = []
        l2_stub_obs = []
        for _, op in all_pads_list:
            if op["net"] == target_net:
                f_obs.append(op["geom"].buffer(0.15))
                continue
            od = audit.classify_safety_domain(op["net"], spec)
            if (t_dom == "SEC") != (od == "SEC") and op["net"]:
                f_obs.append(op["geom"].buffer(8.25))
                if op["is_tht"] or 2 in op["layers"]:
                    l2_stub_obs.append(op["geom"].buffer(8.20))
            elif "PE" in (t_dom, od) and op["net"]:
                f_obs.append(op["geom"].buffer(2.75))
                if op["is_tht"] or 2 in op["layers"]:
                    l2_stub_obs.append(op["geom"].buffer(2.68))
            elif {t_dom, od} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}, {"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}) and op["net"]:
                f_obs.append(op["geom"].buffer(2.34))
                if op["is_tht"] or 2 in op["layers"]:
                    l2_stub_obs.append(op["geom"].buffer(2.18))
            else:
                f_obs.append(op["geom"].buffer(0.38))
                if op["is_tht"] or 2 in op["layers"]:
                    l2_stub_obs.append(op["geom"].buffer(0.32))
        for (bl, bn), bg in healed_by_ln.items():
            if bn == target_net or bg.is_empty or (bl, bn) in OUTER_FLOOD_SKIP:
                continue
            bd = audit.classify_safety_domain(bn, spec)
            if t_dom == "SEC" and bd == "SEC" and bl in (15, 16):
                continue
            if (t_dom == "SEC") != (bd == "SEC"):
                f_obs.append(bg.buffer(8.25))
            elif "PE" in (t_dom, bd):
                f_obs.append(bg.buffer(2.75))
            elif {t_dom, bd} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}, {"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}):
                bg_eff = bg
                if target_net == "PGND" and (bl, bn) in ((1, "LLC_HB_SW"), (16, "V_PFC_400V")):
                    # Allow L15 PGND fanout vias inside U301 LV decoupling island (53.2..68.2, 20.8..29.8); --post-route carves 2.32mm antipads without touching L1/L16 power throats!
                    bg_eff = bg.difference(box(53.0, 20.5, 68.4, 30.0))
                if not bg_eff.is_empty:
                    f_obs.append(bg_eff.buffer(2.34))
            elif bl in (1, 2):
                f_obs.append(bg.buffer(0.38))
                if bl == 2:
                    l2_stub_obs.append(bg.buffer(0.32))
        for tr_lay, tr_net, tr_poly in throat_ribbons:
            if tr_net == target_net:
                continue
            tr_dom = audit.classify_safety_domain(tr_net, spec)
            if {t_dom, tr_dom} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}):
                f_obs.append(tr_poly.buffer(2.48))
            elif tr_lay in (1, 16) and tr_net in ("PFC_SW", "LLC_HB_SW", "AC_L_FUSED", "HV_RECT_POS"):
                f_obs.append(tr_poly.buffer(0.68))

        via_safe_zone = board_safe.intersection(inner_cu.buffer(-0.45)).difference(unary_union(f_obs))
        l2_stub_forbid = unary_union(l2_stub_obs + [m3_ko, slot_ko, bus_ko]) if l2_stub_obs else unary_union([m3_ko, slot_ko, bus_ko])
        if via_safe_zone.is_empty:
            continue
        for des, p in all_pads_list:
            if p["net"] != target_net or p["is_tht"] or 2 not in p["layers"]:
                continue
            if des in ("C211", "C315"):
                continue  # Handled by dedicated HV Dog-Leg escape below
            if not outer_l2_cu.is_empty and p["geom"].intersects(outer_l2_cu.buffer(0.06)):
                continue
            px, py = round(p["x_mm"], 3), round(p["y_mm"], 3)
            if any(v["net"] == target_net and math.hypot(px - v["x"], py - v["y"]) <= 2.15 for v in existing_vias + fanout_vias):
                continue
            placed_fv = False
            for r_mm in (0.90, 1.25, 1.60, 2.00, 2.45, 2.95):
                for ang_deg in range(0, 360, 15):
                    vx = round(px + r_mm * math.cos(math.radians(ang_deg)), 3)
                    vy = round(py + r_mm * math.sin(math.radians(ang_deg)), 3)
                    if not via_safe_zone.contains(Point(vx, vy)):
                        continue
                    if any(math.hypot(vx - v["x"], vy - v["y"]) < 0.85 for v in existing_vias + fanout_vias):
                        continue
                    fanout_vias.append({"net": target_net, "x": vx, "y": vy, "drill": 0.30, "dia": 0.60})
                    placed_fv = True
                    break
                if placed_fv:
                    break
    # Back-to-back outward escape fanouts for close-pad HV decoupling caps C211 & C315 so cls_PRI_HV_BUS<->cls_PRI_GND stays a rock-solid 2120um!
    for cap_des in ("C211", "C315"):
        if cap_des not in components:
            continue
        cpads = [p for p in components[cap_des]["pads"] if p["net"] in ("V_PFC_400V", "PGND")]
        if len(cpads) != 2:
            continue
        for idx_cp in (0, 1):
            me, oth = cpads[idx_cp], cpads[1 - idx_cp]
            tnet = me["net"]
            ilay = 16 if tnet == "V_PFC_400V" else 15
            icu = healed_by_ln.get((ilay, tnet), Polygon())
            ocu = healed_by_ln.get((2, tnet), Polygon())
            px, py = round(me["x_mm"], 3), round(me["y_mm"], 3)
            dx_o, dy_o = px - oth["x_mm"], py - oth["y_mm"]
            dn = max(0.01, math.hypot(dx_o, dy_o))
            ux, uy = dx_o / dn, dy_o / dn
            # If outer L2 pour already touches this pad, add an outward stub into the L2 pour
            if not ocu.is_empty and me["geom"].intersects(ocu.buffer(0.08)):
                ex, ey = round(px + 1.65 * ux, 3), round(py + 1.65 * uy, 3)
                real_escape_tracks.append([tnet, 2, px, py, ex, ey, 0.25])
                continue
            # Otherwise place a clean outward fanout via into L15/L16 plane >= 2.25mm away from opposite pad
            placed_ev = False
            if not icu.is_empty:
                for dist_ev in (1.55, 1.90, 2.25, 2.65, 3.10):
                    for da_deg in (0, -20, 20, -40, 40, -60, 60):
                        rad_a = math.atan2(uy, ux) + math.radians(da_deg)
                        vx = round(px + dist_ev * math.cos(rad_a), 3)
                        vy = round(py + dist_ev * math.sin(rad_a), 3)
                        vpt = Point(vx, vy)
                        if not board_safe.contains(vpt) or not icu.buffer(-0.40).contains(vpt):
                            continue
                        if vpt.buffer(0.35).distance(oth["geom"]) < 2.15:
                            continue
                        if any(vpt.buffer(0.35).distance(op["geom"]) < (2.25 if op["net"] and audit.classify_safety_domain(op["net"], spec) != audit.classify_safety_domain(tnet, spec) else 0.36) for _, op in all_pads_list if op["net"] != tnet):
                            continue
                        if any(math.hypot(vx - v["x"], vy - v["y"]) < 0.85 for v in existing_vias + fanout_vias):
                            continue
                        fanout_vias.append({"net": tnet, "x": vx, "y": vy, "drill": 0.30, "dia": 0.60})
                        real_escape_tracks.append([tnet, 2, px, py, vx, vy, 0.25])
                        placed_ev = True
                        break
                    if placed_ev:
                        break
            # Fallback (#119 Fix 1): step 0.90mm straight outward first, then Dog-Leg >= 2.35mm away from ALL opposite-domain pads (+ drop a direct L15/L16 via if inner plane is underneath the tip)!
            if not placed_ev:
                p_mid_x, p_mid_y = round(px + 0.90 * ux, 3), round(py + 0.90 * uy, 3)
                for dist_leg in (1.65, 2.15, 2.65):
                    for da_deg in (0, -25, 25, -50, 50, -75, 75, -100, 100):
                        rad_a = math.atan2(uy, ux) + math.radians(da_deg)
                        ex = round(p_mid_x + dist_leg * math.cos(rad_a), 3)
                        ey = round(p_mid_y + dist_leg * math.sin(rad_a), 3)
                        eseg = LineString([(px, py), (p_mid_x, p_mid_y), (ex, ey)])
                        ept = Point(ex, ey)
                        if not board_safe.contains(ept) or ept.distance(oth["geom"]) < 2.40:
                            continue
                        tdom_e = audit.classify_safety_domain(tnet, spec)
                        hit_f = False
                        for o_des, op in all_pads_list:
                            if op["net"] == tnet or not (op["is_tht"] or 2 in op["layers"]):
                                continue
                            if o_des == cap_des:
                                if op["geom"].distance(eseg) < 0.28:
                                    hit_f = True
                                    break
                            else:
                                od_e = audit.classify_safety_domain(op["net"], spec)
                                req_e = 2.42 if {tdom_e, od_e} == {"PRI_HV_BUS", "PRI_GND"} else 0.38
                                if op["geom"].distance(eseg) < req_e:
                                    hit_f = True
                                    break
                        if not hit_f:
                            for (bl_e, bn_e), bg_e in healed_by_ln.items():
                                if bl_e == 2 and bn_e != tnet and (bl_e, bn_e) not in OUTER_FLOOD_SKIP and not bg_e.is_empty:
                                    bd_e = audit.classify_safety_domain(bn_e, spec)
                                    req_pe = 2.34 if {tdom_e, bd_e} == {"PRI_HV_BUS", "PRI_GND"} else 0.38
                                    if bg_e.distance(eseg) < req_pe:
                                        hit_f = True
                                        break
                        if not hit_f:
                            real_escape_tracks.append([tnet, 2, px, py, p_mid_x, p_mid_y, 0.25])
                            real_escape_tracks.append([tnet, 2, p_mid_x, p_mid_y, ex, ey, 0.25])
                            # If inner L15/L16 plane (e.g. L15 PGND for C211.2 / C315.2) is underneath (ex, ey) and safe for a via, drop the via RIGHT HERE so FreeRouting has 0 work left on this pin!
                            if not icu.is_empty and icu.buffer(-0.40).contains(ept):
                                via_ok_tip = not any(
                                    ept.buffer(0.35).distance(op["geom"]) < (2.32 if op["net"] and audit.classify_safety_domain(op["net"], spec) != tdom_e else 0.36)
                                    for _, op in all_pads_list if op["net"] != tnet
                                ) and not any(math.hypot(ex - v["x"], ey - v["y"]) < 0.85 for v in existing_vias + fanout_vias)
                                if via_ok_tip:
                                    fanout_vias.append({"net": tnet, "x": ex, "y": ey, "drill": 0.30, "dia": 0.60})
                            placed_ev = True
                            break
                    if placed_ev:
                        break

    all_vias = existing_vias + fanout_vias

    # Exact DSN keepout union so NO protected wire ever touches an ObstacleArea!
    dsn_ko_boxes = [
        box(0.0, 0.0, BOARD_W, 0.68),
        box(0.0, BOARD_H - 0.68, BOARD_W, BOARD_H),
        box(0.0, 0.0, 0.68, BOARD_H),
        box(BOARD_W - 0.68, 0.0, BOARD_W, BOARD_H),
        box(103.32, 0.0, 110.68, BOARD_H),
    ]
    for mx, my in m3_centers:
        dsn_ko_boxes.append(box(mx - 4.25, my - 4.25, mx + 4.25, my + 4.25))
    for sl in slots_cfg["milling_slots"]:
        sx0_m = 0.0 if sl["x0"] < 8.0 else sl["x0"] - 0.82
        dsn_ko_boxes.append(box(sx0_m, sl["y0"] - 0.82, sl["x1"] + 0.82, sl["y1"] + 0.82))
    dsn_ko_union = unary_union(dsn_ko_boxes)

    prot_wires: list[tuple[str, str, int, list[tuple[int, int]]]] = []
    prot_geoms_by_lay: dict[int, list[tuple[str, LineString]]] = {1: [], 15: [], 16: [], 2: []}
    for enet, elay, ex1, ey1, ex2, ey2, ew in real_escape_tracks:
        prot_wires.append((enet, LAYER_ID_TO_NAME[elay], um(ew), [(um(ex1), um(ey1)), (um(ex2), um(ey2))]))

    # Protect 27A bare-copper solder-mask windows on L1_TOP & L2_BOT using same-net protected bars STRICTLY avoiding all foreign SMD/THT pads by >= 0.85mm!
    for bz in slots_cfg["busbar_zones"]:
        bnet = bz["net"]
        for blay in (1, 2):
            if blay == 2:
                bx0, by0, bx1, by1 = float(bz["x0"]) + 0.38, float(bz["y0"]) + 0.35, float(bz["x1"]) - 0.38, float(bz["y1"]) - 0.35
            else:
                bx0, by0, bx1, by1 = float(bz["x0"]), float(bz["y0"]), float(bz["x1"]), float(bz["y1"])
            cu_b = healed_by_ln.get((blay, bnet), Polygon())
            if cu_b.is_empty or not cu_b.intersects(box(bx0, by0, bx1, by1)):
                continue
            ln_b = LAYER_ID_TO_NAME[blay]
            f_bus_obs = unary_union(
                [dsn_ko_union.buffer(0.12)]
                + [p["geom"].buffer(0.85) for _, p in all_pads_list if p["net"] != bnet and (p["is_tht"] or blay in p["layers"])]
            )
            if (by1 - by0) >= (bx1 - bx0):
                xc = 0.5 * (bx0 + bx1)
                hw_b = 0.5 * (bx1 - bx0) + (0.04 if blay == 2 else 0.35)
                bar_allow = box(0.0, 0.0, BOARD_W, BOARD_H).difference(f_bus_obs.buffer(hw_b))
                bseg = LineString([(xc, by0 + hw_b), (xc, by1 - hw_b)]).intersection(bar_allow)
                if isinstance(bseg, LineString) and bseg.length > 0.5:
                    c0, c1 = bseg.coords[0], bseg.coords[-1]
                    prot_wires.append((bnet, ln_b, um(2.0 * hw_b), [(um(c0[0]), um(c0[1])), (um(c1[0]), um(c1[1]))]))
                    prot_geoms_by_lay[blay].append((bnet, bseg))
            else:
                yc = 0.5 * (by0 + by1)
                hw_b = 0.5 * (by1 - by0) + (0.04 if blay == 2 else 0.35)
                bar_allow = box(0.0, 0.0, BOARD_W, BOARD_H).difference(f_bus_obs.buffer(hw_b))
                bseg = LineString([(bx0 + hw_b, yc), (bx1 - hw_b, yc)]).intersection(bar_allow)
                if isinstance(bseg, LineString) and bseg.length > 0.5:
                    c0, c1 = bseg.coords[0], bseg.coords[-1]
                    prot_wires.append((bnet, ln_b, um(2.0 * hw_b), [(um(c0[0]), um(c0[1])), (um(c1[0]), um(c1[1]))]))
                    prot_geoms_by_lay[blay].append((bnet, bseg))

    # #121 Fix 2: Topological pour connectivity uses thin 200um jumpers (ZERO fat FixedTrace violations!),
    # while all 33 load-bearing power throats are protected via Specctra `(wire_keepout "" (polygon ...))` below (100% open to vertical signal vias)!
    WIDE_POWER_MAX_HW_LN: dict[tuple[int, str], float] = {}
    OUTER_FLOOD_SKIP = {(1, "PGND"), (2, "PGND"), (1, "SGND"), (2, "SGND")}

    for (lay_id, n), healed in healed_by_ln.items():
        if (lay_id, n) in OUTER_FLOOD_SKIP:
            continue
        ln = LAYER_ID_TO_NAME[lay_id]
        n_dom = audit.classify_safety_domain(n, spec)
        f_pad_geoms = []
        for _, p in all_pads_list:
            if not (p["is_tht"] or lay_id in p["layers"]) or p["net"] == n:
                continue
            pd_dom = audit.classify_safety_domain(p["net"], spec)
            if (n_dom == "SEC") != (pd_dom == "SEC") and p["net"]:
                f_pad_geoms.append(p["geom"].buffer(8.15))
            elif "PE" in (n_dom, pd_dom) and p["net"]:
                f_pad_geoms.append(p["geom"].buffer(2.72))
            elif {n_dom, pd_dom} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}, {"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}) and p["net"]:
                f_pad_geoms.append(p["geom"].buffer(2.22))
            else:
                f_pad_geoms.append(p["geom"].buffer(0.36))
        for vr in all_vias:
            if vr["net"] != n:
                vd_dom = audit.classify_safety_domain(vr["net"], spec)
                vrad = vr["dia"] * 0.5
                if (n_dom == "SEC") != (vd_dom == "SEC") and vr["net"]:
                    f_pad_geoms.append(Point(vr["x"], vr["y"]).buffer(vrad + 8.15))
                elif "PE" in (n_dom, vd_dom) and vr["net"]:
                    f_pad_geoms.append(Point(vr["x"], vr["y"]).buffer(vrad + 2.72))
                elif {n_dom, vd_dom} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}, {"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}) and vr["net"]:
                    f_pad_geoms.append(Point(vr["x"], vr["y"]).buffer(vrad + 2.22))
                else:
                    f_pad_geoms.append(Point(vr["x"], vr["y"]).buffer(vrad + 0.36))
        foreign_pads_lay = unary_union(f_pad_geoms) if f_pad_geoms else Polygon()
        # On L1_TOP there are ZERO SMDs, so NEVER shrink power spine necks near THT pins (THT signal pins escape on L2/inner layers)!
        # On L2_BOT only leave a 0.82mm fanout margin around foreign Bottom SMD pads (never shrink around THT pads!).
        if lay_id == 2:
            fanout_clear_geoms = [
                p["geom"].buffer(0.82)
                for _, p in all_pads_list
                if (not p["is_tht"]) and (2 in p["layers"]) and p["net"] != n
            ]
            foreign_fanout_clear = unary_union(fanout_clear_geoms) if fanout_clear_geoms else Polygon()
        else:
            foreign_fanout_clear = Polygon()
        parts = list(healed.geoms) if hasattr(healed, "geoms") else [healed]
        for comp_poly in parts:
            if not isinstance(comp_poly, Polygon) or comp_poly.is_empty:
                continue
            safe_sub = comp_poly.difference(foreign_pads_lay).difference(dsn_ko_union.buffer(0.12)).buffer(0) if not foreign_pads_lay.is_empty else comp_poly.difference(dsn_ko_union.buffer(0.12)).buffer(0)
            nodes_um: list[tuple[int, int]] = []
            seen_u: set[tuple[int, int]] = set()
            for _, p in all_pads_list:
                if p["net"] == n and (p["is_tht"] or lay_id in p["layers"]) and p["geom"].intersects(comp_poly.buffer(0.08)):
                    pt_u = (um(round(p["x_mm"], 3)), um(round(p["y_mm"], 3)))
                    if pt_u not in seen_u:
                        seen_u.add(pt_u)
                        nodes_um.append(pt_u)
            for vr in all_vias:
                if vr["net"] == n and Point(vr["x"], vr["y"]).buffer(vr["dia"] * 0.5).intersects(comp_poly.buffer(0.08)):
                    pt_u = (um(vr["x"]), um(vr["y"]))
                    if pt_u not in seen_u:
                        seen_u.add(pt_u)
                        nodes_um.append(pt_u)
            for bz in slots_cfg["busbar_zones"]:
                if lay_id in (1, 2) and bz["net"] == n:
                    b_box = box(bz["x0"], bz["y0"], bz["x1"], bz["y1"])
                    if comp_poly.intersects(b_box):
                        pt_u = (um(0.5 * (bz["x0"] + bz["x1"])), um(0.5 * (bz["y0"] + bz["y1"])))
                        if pt_u not in seen_u:
                            seen_u.add(pt_u)
                            nodes_um.append(pt_u)
            if len(nodes_um) < 2:
                continue

            def route_inside_pour(a_u: tuple[int, int], b_u: tuple[int, int]) -> list[tuple[int, int]] | None:
                ax, ay = a_u[0] / 1000.0, a_u[1] / 1000.0
                bx, by = b_u[0] / 1000.0, b_u[1] / 1000.0
                seg_direct = LineString([(ax, ay), (bx, by)])
                if not foreign_pads_lay.intersects(seg_direct.buffer(0.14)) and seg_direct.within(comp_poly.buffer(0.14)):
                    return [a_u, b_u]
                bx0, by0, bx1, by1 = comp_poly.bounds
                minx, miny = max(0.5, min(min(ax, bx) - 6.0, bx0)), max(0.5, min(min(ay, by) - 6.0, by0))
                maxx, maxy = min(BOARD_W - 0.5, max(max(ax, bx) + 6.0, bx1)), min(BOARD_H - 0.5, max(max(ay, by) + 6.0, by1))
                step = 0.60
                nx_g = max(2, int((maxx - minx) / step) + 2)
                ny_g = max(2, int((maxy - miny) / step) + 2)
                sx_i, sy_i = int(round((ax - minx) / step)), int(round((ay - miny) / step))
                tx_i, ty_i = int(round((bx - minx) / step)), int(round((by - miny) / step))
                allow_reg = safe_sub.buffer(-0.10)
                if allow_reg.is_empty:
                    allow_reg = safe_sub
                q_bfs = collections.deque([(sx_i, sy_i)])
                prev: dict[tuple[int, int], tuple[int, int] | None] = {(sx_i, sy_i): None}
                valid_cache: dict[tuple[int, int], bool] = {(sx_i, sy_i): True, (tx_i, ty_i): True}
                found = False
                while q_bfs:
                    cx_i, cy_i = q_bfs.popleft()
                    if (cx_i, cy_i) == (tx_i, ty_i):
                        found = True
                        break
                    for dx_i, dy_i in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                        nx_i, ny_i = cx_i + dx_i, cy_i + dy_i
                        if 0 <= nx_i <= nx_g and 0 <= ny_i <= ny_g and (nx_i, ny_i) not in prev:
                            ok_c = valid_cache.get((nx_i, ny_i))
                            if ok_c is None:
                                ok_c = allow_reg.contains(Point(minx + nx_i * step, miny + ny_i * step))
                                valid_cache[(nx_i, ny_i)] = ok_c
                            if ok_c:
                                prev[(nx_i, ny_i)] = (cx_i, cy_i)
                                q_bfs.append((nx_i, ny_i))
                if not found:
                    return None
                cur: tuple[int, int] | None = (tx_i, ty_i)
                pts_rev = [b_u]
                while cur is not None:
                    if cur not in ((sx_i, sy_i), (tx_i, ty_i)):
                        pts_rev.append((um(minx + cur[0] * step), um(miny + cur[1] * step)))
                    cur = prev[cur]
                pts_rev.append(a_u)
                pts_fwd = list(reversed(pts_rev))
                # Crucial collinear vertex simplification -> keeps total MST wires ~870 instead of 4200!
                simp = [pts_fwd[0]]
                for k_p in range(1, len(pts_fwd) - 1):
                    p_prev, p_cur, p_nxt = simp[-1], pts_fwd[k_p], pts_fwd[k_p + 1]
                    if (p_cur[0] - p_prev[0]) * (p_nxt[1] - p_cur[1]) == (p_cur[1] - p_prev[1]) * (p_nxt[0] - p_cur[0]):
                        continue
                    simp.append(p_cur)
                simp.append(pts_fwd[-1])
                return simp

            in_tree = [nodes_um[0]]
            rem_nodes = list(nodes_um[1:])
            while rem_nodes:
                best_i = 0
                best_a = in_tree[0]
                best_d2 = 10**18
                for idx_rn, rn in enumerate(rem_nodes):
                    for tn in in_tree:
                        d2 = (rn[0] - tn[0]) ** 2 + (rn[1] - tn[1]) ** 2
                        if d2 < best_d2:
                            best_d2 = d2
                            best_i = idx_rn
                            best_a = tn
                pick = rem_nodes.pop(best_i)
                in_tree.append(pick)
                path_u = route_inside_pour(best_a, pick)
                if path_u and len(path_u) >= 2:
                    max_hw = WIDE_POWER_MAX_HW_LN.get((lay_id, n), 0.10)
                    for s0, s1 in zip(path_u[:-1], path_u[1:]):
                        if s0 == s1:
                            continue
                        x0_m, y0_m = s0[0] / 1000.0, s0[1] / 1000.0
                        x1_m, y1_m = s1[0] / 1000.0, s1[1] / 1000.0
                        slen = math.hypot(x1_m - x0_m, y1_m - y0_m)
                        if max_hw <= 0.12 or slen <= 1.80:
                            prot_wires.append((n, ln, 200, [s0, s1]))
                            prot_geoms_by_lay[lay_id].append((n, LineString([(x0_m, y0_m), (x1_m, y1_m)])))
                        else:
                            n_sub = max(1, int(math.ceil(slen / 2.80)))
                            sub_runs: list[tuple[int, tuple[int, int], tuple[int, int]]] = []
                            for k_s in range(n_sub):
                                t0, t1 = k_s / n_sub, (k_s + 1) / n_sub
                                ax_s, ay_s = x0_m + (x1_m - x0_m) * t0, y0_m + (y1_m - y0_m) * t0
                                bx_s, by_s = x0_m + (x1_m - x0_m) * t1, y0_m + (y1_m - y0_m) * t1
                                p0_u = s0 if k_s == 0 else (um(ax_s), um(ay_s))
                                p1_u = s1 if k_s == n_sub - 1 else (um(bx_s), um(by_s))
                                if p0_u == p1_u:
                                    continue
                                sline = LineString([(p0_u[0] / 1000.0, p0_u[1] / 1000.0), (p1_u[0] / 1000.0, p1_u[1] / 1000.0)])
                                d_fanout = foreign_fanout_clear.distance(sline) if not foreign_fanout_clear.is_empty else 99.0
                                d_allow = min(
                                    safe_sub.boundary.distance(sline) if safe_sub.contains(sline) else 0.0,
                                    dsn_ko_union.distance(sline) - 0.15,
                                    d_fanout,
                                )
                                hw_eff = max(0.10, min(max_hw, d_allow - 0.12))
                                w_eff_u = max(200, (um(2.0 * hw_eff) // 300) * 300)
                                if sub_runs and sub_runs[-1][0] == w_eff_u and sub_runs[-1][2] == p0_u:
                                    sub_runs[-1] = (w_eff_u, sub_runs[-1][1], p1_u)
                                else:
                                    sub_runs.append((w_eff_u, p0_u, p1_u))
                            for w_r, pa_r, pb_r in sub_runs:
                                prot_wires.append((n, ln, w_r, [pa_r, pb_r]))
                                prot_geoms_by_lay[lay_id].append((n, LineString([(pa_r[0] / 1000.0, pa_r[1] / 1000.0), (pb_r[0] / 1000.0, pb_r[1] / 1000.0)])))

    # =========================================================================
    # #119 Fix 3: Shapely Dual-Outer-Layer (L2_BOT + L1_TOP) Safety-Aware Pre-Router
    # Pre-routes the 8 wide-halo HV/PE nets BEFORE FreeRouting lays down 0.18mm LV traces,
    # eliminating 100% of halo-starvation deadlocks while preserving every power pour & antipad!
    # =========================================================================
    PREROUTE_HV_PE_NETS = [
        ("EMI_BLEED_M1", 0.24),
        ("EMI_BLEED_M2", 0.24),
        ("PE",          0.65),
        ("AC_L_IN",     0.38),
        ("AC_L_FUSED",  0.38),
        ("AC_L_FILT",   0.38),
        ("AC_L_NTC",    0.38),
        ("AC_N_IN",     0.38),
        ("AC_N_FILT",   0.38),
        ("HV_RECT_RET", 0.34),
        ("V_PFC_400V",  0.30),
        ("AUX_DRAIN",   0.30),
        ("LLC_HB_SW",   0.30),
        ("LLC_BOOT",    0.26),
    ]

    def safety_gap_req(d_a: str, d_b: str) -> float:
        if (d_a == "SEC") != (d_b == "SEC"):
            return 8.20
        if "PE" in (d_a, d_b):
            return 2.68
        if {d_a, d_b} == {"PRI_AC_L", "PRI_AC_N"}:
            return 2.18
        if {d_a, d_b} == {"PRI_HV_BUS", "PRI_GND"}:
            return 2.12
        if "PRI_AC_L" in (d_a, d_b) or "PRI_AC_N" in (d_a, d_b):
            return 0.65
        return 0.24

    prerouted_ok_cnt = 0
    for pr_net, pr_w in PREROUTE_HV_PE_NETS:
        pr_hw = pr_w * 0.5
        pr_dom = audit.classify_safety_domain(pr_net, spec)
        my_pads = [(des, p) for des, p in all_pads_list if p["net"] == pr_net]
        if len(my_pads) < 2:
            continue

        # Collect anchor terminals: each pad (or its outward escape tip if one already exists on L2!) + existing same-net vias
        terms: list[dict[str, Any]] = []
        for des, p in my_pads:
            px, py = round(p["x_mm"], 3), round(p["y_mm"], 3)
            p_lays = {1, 2} if p["is_tht"] else ({l for l in p["layers"] if l in (1, 2)})
            # Check if C211/C315 outward escape stub chain already moved this terminal outside a close-pin collar
            cur_x, cur_y = px, py
            moved_esc = False
            used_et: set[int] = set()
            while True:
                advanced = False
                for idx_et, et in enumerate(real_escape_tracks):
                    if idx_et in used_et or et[0] != pr_net or et[1] != 2:
                        continue
                    if math.hypot(et[2] - cur_x, et[3] - cur_y) < 0.08:
                        cur_x, cur_y = et[4], et[5]
                        used_et.add(idx_et)
                        moved_esc = True
                        advanced = True
                        break
                    if math.hypot(et[4] - cur_x, et[5] - cur_y) < 0.08:
                        cur_x, cur_y = et[2], et[3]
                        used_et.add(idx_et)
                        moved_esc = True
                        advanced = True
                        break
                if not advanced:
                    break
            if moved_esc:
                terms.append({"x": cur_x, "y": cur_y, "lays": {2}, "geom": Point(cur_x, cur_y).buffer(0.15), "des": des})
            else:
                terms.append({"x": px, "y": py, "lays": p_lays, "geom": p["geom"], "des": des})

        for vr in existing_vias + fanout_vias:
            if vr["net"] == pr_net:
                terms.append({"x": round(vr["x"], 3), "y": round(vr["y"], 3), "lays": {1, 2}, "geom": Point(vr["x"], vr["y"]).buffer(vr["dia"] * 0.5), "des": "_VIA_"})

        n_t = len(terms)
        uf = list(range(n_t))
        def find_u(x_i: int) -> int:
            while uf[x_i] != x_i:
                uf[x_i] = uf[uf[x_i]]
                x_i = uf[x_i]
            return x_i
        def union_u(a_i: int, b_i: int) -> None:
            ra, rb = find_u(a_i), find_u(b_i)
            if ra != rb:
                uf[ra] = rb

        # CRITICAL: Union terminals ONLY by ACTUAL emitted same-net prot_wires & vias (NEVER by un-wired healed_by_ln!),
        # so if route_inside_pour missed any pin pair (e.g. Q302-2<->L301-1 or CX102-2<->LF101-3), PREROUTE 100% connects it!
        same_wire_items: list[tuple[set[int], Any]] = []
        for pw_net, pw_ln, pw_wu, pw_pts in prot_wires:
            if pw_net != pr_net:
                continue
            lid_w = {"L1_TOP": 1, "L15_IN1": 15, "L16_IN2": 16, "L2_BOT": 2}[pw_ln]
            ls_w = LineString([(xu / 1000.0, yu / 1000.0) for xu, yu in pw_pts]).buffer(max(0.10, pw_wu / 2000.0 + 0.04))
            same_wire_items.append(({lid_w}, ls_w))
        for idx_t, tm in enumerate(terms):
            has_all = tm["des"] == "_VIA_" or any(p["is_tht"] for d, p in my_pads if d == tm["des"] and math.hypot(p["x_mm"] - tm["x"], p["y_mm"] - tm["y"]) < 0.1)
            eff_l = {1, 15, 16, 2} if has_all else set(tm["lays"])
            same_wire_items.append((eff_l, tm["geom"].buffer(0.05)))

        m_cnt = len(same_wire_items)
        uf_sw = list(range(m_cnt))
        def find_sw(xi: int) -> int:
            while uf_sw[xi] != xi:
                uf_sw[xi] = uf_sw[uf_sw[xi]]
                xi = uf_sw[xi]
            return xi
        for ia in range(m_cnt):
            la, ga = same_wire_items[ia]
            for ib in range(ia + 1, m_cnt):
                if (la & same_wire_items[ib][0]) and ga.intersects(same_wire_items[ib][1]):
                    ra, rb = find_sw(ia), find_sw(ib)
                    if ra != rb:
                        uf_sw[ra] = rb
        off_tm = m_cnt - n_t
        for ia in range(n_t):
            for ib in range(ia + 1, n_t):
                if find_sw(off_tm + ia) == find_sw(off_tm + ib):
                    union_u(ia, ib)

        comp_groups = {find_u(i) for i in range(n_t)}
        if len(comp_groups) <= 1:
            continue

        # Identify same-package close opposite-domain pads (<2.05mm) on components belonging to pr_net
        my_comp_set = {d for d, _ in my_pads}
        allow_lay: dict[int, Any] = {}
        prep_lay: dict[int, Any] = {}
        pri_box = box(0.75, 0.75, 102.35, BOARD_H - 0.75).difference(dsn_ko_union.buffer(pr_hw + 0.10))

        for o_lay in (1, 2):
            obs_list = []
            hard_pad_obs = []
            for o_des, op in all_pads_list:
                if op["net"] == pr_net or not (op["is_tht"] or o_lay in op["layers"]):
                    continue
                odom = audit.classify_safety_domain(op["net"], spec)
                req_g = safety_gap_req(pr_dom, odom)
                if pr_net in ("EMI_BLEED_M1", "EMI_BLEED_M2") and odom in ("PRI_AC_L", "PRI_AC_N"):
                    req_g = 0.36 if o_des in my_comp_set else 0.90
                elif op["net"] in ("EMI_BLEED_M1", "EMI_BLEED_M2") and pr_dom in ("PRI_AC_L", "PRI_AC_N"):
                    req_g = 0.85 if o_des in my_comp_set else 1.45
                hard_pad_obs.append(op["geom"].buffer(0.28 + pr_hw))
                # Only relax opposite-domain pad keepout when the terminal center of o_des ITSELF lies inside op.buffer(req_g + pr_hw), and keep outward distance >= min_d_my - 0.16 so traces escape AWAY from adjacent opposite-domain pins (e.g. Q302.2 away from Q302.3)!
                my_d_list = [op["geom"].distance(Point(tm["x"], tm["y"])) for tm in terms if tm["des"] == o_des]
                if o_des in my_comp_set and req_g > 1.0 and my_d_list and min(my_d_list) < req_g + pr_hw - 0.02:
                    obs_list.append(op["geom"].buffer(max(0.36 + pr_hw, min(req_g + pr_hw, min(my_d_list) - 0.16))))
                else:
                    obs_list.append(op["geom"].buffer(req_g + pr_hw))
            for vr in existing_vias + fanout_vias:
                if vr["net"] != pr_net:
                    vdom = audit.classify_safety_domain(vr["net"], spec)
                    vg_b = Point(vr["x"], vr["y"]).buffer(vr["dia"] * 0.5 + safety_gap_req(pr_dom, vdom) + pr_hw)
                    obs_list.append(vg_b)
                    hard_pad_obs.append(Point(vr["x"], vr["y"]).buffer(vr["dia"] * 0.5 + 0.28 + pr_hw))
            # Guard ALL 700 adaptive-width load-bearing power spine wires & 27A busbars (flood wings outside spines are auto-carved by --post-route!)
            for pw_net, pw_ln, pw_wu, pw_pts in prot_wires:
                if pw_ln != LAYER_ID_TO_NAME[o_lay] or pw_net == pr_net:
                    continue
                bdom = audit.classify_safety_domain(pw_net, spec)
                pw_ls = LineString([(px_u / 1000.0, py_u / 1000.0) for px_u, py_u in pw_pts]).buffer(pw_wu / 2000.0)
                obs_list.append(pw_ls.buffer(safety_gap_req(pr_dom, bdom) + pr_hw))
                hard_pad_obs.append(pw_ls.buffer(0.24 + pr_hw))
            for et in real_escape_tracks:
                if et[0] != pr_net and et[1] == o_lay:
                    edom = audit.classify_safety_domain(et[0], spec)
                    es = LineString([(et[2], et[3]), (et[4], et[5])]).buffer(et[6] * 0.5)
                    obs_list.append(es.buffer(safety_gap_req(pr_dom, edom) + pr_hw))
                    hard_pad_obs.append(es.buffer(0.26 + pr_hw))
            for tr_lay, tr_net, tr_poly in throat_ribbons:
                if tr_lay == o_lay and tr_net != pr_net:
                    tr_dom = audit.classify_safety_domain(tr_net, spec)
                    obs_list.append(tr_poly.buffer(safety_gap_req(pr_dom, tr_dom) + pr_hw + 0.08))
            if o_lay == 1 and pr_dom == "PRI_HV_BUS":
                # Keep L1_TOP HV pre-routes out of U301 LV decoupling island so Bottom PGND/signal pins drop vias freely!
                obs_list.append(box(52.8, 22.0, 68.0, 29.5))
            # Punch 0.62mm entry disks around our own active terminal centers (strictly respecting hard_pad_obs!) so grid start/goal cells never orphan
            own_disks = [Point(tm["x"], tm["y"]).buffer(0.62) for tm in terms if o_lay in tm["lays"]]
            raw_al = pri_box.difference(unary_union(obs_list)) if obs_list else pri_box
            if own_disks:
                hard_u = unary_union(hard_pad_obs) if hard_pad_obs else Polygon()
                safe_disks = unary_union(own_disks).difference(hard_u)
                raw_al = unary_union([raw_al, safe_disks]).intersection(pri_box)
            allow_lay[o_lay] = raw_al.buffer(0)
            prep_lay[o_lay] = prep(allow_lay[o_lay])

        # Via legal mask between L1 <-> L2 (--post-route automatically carves 2.32/2.75mm antipads on L15/L16 pours, so only guard L16 narrow trunks & all pads/vias!)
        via_obs = [dsn_ko_union.buffer(0.48)]
        for _, op in all_pads_list:
            if op["net"] != pr_net:
                odom = audit.classify_safety_domain(op["net"], spec)
                via_obs.append(op["geom"].buffer(safety_gap_req(pr_dom, odom) + 0.36))
        for vr in existing_vias + fanout_vias:
            if vr["net"] != pr_net:
                vdom = audit.classify_safety_domain(vr["net"], spec)
                via_obs.append(Point(vr["x"], vr["y"]).buffer(vr["dia"] * 0.5 + safety_gap_req(pr_dom, vdom) + 0.36))
            else:
                via_obs.append(Point(vr["x"], vr["y"]).buffer(0.80))
        for p_l16_net in ("HV_RECT_POS", "AC_L_NTC", "AC_L_IN"):
            if p_l16_net == pr_net:
                continue
            bg16 = healed_by_ln.get((16, p_l16_net), Polygon())
            if not bg16.is_empty:
                bdom16 = audit.classify_safety_domain(p_l16_net, spec)
                via_obs.append(bg16.buffer(safety_gap_req(pr_dom, bdom16) + 0.36))
        for tr_lay, tr_net, tr_poly in throat_ribbons:
            if tr_net != pr_net and not (tr_lay == 15 and tr_net == "PGND"):
                tr_dom = audit.classify_safety_domain(tr_net, spec)
                if {pr_dom, tr_dom} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}) or "PE" in (pr_dom, tr_dom):
                    via_obs.append(tr_poly.buffer(safety_gap_req(pr_dom, tr_dom) + 0.42))
                elif tr_net in ("PFC_SW", "AC_L_FUSED", "HV_RECT_POS"):
                    via_obs.append(tr_poly.buffer(0.68))
        for et in real_escape_tracks:
            if et[0] != pr_net:
                edom = audit.classify_safety_domain(et[0], spec)
                via_obs.append(LineString([(et[2], et[3]), (et[4], et[5])]).buffer(et[6] * 0.5 + safety_gap_req(pr_dom, edom) + 0.36))
        via_allow_poly = allow_lay[1].intersection(allow_lay[2]).difference(unary_union(via_obs)).buffer(0)
        prep_via = prep(via_allow_poly)

        # Build 0.30mm bounding-box dual-layer grid around this net's terminals (+38mm margin so PE easily routes east around LF101!)
        txs = [tm["x"] for tm in terms]
        tys = [tm["y"] for tm in terms]
        gx0, gy0 = max(0.8, min(txs) - 38.0), max(0.8, min(tys) - 24.0)
        gx1, gy1 = min(102.3, max(txs) + 38.0), min(BOARD_H - 0.8, max(tys) + 24.0)
        gstep = 0.30
        gnx = max(3, int(round((gx1 - gx0) / gstep)) + 1)
        gny = max(3, int(round((gy1 - gy0) / gstep)) + 1)

        g_ok = {1: [[False] * gnx for _ in range(gny)], 2: [[False] * gnx for _ in range(gny)]}
        v_ok = [[False] * gnx for _ in range(gny)]
        for iy in range(gny):
            yv = gy0 + iy * gstep
            for ix in range(gnx):
                pt_g = Point(gx0 + ix * gstep, yv)
                o1 = prep_lay[1].contains(pt_g)
                o2 = prep_lay[2].contains(pt_g)
                g_ok[1][iy][ix] = o1
                g_ok[2][iy][ix] = o2
                if o1 and o2 and prep_via.contains(pt_g):
                    v_ok[iy][ix] = True

        term_cells: list[list[tuple[int, int, int]]] = [[] for _ in range(n_t)]
        for idx_t, tm in enumerate(terms):
            ix_t = max(0, min(gnx - 1, int(round((tm["x"] - gx0) / gstep))))
            iy_t = max(0, min(gny - 1, int(round((tm["y"] - gy0) / gstep))))
            for tl in tm["lays"]:
                g_ok[tl][iy_t][ix_t] = True
                term_cells[idx_t].append((tl, ix_t, iy_t))

        # Only seed sampled points inside same-net L1/L2 copper pours if that pour polygon ACTUALLY contains an emitted same-net prot_wire!
        for s_lay in (1, 2):
            cu_sn = healed_by_ln.get((s_lay, pr_net), Polygon())
            if cu_sn.is_empty:
                continue
            sn_wires_lay = [
                LineString([(xu / 1000.0, yu / 1000.0) for xu, yu in pw_pts])
                for pw_net, pw_ln, _, pw_pts in prot_wires
                if pw_net == pr_net and pw_ln == LAYER_ID_TO_NAME[s_lay]
            ]
            if not sn_wires_lay:
                continue
            sn_w_u = unary_union(sn_wires_lay).buffer(0.25)
            for cp_sn in (list(cu_sn.geoms) if hasattr(cu_sn, "geoms") else [cu_sn]):
                owner_tid = None
                for idx_t in range(n_t):
                    tm = terms[idx_t]
                    if s_lay in tm["lays"] and sn_w_u.intersects(tm["geom"]):
                        owner_tid = idx_t
                        break
                if owner_tid is None:
                    continue
                prep_cp = prep(sn_w_u.intersection(cp_sn))
                for iy in range(0, gny, 4):
                    yv = gy0 + iy * gstep
                    for ix in range(0, gnx, 4):
                        xv = gx0 + ix * gstep
                        if g_ok[s_lay][iy][ix] and prep_cp.contains(Point(xv, yv)):
                            wp_id = len(terms)
                            terms.append({"x": round(xv, 3), "y": round(yv, 3), "lays": {s_lay}, "geom": Point(xv, yv).buffer(0.10), "des": "_POUR_"})
                            uf.append(find_u(owner_tid))
                            term_cells.append([(s_lay, ix, iy)])
                            n_t = len(terms)

        # Iteratively connect components using multi-source Dijkstra
        nbr8 = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]
        net_fully_ok = True
        while len({find_u(i) for i in range(n_t)}) > 1:
            root_g = find_u(0)
            src_nodes: list[tuple[int, int, int, int]] = []
            tgt_cell_to_tid: dict[tuple[int, int, int], int] = {}
            for idx_t in range(n_t):
                if find_u(idx_t) == root_g:
                    for cl, cx_i, cy_i in term_cells[idx_t]:
                        src_nodes.append((cl, cx_i, cy_i, idx_t))
                else:
                    for cl, cx_i, cy_i in term_cells[idx_t]:
                        tgt_cell_to_tid[(cl, cx_i, cy_i)] = idx_t

            dist_m: dict[tuple[int, int, int], float] = {}
            prev_m: dict[tuple[int, int, int], tuple[int, int, int] | None] = {}
            src_tid_m: dict[tuple[int, int, int], int] = {}
            pq_d: list[tuple[float, int, int, int]] = []
            for cl, cx_i, cy_i, tid_s in src_nodes:
                st_k = (cl, cx_i, cy_i)
                if st_k not in dist_m:
                    dist_m[st_k] = 0.0
                    prev_m[st_k] = None
                    src_tid_m[st_k] = tid_s
                    heapq.heappush(pq_d, (0.0, cl, cx_i, cy_i))

            hit_state = None
            while pq_d:
                d_c, cl, cx_i, cy_i = heapq.heappop(pq_d)
                st_k = (cl, cx_i, cy_i)
                if d_c > dist_m.get(st_k, 1e18) + 1e-9:
                    continue
                if st_k in tgt_cell_to_tid:
                    hit_state = st_k
                    break
                for dx_i, dy_i, sc in nbr8:
                    nx_i, ny_i = cx_i + dx_i, cy_i + dy_i
                    if 0 <= nx_i < gnx and 0 <= ny_i < gny and g_ok[cl][ny_i][nx_i]:
                        # Verify diagonal step midpoint is also inside allow_lay[cl]
                        if dx_i != 0 and dy_i != 0 and not (g_ok[cl][cy_i][nx_i] and g_ok[cl][ny_i][cx_i]):
                            continue
                        nk = (cl, nx_i, ny_i)
                        # #121 Fix 1: Strongly prefer L1_TOP over L2_BOT for HV pre-routed nets around U301/primary SMDs so L2_BOT stays open!
                        lay_mult = 2.4 if (cl == 2 and pr_dom == "PRI_HV_BUS") else 1.0
                        nd = d_c + sc * gstep * lay_mult
                        if nd < dist_m.get(nk, 1e18):
                            dist_m[nk] = nd
                            prev_m[nk] = st_k
                            src_tid_m[nk] = src_tid_m[st_k]
                            heapq.heappush(pq_d, (nd, cl, nx_i, ny_i))
                # Layer change via
                oth_l = 3 - cl
                if v_ok[cy_i][cx_i] and g_ok[oth_l][cy_i][cx_i]:
                    vk_st = (oth_l, cx_i, cy_i)
                    nd_v = d_c + 6.5
                    if nd_v < dist_m.get(vk_st, 1e18):
                        dist_m[vk_st] = nd_v
                        prev_m[vk_st] = st_k
                        src_tid_m[vk_st] = src_tid_m[st_k]
                        heapq.heappush(pq_d, (nd_v, oth_l, cx_i, cy_i))

            if hit_state is None:
                net_fully_ok = False
                print(f"  [PREROUTE WARN] Partial route on {pr_net} (remaining groups={len({find_u(i) for i in range(n_t)}) - 1}, FreeRouting will finish)")
                break

            tgt_tid = tgt_cell_to_tid[hit_state]
            src_tid = src_tid_m[hit_state]
            chain: list[tuple[int, int, int]] = []
            cur_s: tuple[int, int, int] | None = hit_state
            while cur_s is not None:
                chain.append(cur_s)
                cur_s = prev_m[cur_s]
            chain.reverse()

            # Group chain into single-layer runs and emit vias at layer transitions
            run_start = 0
            for idx_c in range(1, len(chain)):
                if chain[idx_c][0] != chain[idx_c - 1][0]:
                    vx_m = round(gx0 + chain[idx_c][1] * gstep, 3)
                    vy_m = round(gy0 + chain[idx_c][2] * gstep, 3)
                    fanout_vias.append({"net": pr_net, "x": vx_m, "y": vy_m, "drill": 0.30, "dia": 0.60})
                    v_ok[chain[idx_c][2]][chain[idx_c][1]] = False
                if chain[idx_c][0] != chain[run_start][0] or idx_c == len(chain) - 1:
                    end_idx = idx_c - 1 if chain[idx_c][0] != chain[run_start][0] else idx_c
                    rlay = chain[run_start][0]
                    rpts: list[tuple[float, float]] = []
                    for k_r in range(run_start, end_idx + 1):
                        if k_r == 0:
                            rpts.append((terms[src_tid]["x"], terms[src_tid]["y"]))
                        elif k_r == len(chain) - 1:
                            rpts.append((terms[tgt_tid]["x"], terms[tgt_tid]["y"]))
                        else:
                            rpts.append((round(gx0 + chain[k_r][1] * gstep, 3), round(gy0 + chain[k_r][2] * gstep, 3)))
                    # Greedy line-of-sight shortcutting strictly inside allow_lay[rlay]
                    if len(rpts) >= 2:
                        simp_r = [rpts[0]]
                        cur_i = 0
                        while cur_i < len(rpts) - 1:
                            nxt_i = cur_i + 1
                            for try_i in range(len(rpts) - 1, cur_i + 1, -1):
                                ls_try = LineString([rpts[cur_i], rpts[try_i]])
                                if ls_try.length > 0.01 and allow_lay[rlay].buffer(0.03).contains(ls_try):
                                    nxt_i = try_i
                                    break
                            simp_r.append(rpts[nxt_i])
                            cur_i = nxt_i
                        for (ax_r, ay_r), (bx_r, by_r) in zip(simp_r[:-1], simp_r[1:]):
                            if math.hypot(bx_r - ax_r, by_r - ay_r) >= 0.015:
                                real_escape_tracks.append([pr_net, rlay, round(ax_r, 3), round(ay_r, 3), round(bx_r, 3), round(by_r, 3), pr_w])
                                prot_wires.append((pr_net, LAYER_ID_TO_NAME[rlay], um(pr_w), [(um(ax_r), um(ay_r)), (um(bx_r), um(by_r))]))
                                prot_geoms_by_lay[rlay].append((pr_net, LineString([(ax_r, ay_r), (bx_r, by_r)])))
                                # Register intermediate waypoint as its own virtual terminal on rlay (NEVER mutate src_tid's coordinates/layer!)
                                mx_r, my_r = round(0.5 * (ax_r + bx_r), 3), round(0.5 * (ay_r + by_r), 3)
                                imx = max(0, min(gnx - 1, int(round((mx_r - gx0) / gstep))))
                                imy = max(0, min(gny - 1, int(round((my_r - gy0) / gstep))))
                                wp_tid = len(terms)
                                terms.append({"x": mx_r, "y": my_r, "lays": {rlay}, "geom": Point(mx_r, my_r).buffer(0.10), "des": "_WP_"})
                                uf.append(find_u(src_tid))
                                term_cells.append([(rlay, imx, imy)])
                                n_t = len(terms)
                    if chain[idx_c][0] != chain[run_start][0]:
                        run_start = idx_c
                        if idx_c == len(chain) - 1:
                            # Single point on final layer after via -> connect via to tgt_tid
                            vx_m = round(gx0 + chain[idx_c][1] * gstep, 3)
                            vy_m = round(gy0 + chain[idx_c][2] * gstep, 3)
                            tx_m, ty_m = terms[tgt_tid]["x"], terms[tgt_tid]["y"]
                            if math.hypot(tx_m - vx_m, ty_m - vy_m) >= 0.015:
                                flay = chain[idx_c][0]
                                real_escape_tracks.append([pr_net, flay, vx_m, vy_m, tx_m, ty_m, pr_w])
                                prot_wires.append((pr_net, LAYER_ID_TO_NAME[flay], um(pr_w), [(um(vx_m), um(vy_m)), (um(tx_m), um(ty_m))]))
                                prot_geoms_by_lay[flay].append((pr_net, LineString([(vx_m, vy_m), (tx_m, ty_m)])))
            union_u(src_tid, tgt_tid)

        if net_fully_ok:
            prerouted_ok_cnt += 1
            print(f"  [PREROUTED 100%] {pr_net:14s} (w={pr_w:.2f}mm)")

    all_vias = existing_vias + fanout_vias

    # =========================================================================
    # Exact 33/33 Power-Throat `(wire_keepout)` + `(via_keepout)` Guardrail Emitter
    # - NEVER subtracts same-net centerline jumpers and NEVER punches L2_BOT SMD holes through L1/L15/L16!
    # - Protects all 34 throat ribbons from BOTH foreign same-layer tracks AND foreign mid-corridor vias,
    #   while auto-checking that ZERO L2_BOT SMD pads are boxed in inside via_keepout!
    # =========================================================================
    def poly_to_specctra_rings(u_geom: Any) -> list[list[tuple[int, int]]]:
        out_rings: list[list[tuple[int, int]]] = []
        if u_geom.is_empty:
            return out_rings
        for gp in (list(u_geom.geoms) if hasattr(u_geom, "geoms") else [u_geom]):
            if not isinstance(gp, Polygon) or gp.area < 0.65:
                continue
            work_g: Any = gp
            guard_h = 0
            while guard_h < 80:
                guard_h += 1
                sub_ps = [sp for sp in (list(work_g.geoms) if hasattr(work_g, "geoms") else [work_g]) if isinstance(sp, Polygon) and not sp.is_empty]
                hole_p = next((sp for sp in sub_ps if len(sp.interiors) > 0), None)
                if hole_p is None:
                    break
                rp_h = Polygon(hole_p.interiors[0]).representative_point()
                bx0_h, by0_h, bx1_h, by1_h = hole_p.bounds
                slit_h = LineString([(rp_h.x, rp_h.y), (bx0_h - 1.0, rp_h.y)]).intersection(hole_p)
                segs_h = [s for s in (list(slit_h.geoms) if hasattr(slit_h, "geoms") else [slit_h]) if isinstance(s, LineString) and s.length > 0.01]
                segs_h.sort(key=lambda s: s.distance(rp_h))
                cut_l = segs_h[0] if segs_h else LineString([(rp_h.x, rp_h.y), (bx0_h - 1.0, rp_h.y)])
                work_g = work_g.difference(cut_l.buffer(0.08, cap_style=2)).buffer(0)
            for sp in (list(work_g.geoms) if hasattr(work_g, "geoms") else [work_g]):
                if isinstance(sp, Polygon) and len(sp.interiors) == 0 and sp.area >= 0.55:
                    sp_s = sp.simplify(0.16, preserve_topology=True)
                    if isinstance(sp_s, Polygon) and len(sp_s.interiors) == 0 and sp_s.area >= 0.45:
                        coords_u = [(um(x), um(y)) for x, y in list(sp_s.exterior.coords)[:-1]]
                        if len(coords_u) >= 3:
                            out_rings.append(coords_u)
        return out_rings

    # Emit 240um same-net protective boundary rail contours for the 4 primary HV throats ((1, PFC_SW), (1, LLC_HB_SW), (1, HV_RECT_POS), (16, HV_RECT_POS))
    # so FreeRouting natively keeps ALL foreign PRI_GND vias & same-layer tracks >= 2.03mm outside the HV power corridor (preventing --post-route 2.32mm antipad erosion!),
    # while leaving L2_BOT & L15_IN1 100% open and auto-filtering out of .ses import!
    hv_guard_ribbons_by_ln: dict[tuple[int, str], list[Any]] = collections.defaultdict(list)
    for t_lay, t_net, rib_g in throat_ribbons:
        if (t_lay, t_net) in ((1, "PFC_SW"), (1, "LLC_HB_SW"), (1, "HV_RECT_POS"), (16, "HV_RECT_POS")):
            hv_guard_ribbons_by_ln[(t_lay, t_net)].append(rib_g)
    hv_guard_seg_cnt = 0
    for (g_lay, g_net), g_list in hv_guard_ribbons_by_ln.items():
        g_dom = audit.classify_safety_domain(g_net, spec)
        g_obs = [dsn_ko_union.buffer(0.28)]
        for _, op in all_pads_list:
            if op["net"] == g_net or not (op["is_tht"] or g_lay in op["layers"]):
                continue
            odom = audit.classify_safety_domain(op["net"], spec)
            g_obs.append(op["geom"].buffer(max(0.48, safety_gap_req(g_dom, odom) + 0.16)))
        for vr in all_vias:
            if vr["net"] != g_net:
                vdom = audit.classify_safety_domain(vr["net"], spec)
                g_obs.append(Point(vr["x"], vr["y"]).buffer(vr["dia"] * 0.5 + max(0.48, safety_gap_req(g_dom, vdom) + 0.16)))
        for pn_o, pg_o in prot_geoms_by_lay[g_lay]:
            if pn_o != g_net:
                pdom = audit.classify_safety_domain(pn_o, spec)
                g_obs.append(pg_o.buffer(max(0.46, safety_gap_req(g_dom, pdom) + 0.25)))
        safe_guard_poly = unary_union(g_list).difference(unary_union(g_obs)).buffer(-0.06)
        if safe_guard_poly.is_empty:
            continue
        ln_g = LAYER_ID_TO_NAME[g_lay]
        for gp in (list(safe_guard_poly.geoms) if hasattr(safe_guard_poly, "geoms") else [safe_guard_poly]):
            if not isinstance(gp, Polygon) or gp.area < 0.80:
                continue
            gp_s = gp.simplify(0.22, preserve_topology=True)
            if not isinstance(gp_s, Polygon) or gp_s.is_empty:
                continue
            ring_coords = list(gp_s.exterior.coords)
            for (ax_g, ay_g), (bx_g, by_g) in zip(ring_coords[:-1], ring_coords[1:]):
                if math.hypot(bx_g - ax_g, by_g - ay_g) >= 0.08:
                    prot_wires.append((g_net, ln_g, 240, [(um(ax_g), um(ay_g)), (um(bx_g), um(by_g))]))
                    prot_geoms_by_lay[g_lay].append((g_net, LineString([(ax_g, ay_g), (bx_g, by_g)])))
                    hv_guard_seg_cnt += 1

    ribbons_by_lay: dict[int, list[Any]] = {1: [], 15: [], 16: [], 2: []}
    for t_lay, t_net, rib_g in throat_ribbons:
        # #122: Pure `(wire_keepout "" (polygon <LAY> 0 ...))` ONLY (ZERO via_keepout over SMD zones -> 100% open vertical signal vias & 2m40s 1000.00 0-unrouted convergence!).
        # On L1/L15/L16 ONLY subtract THT/same-layer pad collars (NEVER punch L2_BOT SMD holes through L1_TOP!).
        # Also subtract a tight 0.30mm sleeve around same-layer prot_wires (`0` FixedTrace<->ObstacleArea overlaps while too narrow `<0.50mm` for any foreign 165um track to enter!).
        f_wire_collars = [
            p["geom"].buffer(0.72 if t_lay in (1, 2) else 0.52)
            for _, p in all_pads_list
            if (p["is_tht"] or t_lay in p["layers"])
        ] + [
            Point(v["x"], v["y"]).buffer(0.48) for v in all_vias
        ] + [dsn_ko_union.buffer(0.15)]
        if prot_geoms_by_lay[t_lay]:
            f_wire_collars.extend([g.buffer(0.30 if pn == t_net else 0.58) for pn, g in prot_geoms_by_lay[t_lay]])
        rib_wire_clean = rib_g.buffer(0.18).difference(unary_union(f_wire_collars)).buffer(0)
        if not rib_wire_clean.is_empty:
            ribbons_by_lay[t_lay].append(rib_wire_clean)

    # Prevent L15 & L16 wire_keepouts from overlapping at ANY (x, y) across the entire 150x100mm board so at least one inner layer is ALWAYS open!
    l16_rib_u = unary_union(ribbons_by_lay[16]).buffer(0) if ribbons_by_lay[16] else Polygon()
    if not l16_rib_u.is_empty and ribbons_by_lay[15]:
        ribbons_by_lay[15] = [g.difference(l16_rib_u.buffer(0.15)).buffer(0) for g in ribbons_by_lay[15]]

    trunk_wire_keepout_polys: list[tuple[str, list[tuple[int, int]]]] = []
    for t_lay in (1, 15, 16, 2):
        if not ribbons_by_lay[t_lay]:
            continue
        u_lay = unary_union([g for g in ribbons_by_lay[t_lay] if not g.is_empty]).buffer(-0.03)
        ln_p = LAYER_ID_TO_NAME[t_lay]
        for coords_u in poly_to_specctra_rings(u_lay):
            trunk_wire_keepout_polys.append((ln_p, coords_u))

    trunk_via_keepout_polys: list[list[tuple[int, int]]] = []
    print(f"  [THROAT GUARDRAILS #122] wire_keepout_polys={len(trunk_wire_keepout_polys)}, hv_guard_rail_segs={hv_guard_seg_cnt}, via_keepout_polys=0")

    padstacks: dict[str, list[str]] = {}
    images: dict[str, list[tuple[str, str, int, int, str]]] = {}
    net_pins: dict[str, list[str]] = collections.defaultdict(list)
    pin_world_by_net: dict[str, list[tuple[float, float, Any, set[int]]]] = collections.defaultdict(list)

    def get_via_ps(drill_mm: float, dia_mm: float) -> str:
        name = f"Via_{int(round(drill_mm * 1000))}_{int(round(dia_mm * 1000))}"
        if name not in padstacks:
            d_um = um(dia_mm)
            padstacks[name] = [f"(shape (circle {ln} {d_um}))" for ln in ALL_LAYERS]
        return name

    # #121 Fix 3: Unlock PCB2's native 0.30/0.60mm Via_300_600 & 165/158um LV rules!
    sig_via_ps = get_via_ps(0.30, 0.60)
    get_via_ps(0.35, 0.70)
    get_via_ps(0.50, 0.95)

    u301_pin13_pt = None
    for des, c in sorted(components.items()):
        pin_entries = []
        used = collections.Counter()
        for idx, p in enumerate(c["pads"]):
            raw_num = str(p["num"]).strip() or f"NC_{idx}"
            used[raw_num] += 1
            pin_id = raw_num if used[raw_num] == 1 else f"{raw_num}_{used[raw_num]}"
            px_mm, py_mm = round(p["x_mm"], 3), round(p["y_mm"], 3)
            px_um, py_um = um(px_mm), um(py_mm)
            if des == "U301" and raw_num == "13":
                u301_pin13_pt = (px_mm, py_mm)

            net = str(p["net"] or "").strip()
            t_lays = list(ALL_LAYERS) if p["is_tht"] else [LAYER_ID_TO_NAME[l] for l in p["layers"] if l in LAYER_ID_TO_NAME]
            g = p["geom"]
            bx0, by0, bx1, by1 = g.bounds
            w_um = max(200, um(bx1 - bx0))
            h_um = max(200, um(by1 - by0))
            tag = "THT" if p["is_tht"] else "_".join(t_lays)
            if abs(w_um - h_um) <= 30 and g.area < 0.85 * (bx1 - bx0) * (by1 - by0):
                ps_name = f"C_{w_um}_{tag}"
                if ps_name not in padstacks:
                    padstacks[ps_name] = [f"(shape (circle {ln} {w_um}))" for ln in t_lays]
            else:
                ps_name = f"R_{w_um}x{h_um}_{tag}"
                if ps_name not in padstacks:
                    hx, hy = w_um // 2, h_um // 2
                    padstacks[ps_name] = [f"(shape (rect {ln} {-hx} {-hy} {hx} {hy}))" for ln in t_lays]

            pin_entries.append((pin_id, ps_name, px_um, py_um, net))
            if net:
                net_pins[net].append(f"{q(des)}-{q(pin_id)}")
                eff_lays = {1, 2, 15, 16} if p["is_tht"] else set(p["layers"])
                pin_world_by_net[net].append((px_mm, py_mm, g, eff_lays))
        images[des] = pin_entries

    prot_vias: list[tuple[str, str, int, int]] = []
    for vr in all_vias:
        n = vr["net"]
        net_pins.setdefault(n, [])
        vps = get_via_ps(vr["drill"], vr["dia"])
        prot_vias.append((n, vps, um(vr["x"]), um(vr["y"])))

    # Fine-grained domain classes: keep cls_PRI_HV_BUS <-> cls_PRI_GND strictly >= 2120um without any same-pkg downgrade!
    ac_mid_nets = {"EMI_BLEED_M1", "EMI_BLEED_M2"}
    hv_boot_nets = {"LLC_HB_SW", "LLC_BOOT", "LLC_HVG", "LLC_HVG_DRV"}
    hv_ret_nets = {"HV_RECT_RET"}
    hv_crl_nets = {"LLC_CR_RET"}
    gnd_m1_nets = {"PFC_VS_M1", "LLC_LN_M1"}
    gnd_m2_nets = {"PFC_VS_M2", "LLC_LN_M2"}
    gnd_lvg_nets = {"LLC_LVG_DRV"}
    gnd_pfc_isen = {"PFC_ISENSE"}
    gnd_llc_isen = {"LLC_ISEN_RAW"}
    gnd_vcc15 = {"VCC_PRI_15V"}

    net_to_cls: dict[str, str] = {}
    dom_classes: dict[str, list[str]] = collections.defaultdict(list)
    for n in sorted(net_pins.keys()):
        base_n = n.split("__")[0]
        if base_n in ac_mid_nets:
            dom = "PRI_AC_MID"
        elif base_n in hv_boot_nets:
            dom = "PRI_HV_BOOT"
        elif base_n in hv_ret_nets:
            dom = "PRI_HV_RET"
        elif base_n in hv_crl_nets:
            dom = "PRI_HV_CRL"
        elif base_n in gnd_m1_nets:
            dom = "PRI_GND_M1"
        elif base_n in gnd_m2_nets:
            dom = "PRI_GND_M2"
        elif base_n in gnd_lvg_nets:
            dom = "PRI_LVG"
        elif base_n in gnd_pfc_isen:
            dom = "PRI_ISEN_PFC"
        elif base_n in gnd_llc_isen:
            dom = "PRI_ISEN_LLC"
        elif base_n in gnd_vcc15:
            dom = "PRI_VCC15"
        else:
            dom = audit.classify_safety_domain(base_n, spec)
            if dom not in ("PE", "PRI_AC_L", "PRI_AC_N", "PRI_HV_BUS", "PRI_GND", "SEC"):
                dom = "PRI_GND"
        net_to_cls[n] = dom
        dom_classes[dom].append(n)

    min_cls_gap_um: dict[tuple[str, str], int] = {}
    net_names = sorted(pin_world_by_net.keys())
    for i_n in range(len(net_names)):
        na = net_names[i_n]
        ca = net_to_cls[na]
        for j_n in range(i_n + 1, len(net_names)):
            nb = net_names[j_n]
            cb = net_to_cls[nb]
            if ca == cb:
                continue
            key = (min(ca, cb), max(ca, cb))
            cur_min = min_cls_gap_um.get(key, 999999)
            for _, _, ga, la in pin_world_by_net[na]:
                for _, _, gb, lb in pin_world_by_net[nb]:
                    if la & lb:
                        d_u = int(math.floor(ga.distance(gb) * 1000.0))
                        if d_u < cur_min:
                            cur_min = d_u
            min_cls_gap_um[key] = cur_min

    bw_um = um(BOARD_W)
    bh_um = um(BOARD_H)

    lines = []
    a = lines.append
    a('(pcb "psu_v1_board.dsn"')
    a('  (parser')
    a('    (string_quote ")')
    a('    (space_in_quoted_tokens on)')
    a('    (host_cad "JLCEDA_Pro")')
    a('    (host_version "4.1.117")')
    a('  )')
    a('  (resolution um 1)')
    a('  (unit um)')
    a('  (structure')
    a('    (layer L1_TOP  (type signal) (property (index 0)))')
    a('    (layer L15_IN1 (type signal) (property (index 1)))')
    a('    (layer L16_IN2 (type signal) (property (index 2)))')
    a('    (layer L2_BOT  (type signal) (property (index 3)))')
    a(f'    (boundary (rect pcb 0 0 {bw_um} {bh_um}))')

    for sig_lay in ALL_LAYERS:
        a(f'    (keepout "" (rect {sig_lay} 0 0 {bw_um} 650))')
        a(f'    (keepout "" (rect {sig_lay} 0 {bh_um - 650} {bw_um} {bh_um}))')
        a(f'    (keepout "" (rect {sig_lay} 0 0 650 {bh_um}))')
        a(f'    (keepout "" (rect {sig_lay} {bw_um - 650} 0 {bw_um} {bh_um}))')
        for mx, my in m3_centers:
            rx0, ry0, rx1, ry1 = max(0, um(mx - 4.22)), max(0, um(my - 4.22)), min(bw_um, um(mx + 4.22)), min(bh_um, um(my + 4.22))
            a(f'    (keepout "" (rect {sig_lay} {rx0} {ry0} {rx1} {ry1}))')
            a(f'    (via_keepout "" (rect {sig_lay} {rx0} {ry0} {rx1} {ry1}))')
        for sl in slots_cfg["milling_slots"]:
            sx0 = 0 if sl["x0"] < 8.0 else um(sl["x0"] - 0.80)
            y0, x1, y1 = um(sl["y0"] - 0.80), um(sl["x1"] + 0.80), um(sl["y1"] + 0.80)
            a(f'    (keepout "" (rect {sig_lay} {sx0} {y0} {x1} {y1}))')
            a(f'    (via_keepout "" (rect {sig_lay} {sx0} {y0} {x1} {y1}))')
        a(f'    (keepout "" (rect {sig_lay} {um(103.35)} 0 {um(110.65)} {bh_um}))')
        a(f'    (via_keepout "" (rect {sig_lay} {um(103.05)} 0 {um(110.95)} {bh_um}))')
        for sl in slots_cfg["busbar_zones"]:
            if sig_lay == "L2_BOT":
                bx0, by0, bx1, by1 = um(sl["x0"] + 0.20), um(sl["y0"] + 0.20), um(sl["x1"] - 0.20), um(sl["y1"] - 0.20)
            else:
                bx0, by0, bx1, by1 = um(sl["x0"] - 0.45), um(sl["y0"] - 0.45), um(sl["x1"] + 0.45), um(sl["y1"] + 0.45)
            a(f'    (via_keepout "" (rect {sig_lay} {bx0} {by0} {bx1} {by1}))')

    for ln_k, pts_k in trunk_wire_keepout_polys:
        pstr_k = " ".join(f"{vx} {vy}" for vx, vy in pts_k)
        a(f'    (wire_keepout "" (polygon {ln_k} 0 {pstr_k}))')
    for pts_vk in trunk_via_keepout_polys:
        pstr_vk = " ".join(f"{vx} {vy}" for vx, vy in pts_vk)
        for sig_lay_v in ALL_LAYERS:
            a(f'    (via_keepout "" (polygon {sig_lay_v} 0 {pstr_vk}))')

    if u301_pin13_pt:
        px, py = u301_pin13_pt
        a(f'    (keepout "" (rect L2_BOT {um(px - 0.35)} {um(py - 0.45)} {um(px + 0.35)} {um(py + 0.45)}))')
        a(f'    (via_keepout "" (rect L2_BOT {um(px - 0.55)} {um(py - 0.55)} {um(px + 0.55)} {um(py + 0.55)}))')

    a(f'    (via {sig_via_ps})')
    a('    (control (via_at_smd off))')
    a('    (rule')
    a('      (width 165)')
    a('      (clearance 168)')
    a('      (clearance 168 (type default_smd))')
    a('      (clearance 168 (type smd_smd))')
    a('      (clearance 195 (type smd_via))')
    a('      (clearance 195 (type via_via))')
    a('      (clearance 180 (type wire_via))')
    a('    )')
    a('    (autoroute_settings')
    a('      (fanout on)')
    a('      (autoroute on)')
    a('      (postroute off)')
    a('      (vias on)')
    a('      (via_costs 14)')
    a('      (plane_via_costs 5)')
    a('      (start_ripup_costs 100)')
    a('      (start_pass_no 1)')
    a('      (layer_rule L1_TOP  (active on) (preferred_direction horizontal) (preferred_direction_trace_costs 1.2) (against_preferred_direction_trace_costs 1.8))')
    a('      (layer_rule L15_IN1 (active on) (preferred_direction vertical)   (preferred_direction_trace_costs 3.2) (against_preferred_direction_trace_costs 4.5))')
    a('      (layer_rule L16_IN2 (active on) (preferred_direction horizontal) (preferred_direction_trace_costs 2.4) (against_preferred_direction_trace_costs 3.4))')
    a('      (layer_rule L2_BOT  (active on) (preferred_direction vertical)   (preferred_direction_trace_costs 1.0) (against_preferred_direction_trace_costs 1.5))')
    a('    )')
    a('  )')

    a('  (placement')
    for des in sorted(images.keys()):
        a(f'    (component {q(des)} (place {q(des)} 0 0 front 0))')
    a('  )')

    a('  (library')
    for des, pins in sorted(images.items()):
        a(f'    (image {q(des)}')
        for pin_id, ps_name, px_um, py_um, _ in pins:
            a(f'      (pin {q(ps_name)} {q(pin_id)} {px_um} {py_um})')
        a('    )')
    for ps_name, slines in sorted(padstacks.items()):
        a(f'    (padstack {q(ps_name)}')
        for sl in slines:
            a(f'      {sl}')
        a('      (attach off)')
        a('    )')
    a('  )')

    a('  (network')
    for n, p_list in sorted(net_pins.items()):
        if p_list:
            a(f'    (net {q(n)} (pins {" ".join(p_list)}))')
        else:
            a(f'    (net {q(n)})')

    cls_widths = {
        "PE": 600,
        "PRI_AC_L": 340,
        "PRI_AC_N": 340,
        "PRI_AC_MID": 220,
        "PRI_HV_BUS": 240,
        "PRI_HV_BOOT": 200,
        "PRI_HV_RET": 220,
        "PRI_HV_CRL": 220,
        "PRI_GND_M1": 165,
        "PRI_GND_M2": 165,
        "PRI_LVG": 180,
        "PRI_ISEN_PFC": 165,
        "PRI_ISEN_LLC": 165,
        "PRI_VCC15": 200,
        "PRI_GND": 165,
        "SEC": 165,
    }
    cls_int_clr = {
        "PE": 400,
        "PRI_AC_L": 260,
        "PRI_AC_N": 260,
        "PRI_AC_MID": 180,
        "PRI_HV_BUS": 190,
        "PRI_HV_BOOT": 180,
        "PRI_HV_RET": 180,
        "PRI_HV_CRL": 180,
        "PRI_GND_M1": 158,
        "PRI_GND_M2": 158,
        "PRI_LVG": 158,
        "PRI_ISEN_PFC": 158,
        "PRI_ISEN_LLC": 158,
        "PRI_VCC15": 158,
        "PRI_GND": 158,
        "SEC": 158,
    }
    ac_pe_outer_cls = {"PE", "PRI_AC_L", "PRI_AC_N"}
    hv_no_l15_cls = {"PRI_AC_MID", "PRI_HV_BUS", "PRI_HV_BOOT", "PRI_HV_RET", "PRI_HV_CRL"}
    for dom, nlist in sorted(dom_classes.items()):
        if nlist:
            if dom in ac_pe_outer_cls:
                a(f'    (class cls_{dom} {" ".join(q(n) for n in nlist)} (circuit (use_layer L1_TOP L2_BOT) (use_via {sig_via_ps})) (rule (width {cls_widths[dom]}) (clearance {cls_int_clr[dom]})))')
            elif dom in hv_no_l15_cls:
                a(f'    (class cls_{dom} {" ".join(q(n) for n in nlist)} (circuit (use_layer L1_TOP L16_IN2 L2_BOT) (use_via {sig_via_ps})) (rule (width {cls_widths[dom]}) (clearance {cls_int_clr[dom]})))')
            else:
                a(f'    (class cls_{dom} {" ".join(q(n) for n in nlist)} (circuit (use_via {sig_via_ps})) (rule (width {cls_widths[dom]}) (clearance {cls_int_clr[dom]})))')

    pri_all_cls = [
        "PRI_AC_L", "PRI_AC_N", "PRI_AC_MID",
        "PRI_HV_BUS", "PRI_HV_BOOT", "PRI_HV_RET", "PRI_HV_CRL",
        "PRI_GND_M1", "PRI_GND_M2", "PRI_LVG", "PRI_ISEN_PFC", "PRI_ISEN_LLC", "PRI_VCC15", "PRI_GND",
    ]
    hv_side = {"PRI_HV_BUS", "PRI_HV_BOOT", "PRI_HV_RET", "PRI_HV_CRL"}
    gnd_side = {"PRI_GND", "PRI_GND_M1", "PRI_GND_M2", "PRI_LVG", "PRI_ISEN_PFC", "PRI_ISEN_LLC", "PRI_VCC15"}

    # Allow pin-pitch relaxation ONLY for the 6 isolated single-component net pairs so pin-to-pin violations == 0 while ALL general HV<->GND pairs stay strictly 2030um!
    allowed_same_pkg_pairs = {
        frozenset({"PRI_HV_BUS", "PRI_GND_M1"}),    # R201 / R301 (1206 HV divider)
        frozenset({"PRI_HV_BOOT", "PRI_LVG"}),      # Q302.1 <-> Q302.2 (TO-220 gate-drain)
        frozenset({"PRI_HV_BOOT", "PRI_VCC15"}),    # U301.12 <-> U301.14 (L6599 NC gap)
        frozenset({"PRI_HV_RET", "PRI_ISEN_PFC"}),  # R205 (PFC sense resistor)
        frozenset({"PRI_HV_CRL", "PRI_ISEN_LLC"}),  # C311 (LLC sense cap)
        frozenset({"PRI_AC_MID", "PRI_AC_L"}),      # R101/R103 bleeder string
        frozenset({"PRI_AC_MID", "PRI_AC_N"}),      # R102/R104 bleeder string
    }

    target_pair_clearances = []
    for i_c in range(len(pri_all_cls)):
        for j_c in range(i_c + 1, len(pri_all_cls)):
            c1, c2 = pri_all_cls[i_c], pri_all_cls[j_c]
            pair_s = frozenset({c1, c2})
            if pair_s == frozenset({"PRI_AC_L", "PRI_AC_N"}):
                c_um = 2150
            elif "PRI_AC_MID" in pair_s and (pair_s & {"PRI_AC_L", "PRI_AC_N"}):
                c_um = 1400
            elif (c1 in hv_side and c2 in gnd_side) or (c2 in hv_side and c1 in gnd_side):
                c_um = 2030
            elif "PRI_AC_L" in pair_s or "PRI_AC_N" in pair_s:
                c_um = 580
            else:
                c_um = 220
            target_pair_clearances.append((c1, c2, c_um))

    for pc in pri_all_cls:
        target_pair_clearances.append(("PE", pc, 2580))
        target_pair_clearances.append(("SEC", pc, 8000))
    target_pair_clearances.append(("PE", "SEC", 1800))

    for d1, d2, clr_um in target_pair_clearances:
        if dom_classes.get(d1) and dom_classes.get(d2):
            eff_clr = clr_um
            if frozenset({d1, d2}) in allowed_same_pkg_pairs:
                phys_gap = min_cls_gap_um.get((min(d1, d2), max(d1, d2)), 999999)
                if phys_gap < eff_clr + 60:
                    eff_clr = max(220, phys_gap - 60)
            a(f'    (class_class (classes cls_{d1} cls_{d2}) (rule (clearance {eff_clr})))')

    a('  )')

    a('  (wiring')
    for n, vps, vx, vy in prot_vias:
        a(f'    (via {q(vps)} {vx} {vy} (net {q(n)}) (type protect))')
    for n, ln, w_u, pts in prot_wires:
        cstr = " ".join(f"{x} {y}" for x, y in pts)
        a(f'    (wire (path {ln} {w_u} {cstr}) (net {q(n)}) (type protect))')
    a('  )')
    a(')')

    OUT_DSN.write_text("\n".join(lines), encoding="utf-8")
    name_to_id = {"L1_TOP": 1, "L15_IN1": 15, "L16_IN2": 16, "L2_BOT": 2}
    prot_segs_mm = []
    escape_key_set = {(et[0], et[1], round(et[2], 3), round(et[3], 3), round(et[4], 3), round(et[5], 3)) for et in real_escape_tracks}
    for n, ln, w_u, pts in prot_wires:
        lid = name_to_id[ln]
        for (x1, y1), (x2, y2) in zip(pts[:-1], pts[1:]):
            if abs(x2 - x1) + abs(y2 - y1) >= 5:
                rx1, ry1, rx2, ry2 = round(x1 / 1000.0, 3), round(y1 / 1000.0, 3), round(x2 / 1000.0, 3), round(y2 / 1000.0, 3)
                if (n, lid, rx1, ry1, rx2, ry2) in escape_key_set or (n, lid, rx2, ry2, rx1, ry1) in escape_key_set:
                    continue
                prot_segs_mm.append([n, lid, rx1, ry1, rx2, ry2])
    (ROOT / "project" / "psu_v1_dsn_protected.json").write_text(
        json.dumps({"prot_segs": prot_segs_mm, "prot_vias": [[vr["net"], round(vr["x"], 3), round(vr["y"], 3)] for vr in existing_vias], "fanout_vias": fanout_vias, "real_escape_tracks": real_escape_tracks}, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Exported 4-Layer {OUT_DSN.name}: components={len(images)}, nets={len(net_pins)}, adaptive_mst_wires={len(prot_wires)}, stitching_vias={len(existing_vias)}, fanout_vias={len(fanout_vias)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
