"""Stage 1 (Plan A Tier-1 Strict Locks) before FreeRouting v2.6.0:
Locks ONLY strict high-speed / high-di/dt / Kelvin / 90-ohm diff-pair nets:
1. Aux & Bleeder (L1_TOP, 0 vias)
2. C1..C4 Gate Drive & Hot Loops (VIN, HG, BST, SW, LG, 0-via COMP, COMP_RC) + Exact Kelvin VOUT/CSN + VBUS_SENSE
3. A1..A2 Gate Drive & Hot Loops (VIN, HG, BST, R506/606 BST_CAP, SW, LG, VDRV, C15-C16 COMP) + Local/East Kelvin anchors
4. All 6 Coupled 90-ohm USB Differential Pairs (C1..C4_DP/DM |dL|=0.016mm, A1..A2_DP/DM |dL|<=0.05mm + GND return vias)

Exports:
- v2_critical_links_manifest.json (locked tracks, vias, kelvin_taps)
- v2_usb_diff_report.json
- v2_remaining_ratlines.json (all remaining Tier-2 non-strict nets for FreeRouting v2.6.0)
"""
import collections
import json
import math
import pathlib
import sys
import time

SCRIPTS_DIR = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\scripts")
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import auto_route_135 as ar  # noqa: E402
import gen_v2_critical_links as g  # noqa: E402
g.ar = ar
import gen_v2_signal_routing as s2  # noqa: E402

CRIT_MANIFEST_OUT = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_critical_links_manifest.json")
DIFF_REPORT_OUT = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_usb_diff_report.json")
REMAINING_OUT = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_remaining_ratlines.json")


def snap_mark(c: g.RoutingCanvas):
    return (len(c.crit_tracks), len(c.crit_vias))


def slice_since(c: g.RoutingCanvas, mark):
    return (list(c.crit_tracks[mark[0]:]), list(c.crit_vias[mark[1]:]))


