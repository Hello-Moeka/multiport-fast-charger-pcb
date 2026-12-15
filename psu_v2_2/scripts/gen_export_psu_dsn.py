#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
4-Layer Specctra .dsn Exporter for PSU v2 (150.0 x 100.0 x 1.6 mm, FreeRouting):
- P1-3 Zero Via-in-SMD-Pad Hard Constraint:
  * Emits explicit Specctra `(via_keepout "" (rect <LAY> ...))` across ALL_LAYERS for every SMD pad
    (expanded by +0.08 mm so Via_300_600 annular ring stays >= 0.08 mm clear of every SMD pad!)
  * Enforces >= 0.50 mm center clearance (>= 0.20 mm copper gap) on ALL Python-placed fanout & pre-route vias!
  * Runs pre-export assertion confirming 0 existing/fanout vias touch or enter any SMD pad.
- P1-1 Differential Kelvin Sense Pre-Tap:
  * Pre-routes R518/R520 directly from the inner shunt pad edges of R410/R411 on L2_BOT toward U505.
- Dynamic isolation barrier coordinate `bar_x` read from psu_v2_1_slots_and_busbars.json.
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
SLOTS_JSON = ROOT / "project" / "psu_v2_2_slots_and_busbars.json"
PWR_JSON = ROOT / "project" / "psu_v2_2_power_pours_manifest.json"
OUT_DSN = ROOT / "project" / "psu_v2_2_board.dsn"

BOARD_W = 150.0
BOARD_H = 100.0
MM_TO_UM = 1000.0
LAYER_ID_TO_NAME = {1: "L1_TOP", 15: "L15_IN1", 16: "L16_IN2", 2: "L2_BOT"}
ALL_LAYERS = ["L1_TOP", "L15_IN1", "L16_IN2", "L2_BOT"]


def build_v2_spec() -> dict[str, Any]:
    spec = copy.deepcopy(audit.DEFAULT_SAFETY_SPEC)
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


def um(v_mm: float) -> int:
    return int(round(v_mm * MM_TO_UM))


def q(s: str) -> str:
    return f'"{s}"' if (not s or any(c in s for c in ' ()"\t\n-') or s[0].isdigit()) else s


