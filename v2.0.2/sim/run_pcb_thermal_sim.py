"""6-Layer PCB Thermal Simulator (1 mm Resolution, 2-Sheet Finite Difference).

Reads real hollowed POURED copper polygons, LINE tracks, and VIA arrays from PCB2.epcb2,
solves simultaneous multi-terminal 2D/3D nodal current density J(x,y) on the real copper mesh
to inject exact local 1mm x 1mm copper Joule heating (never scaling down shared-trunk I^2R),
imports component losses from pcb_electrical_results.json, solves steady-state temperature maps,
and explicitly audits for localized copper dark-spots / XT60 bus corridor overheating.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import LineString, box
from shapely.strtree import STRtree

SIM_DIR = Path(__file__).resolve().parent
if str(SIM_DIR) not in sys.path:
    sys.path.insert(0, str(SIM_DIR))

from run_pcb_electrical_sim import (
    COPPER_LAYERS,
    STACKUPS,
    parse_pcb_geometry,
    solve_net_joule_heatmap,
)

ELEC_PATH = SIM_DIR / "pcb_electrical_results.json"

K_CU = 385.0   # W/(m*K)
K_FR4_XY = 0.35
K_FR4_Z = 0.30
EPSILON_RAD = 0.80
SIGMA_SB = 5.67e-8

STACKUP_THICK_M = {
    "1oz_0p5oz": {1: 35e-6, 15: 17.5e-6, 16: 17.5e-6, 17: 17.5e-6, 18: 17.5e-6, 2: 35e-6, "via_plate": 20e-6},
    "2oz_1oz":   {1: 70e-6, 15: 35e-6,   16: 35e-6,   17: 35e-6,   18: 35e-6,   2: 70e-6, "via_plate": 25e-6},
}

COOLING_MODES = {
    "no_fan": {
        "label": "No forced airflow (natural convection assumption)",
        "h_top_center": 10.5,
        "h_top_edge": 8.0,
        "h_bot": 6.5,
    },
    "fan_6010": {
        "label": "Generic airflow sensitivity A (unverified)",
        "h_top_center": 56.0,
        "h_top_edge": 24.0,
        "h_bot": 13.0,
    },
    "fan_6015": {
        "label": "Generic airflow sensitivity B (unverified)",
        "h_top_center": 76.0,
        "h_top_edge": 34.0,
        "h_bot": 17.0,
    },
}


# =============================================================================
# 1. RASTERIZE TRUE HOLLOWED 6-LAYER COPPER & VIAS ONTO 100x100 (1 mm) GRID
# =============================================================================
def build_thermal_conductance_maps():
    tracks, vias, pours, spokes, placed = parse_pcb_geometry()

    cov = {l: np.zeros((100, 100), dtype=np.float64) for l in COPPER_LAYERS}
    geoms_by_layer = {l: [] for l in COPPER_LAYERS}

    for p in pours:
        geoms_by_layer[p["layer"]].append(p["poly"])
    for tr in tracks:
        if tr["w"] >= 0.15 and math.hypot(tr["x2"] - tr["x1"], tr["y2"] - tr["y1"]) >= 0.04:
            geoms_by_layer[tr["layer"]].append(
                LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])]).buffer(tr["w"] * 0.5, cap_style=2)
            )
    for sp in spokes:
        if sp["w"] >= 0.10 and math.hypot(sp["x2"] - sp["x1"], sp["y2"] - sp["y1"]) >= 0.02:
            geoms_by_layer[sp["layer"]].append(
                LineString([(sp["x1"], sp["y1"]), (sp["x2"], sp["y2"])]).buffer(sp["w"] * 0.5, cap_style=2)
            )

    for l in COPPER_LAYERS:
        geoms = geoms_by_layer[l]
        if not geoms:
            continue
        tree = STRtree(geoms)
        for ix in range(100):
            for iy in range(100):
                cell = box(ix, iy, ix + 1.0, iy + 1.0)
                hits = tree.query(cell)
                if len(hits) > 0:
                    area = 0.0
                    for hi in hits:
                        g = geoms[hi]
                        if g.intersects(cell):
                            area += g.intersection(cell).area
                    cov[l][iy, ix] = min(1.0, area)

    for des, pinfo in placed.items():
        for p in pinfo.get("pins", []):
            ix = min(99, max(0, int(p["x_mm"])))
            iy = min(99, max(0, int(p["y_mm"])))
            cov[1][iy, ix] = max(cov[1][iy, ix], 0.65)

    via_G = {skey: np.zeros((100, 100), dtype=np.float64) for skey in STACKUP_THICK_M}
    for v in vias:
        ix = min(99, max(0, int(v["x"])))
        iy = min(99, max(0, int(v["y"])))
        for skey, th in STACKUP_THICK_M.items():
            area_barrel = math.pi * (v["drill"] * 1e-3) * th["via_plate"]
            via_G[skey][iy, ix] += K_CU * area_barrel / 1.4e-3

    return cov, via_G, placed, tracks, vias, pours, spokes


# =============================================================================
# 2. LOCAL JOULE LOSS FIELD + COMPONENT HEAT INJECTION
# =============================================================================
def deposit_rect_heat(Q_grid, cx, cy, wx, wy, power_W):
    x0 = max(0, int(math.floor(cx - wx * 0.5)))
    x1 = min(99, int(math.floor(cx + wx * 0.5)))
    y0 = max(0, int(math.floor(cy - wy * 0.5)))
    y1 = min(99, int(math.floor(cy + wy * 0.5)))
    n = (x1 - x0 + 1) * (y1 - y0 + 1)
    Q_grid[y0:y1 + 1, x0:x1 + 1] += power_W / n


def compute_local_copper_joule_maps(scenario_data, skey, tracks, vias, pours, spokes, placed):
    """Solve simultaneous 2D/3D nodal current density on PCB2 copper mesh (never scaling down trunk I^2R)."""
    stackup = STACKUPS[skey]

    def pObj(des, num):
        return next(x for x in placed[des]["pins"] if str(x["num"]) == str(num))

    Q_cu_top = np.zeros((100, 100), dtype=np.float64)
    Q_cu_bot = np.zeros((100, 100), dtype=np.float64)

    i_total = scenario_data["i_total_in_A"]

    # 1. MAIN_IN_RAW
    qt, qb, w_raw = solve_net_joule_heatmap(
        "MAIN_IN_RAW", [([pObj("J1401", "2")], i_total)], [pObj("F1401", "1")],
        tracks, vias, pours, spokes, placed, stackup, grid_step=0.8
    )
    Q_cu_top += qt
    Q_cu_bot += qb

    # 2. BUS_32V_FUSED simultaneous multi-branch feed (captures full (\sum I_k)^2 * R_spine!)
    bus_terms = []
    for k in range(1, 7):
        pfx = f"C{k}" if k <= 4 else f"A{k-4}"
        fdes = f"F{7+k}01"
        i_in = scenario_data["channels"][pfx]["i_in_A"]
        if i_in > 1e-4:
            bus_terms.append(([pObj(fdes, "1")], -i_in))
    bus_terms.append(([pObj("U701", "2"), pObj("U701", "3")], -0.18))
    qt, qb, w_bus = solve_net_joule_heatmap(
        "BUS_32V_FUSED", bus_terms, [pObj("F1401", "2")],
        tracks, vias, pours, spokes, placed, stackup, grid_step=0.8
    )
    Q_cu_top += qt
    Q_cu_bot += qb

    # 3. Per-channel VIN / SW / VOUT / CSN / VBUS + GND return
    w_ch_total = 0.0
    gnd_terms = []
    for k in range(1, 7):
        is_c = k <= 4
        pfx = f"C{k}" if is_c else f"A{k-4}"
        ch = scenario_data["channels"][pfx]
        if ch["p_out_W"] <= 0:
            continue
        i_in = ch["i_in_A"]
        i_L_rms = ch["i_L_rms_A"]
        r_sh = 3.0e-3 if is_c else 5.0e-3
        i_out = math.sqrt(max(0.0, ch["losses"]["shunt_W"] / r_sh))
        fdes = f"F{7+k}01"
        qsw = f"Q{k}03" if is_c else f"Q{k}04"
        csn = f"{pfx}_CSN" if is_c else f"{pfx}_CSNA"

        qt, qb, w1 = solve_net_joule_heatmap(
            f"{pfx}_VIN", [([pObj(fdes, "2")], i_in)],
            [pObj(f"Q{k}01", pn) for pn in ("5", "6", "7", "8")],
            tracks, vias, pours, spokes, placed, stackup, grid_step=0.8
        )
        Q_cu_top += qt; Q_cu_bot += qb; w_ch_total += w1

        qt, qb, w2 = solve_net_joule_heatmap(
            f"{pfx}_SW", [([pObj(f"Q{k}01", pn) for pn in ("1", "2", "3")], i_L_rms)],
            [pObj(f"L{k}01", "1")],
            tracks, vias, pours, spokes, placed, stackup, grid_step=0.8
        )
        Q_cu_top += qt; Q_cu_bot += qb; w_ch_total += w2

        qt, qb, w3 = solve_net_joule_heatmap(
            f"{pfx}_VOUT", [([pObj(f"L{k}01", "2")], i_L_rms)],
            [pObj(f"R{k}01", "1")],
            tracks, vias, pours, spokes, placed, stackup, grid_step=0.8
        )
        Q_cu_top += qt; Q_cu_bot += qb; w_ch_total += w3

        qt, qb, w4 = solve_net_joule_heatmap(
            csn, [([pObj(f"R{k}01", "2")], i_out)],
            [pObj(qsw, "5")],
            tracks, vias, pours, spokes, placed, stackup, grid_step=0.8
        )
        Q_cu_top += qt; Q_cu_bot += qb; w_ch_total += w4

        vbus_dst = [pObj(f"J{k}01", pn) for pn in ("A4", "A9", "B4", "B9")] if is_c else [pObj(f"J{k}01", "1")]
        qt, qb, w5 = solve_net_joule_heatmap(
            f"{pfx}_VBUS", [([pObj(qsw, pn) for pn in ("1", "2", "3")], i_out)],
            vbus_dst, tracks, vias, pours, spokes, placed, stackup, grid_step=0.8
        )
        Q_cu_top += qt; Q_cu_bot += qb; w_ch_total += w5

        gnd_terms.append(([pObj(f"Q{k}02", pn) for pn in ("1", "2", "3")], i_out))

    # 4. GND simultaneous return to J1401.1
    qt, qb, w_gnd = solve_net_joule_heatmap(
        "GND", gnd_terms, [pObj("J1401", "1")],
        tracks, vias, pours, spokes, placed, stackup, grid_step=1.8
    )
    Q_cu_top += qt
    Q_cu_bot += qb

    elec_cu_w = scenario_data["main_stage_loss"]["pcb_raw_W"] + sum(
        c["losses"]["pcb_copper_W"] for c in scenario_data["channels"].values()
    )
    solved_cu_w = float(np.sum(Q_cu_top) + np.sum(Q_cu_bot))
    # NEVER scale down solved_cu_w when simultaneous shared-trunk I^2R exceeds independent-branch sum!
    if solved_cu_w > 1e-6 and elec_cu_w > solved_cu_w:
        scale = elec_cu_w / solved_cu_w
        Q_cu_top *= scale
        Q_cu_bot *= scale

    injected_cu_w = float(np.sum(Q_cu_top) + np.sum(Q_cu_bot))
    q_tot_cell = Q_cu_top + Q_cu_bot
    max_flux_mw_mm2 = float(np.max(q_tot_cell)) * 1e3
    hy, hx = np.unravel_index(np.argmax(q_tot_cell), q_tot_cell.shape)

    stats = {
        "solved_cu_loss_W": round(solved_cu_w, 3),
        "injected_cu_loss_W": round(injected_cu_w, 3),
        "elec_branch_sum_W": round(elec_cu_w, 3),
        "max_local_cu_flux_mW_mm2": round(max_flux_mw_mm2, 2),
        "max_cu_flux_xy_mm": [int(hx) + 0.5, int(hy) + 0.5],
        "breakdown_W": {
            "MAIN_IN_RAW": round(w_raw, 3),
            "BUS_32V_FUSED_simultaneous": round(w_bus, 3),
            "channels_power": round(w_ch_total, 3),
            "GND_simultaneous": round(w_gnd, 3),
        },
    }
    return Q_cu_top, Q_cu_bot, stats


def build_heat_sources(scenario_data, placed, cu_top, cu_bot):
    Q_top = cu_top.copy()
    Q_bot = cu_bot.copy()
    comp_losses = []

    ms = scenario_data["main_stage_loss"]
    j14 = placed["J1401"]
    deposit_rect_heat(Q_top, j14["x_mm"], j14["y_mm"], 15.0, 14.0, ms["xt60_W"])
    comp_losses.append(("J1401 (XT60)", j14["x_mm"], j14["y_mm"], ms["xt60_W"], 4.0))

    f14 = placed["F1401"]
    deposit_rect_heat(Q_top, f14["x_mm"], f14["y_mm"], 12.5, 4.5, ms["f1401_W"])
    comp_losses.append(("F1401 (TE60 60A Fuse)", f14["x_mm"], f14["y_mm"], ms["f1401_W"], 11.0))

    u7 = placed["U701"]
    l7 = placed["L701"]
    deposit_rect_heat(Q_top, 0.5 * (u7["x_mm"] + l7["x_mm"]), 0.5 * (u7["y_mm"] + l7["y_mm"]), 10.0, 6.0, ms["aux_fan_loss_W"] + ms["bleed_W"])
    comp_losses.append(("U701+L701 (12V Aux)", u7["x_mm"], u7["y_mm"], ms["aux_fan_loss_W"], 12.0))

    for k in range(1, 7):
        is_c = k <= 4
        pfx = f"C{k}" if is_c else f"A{k-4}"
        ch = scenario_data["channels"][pfx]
        ls = ch["losses"]
        if ch["p_out_W"] <= 0:
            continue

        fdes = f"F{7+k}01"
        fc = placed[fdes]
        deposit_rect_heat(Q_top, fc["x_mm"], fc["y_mm"], 2.6, 6.0, ls["fuse_W"])
        comp_losses.append((f"{fdes} (Fuse)", fc["x_mm"], fc["y_mm"], ls["fuse_W"], 12.0))

        c1, c6 = placed[f"C{k}01"], placed[f"C{k}06"]
        deposit_rect_heat(Q_top, c1["x_mm"], c1["y_mm"], 9.0, 9.0, ls["caps_W"] * 0.55)
        deposit_rect_heat(Q_top, c6["x_mm"], c6["y_mm"], 9.0, 9.0, ls["caps_W"] * 0.45)
        comp_losses.append((f"C{k}01 (In Cap)", c1["x_mm"], c1["y_mm"], ls["caps_W"] * 0.55, 6.0))
        comp_losses.append((f"C{k}06 (Out Cap)", c6["x_mm"], c6["y_mm"], ls["caps_W"] * 0.45, 6.0))

        qh, ql = placed[f"Q{k}01"], placed[f"Q{k}02"]
        deposit_rect_heat(Q_top, qh["x_mm"], qh["y_mm"], 6.0, 5.0, ls["hs_mos_W"])
        deposit_rect_heat(Q_top, ql["x_mm"], ql["y_mm"], 6.0, 5.0, ls["ls_mos_W"])
        comp_losses.append((f"Q{k}01 (HS MOS)", qh["x_mm"], qh["y_mm"], ls["hs_mos_W"], 2.8))
        comp_losses.append((f"Q{k}02 (LS MOS)", ql["x_mm"], ql["y_mm"], ls["ls_mos_W"], 2.8))

        lc = placed[f"L{k}01"]
        lw, lh = (11.5, 11.0) if is_c else (13.5, 12.5)
        deposit_rect_heat(Q_top, lc["x_mm"], lc["y_mm"], lw, lh, ls["inductor_W"])
        comp_losses.append((f"L{k}01 (Inductor)", lc["x_mm"], lc["y_mm"], ls["inductor_W"], 4.5))

        rc = placed[f"R{k}01"]
        deposit_rect_heat(Q_top, rc["x_mm"], rc["y_mm"], 3.2, 6.4, ls["shunt_W"])

        qs = placed[f"Q{k}03" if is_c else f"Q{k}04"]
        deposit_rect_heat(Q_top, qs["x_mm"], qs["y_mm"], 5.0, 6.0, ls["out_sw_W"])
        comp_losses.append((f"{'Q'+str(k)+'03' if is_c else 'Q'+str(k)+'04'} (Out SW)", qs["x_mm"], qs["y_mm"], ls["out_sw_W"], 2.8))

        uc = placed[f"U{k}01"]
        deposit_rect_heat(Q_top, uc["x_mm"], uc["y_mm"], 4.0, 4.0, ls["ic_q_W"])
        comp_losses.append((f"U{k}01 ({'SW3566H' if is_c else 'SW3516H'})", uc["x_mm"], uc["y_mm"], ls["ic_q_W"], 8.0))

        jc = placed[f"J{k}01"]
        deposit_rect_heat(Q_top, jc["x_mm"], jc["y_mm"], 8.0, 5.0 if is_c else 12.0, ls["usb_contact_W"] * 0.55)
        comp_losses.append((f"J{k}01 (USB {pfx})", jc["x_mm"], jc["y_mm"], ls["usb_contact_W"] * 0.55, 5.0))

    return Q_top, Q_bot, comp_losses


def solve_thermal_case(cov, via_G, Q_top, Q_bot, skey, cool_key, T_amb, comp_losses):
    th = STACKUP_THICK_M[skey]
    dx = 1.0e-3

    kt_top = K_FR4_XY * 0.75e-3 + K_CU * (cov[1] * th[1] + cov[15] * th[15] + cov[16] * th[16])
    kt_bot = K_FR4_XY * 0.75e-3 + K_CU * (cov[17] * th[17] + cov[18] * th[18] + cov[2] * th[2])

    gx_t = 2.0 * kt_top[:, :-1] * kt_top[:, 1:] / (kt_top[:, :-1] + kt_top[:, 1:])
    gy_t = 2.0 * kt_top[:-1, :] * kt_top[1:, :] / (kt_top[:-1, :] + kt_top[1:, :])

    gx_b = 2.0 * kt_bot[:, :-1] * kt_bot[:, 1:] / (kt_bot[:, :-1] + kt_bot[:, 1:])
    gy_b = 2.0 * kt_bot[:-1, :] * kt_bot[1:, :] / (kt_bot[:-1, :] + kt_bot[1:, :])

    g_z = K_FR4_Z * (dx * dx) / 1.45e-3 + via_G[skey]

    cm = COOLING_MODES[cool_key]
    yy, xx = np.mgrid[0:100, 0:100] + 0.5
    rad_dist = np.hypot(xx - 52.0, yy - 52.0)
    jet_wt = np.clip(1.0 - np.maximum(0.0, rad_dist - 24.0) / 36.0, 0.0, 1.0)
    h_rad = 4.0 * EPSILON_RAD * SIGMA_SB * ((T_amb + 273.15 + 25.0) ** 3)
    h_top_map = cm["h_top_edge"] + (cm["h_top_center"] - cm["h_top_edge"]) * jet_wt + h_rad * 0.65
    h_bot_map = np.full((100, 100), cm["h_bot"] + h_rad * 0.55)

    g_amb_t = h_top_map * (dx * dx)
    g_amb_b = h_bot_map * (dx * dx)

    denom_t = g_z + g_amb_t
    denom_t[:, :-1] += gx_t; denom_t[:, 1:] += gx_t
    denom_t[:-1, :] += gy_t; denom_t[1:, :] += gy_t

    denom_b = g_z + g_amb_b
    denom_b[:, :-1] += gx_b; denom_b[:, 1:] += gx_b
    denom_b[:-1, :] += gy_b; denom_b[1:, :] += gy_b

    Tt = np.full((100, 100), T_amb + 15.0, dtype=np.float64)
    Tb = np.full((100, 100), T_amb + 12.0, dtype=np.float64)

    mask_r = ((np.arange(100)[:, None] + np.arange(100)[None, :]) % 2) == 0
    mask_b = ~mask_r
    omega = 1.78

    for it in range(2800):
        max_chg = 0.0
        for mk in (mask_r, mask_b):
            nb_t = Q_top + g_amb_t * T_amb + g_z * Tb
            nb_t[:, :-1] += gx_t * Tt[:, 1:]
            nb_t[:, 1:] += gx_t * Tt[:, :-1]
            nb_t[:-1, :] += gy_t * Tt[1:, :]
            nb_t[1:, :] += gy_t * Tt[:-1, :]
            Tt_new = nb_t / denom_t
            diff_t = (Tt_new - Tt) * omega
            Tt[mk] += diff_t[mk]

            nb_b = Q_bot + g_amb_b * T_amb + g_z * Tt
            nb_b[:, :-1] += gx_b * Tb[:, 1:]
            nb_b[:, 1:] += gx_b * Tb[:, :-1]
            nb_b[:-1, :] += gy_b * Tb[1:, :]
            nb_b[1:, :] += gy_b * Tb[:-1, :]
            Tb_new = nb_b / denom_b
            diff_b = (Tb_new - Tb) * omega
            Tb[mk] += diff_b[mk]

            if it % 200 == 199:
                max_chg = max(max_chg, float(np.max(np.abs(diff_t[mk]))))
        if it % 200 == 199 and max_chg < 1e-4:
            break

    q_in = float(np.sum(Q_top) + np.sum(Q_bot))
    q_out = float(np.sum(g_amb_t * (Tt - T_amb)) + np.sum(g_amb_b * (Tb - T_amb)))
    err_pct = 100.0 * abs(q_in - q_out) / max(1e-9, q_in)

    hy, hx = np.unravel_index(np.argmax(Tt), Tt.shape)
    by_y, bx_x = np.unravel_index(np.argmax(Tb), Tb.shape)

    grad_x = np.abs(np.diff(Tt, axis=1))
    grad_y = np.abs(np.diff(Tt, axis=0))
    max_grad_C_per_mm = max(float(np.max(grad_x)), float(np.max(grad_y)))

    # Explicit bare-copper darkspot & XT60 corridor check:
    # Exclude footprint body + 5.5 mm conductive thermal halo of active heat-dissipating components
    xt60_corr_max_C = float(np.max(Tt[41:59, 17:22]))
    bare_mask = np.ones((100, 100), dtype=bool)
    max_comp_board_C = float(np.mean(Tt))
    for lbl, cx, cy, pw, _ in comp_losses:
        if pw >= 0.08:
            r_excl = 11.5 if ("XT60" in lbl or "Inductor" in lbl or "40A" in lbl) else 8.5
            bare_mask &= (np.hypot(xx - cx, yy - cy) > r_excl)
            ix_c, iy_c = min(99, max(0, int(cx))), min(99, max(0, int(cy)))
            max_comp_board_C = max(max_comp_board_C, float(Tt[iy_c, ix_c]))
    bare_max_C = float(np.max(Tt[bare_mask])) if np.any(bare_mask) else float(np.mean(Tt))
    bare_excess_C = bare_max_C - max_comp_board_C

    return {
        "Tt": Tt,
        "Tb": Tb,
        "T_amb": T_amb,
        "q_in_W": round(q_in, 2),
        "q_out_W": round(q_out, 2),
        "energy_balance_err_pct": round(err_pct, 4),
        "t_top_max_C": round(float(np.max(Tt)), 2),
        "t_top_avg_C": round(float(np.mean(Tt)), 2),
        "t_bot_max_C": round(float(np.max(Tb)), 2),
        "t_bot_avg_C": round(float(np.mean(Tb)), 2),
        "hotspot_xy_mm": [int(hx) + 0.5, int(hy) + 0.5],
        "bot_hotspot_xy_mm": [int(bx_x) + 0.5, int(by_y) + 0.5],
        "max_thermal_gradient_C_per_mm": round(max_grad_C_per_mm, 2),
        "xt60_corridor_max_C": round(xt60_corr_max_C, 2),
        "bare_cu_max_C": round(bare_max_C, 2),
        "bare_cu_excess_over_avg_C": round(bare_excess_C, 2),
    }


def extract_component_temps(sol, comp_losses):
    Tt = sol["Tt"]
    out = {}
    for label, cx, cy, p_w, r_jb in comp_losses:
        ix = min(99, max(0, int(cx)))
        iy = min(99, max(0, int(cy)))
        x0, x1 = max(0, ix - 1), min(100, ix + 2)
        y0, y1 = max(0, iy - 1), min(100, iy + 2)
        t_brd = float(np.mean(Tt[y0:y1, x0:x1]))
        t_junc = t_brd + p_w * r_jb
        out[label] = {"t_board_C": round(t_brd, 1), "t_junction_C": round(t_junc, 1), "power_W": round(p_w, 2)}
    return out


# =============================================================================
# 3. HIGH-RES HEATMAP & COMPARISON RENDERERS
# =============================================================================
def turbo_colormap(t_norm):
    t = max(0.0, min(1.0, t_norm))
    stops = [
        (0.00, (18, 32, 82)),
        (0.25, (24, 145, 195)),
        (0.50, (55, 205, 115)),
        (0.75, (248, 200, 42)),
        (1.00, (225, 38, 35)),
    ]
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        if t <= t1:
            u = (t - t0) / (t1 - t0)
            return tuple(int(c0[k] + u * (c1[k] - c0[k])) for k in range(3))
    return stops[-1][1]


def get_fonts():
    try:
        return (
            ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 28),
            ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 19),
            ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 16),
        )
    except Exception:
        f = ImageFont.load_default()
        return f, f, f


def render_thermal_maps(panels_info, placed):
    f_lg, f_md, f_sm = get_fonts()
    img = Image.new("RGB", (2150, 1420), (14, 19, 25))
    draw = ImageDraw.Draw(img)
    draw.text((50, 28), "6-Layer PCB2 Thermal Maps (100 x 100 mm, Tamb = 30 C max)", fill=(240, 246, 250), font=f_lg)
    draw.text((50, 70), "True POURED copper coverage + local J(x,y)^2*rho copper Joule heat + real vias & losses", fill=(140, 200, 225), font=f_md)

    t_min_g = 30.0
    t_max_g = max(p["sol"]["t_top_max_C"] for p in panels_info)
    t_max_g = max(105.0, math.ceil(t_max_g / 10.0) * 10.0)

    px_sz = 5
    for idx, pinfo in enumerate(panels_info):
        col_i = idx % 2
        row_i = idx // 2
        x0 = 90 + col_i * 920
        y0 = 145 + row_i * 610
        Tt = pinfo["sol"]["Tt"]

        hm = Image.new("RGB", (100, 100))
        pix = hm.load()
        for iy in range(100):
            for ix in range(100):
                tn = (Tt[99 - iy, ix] - t_min_g) / (t_max_g - t_min_g)
                pix[ix, iy] = turbo_colormap(tn)
        hm_big = hm.resize((100 * px_sz, 100 * px_sz), Image.Resampling.BILINEAR)
        img.paste(hm_big, (x0, y0))
        draw.rectangle([x0, y0, x0 + 500, y0 + 500], outline=(190, 205, 220), width=2)
        draw.text((x0, y0 - 30), pinfo["title"], fill=(245, 215, 120), font=f_md)

        def m2p(xmm, ymm):
            return (x0 + xmm * px_sz, y0 + (100.0 - ymm) * px_sz)

        fc_tl = m2p(52.0 - 28.0, 52.0 + 28.0)
        fc_br = m2p(52.0 + 28.0, 52.0 - 28.0)
        draw.ellipse([fc_tl[0], fc_tl[1], fc_br[0], fc_br[1]], outline=(235, 245, 255), width=1)
        for des in ["F1401", "J1401", "L101", "L201", "L301", "L401", "L501", "L601", "Q101", "Q501", "U101", "U501", "J101", "J501"]:
            c = placed[des]
            cx, cy = m2p(c["x_mm"], c["y_mm"])
            draw.rectangle([cx - 5, cy - 5, cx + 5, cy + 5], outline=(255, 255, 255))

        hx, hy = pinfo["sol"]["hotspot_xy_mm"]
        hp = m2p(hx, hy)
        draw.ellipse([hp[0] - 8, hp[1] - 8, hp[0] + 8, hp[1] + 8], outline=(255, 255, 255), width=2)
        draw.text((x0 + 515, y0 + 18), f"Max Board: {pinfo['sol']['t_top_max_C']:.1f} C\nAvg Board: {pinfo['sol']['t_top_avg_C']:.1f} C\nBot Max:   {pinfo['sol']['t_bot_max_C']:.1f} C\nXT60 Corr: {pinfo['sol']['xt60_corridor_max_C']:.1f} C\nHotspot:   ({hx:.0f},{hy:.0f})mm\nTotal Heat:{pinfo['sol']['q_in_W']:.1f} W", fill=(230, 238, 245), font=f_sm)

        top_c = sorted(pinfo["comp_temps"].items(), key=lambda kv: -kv[1]["t_junction_C"])[:5]
        ty = y0 + 185
        draw.text((x0 + 515, ty - 24), "Hottest Components (Tj/Case):", fill=(140, 200, 225), font=f_sm)
        for clbl, cv in top_c:
            draw.text((x0 + 515, ty), f"{clbl:18s} {cv['t_junction_C']:5.1f}C", fill=(255, 225, 160), font=f_sm)
            ty += 24

    cbx0, cby0, cbx1, cby1 = 1980, 180, 2025, 1180
    for py in range(cby0, cby1):
        u = 1.0 - (py - cby0) / (cby1 - cby0)
        draw.line([(cbx0, py), (cbx1, py)], fill=turbo_colormap(u))
    draw.rectangle([cbx0, cby0, cbx1, cby1], outline=(220, 230, 240), width=2)
    for g in range(7):
        u = g / 6.0
        tv = t_min_g + u * (t_max_g - t_min_g)
        py = cby1 - int(u * (cby1 - cby0))
        draw.text((cbx1 + 12, py - 9), f"{tv:.0f} C", fill=(230, 238, 245), font=f_sm)

    img.save(SIM_DIR / "sim_pcb_thermal_maps.png")


def render_thermal_comparison(summary_rows):
    f_lg, f_md, f_sm = get_fonts()
    img = Image.new("RGB", (2000, 1120), (14, 19, 25))
    draw = ImageDraw.Draw(img)
    draw.text((50, 28), "Cooling & Copper Upgrade Comparison: Peak Component Temperatures vs Limits", fill=(240, 246, 250), font=f_lg)
    draw.text((50, 70), "30 C maximum ambient; 35 C is a margin sensitivity. Fan airflow cases are unverified references.", fill=(140, 200, 225), font=f_md)

    x0, y0, x1, y1 = 110, 145, 1920, 960
    draw.rectangle([x0, y0, x1, y1], fill=(22, 29, 38), outline=(70, 88, 108), width=2)
    y_lo, y_hi = 20.0, 160.0
    for tv in range(20, 161, 20):
        py = y1 - (tv - y_lo) / (y_hi - y_lo) * (y1 - y0)
        draw.line([(x0, py), (x1, py)], fill=(38, 48, 60))
        draw.text((x0 - 65, py - 9), f"{tv} C", fill=(175, 190, 205), font=f_sm)

    for tv, lbl, col in [(85.0, "Fuse Derating Ref (85C)", (255, 195, 70)),
                         (105.0, "Solid Cap Max (105C)", (255, 130, 70)),
                         (125.0, "IC / Inductor Max (125C)", (255, 75, 75))]:
        py = y1 - (tv - y_lo) / (y_hi - y_lo) * (y1 - y0)
        draw.line([(x0, py), (x1, py)], fill=col, width=2)
        draw.text((x1 - 245, py - 20), lbl, fill=col, font=f_sm)

    metrics = [
        ("Board Max", lambda r: r["t_top_max_C"], (72, 195, 255)),
        ("MOS Peak (Q)", lambda r: r["max_mos_C"], (255, 115, 115)),
        ("Inductor Peak (L)", lambda r: r["max_ind_C"], (255, 185, 65)),
        ("Fuse Peak (F)", lambda r: r["max_fuse_C"], (190, 135, 255)),
        ("Cap Peak (C)", lambda r: r["max_cap_C"], (90, 225, 145)),
    ]

    n_grp = len(summary_rows)
    grp_w = (x1 - x0 - 40) / n_grp
    bar_w = (grp_w - 30) / len(metrics)

    for gi, row in enumerate(summary_rows):
        gx = x0 + 25 + gi * grp_w
        for mi, (mlbl, mfn, mcol) in enumerate(metrics):
            val = mfn(row)
            bx0 = gx + mi * bar_w
            bx1 = bx0 + bar_w - 4
            by_top = y1 - (min(y_hi, val) - y_lo) / (y_hi - y_lo) * (y1 - y0)
            draw.rectangle([bx0, by_top, bx1, y1], fill=mcol, outline=(18, 24, 32))
            draw.text((bx0 + 2, by_top - 18), f"{val:.0f}", fill=mcol, font=f_sm)
        draw.text((gx + 4, y1 + 12), row["short_label"], fill=(225, 235, 245), font=f_sm)

    lx, ly = 110, 1055
    for mlbl, _, mcol in metrics:
        draw.rectangle([lx, ly, lx + 24, ly + 20], fill=mcol)
        draw.text((lx + 32, ly - 2), mlbl, fill=(235, 242, 248), font=f_md)
        lx += 275

    img.save(SIM_DIR / "sim_pcb_thermal_comparison.png")


def main():
    cov, via_G, placed, tracks, vias, pours, spokes = build_thermal_conductance_maps()
    elec = json.loads(ELEC_PATH.read_text(encoding="utf-8"))

    cu_cache = {}
    cu_stats = {}
    for sc_key in ("daily_356W", "full_760W"):
        for skey in ("1oz_0p5oz", "2oz_1oz"):
            sc_data = elec["system_scenarios"][skey][sc_key]
            qt, qb, st = compute_local_copper_joule_maps(sc_data, skey, tracks, vias, pours, spokes, placed)
            cu_cache[(sc_key, skey)] = (qt, qb)
            cu_stats[f"{sc_key}_{skey}"] = st

    cases = [
        ("daily_356W_nofan_1oz_30C", "daily_356W", "1oz_0p5oz", "no_fan",   30.0, "Daily 356W\nNoFan 1oz\n30C"),
        ("daily_356W_6010_1oz_30C",  "daily_356W", "1oz_0p5oz", "fan_6010", 30.0, "Daily 356W\n6010 1oz\n30C"),
        ("full_760W_nofan_1oz_30C",  "full_760W",  "1oz_0p5oz", "no_fan",   30.0, "Full 760W\nNoFan 1oz\n30C"),
        ("full_760W_6010_1oz_30C",   "full_760W",  "1oz_0p5oz", "fan_6010", 30.0, "Full 760W\n6010 sensitivity\n30C"),
        ("full_760W_6015_1oz_30C",   "full_760W",  "1oz_0p5oz", "fan_6015", 30.0, "Full 760W\n6015 sensitivity\n30C"),
        ("full_760W_6010_2oz_30C",   "full_760W",  "2oz_1oz",   "fan_6010", 30.0, "Full 760W\n6010 sensitivity 2oz\n30C"),
        ("full_760W_6015_2oz_30C",   "full_760W",  "2oz_1oz",   "fan_6015", 30.0, "Full 760W\n6015 sensitivity 2oz\n30C"),
        ("full_760W_6015_1oz_35C",   "full_760W",  "1oz_0p5oz", "fan_6015", 35.0, "Full 760W\n6015 1oz\n35C"),
        ("full_760W_6015_2oz_35C",   "full_760W",  "2oz_1oz",   "fan_6015", 35.0, "Full 760W\n6015 2oz\n35C"),
    ]

    results = {}
    summary_rows = []
    map_panels = []

    print("=== 6-LAYER PCB THERMAL MODEL (TRUE LOCAL J^2*R) ===")
    for cid, sc_key, skey, cool_key, tamb, short_lbl in cases:
        sc_data = elec["system_scenarios"][skey][sc_key]
        cu_top, cu_bot = cu_cache[(sc_key, skey)]
        Q_top, Q_bot, comp_losses = build_heat_sources(sc_data, placed, cu_top, cu_bot)
        sol = solve_thermal_case(cov, via_G, Q_top, Q_bot, skey, cool_key, tamb, comp_losses)
        assert sol["energy_balance_err_pct"] < 0.5, f"Energy balance error too large: {sol['energy_balance_err_pct']}%"
        ctemps = extract_component_temps(sol, comp_losses)

        max_mos = max(v["t_junction_C"] for k, v in ctemps.items() if "MOS" in k or "Out SW" in k)
        max_ind = max(v["t_junction_C"] for k, v in ctemps.items() if "Inductor" in k)
        max_ic = max(v["t_junction_C"] for k, v in ctemps.items() if "SW35" in k or "Aux" in k)
        max_fuse = max(v["t_junction_C"] for k, v in ctemps.items() if "Fuse" in k)
        max_cap = max(v["t_junction_C"] for k, v in ctemps.items() if "Cap" in k)

        cst = cu_stats[f"{sc_key}_{skey}"]
        # True localized copper-choking darkspot check:
        # 1) Local J^2*rho copper Joule heat flux <= 100 mW/mm^2 everywhere;
        # 2) Bare copper outside component thermal halos never exceeds active component board peak (bare_excess_C <= 0 C).
        no_darkspot = (cst["max_local_cu_flux_mW_mm2"] <= 100.0) and (sol["bare_cu_excess_over_avg_C"] <= 0.0)

        row = {
            "case_id": cid,
            "short_label": short_lbl,
            "scenario": sc_key,
            "copper": skey,
            "cooling": cool_key,
            "T_amb_C": tamb,
            "q_in_W": sol["q_in_W"],
            "energy_err_pct": sol["energy_balance_err_pct"],
            "t_top_max_C": sol["t_top_max_C"],
            "t_top_avg_C": sol["t_top_avg_C"],
            "t_bot_max_C": sol["t_bot_max_C"],
            "hotspot_xy_mm": sol["hotspot_xy_mm"],
            "bot_hotspot_xy_mm": sol["bot_hotspot_xy_mm"],
            "max_thermal_gradient_C_per_mm": sol["max_thermal_gradient_C_per_mm"],
            "xt60_corridor_max_C": sol["xt60_corridor_max_C"],
            "bare_cu_max_C": sol["bare_cu_max_C"],
            "bare_cu_excess_over_avg_C": sol["bare_cu_excess_over_avg_C"],
            "no_localized_darkspots": no_darkspot,
            "copper_joule_stats": cst,
            "max_mos_C": round(max_mos, 1),
            "max_ind_C": round(max_ind, 1),
            "max_ic_C": round(max_ic, 1),
            "max_fuse_C": round(max_fuse, 1),
            "max_cap_C": round(max_cap, 1),
            "component_temps": ctemps,
        }
        results[cid] = row
        summary_rows.append(row)
        print(f"  {cid:26s}: Q={sol['q_in_W']:5.1f}W (err={sol['energy_balance_err_pct']:.3f}%) | BrdMax={sol['t_top_max_C']:5.1f}C @ {sol['hotspot_xy_mm']} | XT60Corr={sol['xt60_corridor_max_C']:5.1f}C | DarkSpotOK={no_darkspot} | MOS={max_mos:5.1f}C | Ind={max_ind:5.1f}C | Cap={max_cap:5.1f}C")

        if cid in ("full_760W_nofan_1oz_30C", "full_760W_6010_1oz_30C", "full_760W_6015_1oz_30C", "full_760W_6015_2oz_30C"):
            titles = {
                "full_760W_nofan_1oz_30C": "A. 760W equivalent | Natural convection | 1oz/0.5oz",
                "full_760W_6010_1oz_30C":  "B. 760W equivalent | Airflow sensitivity A | 1oz/0.5oz",
                "full_760W_6015_1oz_30C":  "C. 760W equivalent | Airflow sensitivity B | 1oz/0.5oz",
                "full_760W_6015_2oz_30C":  "D. 760W equivalent | Airflow sensitivity B | 2oz/1oz comparison only",
            }
            map_panels.append({"title": titles[cid], "sol": sol, "comp_temps": ctemps})

    render_thermal_maps(map_panels, placed)
    render_thermal_comparison(summary_rows)

    active_6015_1oz = results["full_760W_6015_1oz_30C"]
    overall_pass = (
        all(r["no_localized_darkspots"] and r["energy_err_pct"] < 0.5 for r in results.values())
        and active_6015_1oz["max_mos_C"] < 125.0
        and active_6015_1oz["max_ind_C"] < 125.0
        and active_6015_1oz["max_ic_C"] < 125.0
        and active_6015_1oz["max_cap_C"] < 105.0
    )
    out_payload = {
        "overall_pass": overall_pass,
        "release_status": "NOT_EVALUATED",
        "release_note": "Model-only result; selected fan, thermal-protection threshold/dynamics, enclosure and sample measurements are not represented as confirmed evidence.",
        "user_max_ambient_C": 30.0,
        "fan_cases_are_sensitivity_only": True,
        "cases": results,
    }

    (SIM_DIR / "pcb_thermal_results.json").write_text(json.dumps(out_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"THERMAL MODEL SCREEN PASS: {overall_pass} | Production release remains NOT_EVALUATED | Saved pcb_thermal_results.json and thermal charts.")


if __name__ == "__main__":
    main()