def route_c1_tier1(canvas: g.RoutingCanvas, k: int = 1):
    placed = canvas.placed
    yc = g.C_YCS[k]
    pfx = f"C{k}"
    ind_boxes = list(canvas.inductor_boxes.values())

    # 1..5: Hot-loop & gate templates (VIN, HG, BST, SW, LG) + 0-via COMP + COMP_RC
    u_vin = g.pin_xy(placed, f"U{k}01", "22")
    c05_1 = g.pin_xy(placed, f"C{k}05", "1")
    canvas.add_poly_135(f"{pfx}_VIN", g.L1_TOP, g.build_oct_135([u_vin, (round(u_vin[0] + 0.50, 3), u_vin[1]), (round(c05_1[0] - 0.50, 3), c05_1[1]), c05_1], diag_first=True, chamfer=0.20), 0.20)

    u_hg = g.pin_xy(placed, f"U{k}01", "21")
    q_hg = g.pin_xy(placed, f"Q{k}01", "4")
    hg_y = round(yc + 0.22, 3)
    hg_neck = g.build_oct_135([u_hg, (round(u_hg[0] + 0.68, 3), u_hg[1]), (round(u_hg[0] + 0.74, 3), hg_y)], chamfer=0.05)
    hg_trunk = g.build_oct_135([hg_neck[-1], (43.55, hg_y), (round(q_hg[0] - 0.20, 3), hg_y), (q_hg[0], round(hg_y - 0.20, 3)), q_hg], chamfer=0.12)
    canvas.add_poly_135(f"{pfx}_HG", g.L1_TOP, hg_neck, 0.20)
    canvas.add_poly_135(f"{pfx}_HG", g.L1_TOP, hg_trunk, 0.30)

    u_bst = g.pin_xy(placed, f"U{k}01", "19")
    c12_1 = g.pin_xy(placed, f"C{k}12", "1")
    bst_neck_end = (round(u_bst[0] + 0.62, 3), round(u_bst[1], 3))
    bst_trunk = g.build_oct_135([bst_neck_end, (round(c12_1[0] - 0.65, 3), round(u_bst[1], 3)), c12_1], diag_first=False, chamfer=0.10)
    canvas.add_poly_135(f"{pfx}_BST", g.L1_TOP, [u_bst, bst_neck_end], 0.20)
    canvas.add_poly_135(f"{pfx}_BST", g.L1_TOP, bst_trunk, 0.26)

    u_sw = g.pin_xy(placed, f"U{k}01", "20")
    sw_neck = [u_sw, (round(u_sw[0] + 0.74, 3), u_sw[1])]
    sw_v1 = (49.65, round(yc - 0.38, 3))
    sw_v2 = (49.65, round(yc + 1.15, 3))
    sw_l1 = g.build_oct_135([sw_neck[-1], (43.45, sw_neck[-1][1]), (48.80, sw_neck[-1][1]), sw_v1], chamfer=0.10)
    canvas.add_poly_135(f"{pfx}_SW", g.L1_TOP, sw_neck, 0.20)
    canvas.add_poly_135(f"{pfx}_SW", g.L1_TOP, sw_l1, 0.26)
    canvas.add_via(f"{pfx}_SW", sw_v1[0], sw_v1[1], tag="sw_jump")
    canvas.add_poly_135(f"{pfx}_SW", g.L4_OUT, [sw_v1, sw_v2], 0.26)
    canvas.add_via(f"{pfx}_SW", sw_v2[0], sw_v2[1], tag="sw_jump")

    c12_2 = g.pin_xy(placed, f"C{k}12", "2")
    c12_v1 = canvas.find_clean_via(f"{pfx}_SW", c12_2[0], c12_2[1], radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    c12_turn_x = 43.85
    c12_l4 = g.build_oct_135([c12_v1, (c12_turn_x, round(c12_v1[1] + (c12_turn_x - c12_v1[0]), 3)), (c12_turn_x, round(yc - 1.25, 3)), (round(sw_v1[0] - (sw_v1[1] - (yc - 1.25)), 3), round(yc - 1.25, 3)), sw_v1], chamfer=0.20)
    canvas.add_via(f"{pfx}_SW", c12_v1[0], c12_v1[1], tag="sw_c12")
    canvas.add_poly_135(f"{pfx}_SW", g.L4_OUT, c12_l4, 0.30)

    u_lg = g.pin_xy(placed, f"U{k}01", "18")
    q_lg = g.pin_xy(placed, f"Q{k}02", "4")
    lg_x_gap = 41.622
    lg_v1 = (41.35, round(yc - 2.65, 3))
    lg_v2 = (round(q_lg[0], 3), round(q_lg[1], 3))
    if not canvas.via_clear(f"{pfx}_LG", lg_v2[0], lg_v2[1], allow_in_foreign_pour=True):
        lg_v2 = (round(q_lg[0] - 0.30, 3), round(q_lg[1], 3))
    lg_neck = g.build_oct_135([u_lg, (lg_x_gap, u_lg[1]), (lg_x_gap, round(yc - 1.45, 3))], chamfer=0.16)
    lg_l1_t = g.build_oct_135([(lg_x_gap, round(yc - 1.45, 3)), (lg_x_gap, round(yc - 2.35, 3)), lg_v1], diag_first=True, chamfer=0.16)
    lg_l4 = g.build_oct_135([lg_v1, (lg_v2[0], round(yc + 0.40, 3)), lg_v2], diag_first=True, chamfer=0.25)
    canvas.add_poly_135(f"{pfx}_LG", g.L1_TOP, lg_neck, 0.20)
    canvas.add_poly_135(f"{pfx}_LG", g.L1_TOP, lg_l1_t, 0.30)
    canvas.add_via(f"{pfx}_LG", lg_v1[0], lg_v1[1], tag="lg_jump")
    canvas.add_poly_135(f"{pfx}_LG", g.L4_OUT, lg_l4, 0.32)
    canvas.add_via(f"{pfx}_LG", lg_v2[0], lg_v2[1], tag="lg_jump")

    u_cmp = g.pin_xy(placed, f"U{k}01", "8")
    c15_1 = g.pin_xy(placed, f"C{k}15", "1")
    c16_1 = g.pin_xy(placed, f"C{k}16", "1")
    pts_cmp1 = canvas.route_l1_simple(f"{pfx}_COMP", u_cmp, c15_1, 0.16, forbid_rects=ind_boxes)
    pts_cmp2 = g.build_oct_135([c15_1, (round(c15_1[0] - abs(c15_1[1] - (yc - 2.95)), 3), round(yc - 2.95, 3)), (28.50, round(yc - 2.95, 3)), (28.50, round(yc + 3.55, 3)), (round(c16_1[0] + abs(c16_1[1] - (yc + 3.55)), 3), round(yc + 3.55, 3)), c16_1], chamfer=0.16)
    canvas.add_poly_135(f"{pfx}_COMP", g.L1_TOP, pts_cmp1, 0.16)
    canvas.add_poly_135(f"{pfx}_COMP", g.L1_TOP, pts_cmp2, 0.15)

    c15_2 = g.pin_xy(placed, f"C{k}15", "2")
    r03_1 = g.pin_xy(placed, f"R{k}03", "1")
    rc_v1 = canvas.find_clean_via(f"{pfx}_COMP_RC", c15_2[0], c15_2[1], radii=(0.0, 0.12, 0.24), allow_in_foreign_pour=True)
    rc_v2 = canvas.find_clean_via(f"{pfx}_COMP_RC", r03_1[0], r03_1[1], radii=(0.0, 0.12, 0.24), allow_in_foreign_pour=True)
    rc_l4 = g.build_oct_135([rc_v1, (rc_v2[0], round(rc_v1[1] - abs(rc_v1[0] - rc_v2[0]), 3)), rc_v2], chamfer=0.14)
    canvas.add_via(f"{pfx}_COMP_RC", rc_v1[0], rc_v1[1], tag="comp_rc")
    canvas.add_poly_135(f"{pfx}_COMP_RC", g.L4_OUT, rc_l4, 0.15)
    canvas.add_via(f"{pfx}_COMP_RC", rc_v2[0], rc_v2[1], tag="comp_rc")

    # Exact Kelvin VOUT & CSN + VBUS_SENSE
    c13_1 = g.pin_xy(placed, f"C{k}13", "1")
    c13_2 = g.pin_xy(placed, f"C{k}13", "2")
    u25 = g.pin_xy(placed, f"U{k}01", "25")
    u26 = g.pin_xy(placed, f"U{k}01", "26")
    u29 = g.pin_xy(placed, f"U{k}01", "29")
    r01_1 = g.pin_xy(placed, f"R{k}01", "1")
    r01_2 = g.pin_xy(placed, f"R{k}01", "2")
    canvas.add_poly_135(f"{pfx}_VOUT", g.L1_TOP, [(round(u29[0] + 0.15, 3), u29[1]), (round(u26[0] - 0.15, 3), u26[1])], 0.48)

    vout_vc13 = canvas.find_clean_via(f"{pfx}_VOUT", c13_1[0], c13_1[1], radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    vout_vw = canvas.find_clean_via(f"{pfx}_VOUT", 39.55, round(yc + 2.85, 3), radii=(0.0, 0.08, 0.16), allow_in_foreign_pour=True)
    vout_vm = canvas.find_clean_via(f"{pfx}_VOUT", 75.60, round(yc + 5.90, 3), radii=(0.0, 0.08), allow_in_foreign_pour=False)
    vout_ve = canvas.find_clean_via(f"{pfx}_VOUT", 79.95, round(yc - 3.30, 3), radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=True)
    ty_vout = round(yc + 6.42, 3)
    l1_w = g.build_oct_135([u26, (u26[0], round(u26[1] + 0.45, 3)), vout_vw], chamfer=0.06)
    l4_c13 = g.build_oct_135([vout_vc13, (vout_vc13[0], round(yc + 2.85, 3)), vout_vw], chamfer=0.15)
    l4_vout = g.build_oct_135([vout_vw, (round(vout_vw[0] + abs(vout_vw[1] - (yc + 2.42)), 3), round(yc + 2.42, 3)), (41.72, round(yc + 2.42, 3)), (41.72, ty_vout), (42.50, ty_vout), (43.05, round(yc + 6.97, 3)), (45.75, round(yc + 6.97, 3)), (46.30, ty_vout), (round(vout_vm[0] - abs(ty_vout - vout_vm[1]), 3), ty_vout), vout_vm], chamfer=0.14)
    l3_vout = g.build_oct_135([vout_vm, (vout_vm[0], round(yc + 1.35, 3)), (vout_ve[0], round(yc + 1.35 - abs(vout_ve[0] - vout_vm[0]), 3)), vout_ve], chamfer=0.18)
    l1_e = g.build_oct_135([vout_ve, (vout_ve[0], round(r01_1[1] + abs(r01_1[0] - vout_ve[0]), 3)), r01_1], chamfer=0.12)
    canvas.add_via(f"{pfx}_VOUT", vout_vc13[0], vout_vc13[1], tag="kelvin_csp")
    canvas.add_poly_135(f"{pfx}_VOUT", g.L1_TOP, l1_w, 0.15); canvas.add_via(f"{pfx}_VOUT", vout_vw[0], vout_vw[1], tag="kelvin_csp")
    canvas.add_poly_135(f"{pfx}_VOUT", g.L4_OUT, l4_c13, 0.15); canvas.add_poly_135(f"{pfx}_VOUT", g.L4_OUT, l4_vout, 0.15)
    canvas.add_via(f"{pfx}_VOUT", vout_vm[0], vout_vm[1], tag="kelvin_csp"); canvas.add_poly_135(f"{pfx}_VOUT", g.L3_PWR, l3_vout, 0.15)
    canvas.add_via(f"{pfx}_VOUT", vout_ve[0], vout_ve[1], tag="kelvin_csp"); canvas.add_poly_135(f"{pfx}_VOUT", g.L1_TOP, l1_e, 0.15)

    csn_vc13 = canvas.find_clean_via(f"{pfx}_CSN", c13_2[0], round(c13_2[1] + 0.85, 3), radii=(0.0, 0.12, 0.25), allow_in_foreign_pour=True) or canvas.find_clean_via(f"{pfx}_CSN", c13_2[0], c13_2[1], radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    csn_vw = canvas.find_clean_via(f"{pfx}_CSN", 40.45, round(yc + 2.95, 3), radii=(0.0, 0.08, 0.15), allow_in_foreign_pour=True)
    csn_vm = canvas.find_clean_via(f"{pfx}_CSN", 77.40, round(yc + 5.88, 3), radii=(0.0, 0.08), allow_in_foreign_pour=False) or canvas.find_clean_via(f"{pfx}_CSN", 79.55, round(yc + 6.00, 3), radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=False)
    csn_ve = canvas.find_clean_via(f"{pfx}_CSN", 79.40, round(yc + 0.90, 3), radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=True)
    ty_csn = round(yc + 6.72, 3)
    l1_csn_w = g.build_oct_135([u25, (u25[0], round(u25[1] + 0.45, 3)), csn_vw], chamfer=0.06)
    if math.hypot(c13_2[0] - csn_vc13[0], c13_2[1] - csn_vc13[1]) > 0.05:
        canvas.add_poly_135(f"{pfx}_CSN", g.L1_TOP, g.build_oct_135([c13_2, csn_vc13], chamfer=0.05), 0.15)
    l4_csn_c13 = g.build_oct_135([csn_vc13, (round(csn_vc13[0] + abs(csn_vc13[1] - (yc + 3.405)), 3), round(yc + 3.405, 3)), (round(csn_vw[0] - abs((yc + 3.405) - csn_vw[1]), 3), round(yc + 3.405, 3)), csn_vw], chamfer=0.06)
    l4_csn = g.build_oct_135([csn_vw, (41.40, csn_vw[1]), (41.40, ty_csn), (42.35, ty_csn), (42.95, round(yc + 7.32, 3)), (47.35, round(yc + 7.32, 3)), (47.95, ty_csn), (round(csn_vm[0] - abs(ty_csn - csn_vm[1]), 3), ty_csn), csn_vm], chamfer=0.14)
    l3_csn = g.build_oct_135([csn_vm, (78.05, round(csn_vm[1] - abs(78.05 - csn_vm[0]), 3)), (78.05, round(yc + 1.95, 3)), csn_ve], diag_first=False, chamfer=0.18)
    canvas.add_poly_135(f"{pfx}_CSN", g.L1_TOP, l1_csn_w, 0.15); canvas.add_via(f"{pfx}_CSN", csn_vw[0], csn_vw[1], tag="kelvin_csn")
    canvas.add_via(f"{pfx}_CSN", csn_vc13[0], csn_vc13[1], tag="kelvin_csn")
    canvas.add_poly_135(f"{pfx}_CSN", g.L4_OUT, l4_csn_c13, 0.15); canvas.add_poly_135(f"{pfx}_CSN", g.L4_OUT, l4_csn, 0.15)
    canvas.add_via(f"{pfx}_CSN", csn_vm[0], csn_vm[1], tag="kelvin_csn"); canvas.add_poly_135(f"{pfx}_CSN", g.L3_PWR, l3_csn, 0.15)
    canvas.add_via(f"{pfx}_CSN", csn_ve[0], csn_ve[1], tag="kelvin_csn"); canvas.add_poly_135(f"{pfx}_CSN", g.L1_TOP, g.build_oct_135([csn_ve, r01_2], chamfer=0.15), 0.15)

    u24 = g.pin_xy(placed, f"U{k}01", "24"); r04_2 = g.pin_xy(placed, f"R{k}04", "2")
    vs_vw = canvas.find_clean_via(f"{pfx}_VBUS_SENSE", 41.15, round(yc + 1.85, 3), radii=(0.0, 0.08, 0.16), allow_in_foreign_pour=True, emi_isolate=False)
    vs_vm = canvas.find_clean_via(f"{pfx}_VBUS_SENSE", 81.35, round(yc + 3.30, 3), radii=(0.0, 0.10, 0.20), allow_in_foreign_pour=False, emi_isolate=False)
    vs_ve = canvas.find_clean_via(f"{pfx}_VBUS_SENSE", 85.30, round(yc - 0.65, 3), radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=True, emi_isolate=False)
    l1_vs_w = g.build_oct_135([u24, (vs_vw[0], round(u24[1] + abs(vs_vw[0] - u24[0]), 3)), vs_vw], chamfer=0.05)
    ty_vs = round(yc + 6.12, 3)
    l4_vs = g.build_oct_135([vs_vw, (42.02, vs_vw[1]), (42.02, ty_vs), (42.65, ty_vs), (43.18, round(yc + 6.65, 3)), (45.62, round(yc + 6.65, 3)), (46.15, ty_vs), (74.08, ty_vs), (74.80, round(yc + 5.40, 3)), (79.60, round(yc + 5.40, 3)), (79.92, round(yc + 5.08, 3)), (vs_vm[0], round(yc + 5.08, 3)), vs_vm], chamfer=0.14)
    l3_vs = ar.route_1layer_135(canvas, g, f"{pfx}_VBUS_SENSE", g.L3_PWR, vs_vm, vs_ve, 0.15, step=0.35, margin=3.0, bend_penalty=2.5, emi_isolate=False)
    assert l3_vs
    canvas.add_poly_135(f"{pfx}_VBUS_SENSE", g.L1_TOP, l1_vs_w, 0.13); canvas.add_via(f"{pfx}_VBUS_SENSE", vs_vw[0], vs_vw[1], tag="vbus_sense")
    canvas.add_poly_135(f"{pfx}_VBUS_SENSE", g.L4_OUT, l4_vs, 0.15); canvas.add_via(f"{pfx}_VBUS_SENSE", vs_vm[0], vs_vm[1], tag="vbus_sense")
    canvas.add_poly_135(f"{pfx}_VBUS_SENSE", g.L3_PWR, l3_vs, 0.15); canvas.add_via(f"{pfx}_VBUS_SENSE", vs_ve[0], vs_ve[1], tag="vbus_sense")
    canvas.add_poly_135(f"{pfx}_VBUS_SENSE", g.L1_TOP, g.build_oct_135([vs_ve, r04_2], chamfer=0.15), 0.15)


def route_c_local_flex(canvas: g.RoutingCanvas, k: int):
    placed = canvas.placed
    yc = g.C_YCS[k]
    pfx = f"C{k}"
    gpio_keepout = [(38.00, yc - 5.8, 39.80, yc - 2.4)]
    def _flex2(net, ps, pg, b1, b2, pf1=None, pf2=None, bmid=None, fmid=None, af2=True):
        r1 = ar.find_via_and_l1_stub(canvas, g, net, ps, b1, pref_xy=pf1, w_l1=0.125, via_step=0.16, l1_step=0.12, allow_in_foreign_pour=True, emi_isolate=False, clr_pad=0.135)
        r2 = ar.find_via_and_l1_stub(canvas, g, net, pg, b2, pref_xy=pf2, w_l1=0.125, via_step=0.18, l1_step=0.15, allow_in_foreign_pour=af2, emi_isolate=False, clr_pad=0.135)
        assert r1 and r2, f"{net} stubs failed"
        for mlay in (g.L4_OUT, g.L3_PWR):
            for stp in (0.30, 0.18, 0.12):
                pm_pts = ar.route_1layer_135(canvas, g, net, mlay, r1[0], r2[0], 0.135, step=stp, bbox=bmid, margin=6.0, bend_penalty=2.4, max_bends=16, max_expansions=120000, forbid_rects=fmid, emi_isolate=False, clr_pad=0.140, clr_trk=0.127)
                if pm_pts:
                    if len(r1[1]) >= 2: canvas.add_poly_135(net, g.L1_TOP, r1[1], 0.125)
                    canvas.add_via(net, r1[0][0], r1[0][1], tag="flex")
                    canvas.add_poly_135(net, mlay, pm_pts, 0.135)
                    canvas.add_via(net, r2[0][0], r2[0][1], tag="flex")
                    if len(r2[1]) >= 2: canvas.add_poly_135(net, g.L1_TOP, r2[1], 0.125)
                    return
        raise AssertionError(f"{net} flex failed")

    _flex2(f"{pfx}_VDD5", g.pin_xy(placed, f"U{k}01", "15"), g.pin_xy(placed, f"C{k}11", "1"),
           (39.9, yc - 3.6, 40.9, yc - 2.6), (33.5, yc - 4.4, 34.7, yc - 3.0),
           pf1=(40.35, yc - 2.95), pf2=(34.15, yc - 3.55), bmid=(32.5, yc - 6.6, 42.0, yc + 5.8),
           fmid=gpio_keepout + [(37.2, yc - 2.55, 40.1, yc - 1.70)])
    _flex2(f"{pfx}_VDD3V3", g.pin_xy(placed, f"U{k}01", "17"), g.pin_xy(placed, f"C{k}10", "1"),
           (40.5, yc - 2.5, 41.3, yc - 1.75), (33.8, yc + 3.4, 35.1, yc + 4.8),
           pf1=(40.90, yc - 1.98), pf2=(34.50, yc + 4.25), bmid=(32.5, yc - 3.0, 42.0, yc + 5.8), fmid=gpio_keepout)


def route_a_tier1(canvas: g.RoutingCanvas, k: int, kelvin_taps: dict):
    placed = canvas.placed
    yc = g.A_YCS[k]
    pfx = f"A{k-4}"
    ind_boxes = list(canvas.inductor_boxes.values())

    # Real SW3516H (QFN-28, C406808) East-Edge Pinout:
    # Pin 19 = VIN, Pin 18 = SW, Pin 17 = HG, Pin 16 = LG, Pin 15 = BST, Pin 14 = VDRV
    u_vin = g.pin_xy(placed, f"U{k}01", "19"); c05_1 = g.pin_xy(placed, f"C{k}05", "1")
    canvas.add_poly_135(f"{pfx}_VIN", g.L1_TOP, [u_vin, (round(c05_1[0] - abs(c05_1[1] - u_vin[1]), 3), u_vin[1]), c05_1], 0.22)
    vin_v = canvas.find_clean_via(f"{pfx}_VIN", round(c05_1[0] + 0.85, 3), round(c05_1[1], 3), radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    if vin_v:
        canvas.add_poly_135(f"{pfx}_VIN", g.L1_TOP, [c05_1, vin_v], 0.35)
        canvas.add_via(f"{pfx}_VIN", vin_v[0], vin_v[1], tag="avin_tie")

    u_sw = g.pin_xy(placed, f"U{k}01", "18")
    sw_neck = [u_sw, (round(u_sw[0] + 0.72, 3), u_sw[1])]
    sw_v1 = (50.95, round(yc, 3)); sw_v2 = (50.95, round(yc + 1.20, 3))
    sw_l1 = g.build_oct_135([sw_neck[-1], (50.10, sw_neck[-1][1]), sw_v1], chamfer=0.10)
    canvas.add_poly_135(f"{pfx}_SW", g.L1_TOP, sw_neck, 0.20); canvas.add_poly_135(f"{pfx}_SW", g.L1_TOP, sw_l1, 0.26)
    canvas.add_via(f"{pfx}_SW", sw_v1[0], sw_v1[1], tag="asw_jump")
    canvas.add_poly_135(f"{pfx}_SW", g.L4_OUT, [sw_v1, sw_v2], 0.26)
    canvas.add_via(f"{pfx}_SW", sw_v2[0], sw_v2[1], tag="asw_jump")

    u_hg = g.pin_xy(placed, f"U{k}01", "17"); q_hg = g.pin_xy(placed, f"Q{k}01", "4")
    hg_y = round(yc - 0.40, 3)
    hg_neck = [u_hg, (round(u_hg[0] + 0.72, 3), u_hg[1])]
    hg_trunk = g.build_oct_135([hg_neck[-1], (round(q_hg[0] - abs(hg_y - q_hg[1]), 3), hg_y), q_hg], chamfer=0.14)
    canvas.add_poly_135(f"{pfx}_HG", g.L1_TOP, hg_neck, 0.20); canvas.add_poly_135(f"{pfx}_HG", g.L1_TOP, hg_trunk, 0.30)

    c12_2 = g.pin_xy(placed, f"C{k}12", "2")
    c12_v1 = canvas.find_clean_via(f"{pfx}_SW", c12_2[0], c12_2[1], radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    c12_l4 = ar.route_1layer_135(canvas, g, f"{pfx}_SW", g.L4_OUT, c12_v1, sw_v1, 0.30, step=0.25, bbox=(41.8, yc - 6.8, 51.5, yc + 1.5), bend_penalty=2.5, emi_isolate=False)
    assert c12_l4, f"{pfx}_SW c12_l4 failed"
    canvas.add_via(f"{pfx}_SW", c12_v1[0], c12_v1[1], tag="asw_c12")
    canvas.add_poly_135(f"{pfx}_SW", g.L4_OUT, c12_l4, 0.30)

    u_lg = g.pin_xy(placed, f"U{k}01", "16"); q_lg = g.pin_xy(placed, f"Q{k}02", "4")
    rlg1 = ar.find_via_and_l1_stub(canvas, g, f"{pfx}_LG", u_lg, (41.6, yc - 2.8, 43.8, yc - 0.8), pref_xy=(43.50, yc - 2.20), w_l1=0.20, allow_in_foreign_pour=True, emi_isolate=False, clr_pad=0.125)
    assert rlg1, f"{pfx}_LG west stub failed"
    lg_v1, lg_neck = rlg1
    lg_v2 = (round(q_lg[0], 3), round(q_lg[1], 3))
    if not canvas.via_clear(f"{pfx}_LG", lg_v2[0], lg_v2[1], allow_in_foreign_pour=True):
        lg_v2 = (round(q_lg[0] - 0.30, 3), round(q_lg[1], 3))
    lg_l4 = ar.route_1layer_135(canvas, g, f"{pfx}_LG", g.L4_OUT, lg_v1, lg_v2, 0.32, step=0.20, bbox=(41.4, yc - 3.2, 45.2, yc + 2.2), bend_penalty=2.5, emi_isolate=False)
    assert lg_l4, f"{pfx}_LG lg_l4 failed"
    canvas.add_poly_135(f"{pfx}_LG", g.L1_TOP, lg_neck, 0.20)
    canvas.add_via(f"{pfx}_LG", lg_v1[0], lg_v1[1], tag="alg_jump")
    canvas.add_poly_135(f"{pfx}_LG", g.L4_OUT, lg_l4, 0.32)
    canvas.add_via(f"{pfx}_LG", lg_v2[0], lg_v2[1], tag="alg_jump")

    # BST (U.15 -> Rk06.1 planar 0-via on L1_TOP!) & BST_CAP (Ck12.1 -> Rk06.2)
    u_bst = g.pin_xy(placed, f"U{k}01", "15")
    r06_1 = g.pin_xy(placed, f"R{k}06", "1"); r06_2 = g.pin_xy(placed, f"R{k}06", "2")
    c12_1 = g.pin_xy(placed, f"C{k}12", "1")
    bst_neck = [u_bst, (41.52, round(u_bst[1] - 0.51, 3))]
    bst_trunk = g.build_oct_135([bst_neck[-1], (41.52, round(r06_1[1] + abs(r06_1[0] - 41.52), 3)), r06_1], chamfer=0.16)
    canvas.add_poly_135(f"{pfx}_BST", g.L1_TOP, bst_neck, 0.20)
    canvas.add_poly_135(f"{pfx}_BST", g.L1_TOP, bst_trunk, 0.26)

    bcap_l1 = ar.route_1layer_135(canvas, g, f"{pfx}_BST_CAP", g.L1_TOP, c12_1, r06_2, 0.22, step=0.15, bbox=(41.8, yc - 8.2, 44.8, yc - 0.5), bend_penalty=2.5, max_bends=10, emi_isolate=False, clr_pad=0.130)
    if bcap_l1:
        canvas.add_poly_135(f"{pfx}_BST_CAP", g.L1_TOP, bcap_l1, 0.22)

    # VDRV + COMP C15-C16 + NTC_SERIES
    u_vdrv = g.pin_xy(placed, f"U{k}01", "14"); c11_1 = g.pin_xy(placed, f"C{k}11", "1")
    vd_v1 = canvas.find_clean_via(f"{pfx}_VDRV", 40.42, round(yc - 2.55, 3), radii=(0.0, 0.08, 0.16), allow_in_foreign_pour=True)
    vd_v2 = canvas.find_clean_via(f"{pfx}_VDRV", c11_1[0], c11_1[1], radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    vd_l1 = g.build_oct_135([u_vdrv, (u_vdrv[0], round(yc - 2.35, 3)), vd_v1], chamfer=0.06)
    vd_y_top = round(yc - 2.15, 3)
    vd_l4 = g.build_oct_135([vd_v1, (round(vd_v1[0] - abs(vd_y_top - vd_v1[1]), 3), vd_y_top), (round(vd_v2[0] + abs(vd_y_top - vd_v2[1]), 3), vd_y_top), vd_v2], chamfer=0.14)
    canvas.add_poly_135(f"{pfx}_VDRV", g.L1_TOP, vd_l1, 0.15); canvas.add_via(f"{pfx}_VDRV", vd_v1[0], vd_v1[1], tag="avdrv")
    canvas.add_poly_135(f"{pfx}_VDRV", g.L4_OUT, vd_l4, 0.16); canvas.add_via(f"{pfx}_VDRV", vd_v2[0], vd_v2[1], tag="avdrv")
    pts_c16 = canvas.route_l1_simple(f"{pfx}_COMP", g.pin_xy(placed, f"C{k}15", "1"), g.pin_xy(placed, f"C{k}16", "1"), 0.18, mid_cands=[[(round(32.80 - 0.60, 3), round(yc + 5.85, 3)), (round(26.00 + 0.60, 3), round(yc + 5.85, 3))]], forbid_rects=ind_boxes, emi_isolate=False)
    canvas.add_poly_135(f"{pfx}_COMP", g.L1_TOP, pts_c16, 0.18)
    canvas.add_poly_135(f"{pfx}_NTC_SERIES", g.L1_TOP, g.build_oct_135([g.pin_xy(placed, f"R{k}04", "2"), g.pin_xy(placed, f"RT{k}01", "1")], chamfer=0.05), 0.20)
    # Local Kelvin on L1_TOP: Ck13.1 -> U.6,7 (VOUT) + escape via BEFORE l1_csn so {Ck13.1, U.6, U.7} reaches L3/L4!
    c13_1 = g.pin_xy(placed, f"C{k}13", "1"); c13_2 = g.pin_xy(placed, f"C{k}13", "2")
    u6 = g.pin_xy(placed, f"U{k}01", "6"); u7 = g.pin_xy(placed, f"U{k}01", "7"); u8 = g.pin_xy(placed, f"U{k}01", "8")
    r01_1 = g.pin_xy(placed, f"R{k}01", "1"); r01_2 = g.pin_xy(placed, f"R{k}01", "2")
    canvas.add_poly_135(f"{pfx}_VOUT", g.L1_TOP, g.build_oct_135([c13_1, (36.55, round(c13_1[1] - abs(36.55 - c13_1[0]), 3)), (36.55, u6[1]), u6], chamfer=0.14), 0.16)
    canvas.add_poly_135(f"{pfx}_VOUT", g.L1_TOP, g.build_oct_135([u7, (36.55, u7[1]), (36.55, u6[1])], chamfer=0.14), 0.16)
    vout_vw = canvas.find_clean_via(f"{pfx}_VOUT", round(c13_1[0], 3), round(c13_1[1] - 0.85, 3), radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=False)
    if vout_vw:
        canvas.add_poly_135(f"{pfx}_VOUT", g.L1_TOP, [c13_1, vout_vw], 0.16)
        canvas.add_via(f"{pfx}_VOUT", vout_vw[0], vout_vw[1], tag="avout_w")

    u8_exit = (u8[0], round(u8[1] - 0.35, 3))
    l1_csn = ar.route_1layer_135(canvas, g, f"{pfx}_CSNA", g.L1_TOP, u8, c13_2, 0.14, step=0.15, bbox=(31.5, yc - 4.2, 38.25, yc + 4.8), bend_penalty=2.5, max_bends=14, forbid_rects=ind_boxes, emi_isolate=False, clr_pad=0.135, pre_stub=[u8, u8_exit])
    assert l1_csn, f"{pfx}_CSNA U8->C13.2 L1 failed"
    canvas.add_poly_135(f"{pfx}_CSNA", g.L1_TOP, l1_csn, 0.14)
    canvas.add_poly_135(f"{pfx}_CSNA", g.L1_TOP, [r01_2, (round(r01_2[0] + 0.02, 3), r01_2[1])], 0.22)

    # East Kelvin bridges from vout_vm & csna_vm (both strictly outside L3/L4 pours!) -> Rk01.1 & Ck22.1
    vout_vm = canvas.find_clean_via(f"{pfx}_VOUT", 84.85, round(yc - 7.80, 3), radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=False)
    vout_ve = canvas.find_clean_via(f"{pfx}_VOUT", 84.85, round(yc - 4.00, 3), radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=True)
    canvas.add_via(f"{pfx}_VOUT", vout_vm[0], vout_vm[1], tag="kelvin_csp")
    canvas.add_poly_135(f"{pfx}_VOUT", g.L3_PWR, g.build_oct_135([vout_vm, vout_ve], chamfer=0.20), 0.18)
    canvas.add_via(f"{pfx}_VOUT", vout_ve[0], vout_ve[1], tag="kelvin_csp")
    canvas.add_poly_135(f"{pfx}_VOUT", g.L1_TOP, g.build_oct_135([vout_ve, r01_1], chamfer=0.15), 0.18)
    kelvin_taps[f"{pfx}_VOUT"] = {"x": vout_vm[0], "y": vout_vm[1], "anchor_layer": 16, "r_des": f"R{k}01"}

    c22_1 = g.pin_xy(placed, f"C{k}22", "1")
    csna_vm = canvas.find_clean_via(f"{pfx}_CSNA", round(c22_1[0], 3), round(yc - 7.80, 3), radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=False)
    canvas.add_via(f"{pfx}_CSNA", csna_vm[0], csna_vm[1], tag="kelvin_csn")
    canvas.add_poly_135(f"{pfx}_CSNA", g.L1_TOP, g.build_oct_135([csna_vm, c22_1], chamfer=0.15), 0.18)
    kelvin_taps[f"{pfx}_CSNA"] = {"x": csna_vm[0], "y": csna_vm[1], "anchor_layer": 16, "r_des": f"C{k}22"}


def build_remaining_ratlines(pl: dict, canvas: g.RoutingCanvas):
    unrouted = s2.compute_unrouted_ratlines(pl, canvas)
    out = []
    for net, comps in unrouted:
        # Emit 1 entry per disconnected pair so export_v2_dsn.py picks up active_nets
        for i in range(len(comps) - 1):
            out.append({"net": net, "c0": comps[i][0], "c1": comps[i + 1][0]})
    return unrouted, out


def main():
    t0 = time.time()
    pl = json.loads(g.PLACED_PINS_PATH.read_text(encoding="utf-8"))
    pm = json.loads(g.POWER_MANIFEST_PATH.read_text(encoding="utf-8"))
    canvas = g.RoutingCanvas(pl, pm)
    kelvin_taps = {}

    # 1. Aux & Bleeder
    g.route_aux_and_bleeder(canvas)

    # 2. C1..C4 Tier-1 Strict Hot-Loops + Kelvin Sense (solve C1 + clone C2..C4)
    m = snap_mark(canvas)
    route_c1_tier1(canvas, 1)
    ts, vs = slice_since(canvas, m)
    for k in (2, 3, 4):
        ar.clone_slice_dy(canvas, "C1", f"C{k}", round(g.C_YCS[k] - g.C_YCS[1], 3), ts, vs)
    for k in (1, 2, 3, 4):
        route_c_local_flex(canvas, k)
    print(f"[{time.time()-t0:.2f}s] C1..C4 Tier-1 Strict Hot-Loops & Kelvin OK")

    # 3. A1..A2 Tier-1 Strict Hot-Loops & Kelvin anchors
    for k_a in (5, 6):
        route_a_tier1(canvas, k_a, kelvin_taps)
    print(f"[{time.time()-t0:.2f}s] A1..A2 Tier-1 Strict Hot-Loops & Kelvin Anchors OK")

    # 4 & 5. USB C1..C4 & A1..A2 Coupled 90-ohm Differential Pairs (load solved cache!)
    usb_cache_path = CRIT_MANIFEST_OUT.parent / "v2_usb_diff_cache.json"
    uc = json.loads(usb_cache_path.read_text(encoding="utf-8"))
    diff_report = json.loads(DIFF_REPORT_OUT.read_text(encoding="utf-8"))
    for t in uc["tracks"]:
        canvas.crit_tracks.append((t["net"], t["layer"], t["x1"], t["y1"], t["x2"], t["y2"], t["w"]))
    for v in uc["vias"]:
        canvas.crit_vias.append((v["net"], v["x"], v["y"], v["drill"], v["dia"], v.get("tag", "usb")))
    print(f"[{time.time()-t0:.2f}s] Loaded cached 6 Coupled 90-ohm USB Diff Pairs ({len(uc['tracks'])} tracks, {len(uc['vias'])} vias)")

    # 5b. Always provide clean L1->Via escape for J101..J401.A5 (C1..C4_CC1) AND U101..U401.23 (C1..C4_GATE)!
    for k_c, yc_c in g.C_YCS.items():
        j_a5_k = g.pin_xy(pl, f"J{k_c}01", "A5")
        j_a5_in_k = (round(j_a5_k[0] + 0.08, 3), round(j_a5_k[1] - 0.55, 3))
        for xv4, dy4 in ((92.50, 0.45), (92.50, 0.50), (92.50, 0.40), (92.50, 0.55), (92.70, 0.45)):
            vc_k = canvas.find_clean_via(f"C{k_c}_CC1", xv4, round(yc_c + dy4, 3), radii=(0.0, 0.05), allow_in_foreign_pour=True)
            if not vc_k:
                continue
            try:
                a5_c_k = s2.try_poly(canvas, f"C{k_c}_CC1", 1, [[vc_k, j_a5_k], [vc_k, (round(j_a5_in_k[0] - abs(j_a5_in_k[1] - vc_k[1]), 3), vc_k[1]), j_a5_in_k]], w=0.15, chamfer=0.08)
                canvas.add_via(f"C{k_c}_CC1", vc_k[0], vc_k[1], tag="cc1_ja5")
                canvas.add_poly_135(f"C{k_c}_CC1", 1, a5_c_k, 0.15)
                break
            except AssertionError:
                continue

        u23_k = g.pin_xy(pl, f"U{k_c}01", "23")
        p_kn_k = (41.635, round(yc_c + 2.245, 3))
        neck_gw_k = g.build_oct_135([u23_k, (41.52, u23_k[1]), (41.635, round(u23_k[1] + 0.115, 3)), p_kn_k], chamfer=0.05)
        vg_k = canvas.find_clean_via(f"C{k_c}_GATE", 41.635, round(yc_c + 2.55, 3), radii=(0.0, 0.12, 0.24, 0.36), allow_in_foreign_pour=False)
        if vg_k:
            gw_pts = ar.simplify_collinear(list(neck_gw_k) + [(vg_k[0], round(vg_k[1] - abs(vg_k[0] - p_kn_k[0]), 3)), vg_k])
            canvas.add_poly_135(f"C{k_c}_GATE", 1, gw_pts, 0.115)
            canvas.add_via(f"C{k_c}_GATE", vg_k[0], vg_k[1], tag="gate_w_esc")

    # 6. Lock C1..C4 CC1/CC2 if clean (otherwise roll back and let FreeRouting route them!)
    yc = g.C_YCS[1]
    gpio_keepout = [(38.00, yc - 5.8, 39.80, yc - 2.4)]
    m_s2 = snap_mark(canvas)
    try:
        u2 = g.pin_xy(pl, "U101", "2"); c117_1 = g.pin_xy(pl, "C117", "1"); j_a5 = g.pin_xy(pl, "J101", "A5"); d02_1 = g.pin_xy(pl, "D102", "1")
        rcc1 = ar.find_via_and_l1_stub(canvas, g, "C1_CC1", u2, (33.8, yc - 0.4, 35.6, yc + 0.6), pref_xy=(35.25, yc + 0.0), w_l1=0.13, emi_isolate=False, clr_pad=0.145)
        v2_1 = canvas.find_clean_via("C1_CC1", 58.80, round(yc - 4.87, 3), radii=(0.0, 0.10, 0.20), allow_in_foreign_pour=False)
        assert rcc1 and v2_1
        l4_w1 = ar.route_1layer_135(canvas, g, "C1_CC1", g.L4_OUT, rcc1[0], v2_1, 0.14, step=0.35, bbox=(33.4, yc - 6.4, 59.6, yc + 1.2), bend_penalty=2.8, max_bends=10, forbid_rects=gpio_keepout, emi_isolate=False)
        assert l4_w1
        v3_1 = l1_t1 = y_t1_ok = None
        for dy_t1 in (-5.94, -5.98, -6.00, -6.02, -6.04, -5.92):
            yt1 = round(yc + dy_t1, 3)
            x_bend = round(94.75 + (dy_t1 + 5.94), 3)
            v3_cand = canvas.find_clean_via("C1_CC1", round(x_bend - 0.20, 3), yt1, radii=(0.0, 0.05), allow_in_foreign_pour=True)
            if not v3_cand: continue
            y_d02_in = round(yt1 + (d02_1[0] - x_bend), 3)
            try:
                l1_t1 = s2.try_poly(canvas, "C1_CC1", 1, [[v2_1, (round(v2_1[0] + abs(yt1 - v2_1[1]), 3), yt1), (x_bend, yt1), (d02_1[0], y_d02_in)]], w=0.15, chamfer=0.12)
                y_t1_ok, v3_1 = yt1, v3_cand; break
            except AssertionError: continue
        assert v3_1 and l1_t1
        l1_c17 = s2.try_poly(canvas, "C1_CC1", 1, [[(c117_1[0], y_t1_ok), c117_1]], w=0.15, chamfer=0.10)
        j_a5_in = (round(j_a5[0] + 0.08, 3), round(j_a5[1] - 0.55, 3))
        v4_1 = l3_el1 = l1_a5 = None
        for xv4, dy4 in ((92.50,0.45),(92.50,0.50),(92.50,0.40),(92.50,0.55),(92.70,0.45)):
            vc = canvas.find_clean_via("C1_CC1", xv4, round(yc + dy4, 3), radii=(0.0,), allow_in_foreign_pour=True)
            if not vc: continue
            try:
                el_c = s2.try_poly(canvas, "C1_CC1", 16, [[v3_1, (v3_1[0], round(vc[1] - abs(v3_1[0] - vc[0]), 3)), vc]], w=0.15, chamfer=0.10)
                a5_c = s2.try_poly(canvas, "C1_CC1", 1, [[vc, j_a5],[vc, (round(j_a5_in[0] - abs(j_a5_in[1] - vc[1]), 3), vc[1]), j_a5_in]], w=0.15, chamfer=0.08)
                v4_1, l3_el1, l1_a5 = vc, el_c, a5_c; break
            except AssertionError: continue
        assert v4_1 and l3_el1 and l1_a5
        canvas.add_poly_135("C1_CC1", 1, rcc1[1], 0.13); canvas.add_via("C1_CC1", rcc1[0][0], rcc1[0][1], tag="cc1_w")
        canvas.add_poly_135("C1_CC1", 17, l4_w1, 0.14); canvas.add_via("C1_CC1", v2_1[0], v2_1[1], tag="cc1_m")
        canvas.add_poly_135("C1_CC1", 1, l1_t1, 0.15); canvas.add_poly_135("C1_CC1", 1, l1_c17, 0.15)
        canvas.add_via("C1_CC1", v3_1[0], v3_1[1], tag="cc1_e1"); canvas.add_poly_135("C1_CC1", 16, l3_el1, 0.15)
        canvas.add_via("C1_CC1", v4_1[0], v4_1[1], tag="cc1_e2"); canvas.add_poly_135("C1_CC1", 1, l1_a5, 0.15)

        u3 = g.pin_xy(pl, "U101", "3"); c118_1 = g.pin_xy(pl, "C118", "1"); j_b5 = g.pin_xy(pl, "J101", "B5"); d02_2 = g.pin_xy(pl, "D102", "2")
        rcc2 = ar.find_via_and_l1_stub(canvas, g, "C1_CC2", u3, (33.8, yc - 0.6, 35.6, yc + 0.4), pref_xy=(34.2, yc - 0.2), w_l1=0.13, emi_isolate=False, clr_pad=0.145)
        v2_2 = canvas.find_clean_via("C1_CC2", 58.00, round(yc - 5.38, 3), radii=(0.0, 0.10, 0.20, 0.30), allow_in_foreign_pour=False)
        v3_2 = canvas.find_clean_via("C1_CC2", 88.50, round(yc - 4.74, 3), radii=(0.0, 0.10, 0.20, 0.30), allow_in_foreign_pour=False)
        v4_2 = canvas.find_clean_via("C1_CC2", 95.05, round(yc - 4.70, 3), radii=(0.0, 0.05, 0.10), allow_in_foreign_pour=False)
        assert rcc2 and v2_2 and v3_2 and v4_2
        l4_w2 = ar.route_1layer_135(canvas, g, "C1_CC2", g.L4_OUT, rcc2[0], v2_2, 0.14, step=0.35, bbox=(33.4, yc - 6.6, 59.0, yc + 0.8), bend_penalty=2.8, max_bends=10, forbid_rects=gpio_keepout, emi_isolate=False)
        assert l4_w2
        l3_t2 = s2.try_poly(canvas, "C1_CC2", 16, [[v2_2, (round(v2_2[0] + abs((yc + dy) - v2_2[1]), 3), round(yc + dy, 3)), (round(v3_2[0] - abs(v3_2[1] - (yc + dy)), 3), round(yc + dy, 3)), v3_2] for dy in (-5.56, -5.54, -5.58, -5.62)], w=0.14, chamfer=0.12)
        l4_e2 = s2.try_poly(canvas, "C1_CC2", 17, [[v3_2, (92.60, v3_2[1]), (round(92.60 + abs((-5.38) - (v3_2[1] - yc)), 3), round(yc - 5.38, 3)), (round(v4_2[0] - abs(v4_2[1] - (yc - 5.38)), 3), round(yc - 5.38, 3)), v4_2]], w=0.14, chamfer=0.10)
        l1_c18 = s2.try_poly(canvas, "C1_CC2", 1, [[v3_2, (v3_2[0], round(c118_1[1] - abs(c118_1[0] - v3_2[0]), 3)), c118_1]], w=0.14, chamfer=0.12)
        l1_b5 = s2.try_poly(canvas, "C1_CC2", 1, [[v4_2, j_b5],[v4_2, d02_2, (d02_2[0], round(yc - 1.68, 3)), j_b5]], w=0.15, chamfer=0.10)
        canvas.add_poly_135("C1_CC2", 1, rcc2[1], 0.13); canvas.add_via("C1_CC2", rcc2[0][0], rcc2[0][1], tag="cc2_w")
        canvas.add_poly_135("C1_CC2", 17, l4_w2, 0.14); canvas.add_via("C1_CC2", v2_2[0], v2_2[1], tag="cc2_m")
        canvas.add_poly_135("C1_CC2", 16, l3_t2, 0.14); canvas.add_via("C1_CC2", v3_2[0], v3_2[1], tag="cc2_e1")
        canvas.add_poly_135("C1_CC2", 17, l4_e2, 0.14); canvas.add_via("C1_CC2", v4_2[0], v4_2[1], tag="cc2_e2")
        canvas.add_poly_135("C1_CC2", 1, l1_c18, 0.14); canvas.add_poly_135("C1_CC2", 1, l1_b5, 0.15)
        ts2, vs2 = slice_since(canvas, m_s2)
        for k in (2, 3, 4):
            ar.clone_slice_dy(canvas, "C1", f"C{k}", round(g.C_YCS[k] - g.C_YCS[1], 3), ts2, vs2)
        print(f"[{time.time()-t0:.2f}s] C1..C4 VDD5/VDD3V3/CC1/CC2 locked cleanly!")
    except (AssertionError, TypeError) as exc:
        canvas.crit_tracks[m_s2[0]:] = []
        canvas.crit_vias[m_s2[1]:] = []
        print(f"[{time.time()-t0:.2f}s] CC1/CC2 template deferred to FreeRouting ({exc})")

    unrouted, rem_json = build_remaining_ratlines(pl, canvas)
    crit_tracks = [{"net": t[0], "layer": t[1], "x1": t[2], "y1": t[3], "x2": t[4], "y2": t[5], "w": t[6]} for t in canvas.crit_tracks]
    crit_vias = [{"net": v[0], "x": v[1], "y": v[2], "drill": v[3], "dia": v[4], "tag": v[5]} for v in canvas.crit_vias]

    CRIT_MANIFEST_OUT.write_text(json.dumps({"tracks": crit_tracks, "vias": crit_vias, "kelvin_taps": kelvin_taps}, ensure_ascii=False, indent=2), encoding="utf-8")
    DIFF_REPORT_OUT.write_text(json.dumps(diff_report, ensure_ascii=False, indent=2), encoding="utf-8")
    REMAINING_OUT.write_text(json.dumps(rem_json, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[{time.time()-t0:.2f}s] Exported {len(crit_tracks)} locked Tier-1 tracks, {len(crit_vias)} vias; {len(unrouted)} Tier-2 nets ready for FreeRouting:")
    print("  Tier-2 nets:", [n for n, _ in unrouted])


if __name__ == "__main__":
    main()