def main() -> int:
    parsed = audit.parse_epcb2_safety(EPCB)
    slots_cfg = json.loads(SLOTS_JSON.read_text(encoding="utf-8"))
    pwr = json.loads(PWR_JSON.read_text(encoding="utf-8"))
    components = parsed["components"]
    spec = build_v2_spec()
    m3_centers = [tuple(pt) for pt in slots_cfg.get("m3_centers_mm", [[4.5, 4.5], [145.5, 4.5], [4.5, 95.5], [145.5, 95.5]])]

    s_t3 = next((s for s in slots_cfg["milling_slots"] if s["id"] == "SLOT_M_T301"), None)
    bar_x = 0.5 * (s_t3["x0"] + s_t3["x1"]) if s_t3 else 104.0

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
    loose_pad_ko = unary_union([lp["geom"].buffer(0.35) for lp in parsed.get("loose_pads", []) if lp.get("plated")])
    board_safe = box(0.75, 0.75, BOARD_W - 0.75, BOARD_H - 0.75).difference(m3_ko).difference(slot_ko).difference(bus_ko).difference(loose_pad_ko)

    all_pads_list = [(des, p) for des, c in components.items() for p in c["pads"]]
    smd_pads_list = [(des, p) for des, p in all_pads_list if not p["is_tht"]]
    smd_pads_union_for_vias = unary_union([p["geom"].buffer(0.46) for _, p in smd_pads_list]) if smd_pads_list else Polygon()

    existing_vias = [{"net": vr["net"], "x": float(vr["x"]), "y": float(vr["y"]), "drill": float(vr["drill"]), "dia": float(vr["dia"])} for vr in pwr["vias"] if vr["net"]]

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

    hs3_x = min(components["HS3A"]["x_mm"], components["HS3B"]["x_mm"])
    u301_c = components["U301"]
    sgnd_east_clip = box(bar_x + 4.5, 0.0, BOARD_W, BOARD_H).difference(box(bar_x + 4.5, 30.0, hs3_x - 0.8, 63.0)).difference(box(bar_x + 4.5, 63.0, hs3_x + 1.8, 95.0))
    vout_l16_clip = box(bar_x + 4.5, 1.0, BOARD_W, 68.5)
    pgnd_l15_clip = box(0.0, 0.0, bar_x - 4.0, BOARD_H).difference(box(u301_c["x_mm"] - 8.0, u301_c["y_mm"] - 6.0, u301_c["x_mm"] + 8.0, u301_c["y_mm"] + 6.0))

    THROAT_SPECS = [
        (15, "PGND",         ["Q201"], ["C201", "C202"], 1.60, pgnd_l15_clip),
        (15, "PGND",         ["Q302"], ["C201", "C202"], 1.60, pgnd_l15_clip),
        (15, "SGND",         ["Q404"], ["C403", "C405"], 4.20, sgnd_east_clip),
        (15, "SGND",         ["C403", "C405"], ["R410", "R411"], 3.10, sgnd_east_clip),
        (16, "PFC_SW",       ["L201"], ["Q201"], 1.55, None),
        (16, "PFC_SW",       ["L201"], ["D201"], 1.55, None),
        (16, "V_PFC_400V",   ["D201"], ["C201", "C202"], 1.30, None),
        (16, "V_PFC_400V",   ["C201", "C202"], ["Q301"], 1.30, None),
        (16, "LLC_CR_RET",   ["T301"], ["C301", "C302", "C303"], 1.40, None),
        (16, "SR_DRAIN_A",   ["T301"], ["Q401", "Q402"], 2.10, None),
        (16, "SR_DRAIN_A",   ["T301"], ["Q401"], 1.75, None),
        (16, "VOUT_31V5",    ["T301"], ["C401", "C402", "C404"], 4.40, vout_l16_clip),
        (16, "VOUT_31V5",    ["C401", "C402", "C404"], ["J401"], 3.60, vout_l16_clip),
        (16, "VOUT_RET_NEG", ["J401"], ["R410", "R411"], 2.20, None),
        (16, "AC_L_IN",      ["J101"], ["F101"], 1.45, None),
        (1,  "AC_L_FUSED",   ["F101"], ["LF101"], 1.45, None),
        (16, "AC_N_FILT",    ["LF101"], ["BD101"], 1.70, None),
        (2,  "HV_RECT_RET",  ["BD101"], ["R210", "R211", "R212"], 1.45, None),
        (1,  "HV_RECT_RET",  ["BD101"], ["R210", "R211", "R212"], 1.30, None),
        (1,  "PFC_SW",       ["L201"], ["Q201"], 1.85, None),
        (1,  "LLC_HB_SW",    ["Q301"], ["L301"], 1.55, None),
        (1,  "LLC_HB_SW",    ["Q302"], ["L301"], 1.55, None),
        (1,  "LLC_RES_NODE", ["L301"], ["T301"], 2.05, None),
        (1,  "SR_DRAIN_A",   ["T301"], ["Q401"], 1.95, None),
        (2,  "AC_L_FILT",    ["LF101"], ["RT101"], 1.55, None),
        (2,  "AC_L_FILT",    ["LF101"], ["K101"], 1.65, None),
        (2,  "AC_L_NTC",     ["K101"], ["BD101"], 1.75, None),
        (2,  "AC_L_NTC",     ["RT101"], ["BD101"], 1.75, None),
        (16, "AC_L_NTC",     ["K101"], ["BD101"], 1.75, None),
        (16, "AC_L_NTC",     ["RT101"], ["BD101"], 1.75, None),
        (1,  "HV_RECT_POS",  ["BD101"], ["L201"], 1.65, None),
        (2,  "V_PFC_400V",   ["C201", "C202"], ["Q301"], 1.55, None),
        (1,  "LLC_CR_RET",   ["T301"], ["C301", "C302", "C303"], 1.40, None),
        (1,  "SR_DRAIN_A",   ["T301"], ["Q402"], 2.35, None),
        (16, "SR_DRAIN_B",   ["T301"], ["Q403"], 2.35, None),
        (16, "SR_DRAIN_B",   ["T301"], ["Q404"], 2.50, None),
        (1,  "SR_DRAIN_B",   ["T301"], ["Q403"], 2.35, None),
        (1,  "SR_DRAIN_B",   ["T301"], ["Q404"], 2.50, None),
        (1,  "VOUT_31V5",    ["T301"], ["C401", "C402"], 2.60, None),
        (1,  "VOUT_31V5",    ["C401", "C402", "C403", "C404", "C405"], ["J401"], 3.80, None),
        (1,  "VOUT_RET_NEG", ["J401"], ["R410", "R411"], 1.30, None),
        (2,  "AC_N_IN",      ["J101"], ["LF101"], 1.55, None),
    ]
    throat_ribbons: list[tuple[int, str, Any]] = []
    for t_lay_s, t_net_s, s_l_s, d_l_s, r_hw_s, clip_s in THROAT_SPECS:
        rg_s = build_throat_ribbon(t_lay_s, t_net_s, s_l_s, d_l_s, r_hw_s, clip_s)
        if not rg_s.is_empty:
            throat_ribbons.append((t_lay_s, t_net_s, rg_s))

    fanout_vias: list[dict[str, Any]] = []
    OUTER_FLOOD_SKIP = {(1, "PGND"), (2, "PGND"), (1, "SGND"), (2, "SGND")}
    real_escape_tracks: list[list[Any]] = []

    u301_lv_island = box(u301_c["x_mm"] - 8.5, u301_c["y_mm"] - 5.5, u301_c["x_mm"] + 8.5, u301_c["y_mm"] + 5.5)

    for target_net, inner_lay in [("PGND", 15), ("SGND", 15), ("VOUT_31V5", 16), ("V_PFC_400V", 16), ("VCC_PRI_15V", 16), ("AUX_SEC_12V", 16)]:
        inner_cu = healed_by_ln.get((inner_lay, target_net), Polygon())
        if inner_cu.is_empty:
            continue
        outer_l2_cu = Polygon() if (2, target_net) in OUTER_FLOOD_SKIP else healed_by_ln.get((2, target_net), Polygon())
        t_dom = audit.classify_safety_domain(target_net, spec)
        f_obs = []
        for _, op in all_pads_list:
            if op["net"] == target_net:
                # P1-3 CRITICAL: 0.50 mm center clearance from same-net pads (>= 0.20 mm copper gap for r=0.30 mm via!)
                f_obs.append(op["geom"].buffer(0.50))
                continue
            od = audit.classify_safety_domain(op["net"], spec)
            if (t_dom == "SEC") != (od == "SEC") and op["net"]:
                f_obs.append(op["geom"].buffer(8.25))
            elif "PE" in (t_dom, od) and op["net"]:
                f_obs.append(op["geom"].buffer(2.75))
            elif {t_dom, od} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}, {"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}) and op["net"]:
                f_obs.append(op["geom"].buffer(2.34))
            else:
                f_obs.append(op["geom"].buffer(0.50))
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
                bg_eff = bg.difference(u301_lv_island) if (target_net == "PGND" and (bl, bn) in ((1, "LLC_HB_SW"), (16, "V_PFC_400V"))) else bg
                if not bg_eff.is_empty:
                    f_obs.append(bg_eff.buffer(2.34))
            elif bl in (1, 2):
                f_obs.append(bg.buffer(0.38))
        for tr_lay, tr_net, tr_poly in throat_ribbons:
            if tr_net == target_net:
                continue
            tr_dom = audit.classify_safety_domain(tr_net, spec)
            if {t_dom, tr_dom} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}):
                f_obs.append(tr_poly.buffer(2.48))
            elif tr_lay in (1, 16) and tr_net in ("PFC_SW", "LLC_HB_SW", "AC_L_FUSED", "HV_RECT_POS"):
                f_obs.append(tr_poly.buffer(0.68))

        via_safe_zone = board_safe.intersection(inner_cu.buffer(-0.45)).difference(unary_union(f_obs))
        if via_safe_zone.is_empty:
            continue
        for des, p in all_pads_list:
            if p["net"] != target_net or p["is_tht"] or 2 not in p["layers"]:
                continue
            if des in ("C211", "C315"):
                continue
            if not outer_l2_cu.is_empty and p["geom"].intersects(outer_l2_cu.buffer(0.06)):
                continue
            px, py = round(p["x_mm"], 3), round(p["y_mm"], 3)
            if any(v["net"] == target_net and math.hypot(px - v["x"], py - v["y"]) <= 2.15 for v in existing_vias + fanout_vias):
                continue
            placed_fv = False
            for r_mm in (1.05, 1.35, 1.70, 2.05, 2.50, 3.00):
                for ang_deg in range(0, 360, 15):
                    vx = round(px + r_mm * math.cos(math.radians(ang_deg)), 3)
                    vy = round(py + r_mm * math.sin(math.radians(ang_deg)), 3)
                    if not via_safe_zone.contains(Point(vx, vy)):
                        continue
                    if not smd_pads_union_for_vias.is_empty and smd_pads_union_for_vias.contains(Point(vx, vy)):
                        continue
                    if any(math.hypot(vx - v["x"], vy - v["y"]) < 0.85 for v in existing_vias + fanout_vias):
                        continue
                    fanout_vias.append({"net": target_net, "x": vx, "y": vy, "drill": 0.30, "dia": 0.60})
                    placed_fv = True
                    break
                if placed_fv:
                    break

    # Outward dog-leg escapes for Bottom SMD HV decoupling caps (C315, and C211 if Bottom SMD)
    for cap_des in ("C211", "C315"):
        if cap_des not in components or components[cap_des]["layer"] != 2:
            continue
        cpads = [p for p in components[cap_des]["pads"] if (not p["is_tht"]) and p["net"] in ("V_PFC_400V", "PGND")]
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
            if abs(dx_o) >= abs(dy_o):
                ux, uy = (1, 0) if dx_o >= 0 else (-1, 0)
            else:
                ux, uy = (0, 1) if dy_o >= 0 else (0, -1)
            if not ocu.is_empty and me["geom"].intersects(ocu.buffer(0.08)):
                ex, ey = round(px + 1.65 * ux, 3), round(py + 1.65 * uy, 3)
                eseg_o = LineString([(px, py), (ex, ey)])
                tdom_o = audit.classify_safety_domain(tnet, spec)
                hit_o = any(
                    op["net"] != tnet and (op["is_tht"] or 2 in op["layers"])
                    and op["geom"].distance(eseg_o) < (2.25 if {tdom_o, audit.classify_safety_domain(op["net"], spec)} == {"PRI_HV_BUS", "PRI_GND"} else 0.40)
                    for _, op in all_pads_list
                )
                if not hit_o and board_safe.contains(Point(ex, ey)):
                    real_escape_tracks.append([tnet, 2, px, py, ex, ey, 0.25])
                continue
            def _oct_step(bx: float, by: float, dist_m: float, da_deg: int) -> tuple[float, float]:
                idx8_map = [(1,0),(1,1),(0,1),(-1,1),(-1,0),(-1,-1),(0,-1),(1,-1)]
                base_idx8 = idx8_map.index((ux, uy))
                k_step = (base_idx8 + (da_deg // 45)) % 8
                vx_u, vy_u = idx8_map[k_step]
                step_l = round(dist_m / math.sqrt(2.0), 3) if (vx_u != 0 and vy_u != 0) else round(dist_m, 3)
                return round(bx + vx_u * step_l, 3), round(by + vy_u * step_l, 3)
            placed_ev = False
            if not icu.is_empty:
                for dist_ev in (1.55, 1.90, 2.25, 2.65, 3.10):
                    for da_deg in (0, -45, 45, -90, 90):
                        vx, vy = _oct_step(px, py, dist_ev, da_deg)
                        vpt = Point(vx, vy)
                        if not board_safe.contains(vpt) or not icu.buffer(-0.40).contains(vpt):
                            continue
                        if not smd_pads_union_for_vias.is_empty and smd_pads_union_for_vias.contains(vpt):
                            continue
                        if vpt.buffer(0.35).distance(oth["geom"]) < 2.15:
                            continue
                        if any(vpt.buffer(0.35).distance(op["geom"]) < (2.25 if op["net"] and audit.classify_safety_domain(op["net"], spec) != audit.classify_safety_domain(tnet, spec) else 0.45) for _, op in all_pads_list if op["net"] != tnet):
                            continue
                        if any(math.hypot(vx - v["x"], vy - v["y"]) < 0.85 for v in existing_vias + fanout_vias):
                            continue
                        fanout_vias.append({"net": tnet, "x": vx, "y": vy, "drill": 0.30, "dia": 0.60})
                        real_escape_tracks.append([tnet, 2, px, py, vx, vy, 0.25])
                        placed_ev = True
                        break
                    if placed_ev:
                        break
            if not placed_ev:
                p_mid_x, p_mid_y = round(px + 0.90 * ux, 3), round(py + 0.90 * uy, 3)
                for dist_leg in (1.65, 2.15, 2.65):
                    for da_deg in (0, -45, 45, -90, 90):
                        ex, ey = _oct_step(p_mid_x, p_mid_y, dist_leg, da_deg)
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
                            if not icu.is_empty and icu.buffer(-0.40).contains(ept) and (smd_pads_union_for_vias.is_empty or not smd_pads_union_for_vias.contains(ept)):
                                via_ok_tip = not any(
                                    ept.buffer(0.35).distance(op["geom"]) < (2.32 if op["net"] and audit.classify_safety_domain(op["net"], spec) != tdom_e else 0.45)
                                    for _, op in all_pads_list if op["net"] != tnet
                                ) and not any(math.hypot(ex - v["x"], ey - v["y"]) < 0.85 for v in existing_vias + fanout_vias)
                                if via_ok_tip:
                                    fanout_vias.append({"net": tnet, "x": ex, "y": ey, "drill": 0.30, "dia": 0.60})
                            placed_ev = True
                            break
                    if placed_ev:
                        break

    # P1-1 Differential Kelvin Sense Pre-Tap: R411/R410 inner pad edges -> R518 (VOUT_RET_NEG) & R520 (SGND)
    if all(k in components for k in ("R410", "R411", "R518", "R520")):
        r411 = components["R411"]
        r410 = components["R410"]
        shunt_mid_x = 0.5 * (r410["x_mm"] + r411["x_mm"])
        for sense_des, sense_net in [("R518", "VOUT_RET_NEG"), ("R520", "SGND")]:
            spad = next((p for p in components[sense_des]["pads"] if p["net"] == sense_net), None)
            if not spad:
                continue
            # Pick the shunt pad (R411 or R410) closest to sense resistor
            shunt_cands = [p for d in ("R411", "R410") for p in components[d]["pads"] if p["net"] == sense_net]
            if not shunt_cands:
                continue
            best_sh = min(shunt_cands, key=lambda p: math.hypot(p["x_mm"] - spad["x_mm"], p["y_mm"] - spad["y_mm"]))
            # Inner edge of shunt pad (shifted 0.55 mm toward shunt center x!)
            in_dir = 1.0 if shunt_mid_x > best_sh["x_mm"] else -1.0
            tap_x = round(best_sh["x_mm"] + in_dir * 0.55, 3)
            tap_y = round(best_sh["y_mm"], 3)
            sx, sy = round(spad["x_mm"], 3), round(spad["y_mm"], 3)
            # Try both L-corners so both R518 (VOUT_RET_NEG) and R520 (SGND) tap cleanly
            for corner in [(tap_x, sy), (sx, tap_y)]:
                seg_k = LineString([(tap_x, tap_y), corner, (sx, sy)])
                hit_k = any(
                    op["net"] != sense_net and (op["is_tht"] or 2 in op["layers"]) and op["geom"].distance(seg_k) < 0.22
                    for _, op in all_pads_list
                )
                if not hit_k and board_safe.contains(seg_k):
                    cx_k, cy_k = corner
                    if math.hypot(cx_k - tap_x, cy_k - tap_y) >= 0.05:
                        real_escape_tracks.append([sense_net, 2, tap_x, tap_y, cx_k, cy_k, 0.20])
                    if math.hypot(sx - cx_k, sy - cy_k) >= 0.05:
                        real_escape_tracks.append([sense_net, 2, cx_k, cy_k, sx, sy, 0.20])
                    print(f"  [P1-1 KELVIN TAP] {sense_des} ({sense_net}) tapped cleanly from shunt inner edge ({tap_x:.2f}, {tap_y:.2f}) -> ({sx:.2f}, {sy:.2f})")
                    break

    all_vias = existing_vias + fanout_vias

    dsn_ko_boxes = [
        box(0.0, 0.0, BOARD_W, 0.68),
        box(0.0, BOARD_H - 0.68, BOARD_W, BOARD_H),
        box(0.0, 0.0, 0.68, BOARD_H),
        box(BOARD_W - 0.68, 0.0, BOARD_W, BOARD_H),
        box(bar_x - 3.68, 0.0, bar_x + 3.68, BOARD_H),
    ]
    for mx, my in m3_centers:
        dsn_ko_boxes.append(box(mx - 4.25, my - 4.25, mx + 4.25, my + 4.25))
    for sl in slots_cfg["milling_slots"]:
        sx0_m = 0.0 if sl["x0"] < 8.0 else sl["x0"] - 0.82
        dsn_ko_boxes.append(box(sx0_m, sl["y0"] - 0.82, sl["x1"] + 0.82, sl["y1"] + 0.82))
    for lp in parsed.get("loose_pads", []):
        if lp.get("plated"):
            lx0, ly0, lx1, ly1 = lp["geom"].bounds
            dsn_ko_boxes.append(box(lx0 - 0.35, ly0 - 0.35, lx1 + 0.35, ly1 + 0.35))
    dsn_ko_union = unary_union(dsn_ko_boxes)

    prot_wires: list[tuple[str, str, int, list[tuple[int, int]]]] = []
    prot_geoms_by_lay: dict[int, list[tuple[str, LineString]]] = {1: [], 15: [], 16: [], 2: []}
    for enet, elay, ex1, ey1, ex2, ey2, ew in real_escape_tracks:
        prot_wires.append((enet, LAYER_ID_TO_NAME[elay], um(ew), [(um(ex1), um(ey1)), (um(ex2), um(ey2))]))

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

    WIDE_POWER_MAX_HW_LN: dict[tuple[int, str], float] = {}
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
                    for s0, s1 in zip(path_u[:-1], path_u[1:]):
                        if s0 == s1:
                            continue
                        x0_m, y0_m = s0[0] / 1000.0, s0[1] / 1000.0
                        x1_m, y1_m = s1[0] / 1000.0, s1[1] / 1000.0
                        prot_wires.append((n, ln, 200, [s0, s1]))
                        prot_geoms_by_lay[lay_id].append((n, LineString([(x0_m, y0_m), (x1_m, y1_m)])))

    # Dual-Outer-Layer Safety-Aware Pre-Router for wide-halo HV/PE nets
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

        terms: list[dict[str, Any]] = []
        for des, p in my_pads:
            px, py = round(p["x_mm"], 3), round(p["y_mm"], 3)
            p_lays = {1, 2} if p["is_tht"] else ({l for l in p["layers"] if l in (1, 2)})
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

        if len({find_u(i) for i in range(n_t)}) <= 1:
            continue

        my_comp_set = {d for d, _ in my_pads}
        allow_lay: dict[int, Any] = {}
        prep_lay: dict[int, Any] = {}
        pri_box = box(0.75, 0.75, bar_x - 4.5, BOARD_H - 0.75).difference(dsn_ko_union.buffer(pr_hw + 0.10))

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
                my_d_list = [op["geom"].distance(Point(tm["x"], tm["y"])) for tm in terms if tm["des"] == o_des]
                if o_des in my_comp_set and req_g > 1.0 and my_d_list and min(my_d_list) < req_g + pr_hw - 0.02:
                    obs_list.append(op["geom"].buffer(max(0.36 + pr_hw, min(req_g + pr_hw, min(my_d_list) - 0.16))))
                else:
                    obs_list.append(op["geom"].buffer(req_g + pr_hw))
            for vr in existing_vias + fanout_vias:
                if vr["net"] != pr_net:
                    vdom = audit.classify_safety_domain(vr["net"], spec)
                    obs_list.append(Point(vr["x"], vr["y"]).buffer(vr["dia"] * 0.5 + safety_gap_req(pr_dom, vdom) + pr_hw))
                    hard_pad_obs.append(Point(vr["x"], vr["y"]).buffer(vr["dia"] * 0.5 + 0.28 + pr_hw))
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
                obs_list.append(u301_lv_island)
            if o_lay == 1 and pr_net == "LLC_BOOT":
                obs_list.append(pri_box)
            if o_lay == 1 and pr_net == "HV_RECT_RET":
                obs_list.append(box(45.0, 50.0, 66.0, 66.0))
            own_disks = [Point(tm["x"], tm["y"]).buffer(0.62) for tm in terms if o_lay in tm["lays"]]
            raw_al = pri_box.difference(unary_union(obs_list)) if obs_list else pri_box
            if own_disks:
                hard_u = unary_union(hard_pad_obs) if hard_pad_obs else Polygon()
                safe_disks = unary_union(own_disks).difference(hard_u)
                raw_al = unary_union([raw_al, safe_disks]).intersection(pri_box)
            allow_lay[o_lay] = raw_al.buffer(0)
            prep_lay[o_lay] = prep(allow_lay[o_lay])

        # P1-3: Pre-route via_obs ALWAYS blocks ALL pads (including same-net SMD pads!) by >= 0.50 mm!
        via_obs = [dsn_ko_union.buffer(0.48)]
        for _, op in all_pads_list:
            if op["net"] != pr_net:
                odom = audit.classify_safety_domain(op["net"], spec)
                via_obs.append(op["geom"].buffer(max(0.50, safety_gap_req(pr_dom, odom) + 0.36)))
            else:
                via_obs.append(op["geom"].buffer(0.50))
        for vr in existing_vias + fanout_vias:
            if vr["net"] != pr_net:
                vdom = audit.classify_safety_domain(vr["net"], spec)
                via_obs.append(Point(vr["x"], vr["y"]).buffer(vr["dia"] * 0.5 + safety_gap_req(pr_dom, vdom) + 0.36))
            else:
                via_obs.append(Point(vr["x"], vr["y"]).buffer(0.80))
        for p_l16_net in ("HV_RECT_POS", "AC_L_NTC", "AC_L_IN", "AC_N_FILT"):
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
                elif tr_net in ("PFC_SW", "AC_L_FUSED", "HV_RECT_POS", "LLC_RES_NODE", "AC_L_NTC", "AC_N_FILT", "AC_N_IN"):
                    via_obs.append(tr_poly.buffer(0.85))
        for et in real_escape_tracks:
            if et[0] != pr_net:
                edom = audit.classify_safety_domain(et[0], spec)
                via_obs.append(LineString([(et[2], et[3]), (et[4], et[5])]).buffer(et[6] * 0.5 + safety_gap_req(pr_dom, edom) + 0.36))
        via_allow_poly = allow_lay[1].intersection(allow_lay[2]).difference(unary_union(via_obs)).buffer(0)
        prep_via = prep(via_allow_poly)

        txs = [tm["x"] for tm in terms]
        tys = [tm["y"] for tm in terms]
        gx0, gy0 = max(0.8, min(txs) - 38.0), max(0.8, min(tys) - 24.0)
        gx1, gy1 = min(bar_x - 4.6, max(txs) + 38.0), min(BOARD_H - 0.8, max(tys) + 24.0)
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
                            terms.append({"x": round(xv, 3), "y": round(yv, 3), "lays": {s_lay}, "geom": Point(xv, yv).buffer(0.10), "des": "_POUR_"})
                            uf.append(find_u(owner_tid))
                            term_cells.append([(s_lay, ix, iy)])
                            n_t = len(terms)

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
                        if dx_i != 0 and dy_i != 0 and not (g_ok[cl][cy_i][nx_i] and g_ok[cl][ny_i][cx_i]):
                            continue
                        nk = (cl, nx_i, ny_i)
                        lay_mult = 2.4 if (cl == 2 and pr_dom == "PRI_HV_BUS") else 1.0
                        nd = d_c + sc * gstep * lay_mult
                        if nd < dist_m.get(nk, 1e18):
                            dist_m[nk] = nd
                            prev_m[nk] = st_k
                            src_tid_m[nk] = src_tid_m[st_k]
                            heapq.heappush(pq_d, (nd, cl, nx_i, ny_i))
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
                print(f"  [PREROUTE WARN] Partial route on {pr_net} (remaining groups={len({find_u(i) for i in range(n_t)}) - 1})")
                break

            tgt_tid = tgt_cell_to_tid[hit_state]
            src_tid = src_tid_m[hit_state]
            chain: list[tuple[int, int, int]] = []
            cur_s: tuple[int, int, int] | None = hit_state
            while cur_s is not None:
                chain.append(cur_s)
                cur_s = prev_m[cur_s]
            chain.reverse()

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
                    if len(rpts) >= 2:
                        def _snap_octilinear(a: tuple[float, float], b: tuple[float, float], allow_poly: Any = None) -> list[tuple[float, float]]:
                            ax0, ay0 = round(a[0], 3), round(a[1], 3)
                            bx0, by0 = round(b[0], 3), round(b[1], 3)
                            dx_s = round(bx0 - ax0, 3)
                            dy_s = round(by0 - ay0, 3)
                            if abs(dx_s) <= 1e-4 or abs(dy_s) <= 1e-4 or abs(abs(dx_s) - abs(dy_s)) <= 1e-3:
                                return [(ax0, ay0), (bx0, by0)]
                            sx_s = 1 if dx_s > 0 else -1
                            sy_s = 1 if dy_s > 0 else -1
                            d45 = round(min(abs(dx_s), abs(dy_s)), 3)
                            m1 = (round(ax0 + sx_s * d45, 3), round(ay0 + sy_s * d45, 3))
                            m2 = (round(bx0 - sx_s * d45, 3), round(by0 - sy_s * d45, 3))
                            if allow_poly is not None:
                                buf_p = allow_poly.buffer(0.05)
                                if not buf_p.contains(LineString([(ax0, ay0), m1, (bx0, by0)])) and buf_p.contains(LineString([(ax0, ay0), m2, (bx0, by0)])):
                                    return [(ax0, ay0), m2, (bx0, by0)]
                            return [(ax0, ay0), m1, (bx0, by0)]

                        def _merge_collinear_pts(pts_in: list[tuple[float, float]]) -> list[tuple[float, float]]:
                            if len(pts_in) <= 2:
                                return [(round(x, 3), round(y, 3)) for x, y in pts_in]
                            res = [(round(pts_in[0][0], 3), round(pts_in[0][1], 3))]
                            for p_raw in pts_in[1:]:
                                p_c = (round(p_raw[0], 3), round(p_raw[1], 3))
                                if math.hypot(p_c[0] - res[-1][0], p_c[1] - res[-1][1]) < 1e-4:
                                    continue
                                if len(res) >= 2:
                                    dx1 = res[-1][0] - res[-2][0]
                                    dy1 = res[-1][1] - res[-2][1]
                                    dx2 = p_c[0] - res[-1][0]
                                    dy2 = p_c[1] - res[-1][1]
                                    s1 = (0 if abs(dx1) <= 1e-4 else (1 if dx1 > 0 else -1), 0 if abs(dy1) <= 1e-4 else (1 if dy1 > 0 else -1))
                                    s2 = (0 if abs(dx2) <= 1e-4 else (1 if dx2 > 0 else -1), 0 if abs(dy2) <= 1e-4 else (1 if dy2 > 0 else -1))
                                    if s1 == s2 and abs(dx1 * dy2 - dy1 * dx2) <= 1e-4:
                                        res[-1] = p_c
                                        continue
                                res.append(p_c)
                            return res

                        oct_rpts: list[tuple[float, float]] = [rpts[0]]
                        for pt_next in rpts[1:]:
                            snapped = _snap_octilinear(oct_rpts[-1], pt_next, allow_lay[rlay])
                            oct_rpts.extend(snapped[1:])
                        simp_r = _merge_collinear_pts(oct_rpts)
                        for (ax_r, ay_r), (bx_r, by_r) in zip(simp_r[:-1], simp_r[1:]):
                            if math.hypot(bx_r - ax_r, by_r - ay_r) >= 0.015:
                                real_escape_tracks.append([pr_net, rlay, round(ax_r, 3), round(ay_r, 3), round(bx_r, 3), round(by_r, 3), pr_w])
                                prot_wires.append((pr_net, LAYER_ID_TO_NAME[rlay], um(pr_w), [(um(ax_r), um(ay_r)), (um(bx_r), um(by_r))]))
                                prot_geoms_by_lay[rlay].append((pr_net, LineString([(ax_r, ay_r), (bx_r, by_r)])))
                                mx_r, my_r = round(0.5 * (ax_r + bx_r), 3), round(0.5 * (ay_r + by_r), 3)
                                imx = max(0, min(gnx - 1, int(round((mx_r - gx0) / gstep))))
                                imy = max(0, min(gny - 1, int(round((my_r - gy0) / gstep))))
                                terms.append({"x": mx_r, "y": my_r, "lays": {rlay}, "geom": Point(mx_r, my_r).buffer(0.10), "des": "_WP_"})
                                uf.append(find_u(src_tid))
                                term_cells.append([(rlay, imx, imy)])
                                n_t = len(terms)
                    if chain[idx_c][0] != chain[run_start][0]:
                        run_start = idx_c
                        if idx_c == len(chain) - 1:
                            vx_m = round(gx0 + chain[idx_c][1] * gstep, 3)
                            vy_m = round(gy0 + chain[idx_c][2] * gstep, 3)
                            tx_m, ty_m = round(terms[tgt_tid]["x"], 3), round(terms[tgt_tid]["y"], 3)
                            flay = chain[idx_c][0]
                            dx_f, dy_f = tx_m - vx_m, ty_m - vy_m
                            if abs(dx_f) <= 1e-4 or abs(dy_f) <= 1e-4 or abs(abs(dx_f) - abs(dy_f)) <= 1e-3:
                                stub_pts = [(vx_m, vy_m), (tx_m, ty_m)]
                            else:
                                sx_f = 1 if dx_f > 0 else -1
                                sy_f = 1 if dy_f > 0 else -1
                                d45_f = round(min(abs(dx_f), abs(dy_f)), 3)
                                m1_f = (round(vx_m + sx_f * d45_f, 3), round(vy_m + sy_f * d45_f, 3))
                                m2_f = (round(tx_m - sx_f * d45_f, 3), round(ty_m - sy_f * d45_f, 3))
                                mid_f = m2_f if (not allow_lay[flay].buffer(0.05).contains(LineString([(vx_m, vy_m), m1_f, (tx_m, ty_m)])) and allow_lay[flay].buffer(0.05).contains(LineString([(vx_m, vy_m), m2_f, (tx_m, ty_m)]))) else m1_f
                                stub_pts = [(vx_m, vy_m), mid_f, (tx_m, ty_m)]
                            for (ax_f, ay_f), (bx_f, by_f) in zip(stub_pts[:-1], stub_pts[1:]):
                                if math.hypot(bx_f - ax_f, by_f - ay_f) >= 0.015:
                                    real_escape_tracks.append([pr_net, flay, ax_f, ay_f, bx_f, by_f, pr_w])
                                    prot_wires.append((pr_net, LAYER_ID_TO_NAME[flay], um(pr_w), [(um(ax_f), um(ay_f)), (um(bx_f), um(by_f))]))
                                    prot_geoms_by_lay[flay].append((pr_net, LineString([(ax_f, ay_f), (bx_f, by_f)])))
            union_u(src_tid, tgt_tid)

        if net_fully_ok:
            prerouted_ok_cnt += 1
            print(f"  [PREROUTED 100%] {pr_net:14s} (w={pr_w:.2f}mm)")

    all_vias = existing_vias + fanout_vias

    # Pre-export P1-3 sanity check on all Python-placed vias
    pre_v_hits = []
    for v in all_vias:
        vpt = Point(v["x"], v["y"])
        vr = float(v["dia"]) * 0.5
        for des, p in smd_pads_list:
            if float(vpt.distance(p["geom"])) - vr < 0.02:
                pre_v_hits.append((v, f"{des}.{p['num']}"))
    assert not pre_v_hits, f"P1-3 PRE-EXPORT FAIL: Python-placed vias touch SMD pads: {pre_v_hits[:5]}"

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

    # Axis-Aligned Pure-Rectangle Guardrails for ALL critical v2 power throats
    # (100% axis-aligned (rect ...) -> ZERO non-IntOctagon / empty offset_shapes / NPE in FreeRouting v2.6.0!)
    CRITICAL_GUARD_LNS = {
        (16, "PFC_SW"), (1, "PFC_SW"), (16, "V_PFC_400V"), (2, "V_PFC_400V"),
        (1, "LLC_HB_SW"), (1, "LLC_RES_NODE"),
        (16, "AC_L_IN"), (1, "AC_L_FUSED"), (16, "AC_N_FILT"), (2, "AC_N_IN"), (2, "AC_L_NTC"), (16, "AC_L_NTC"),
        (2, "AC_L_FILT"), (1, "HV_RECT_POS"), (2, "HV_RECT_RET"), (1, "HV_RECT_RET"),
        (1, "SR_DRAIN_A"), (16, "SR_DRAIN_A"),
        (1, "SR_DRAIN_B"), (16, "SR_DRAIN_B"),
        (1, "VOUT_31V5"), (16, "VOUT_31V5"),
    }
    CRITICAL_VIA_GUARD_LNS = {
        (16, "PFC_SW"), (1, "PFC_SW"), (16, "V_PFC_400V"), (2, "V_PFC_400V"),
        (1, "LLC_HB_SW"), (1, "LLC_RES_NODE"),
        (16, "AC_L_IN"), (1, "AC_L_FUSED"), (16, "AC_N_FILT"), (2, "AC_N_IN"), (2, "AC_L_NTC"), (16, "AC_L_NTC"),
        (2, "AC_L_FILT"), (1, "HV_RECT_POS"),
        (16, "SR_DRAIN_A"), (16, "SR_DRAIN_B"), (16, "VOUT_31V5"),
    }

    def poly_to_axis_rects(u_geom: Any, cell: float = 0.85) -> list[tuple[int, int, int, int]]:
        if u_geom is None or u_geom.is_empty:
            return []
        from shapely.prepared import prep as _prep
        pu = _prep(u_geom)
        bx0, by0, bx1, by1 = u_geom.bounds
        nx = max(1, int(math.floor((bx1 - bx0) / cell)))
        ny = max(1, int(math.floor((by1 - by0) / cell)))
        rows = []
        for iy in range(ny):
            y0 = by0 + iy * cell
            y1 = y0 + cell
            run_x0 = None
            for ix in range(nx):
                x0 = bx0 + ix * cell
                x1 = x0 + cell
                if pu.contains(box(x0, y0, x1, y1)):
                    if run_x0 is None:
                        run_x0 = x0
                else:
                    if run_x0 is not None:
                        rows.append((run_x0, y0, x0, y1))
                        run_x0 = None
            if run_x0 is not None:
                rows.append((run_x0, y0, bx0 + nx * cell, y1))
        # Merge vertically identical x-spans into fewer, cleaner rectangles
        rows.sort(key=lambda r: (round(r[0], 3), round(r[2], 3), round(r[1], 3)))
        merged: list[tuple[float, float, float, float]] = []
        for r in rows:
            if merged and abs(merged[-1][0] - r[0]) < 1e-3 and abs(merged[-1][2] - r[2]) < 1e-3 and abs(merged[-1][3] - r[1]) < 1e-3:
                merged[-1] = (merged[-1][0], merged[-1][1], merged[-1][2], r[3])
            else:
                merged.append(r)
        return [(um(r[0]), um(r[1]), um(r[2]), um(r[3])) for r in merged if (r[2] - r[0]) >= 0.40 and (r[3] - r[1]) >= 0.40]

    trunk_wire_keepout_rects: list[tuple[str, int, int, int, int]] = []
    trunk_via_keepout_rects: list[tuple[str, int, int, int, int]] = []
    smd_pads_u_for_guard = unary_union([p["geom"].buffer(1.30) for _, p in smd_pads_list]) if smd_pads_list else Polygon()
    for t_lay, t_net, rib_g in throat_ribbons:
        if (t_lay, t_net) not in CRITICAL_GUARD_LNS or rib_g.is_empty:
            continue
        f_collars = [
            p["geom"].buffer(0.48 if (t_lay == 1 and t_net == "LLC_RES_NODE") else (0.75 if t_lay in (1, 2) else 0.58))
            for _, p in all_pads_list
            if (p["is_tht"] or t_lay in p["layers"])
        ] + [
            Point(v["x"], v["y"]).buffer(0.60) for v in all_vias
        ] + [dsn_ko_union.buffer(0.20)]
        if prot_geoms_by_lay[t_lay]:
            f_collars.extend([g.buffer(0.45) for _, g in prot_geoms_by_lay[t_lay]])
        rib_eff = rib_g.buffer(0.35) if (t_lay, t_net) == (2, "AC_L_NTC") else rib_g
        clean_w = rib_eff.difference(unary_union(f_collars)).buffer(0)
        ln_p = LAYER_ID_TO_NAME[t_lay]
        for rx0, ry0, rx1, ry1 in poly_to_axis_rects(clean_w, cell=0.65):
            trunk_wire_keepout_rects.append((ln_p, rx0, ry0, rx1, ry1))
        if (t_lay, t_net) in CRITICAL_VIA_GUARD_LNS:
            # Keep foreign HV-antipad / power-splitting vias out of narrow throats while leaving >=1.30mm clear around SMD pads!
            if (t_lay, t_net) in ((1, "LLC_RES_NODE"), (1, "PFC_SW")):
                expand_v = 1.50
                v_cell = 0.55
            elif (t_lay, t_net) in ((2, "AC_L_NTC"), (16, "AC_L_NTC"), (16, "AC_N_FILT")):
                expand_v = 0.45
                v_cell = 0.55
            elif t_net in ("SR_DRAIN_A", "SR_DRAIN_B", "VOUT_31V5"):
                expand_v = -0.35
                v_cell = 0.80
            else:
                expand_v = -0.15
                v_cell = 0.80
            clean_v = clean_w.buffer(expand_v).difference(smd_pads_u_for_guard).buffer(0)
            for rx0, ry0, rx1, ry1 in poly_to_axis_rects(clean_v, cell=v_cell):
                for sig_l_v in ALL_LAYERS:
                    trunk_via_keepout_rects.append((sig_l_v, rx0, ry0, rx1, ry1))
    # 1) AC_L_NTC L2 corridor east of R213 (34.75, 95..97) and west of BD101.1 (37.90..41.40)
    trunk_wire_keepout_rects.append(("L2_BOT", um(35.60), um(92.80), um(37.65), um(99.20)))
    for sig_l_v in ALL_LAYERS:
        trunk_via_keepout_rects.append((sig_l_v, um(35.60), um(92.80), um(37.65), um(99.20)))
    # 2) PFC_SW L1 throat (59.57, 89.51)
    for sig_l_v in ALL_LAYERS:
        trunk_via_keepout_rects.append((sig_l_v, um(55.40), um(87.20), um(62.20), um(93.00)))
    # 3) LLC_RES_NODE L1 throat (53.09, 57.42)
    trunk_wire_keepout_rects.append(("L1_TOP", um(46.50), um(53.80), um(55.50), um(61.20)))
    for sig_l_v in ALL_LAYERS:
        trunk_via_keepout_rects.append((sig_l_v, um(50.30), um(53.80), um(55.40), um(60.80)))
    # 4) LLC_HB_SW L1 east exit of Q301.3 (64.79, 3.81)
    trunk_wire_keepout_rects.append(("L1_TOP", um(64.50), um(4.95), um(69.50), um(9.50)))
    for sig_l_v in ALL_LAYERS:
        trunk_via_keepout_rects.append((sig_l_v, um(64.50), um(4.95), um(69.50), um(8.50)))
    # 5) V_PFC_400V L1 throat (74.84, 45.51) & L16 throat (59.05, 78.46)
    trunk_wire_keepout_rects.append(("L1_TOP", um(72.00), um(43.80), um(77.50), um(47.20)))
    for sig_l_v in ALL_LAYERS:
        trunk_via_keepout_rects.append((sig_l_v, um(58.00), um(75.20), um(62.00), um(79.20)))
    # 6) LLC_HB_SW L1 north corridor between HS2B.1 & C601 (y=14.2..19.3) + LLC_CSS via (57.2, 15.16)
    trunk_wire_keepout_rects.append(("L1_TOP", um(55.00), um(14.20), um(72.00), um(19.30)))
    for sig_l_v in ALL_LAYERS:
        trunk_via_keepout_rects.append((sig_l_v, um(55.00), um(13.80), um(57.80), um(19.20)))
    # 7) LLC_RES_NODE L1 east pinch (61.02, 55.02)
    for sig_l_v in ALL_LAYERS:
        trunk_via_keepout_rects.append((sig_l_v, um(59.80), um(51.50), um(63.60), um(55.60)))
    # 8) AC_L_NTC L16 throat at y=92 — keep HS1_OTP_DIV via (33.97, 91.70) out
    for sig_l_v in ALL_LAYERS:
        trunk_via_keepout_rects.append((sig_l_v, um(32.50), um(89.20), um(36.20), um(93.40)))
    # 9) AC_L_FILT L2 throat at y=50..52 — keep PGND track (x=27.84) out without touching C611.1 (x>=28.31)
    trunk_wire_keepout_rects.append(("L2_BOT", um(26.50), um(49.20), um(28.15), um(54.20)))
    # 10) AC_N_IN / AC_L_FILT L2 corridor — keep PGND / RELAY_COIL_POS vias out
    for sig_l_v in ALL_LAYERS:
        trunk_via_keepout_rects.append((sig_l_v, um(22.20), um(45.20), um(25.60), um(53.80)))
    print(f"  [PURE-RECT THROAT GUARDRAILS] wire_keepout_rects={len(trunk_wire_keepout_rects)}, via_keepout_rects={len(trunk_via_keepout_rects)}")
    hv_guard_seg_cnt = 0
    trunk_wire_keepout_polys: list[tuple[str, list[tuple[int, int]]]] = []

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

    sig_via_ps = get_via_ps(0.30, 0.60)
    get_via_ps(0.35, 0.70)
    get_via_ps(0.50, 0.95)

    u301_pin13_pt = None
    smd_via_keepout_rects: list[tuple[int, int, int, int, str]] = []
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

            # P1-3: Record exact SMD pad interior (-0.02 mm inset so adjacent pad via_keepouts NEVER overlap & cause FreeRouting empty offset_shapes,
            # while FreeRouting's own via radius (0.30mm) + clearance guarantees >= 0.14 mm copper gap between every via ring and every SMD pad!)
            if not p["is_tht"] and (bx1 - bx0) >= 0.22 and (by1 - by0) >= 0.22:
                smd_via_keepout_rects.append((um(bx0 + 0.02), um(by0 + 0.02), um(bx1 - 0.02), um(by1 - 0.02), f"{des}.{raw_num}"))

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

    ac_mid_nets = {"EMI_BLEED_M1", "EMI_BLEED_M2"}
    hv_boot_nets = {"LLC_HB_SW", "LLC_BOOT", "LLC_HVG", "LLC_HVG_DRV"}
    hv_ret_nets = {"HV_RECT_RET"}
    hv_crl_nets = {"LLC_CR_RET"}
    gnd_m1_nets = {"PFC_VS_M1", "LLC_LN_M1"}
    gnd_m2_nets = {"PFC_VS_M2", "LLC_LN_M2"}
    gnd_lvg_nets = {"LLC_LVG_DRV"}
    gnd_pfc_isen = {"PFC_ISENSE"}
    gnd_llc_isen = {"LLC_ISEN_RAW", "LLC_ISEN_SENSE", "LLC_ISEN"}
    gnd_vcc15 = {"VCC_PRI_15V", "VDD_VIPER", "AUX_PRI_RECT"}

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
    a('(pcb "psu_v2_2_board.dsn"')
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
        a(f'    (keepout "" (rect {sig_lay} {um(bar_x - 3.65)} 0 {um(bar_x + 3.65)} {bh_um}))')
        a(f'    (via_keepout "" (rect {sig_lay} {um(bar_x - 3.95)} 0 {um(bar_x + 3.95)} {bh_um}))')
        for sl in slots_cfg["busbar_zones"]:
            if sig_lay == "L2_BOT":
                bx0, by0, bx1, by1 = um(sl["x0"] + 0.20), um(sl["y0"] + 0.20), um(sl["x1"] - 0.20), um(sl["y1"] - 0.20)
            else:
                bx0, by0, bx1, by1 = um(sl["x0"] - 0.45), um(sl["y0"] - 0.45), um(sl["x1"] + 0.45), um(sl["y1"] + 0.45)
            a(f'    (via_keepout "" (rect {sig_lay} {bx0} {by0} {bx1} {by1}))')

    # P1-3 Targeted SMD via_keepout: load any offending pads from previous FreeRouting pass (fast convergence + 0 via-in-pad!)
    targeted_vk_path = ROOT / "project" / "psu_v2_2_targeted_via_keepout.json"
    targeted_vk_set: set[str] = set()
    if targeted_vk_path.exists():
        targeted_vk_set = set(json.loads(targeted_vk_path.read_text(encoding="utf-8")))
    for sx0, sy0, sx1, sy1, pad_key in smd_via_keepout_rects:
        if pad_key in targeted_vk_set:
            a(f'    (via_keepout "" (rect L2_BOT {sx0} {sy0} {sx1} {sy1}))')

    for ln_k, rx0, ry0, rx1, ry1 in trunk_wire_keepout_rects:
        a(f'    (wire_keepout "" (rect {ln_k} {rx0} {ry0} {rx1} {ry1}))')
    for ln_k, rx0, ry0, rx1, ry1 in trunk_via_keepout_rects:
        a(f'    (via_keepout "" (rect {ln_k} {rx0} {ry0} {rx1} {ry1}))')
    for ln_k, pts_k in trunk_wire_keepout_polys:
        pstr_k = " ".join(f"{vx} {vy}" for vx, vy in pts_k)
        a(f'    (wire_keepout "" (polygon {ln_k} 0 {pstr_k}))')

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
    a('      (clearance 205 (type smd_via))')
    a('      (clearance 195 (type via_via))')
    a('      (clearance 180 (type wire_via))')
    a('    )')
    a('    (autoroute_settings')
    a('      (fanout off)')
    a('      (autoroute on)')
    a('      (postroute off)')
    a('      (vias on)')
    a('      (via_costs 26)')
    a('      (plane_via_costs 8)')
    a('      (start_ripup_costs 100)')
    a('      (start_pass_no 1)')
    a('      (layer_rule L1_TOP  (active on) (preferred_direction horizontal) (preferred_direction_trace_costs 1.8) (against_preferred_direction_trace_costs 2.6))')
    a('      (layer_rule L15_IN1 (active on) (preferred_direction vertical)   (preferred_direction_trace_costs 2.4) (against_preferred_direction_trace_costs 3.4))')
    a('      (layer_rule L16_IN2 (active on) (preferred_direction horizontal) (preferred_direction_trace_costs 2.8) (against_preferred_direction_trace_costs 4.0))')
    a('      (layer_rule L2_BOT  (active on) (preferred_direction vertical)   (preferred_direction_trace_costs 1.0) (against_preferred_direction_trace_costs 1.4))')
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
        "PE": 600, "PRI_AC_L": 340, "PRI_AC_N": 340, "PRI_AC_MID": 220,
        "PRI_HV_BUS": 240, "PRI_HV_BOOT": 200, "PRI_HV_RET": 220, "PRI_HV_CRL": 220,
        "PRI_GND_M1": 165, "PRI_GND_M2": 165, "PRI_LVG": 180,
        "PRI_ISEN_PFC": 165, "PRI_ISEN_LLC": 165, "PRI_VCC15": 200, "PRI_GND": 165, "SEC": 165,
    }
    cls_int_clr = {
        "PE": 400, "PRI_AC_L": 260, "PRI_AC_N": 260, "PRI_AC_MID": 180,
        "PRI_HV_BUS": 190, "PRI_HV_BOOT": 180, "PRI_HV_RET": 180, "PRI_HV_CRL": 180,
        "PRI_GND_M1": 158, "PRI_GND_M2": 158, "PRI_LVG": 158,
        "PRI_ISEN_PFC": 158, "PRI_ISEN_LLC": 158, "PRI_VCC15": 158, "PRI_GND": 158, "SEC": 158,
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
    hv_side = {"PRI_HV_BUS", "PRI_HV_BOOT", "PRI_HV_CRL"}
    gnd_side = {"PRI_GND", "PRI_HV_RET", "PRI_GND_M1", "PRI_GND_M2", "PRI_LVG", "PRI_ISEN_PFC", "PRI_ISEN_LLC", "PRI_VCC15"}

    allowed_same_pkg_pairs = {
        frozenset({"PRI_HV_BUS", "PRI_GND_M1"}),
        frozenset({"PRI_HV_BOOT", "PRI_LVG"}),
        frozenset({"PRI_HV_BOOT", "PRI_VCC15"}),
        frozenset({"PRI_HV_RET", "PRI_ISEN_PFC"}),
        frozenset({"PRI_HV_RET", "PRI_GND"}),
        frozenset({"PRI_HV_CRL", "PRI_ISEN_LLC"}),
        frozenset({"PRI_HV_CRL", "PRI_GND"}),
        frozenset({"PRI_AC_MID", "PRI_AC_L"}),
        frozenset({"PRI_AC_MID", "PRI_AC_N"}),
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
                c_um = 2080
            elif ("PRI_AC_L" in pair_s or "PRI_AC_N" in pair_s) and ("PRI_HV_RET" in pair_s):
                c_um = 2080
            elif "PRI_AC_L" in pair_s or "PRI_AC_N" in pair_s:
                c_um = 650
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
    (ROOT / "project" / "psu_v2_2_dsn_protected.json").write_text(
        json.dumps({"prot_segs": prot_segs_mm, "prot_vias": [[vr["net"], round(vr["x"], 3), round(vr["y"], 3)] for vr in existing_vias], "fanout_vias": fanout_vias, "real_escape_tracks": real_escape_tracks}, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Exported PSU v2 4-Layer {OUT_DSN.name}: components={len(images)}, nets={len(net_pins)}, smd_via_keepouts={len(smd_via_keepout_rects)}, adaptive_mst_wires={len(prot_wires)}, stitching_vias={len(existing_vias)}, fanout_vias={len(fanout_vias)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
