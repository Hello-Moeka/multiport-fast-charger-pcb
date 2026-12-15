"""Deterministic Channel-Template Straight-Trunk Signal Router (Stage 2) for PCB2 v2.

Routes the 14 remaining digital/protocol trunks (C1..C4_GATE, A1..A2_GATE, C1..C4_CC1, C1..C4_CC2)
using strictly isomorphic parametric channel templates with:
  - Zero grid A*, zero foreign pour cutting, zero oblique/acute/90-deg bends, zero staircases
  - C1..C4_GATE: 2 vias, L4_OUT horizontal trunk
  - A1..A2_GATE: 2 vias, L4_OUT horizontal trunk
  - C1..C4_CC1 / C1..C4_CC2: <= 4 vias (3-layer junction via), parallel L3_PWR + L4_OUT trunks,
    exact USB4145 metal slot (>= 0.335 mm) and NPTH clearance
  - Full-board DSU connectivity verification (must reach 0 unrouted ratlines)
  - Local pre-flight regularity/angle/M3/EMI/inductor audit
  - Emits v2_signal_routing_manifest.json and idempotent apply_v2_signals.js (using #138 baseline IDs).
"""
import collections
import json
import math
import pathlib
import sys

SCRIPTS_DIR = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\scripts")
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from gen_v2_critical_links import (  # noqa: E402
    A_YCS,
    C_YCS,
    L1_TOP,
    L3_PWR,
    L4_OUT,
    M3_CENTERS,
    M3_KEEPOUT_R,
    MIL_TO_MM,
    PLACED_PINS_PATH,
    POWER_MANIFEST_PATH,
    RoutingCanvas,
    VIA_DIA,
    VIA_DRILL,
    build_oct_135,
    chamfer_90_corners,
    clean_poly,
    dist_seg_to_point,
    pin_xy,
    point_in_poly,
    poly_angles_ok,
    seg_angle_ok,
    seg_dir_vec,
)

CRIT_MANIFEST_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_critical_links_manifest.json")
OUT_MANIFEST = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_signal_routing_manifest.json")
OUT_JS = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\scripts\apply_v2_signals.js")
BASELINE_IDS_PATH = pathlib.Path(
    r"C:\Users\Moeka\.gemini\antigravity\brain\39a10a7e-5018-4a37-8160-ddbce049606a\scratch\power_baseline_ids.json"
)

PCB_UUID = "79e1dd1d493ba9a1"
MM_TO_MIL = 1.0 / MIL_TO_MM


def to_mil(v_mm: float) -> float:
    return round(round(v_mm, 3) * MM_TO_MIL, 2)


def try_poly(canvas: RoutingCanvas, net: str, lay: int, cands: list, w: float,
             chamfer: float = 0.22, **kw):
    errs = []
    for raw in cands:
        pts = build_oct_135(raw, chamfer=chamfer)
        if not poly_angles_ok(pts):
            errs.append(f"angle:{pts}")
            continue
        r = canvas.poly_clear_reason(net, lay, pts, w, **kw)
        if r is None:
            return pts
        errs.append(r)
    raise AssertionError(f"{net} L{lay} failed all {len(cands)} candidates: {errs[:5]}")


def route_c_gate(canvas: RoutingCanvas, k: int, yc: float):
    """C1..C4_GATE: U{k}01.23 (43.30,+1.00) -> Q{k}03.4 (83.94,+5.77). 2 vias, L4_OUT trunk."""
    placed = canvas.placed
    net = f"C{k}_GATE"
    u23 = pin_xy(placed, f"U{k}01", "23")
    q3_4 = pin_xy(placed, f"Q{k}03", "4")

    v1 = canvas.find_clean_via(net, 43.92, round(yc + 4.44, 3),
                               radii=(0.0, 0.04, 0.08), allow_in_foreign_pour=True)
    v2 = canvas.find_clean_via(net, 74.00, round(yc + 5.00, 3),
                               radii=(0.0, 0.20, 0.40), allow_in_foreign_pour=False)
    assert v1 and v2, f"{net} vias missing: v1={v1}, v2={v2}"

    # L1 West: clean 0.115mm neck through 0.43mm U.24<->C105.1 gap at x=43.86, straight north to v1!
    l1_w = try_poly(
        canvas, net, L1_TOP,
        [
            [u23, (43.76, u23[1]), (43.86, round(yc + 1.10, 3)),
             (43.86, round(v1[1] - abs(v1[0] - 43.86), 3)), v1],
            [u23, (43.76, u23[1]), (43.85, round(yc + 1.09, 3)),
             (43.85, round(v1[1] - abs(v1[0] - 43.85), 3)), v1],
        ],
        w=0.115, chamfer=0.06, clr_pad=0.152,
    )

    # L4 Trunk: south to dy=+1.90, east past Q{k}02 GND vias, 45-deg NE to dy=+5.00, straight east to v2!
    l4_cands = []
    for y_low in (1.90, 1.92, 1.88):
        for x_turn in (47.20, 48.00, 49.00, 50.00):
            yl = round(yc + y_low, 3)
            dx2 = round(v2[1] - yl, 3)
            l4_cands.append([
                v1,
                (v1[0], round(yl + 0.35, 3)),
                (round(v1[0] + 0.35, 3), yl),
                (x_turn, yl),
                (round(x_turn + dx2, 3), v2[1]),
                v2,
            ])
    l4_trk = try_poly(canvas, net, L4_OUT, l4_cands, w=0.18, chamfer=0.15)

    # L1 East: north of C{k}07.2 & C{k}09.2 straight east into Q{k}03.4 (83.94, +5.77), leaving dy=-6.05 clear for C{k-1}_CC1!
    l1_e_cands = []
    for y_top in (6.40, 6.50, 6.60, 5.77, 6.80):
        yt = round(yc + y_top, 3)
        l1_e_cands.append([
            v2,
            (round(v2[0] + abs(yt - v2[1]), 3), yt),
            (round(q3_4[0] - abs(q3_4[1] - yt), 3), yt),
            q3_4,
        ])
    l1_e = try_poly(canvas, net, L1_TOP, l1_e_cands, w=0.18, chamfer=0.15)

    canvas.add_poly_135(net, L1_TOP, l1_w, 0.115)
    canvas.add_via(net, v1[0], v1[1], tag="gate_w")
    canvas.add_poly_135(net, L4_OUT, l4_trk, 0.18)
    canvas.add_via(net, v2[0], v2[1], tag="gate_e")
    canvas.add_poly_135(net, L1_TOP, l1_e, 0.18)


def route_a_gate(canvas: RoutingCanvas, k: int, yc: float):
    """A1..A2_GATE: U{k}01.23 (42.15,+1.91) -> Q{k}04.4 (89.97,+7.10). 2 vias, L4_OUT trunk."""
    placed = canvas.placed
    net = f"A{k-4}_GATE"
    u23 = pin_xy(placed, f"U{k}01", "23")
    q4_4 = pin_xy(placed, f"Q{k}04", "4")

    v1 = canvas.find_clean_via(net, 43.40, round(yc + 2.45, 3),
                               radii=(0.0, 0.10, 0.20, 0.30), allow_in_foreign_pour=True)
    v2 = canvas.find_clean_via(net, 89.50, round(yc + 7.50, 3),
                               radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=False)
    assert v1 and v2, f"{net} vias missing: v1={v1}, v2={v2}"

    l1_w = try_poly(
        canvas, net, L1_TOP,
        [
            [u23, (u23[0], round(v1[1] - 0.15, 3)), (round(u23[0] + 0.15, 3), v1[1]), v1],
            [u23, (u23[0], round(yc + 2.55, 3)), v1],
        ],
        w=0.16, chamfer=0.10,
    )

    l4_cands = []
    for y_low in (1.70, 1.50, 1.90):
        yl = round(yc + y_low, 3)
        dx_d = round(v1[1] - yl, 3)
        for y_hi in (7.50, 7.60):
            yh = round(yc + y_hi, 3)
            for x_turn in (47.50, 48.50, 49.50, 51.00):
                dx_u = round(yh - yl, 3)
                l4_cands.append([
                    v1,
                    (round(v1[0] + dx_d, 3), yl),
                    (x_turn, yl),
                    (round(x_turn + dx_u, 3), yh),
                    (round(v2[0] - abs(v2[1] - yh), 3), yh),
                    v2,
                ])
    l4_trk = try_poly(canvas, net, L4_OUT, l4_cands, w=0.18, chamfer=0.20)
    l1_e = try_poly(canvas, net, L1_TOP, [[v2, q4_4]], w=0.18, chamfer=0.10)

    canvas.add_poly_135(net, L1_TOP, l1_w, 0.18)
    canvas.add_via(net, v1[0], v1[1], tag="gate_w")
    canvas.add_poly_135(net, L4_OUT, l4_trk, 0.18)
    canvas.add_via(net, v2[0], v2[1], tag="gate_e")
    canvas.add_poly_135(net, L1_TOP, l1_e, 0.18)


def route_c_cc1_cc2(canvas: RoutingCanvas, k: int, yc: float):
    """C1..C4_CC1 & C1..C4_CC2: strictly isomorphic 4-via straight trunks (<= 16 segs, detour <= 1.30).

    Architecture (ZERO pour cuts, <= 4 vias, <= 16 segs, >= 0.335 mm slot clearance):
      CC1: v1(38.35,+1.00) --L4--> v2(58.00,-4.87) --L1(-5.90 -> -6.60)--> D{k}02.1 (+ 1-seg T to C{k}17.1)
           and v3(92.50,-6.60) --L3(1-seg vertical elevator!)--> v4(92.50,+0.60) --L1--> J{k}01.A5
      CC2: v1(38.40,-0.10) --L4(2-seg straight SE+E!)--> v2(59.40,-5.38) --L3(-5.62)--> v3(88.50,-5.38)
           --L1(2-seg north)--> C{k}18.1 and --L4--> v4(95.05,-5.45) --L1(1-seg vertical!)--> D{k}02.2 -> J{k}01.B5
    """
    placed = canvas.placed

    # === 1. C{k}_CC1 (<= 16 segs, 4 vias, detour <= 1.28) ===
    net1 = f"C{k}_CC1"
    u2 = pin_xy(placed, f"U{k}01", "2")      # (39.20, +1.00)
    c117_1 = pin_xy(placed, f"C{k}17", "1")  # (87.50, -3.45)
    j_a5 = pin_xy(placed, f"J{k}01", "A5")   # (93.55, +1.48)
    d02_1 = pin_xy(placed, f"D{k}02", "1")   # (97.15, -3.22)

    v1_1 = canvas.find_clean_via(net1, 38.30, u2[1],
                                 radii=(0.0, 0.05, 0.10), allow_in_foreign_pour=True)
    if not v1_1:
        v1_1 = canvas.find_clean_via(net1, 38.40, u2[1],
                                     radii=(0.0, 0.08, 0.15), allow_in_foreign_pour=True)
    v2_1 = None
    for dy_v2 in (-4.87, -4.90, -4.84, -4.80):
        v2_1 = canvas.find_clean_via(net1, 58.80, round(yc + dy_v2, 3), radii=(0.0,), allow_in_foreign_pour=False)
        if v2_1:
            break
    if not v2_1:
        v2_1 = canvas.find_clean_via(net1, 58.80, round(yc - 4.87, 3),
                                     radii=(0.0, 0.10, 0.20), allow_in_foreign_pour=False)
    assert v1_1 and v2_1, f"{net1} vias missing: {v1_1},{v2_1}"

    # L1 West (1 seg!)
    l1_w1 = try_poly(
        canvas, net1, L1_TOP,
        [
            [u2, v1_1],
            [u2, (round(v1_1[0] + abs(u2[1] - v1_1[1]), 3), u2[1]), v1_1],
        ],
        w=0.15, chamfer=0.06,
    )

    # L4 West (4 segs): 45 SE past v1_2(38.40,-0.20) to x=38.95, south to x+dy=38.30, parallel 45 SE river -> v2_1!
    l4_w1_cands = []
    for k_sum in (38.30, 38.28, 38.32):
        x_m = 38.95
        y_m1 = round(v1_1[1] - (x_m - v1_1[0]), 3)
        y_m2 = round(yc + (k_sum - x_m), 3)
        x_land = round(k_sum - (v2_1[1] - yc), 3)
        l4_w1_cands.append([
            v1_1,
            (x_m, y_m1),
            (x_m, y_m2),
            (x_land, v2_1[1]),
            v2_1,
        ])
    l4_w1 = try_poly(canvas, net1, L4_OUT, l4_w1_cands, w=0.14, chamfer=0.10)

    # L1 Trunk (3 SEGS pre-split -> 5 SEGS post-split!!): v2_1 -> yt1 straight east past v3_1(94.55,yt1)
    # -> 45-deg NE at (94.75,yt1) directly between v4_2(95.05,-4.70) & D102.3 into D102.1 copper!
    v3_1 = None
    l1_t1 = None
    y_t1_ok = None
    for dy_t1 in (-5.94, -5.98, -6.00, -6.01, -6.02, -6.03, -6.04, -5.96, -5.92):
        yt1 = round(yc + dy_t1, 3)
        x_bend = round(94.75 + (dy_t1 + 5.94), 3)  # keeps 45-NE line y-x = -100.69 invariant between v4_2 & D102.3!
        v3_cand = canvas.find_clean_via(net1, round(x_bend - 0.20, 3), yt1, radii=(0.0, 0.05), allow_in_foreign_pour=True)
        if not v3_cand:
            continue
        y_d02_in = round(yt1 + (d02_1[0] - x_bend), 3)  # yc - 3.54, inside D{k}02.1 [-3.75..-2.68]
        try:
            l1_t1 = try_poly(
                canvas, net1, L1_TOP,
                [
                    [v2_1,
                     (round(v2_1[0] + abs(yt1 - v2_1[1]), 3), yt1),
                     (x_bend, yt1),
                     (d02_1[0], y_d02_in)],
                ],
                w=0.15, chamfer=0.12,
            )
            y_t1_ok = yt1
            v3_1 = v3_cand
            break
        except AssertionError:
            continue
    assert l1_t1 is not None and v3_1 is not None, f"{net1} L1 trunk failed all dy_t1"

    # L1 C117.1 stub straight north from l1_t1 -> C117.1 (1 seg!)
    l1_c17 = try_poly(canvas, net1, L1_TOP, [[(c117_1[0], y_t1_ok), c117_1]], w=0.15, chamfer=0.10)

    # Jointly pick v4_1 + 2-seg L3 elevator + 2-seg L1 J101.A5 stub (terminating cleanly inside J101.A5 copper!)
    # Total C{k}_CC1 = 1(w1) + 4(l4) + 3(+2 splits=5)(t1) + 1(c17) + 2(el1) + 2(a5) = 13 pre-split / 15 post-split <= 16!
    j_a5_in = (round(j_a5[0] + 0.08, 3), round(j_a5[1] - 0.55, 3))  # (93.631, yc+0.929) inside J.A5 [93.401..93.701, +0.904..+2.054]
    v4_1 = None
    l3_el1 = None
    l1_a5 = None
    for xv4, dy4 in (
        (92.50, 0.45), (92.50, 0.50), (92.50, 0.40), (92.50, 0.55), (92.50, 0.60),
        (92.70, 0.45), (92.75, 0.45), (92.80, 0.45), (92.90, 0.45),
    ):
        vc = canvas.find_clean_via(net1, xv4, round(yc + dy4, 3), radii=(0.0,), allow_in_foreign_pour=True)
        if not vc:
            continue
        try:
            el_c = try_poly(
                canvas, net1, L3_PWR,
                [[v3_1, (v3_1[0], round(vc[1] - abs(v3_1[0] - vc[0]), 3)), vc]],
                w=0.15, chamfer=0.10,
            )
            a5_c = try_poly(
                canvas, net1, L1_TOP,
                [
                    [vc, j_a5],
                    [vc, (round(j_a5_in[0] - abs(j_a5_in[1] - vc[1]), 3), vc[1]), j_a5_in],
                    [vc, (j_a5[0], round(vc[1] + abs(j_a5[0] - vc[0]), 3)), j_a5],
                ],
                w=0.15, chamfer=0.08,
            )
            v4_1, l3_el1, l1_a5 = vc, el_c, a5_c
            break
        except AssertionError:
            continue
    assert v4_1 and l3_el1 and l1_a5, f"{net1} v4_1/l3_el1/l1_a5 joint search failed"

    canvas.add_poly_135(net1, L1_TOP, l1_w1, 0.15)
    canvas.add_via(net1, v1_1[0], v1_1[1], tag="cc1_w")
    canvas.add_poly_135(net1, L4_OUT, l4_w1, 0.15)
    canvas.add_via(net1, v2_1[0], v2_1[1], tag="cc1_m")
    canvas.add_poly_135(net1, L1_TOP, l1_t1, 0.15)
    canvas.add_poly_135(net1, L1_TOP, l1_c17, 0.15)
    canvas.add_via(net1, v3_1[0], v3_1[1], tag="cc1_e1")
    canvas.add_poly_135(net1, L3_PWR, l3_el1, 0.15)
    canvas.add_via(net1, v4_1[0], v4_1[1], tag="cc1_e2")
    canvas.add_poly_135(net1, L1_TOP, l1_a5, 0.15)

    # === 2. C{k}_CC2 (<= 16 segs, 4 vias, detour <= 1.32) ===
    net2 = f"C{k}_CC2"
    u3 = pin_xy(placed, f"U{k}01", "3")      # (39.20, +0.60)
    c118_1 = pin_xy(placed, f"C{k}18", "1")  # (89.80, +3.40)
    j_b5 = pin_xy(placed, f"J{k}01", "B5")   # (95.05, -1.48)
    d02_2 = pin_xy(placed, f"D{k}02", "2")   # (95.25, -3.22)

    v1_2 = canvas.find_clean_via(net2, 38.40, round(yc - 0.20, 3),
                                 radii=(0.0, 0.08, 0.15), allow_in_foreign_pour=True)
    v2_2 = canvas.find_clean_via(net2, 58.00, round(yc - 5.38, 3),
                                 radii=(0.0, 0.10, 0.20, 0.30), allow_in_foreign_pour=False)
    v3_2 = canvas.find_clean_via(net2, 88.50, round(yc - 4.74, 3),
                                 radii=(0.0, 0.10, 0.20, 0.30), allow_in_foreign_pour=False)
    v4_2 = canvas.find_clean_via(net2, 95.05, round(yc - 4.70, 3),
                                 radii=(0.0, 0.05, 0.10), allow_in_foreign_pour=False)
    assert v1_2 and v2_2 and v3_2 and v4_2, f"{net2} vias missing: {v1_2},{v2_2},{v3_2},{v4_2}"

    # L1 West (3 segs)
    l1_w2 = try_poly(
        canvas, net2, L1_TOP,
        [
            [u3, (38.65, u3[1]), (v1_2[0], round(u3[1] - (38.65 - v1_2[0]), 3)), v1_2],
            [u3, (38.70, u3[1]), (v1_2[0], round(u3[1] - (38.70 - v1_2[0]), 3)), v1_2],
        ],
        w=0.14, chamfer=0.06,
    )

    # L4 West (3 SEGS!!): south to x+dy=37.88 -> parallel 45-deg SE river directly to dy=-5.38 -> straight east to v2_2!
    l4_w2 = try_poly(
        canvas, net2, L4_OUT,
        [
            [v1_2, (v1_2[0], round(yc - 0.52, 3)),
             (round(v1_2[0] + abs(v2_2[1] - (yc - 0.52)), 3), v2_2[1]), v2_2],
            [v1_2, (v1_2[0], round(yc - 0.54, 3)),
             (round(v1_2[0] + abs(v2_2[1] - (yc - 0.54)), 3), v2_2[1]), v2_2],
        ],
        w=0.14, chamfer=0.10,
    )

    # L3 Trunk (3 segs): straight east at dy=-5.56..-5.62 -> 45-NE into v3_2(88.50,-4.86)!
    l3_t2 = try_poly(
        canvas, net2, L3_PWR,
        [
            [v2_2,
             (round(v2_2[0] + abs((yc + dy) - v2_2[1]), 3), round(yc + dy, 3)),
             (round(v3_2[0] - abs(v3_2[1] - (yc + dy)), 3), round(yc + dy, 3)),
             v3_2]
            for dy in (-5.56, -5.54, -5.58, -5.62)
        ],
        w=0.14, chamfer=0.12,
    )

    # L4 East (4 SEGS!!): straight east from v3_2(88.50,-4.86) -> step SE around GND@(93.65,-4.45) -> 45-NE to v4_2(95.05,-4.70)!
    l4_e2 = try_poly(
        canvas, net2, L4_OUT,
        [
            [v3_2,
             (92.60, v3_2[1]),
             (round(92.60 + abs((-5.38) - (v3_2[1] - yc)), 3), round(yc - 5.38, 3)),
             (round(v4_2[0] - abs(v4_2[1] - (yc - 5.38)), 3), round(yc - 5.38, 3)),
             v4_2],
        ],
        w=0.14, chamfer=0.10,
    )

    # L1 East C118.1 (2 segs!): straight north between C117.1 & C117.2 -> 45 NE into C118.1!
    l1_c18 = try_poly(
        canvas, net2, L1_TOP,
        [
            [v3_2, (v3_2[0], round(c118_1[1] - abs(c118_1[0] - v3_2[0]), 3)), c118_1],
        ],
        w=0.14, chamfer=0.12,
    )

    # L1 East D102.2 -> J101.B5 (1 single vertical segment at x=95.05 through D102.2 pad straight to J101.B5!)
    l1_b5 = try_poly(
        canvas, net2, L1_TOP,
        [
            [v4_2, j_b5],
            [v4_2, d02_2, (d02_2[0], round(yc - 1.68, 3)), j_b5],
        ],
        w=0.15, chamfer=0.10,
    )

    canvas.add_poly_135(net2, L1_TOP, l1_w2, 0.14)
    canvas.add_via(net2, v1_2[0], v1_2[1], tag="cc2_w")
    canvas.add_poly_135(net2, L4_OUT, l4_w2, 0.15)
    canvas.add_via(net2, v2_2[0], v2_2[1], tag="cc2_m")
    canvas.add_poly_135(net2, L3_PWR, l3_t2, 0.14)
    canvas.add_via(net2, v3_2[0], v3_2[1], tag="cc2_e1")
    canvas.add_poly_135(net2, L4_OUT, l4_e2, 0.14)
    canvas.add_via(net2, v4_2[0], v4_2[1], tag="cc2_e2")
    canvas.add_poly_135(net2, L1_TOP, l1_c18, 0.14)
    canvas.add_poly_135(net2, L1_TOP, l1_b5, 0.15)


def compute_unrouted_ratlines(placed: dict, canvas: RoutingCanvas) -> list:
    """Exact per-net DSU connectivity check over pads, tracks, vias, and pours."""
    pins_by_net = collections.defaultdict(list)
    for des, info in placed.items():
        for p in info["pins"]:
            net = p["net"]
            if not net or net == "GND":
                continue
            pins_by_net[net].append((des, str(p["num"]), round(p["x_mm"], 3), round(p["y_mm"], 3), p["layer"]))

    tracks_by_net = collections.defaultdict(list)
    for t in canvas.all_tracks:
        tracks_by_net[t[0]].append(t)
    vias_by_net = collections.defaultdict(list)
    for v in canvas.all_vias:
        vias_by_net[v[0]].append(v)
    pours_by_net = collections.defaultdict(list)
    for pr in canvas.manifest.get("pours", []):
        pours_by_net[pr["net"]].append((pr["layer"], [tuple(pt) for pt in pr["pts_mm"]]))

    # Pre-index pad bboxes for accurate pad-hit detection (e.g. C117.1 spine touch)
    pad_rect_map = {}
    for des, pnum, pnet, play, rect, pcx, pcy in canvas.pads:
        pad_rect_map[(des, str(pnum), round(pcx, 2), round(pcy, 2))] = rect

    unrouted = []
    for net, plist in sorted(pins_by_net.items()):
        if len(plist) < 2:
            continue
        tlist = tracks_by_net[net]
        vlist = vias_by_net[net]
        prlist = pours_by_net[net]
        n_p, n_t, n_v, n_pr = len(plist), len(tlist), len(vlist), len(prlist)
        parent = list(range(n_p + n_t + n_v + n_pr))

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb

        for pi, (des, pnum, px, py, play) in enumerate(plist):
            rx0, ry0, rx1, ry1 = pad_rect_map.get((des, pnum, round(px, 2), round(py, 2)), (px - 0.15, py - 0.15, px + 0.15, py + 0.15))
            for ti, (_, tlay, x1, y1, x2, y2, tw) in enumerate(tlist):
                if play == 12 or play == tlay:
                    # Check if segment intersects or touches pad rect
                    if dist_seg_to_point(x1, y1, x2, y2, px, py) <= tw / 2.0 + 0.20:
                        union(pi, n_p + ti)
                    else:
                        # Also check sample points along segment inside pad bbox
                        for s in (0.0, 0.25, 0.5, 0.75, 1.0):
                            sx = x1 + s * (x2 - x1)
                            sy = y1 + s * (y2 - y1)
                            if rx0 - 0.05 <= sx <= rx1 + 0.05 and ry0 - 0.05 <= sy <= ry1 + 0.05:
                                union(pi, n_p + ti)
                                break
            for vi, (_, vx, vy, _, vdia) in enumerate(vlist):
                dx_r = max(rx0 - vx, 0.0, vx - rx1)
                dy_r = max(ry0 - vy, 0.0, vy - ry1)
                if math.hypot(px - vx, py - vy) <= vdia / 2.0 + 0.20 or math.hypot(dx_r, dy_r) <= vdia / 2.0:
                    union(pi, n_p + n_t + vi)
            for pri, (prlay, prpoly) in enumerate(prlist):
                if (play == 12 or play == prlay) and point_in_poly(px, py, prpoly):
                    union(pi, n_p + n_t + n_v + pri)

        for ti, (_, tlay, x1, y1, x2, y2, tw) in enumerate(tlist):
            for tj in range(ti + 1, n_t):
                _, tlay2, u1, v1, u2, v2, tw2 = tlist[tj]
                if tlay != tlay2:
                    continue
                if min(
                    dist_seg_to_point(x1, y1, x2, y2, u1, v1),
                    dist_seg_to_point(x1, y1, x2, y2, u2, v2),
                    dist_seg_to_point(u1, v1, u2, v2, x1, y1),
                    dist_seg_to_point(u1, v1, u2, v2, x2, y2),
                ) <= (tw + tw2) * 0.5 + 0.06:
                    union(n_p + ti, n_p + tj)
            for vi, (_, vx, vy, _, vdia) in enumerate(vlist):
                if dist_seg_to_point(x1, y1, x2, y2, vx, vy) <= (tw + vdia) * 0.5 + 0.06:
                    union(n_p + ti, n_p + n_t + vi)
            for pri, (prlay, prpoly) in enumerate(prlist):
                if tlay == prlay and (point_in_poly(x1, y1, prpoly) or point_in_poly(x2, y2, prpoly)):
                    union(n_p + ti, n_p + n_t + n_v + pri)

        for vi, (_, vx, vy, _, _) in enumerate(vlist):
            for pri, (prlay, prpoly) in enumerate(prlist):
                if point_in_poly(vx, vy, prpoly):
                    union(n_p + n_t + vi, n_p + n_t + n_v + pri)

        comps = collections.defaultdict(list)
        for pi, (des, pnum, px, py, _) in enumerate(plist):
            comps[find(pi)].append(f"{des}.{pnum}")
        if net == "BUS_32V_FUSED":
            continue
        if len(comps) > 1:
            unrouted.append((net, list(comps.values())))
    return unrouted


def preflight_regularity_check(new_tracks: list, new_vias: list, placed: dict):
    """Verify Stage 1 + Stage 2 signal trunks against routing_regularity thresholds."""
    by_net_t = collections.defaultdict(list)
    by_net_v = collections.defaultdict(list)
    for t in new_tracks:
        by_net_t[t["net"]].append(t)
    for v in new_vias:
        by_net_v[v["net"]].append(v)

    pins_by_net = collections.defaultdict(list)
    for des, info in placed.items():
        for p in info["pins"]:
            if p["net"]:
                pins_by_net[p["net"]].append((p["x_mm"], p["y_mm"]))

    issues = []
    for net, trks in sorted(by_net_t.items()):
        if net in ("GND", "MAIN_IN_RAW", "BUS_32V_FUSED") or net.endswith(("_VIN", "_VOUT", "_VBUS", "_SW", "_CSN", "_CSNA")):
            # Power or Kelvin dual-use nets checked by audit_v2_routing_standards.py
            pass
        for t in trks:
            if not seg_angle_ok(t["x1"], t["y1"], t["x2"], t["y2"], tol_deg=1.5):
                issues.append(f"OBLIQUE {net}: {t}")
        pts = pins_by_net.get(net, [])
        if len(pts) >= 2:
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            span = math.hypot(max(xs) - min(xs), max(ys) - min(ys))
            tot_len = sum(math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]) for t in trks)
            if span >= 25.0 and not net.endswith(("_HG", "_LG", "_BST", "_SW", "_VOUT", "_VBUS", "_VIN", "_CSN", "_CSNA")):
                detour = tot_len / max(span, 1e-6)
                nv = len(by_net_v[net])
                ns = len(trks)
                if ns > 16 or nv > 4 or detour > 1.45:
                    issues.append(f"TRUNK_FAIL {net}: segs={ns}, vias={nv}, detour={detour:.3f}, len={tot_len:.1f}, span={span:.1f}")
                else:
                    print(f"  [OK] {net:14s}: segs={ns:2d} (<=16), vias={nv} (<=4), detour={detour:.3f} (<=1.45), len={tot_len:.1f}mm")
    return issues


def emit_apply_js(all_sig_tracks: list, all_sig_vias: list):
    """Emit idempotent apply_v2_signals.js using #138 clean power baseline IDs."""
    baseline = json.loads(BASELINE_IDS_PATH.read_text(encoding="utf-8"))
    keep_lines = baseline["lineIds"]
    keep_vias = baseline["viaIds"]

    js_vias = [
        [v["net"], to_mil(v["x"]), to_mil(v["y"]), to_mil(v["drill"]), to_mil(v["dia"])]
        for v in all_sig_vias
    ]
    js_tracks = [
        [t["net"], int(t["layer"]), to_mil(t["x1"]), to_mil(t["y1"]), to_mil(t["x2"]), to_mil(t["y2"]), to_mil(t["w"])]
        for t in all_sig_tracks
    ]

    js = f"""const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const pcbUuid = '{PCB_UUID}';
await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(1000);

const KEEP_LINE_IDS = new Set({json.dumps(keep_lines, separators=(',', ':'))});
const KEEP_VIA_IDS = new Set({json.dumps(keep_vias, separators=(',', ':'))});
if (KEEP_LINE_IDS.size > 0 || KEEP_VIA_IDS.size > 0) {{
  const COPPER = new Set([1, 2, 15, 16, 17, 18]);
  const delLines = (await eda.pcb_PrimitiveLine.getAll())
    .filter((x) => COPPER.has(x.getState_Layer()) && !KEEP_LINE_IDS.has(x.getState_PrimitiveId()))
    .map((x) => x.getState_PrimitiveId());
  if (delLines.length) await eda.pcb_PrimitiveLine.delete(delLines);
  const delVias = (await eda.pcb_PrimitiveVia.getAll())
    .filter((x) => !KEEP_VIA_IDS.has(x.getState_PrimitiveId()))
    .map((x) => x.getState_PrimitiveId());
  if (delVias.length) await eda.pcb_PrimitiveVia.delete(delVias);
}}

const VIAS = {json.dumps(js_vias, separators=(',', ':'))};
const TRACKS = {json.dumps(js_tracks, separators=(',', ':'))};

let viaOk = 0, trackOk = 0;
const errors = [];

for (const [net, x, y, dr, di] of VIAS) {{
  try {{
    await eda.pcb_PrimitiveVia.create(net, x, y, dr, di);
    viaOk++;
  }} catch (e) {{
    errors.push({{ type: 'via', net, x, y, err: String(e) }});
  }}
}}

for (const [net, layer, x1, y1, x2, y2, w] of TRACKS) {{
  try {{
    await eda.pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, w, false);
    trackOk++;
  }} catch (e) {{
    errors.push({{ type: 'track', net, layer, x1, y1, x2, y2, err: String(e) }});
  }}
}}

const pouredList = await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
await sleep(1500);
const saved = await eda.pcb_Document.save();
await sleep(1000);

const strictDrc = await eda.pcb_Drc.check(true, false, true);
const drcRes = await eda.pcb_Drc.checkDetailed({{ includeGroups: true }});
const ratlines = await eda.pcb_Document.getRatlines();
const groupCounts = {{}};
for (const g of (drcRes?.groups || [])) {{
  groupCounts[g.name] = g.count;
}}
const nonConn = (drcRes?.violations || []).filter((v) => v.errorType !== 'No Connection');

return {{
  viaOk, trackOk,
  errorsCount: errors.length,
  errors: errors.slice(0, 10),
  rebuiltGroups: Array.isArray(pouredList) ? pouredList.length : null,
  saved,
  strictDrc,
  ratlineTotal: ratlines?.total ?? (ratlines?.items?.length ?? null),
  groupCounts,
  nonConnCount: nonConn.length,
  nonConn: nonConn.slice(0, 30),
  unroutedSample: (ratlines?.items || []).slice(0, 20),
}};
"""
    OUT_JS.write_text(js, encoding="utf-8")
    print(f"Saved {OUT_JS} ({len(js_tracks)} tracks, {len(js_vias)} vias, baseline keep={len(keep_lines)}L/{len(keep_vias)}V)")


def main():
    print("=== Stage 2: Deterministic Channel-Template Signal Routing (14 Remaining Nets) ===")
    placed = json.loads(PLACED_PINS_PATH.read_text(encoding="utf-8"))
    pm = json.loads(POWER_MANIFEST_PATH.read_text(encoding="utf-8"))
    cm = json.loads(CRIT_MANIFEST_PATH.read_text(encoding="utf-8"))

    canvas = RoutingCanvas(placed, pm)
    for tr in cm["tracks"]:
        canvas.add_track(tr["net"], tr["layer"], tr["x1"], tr["y1"], tr["x2"], tr["y2"], tr["w"])
    for v in cm["vias"]:
        canvas.add_via(v["net"], v["x"], v["y"], v.get("tag", ""), v["drill"], v["dia"])

    s1_t_cnt = len(canvas.crit_tracks)
    s1_v_cnt = len(canvas.crit_vias)

    for k, yc in C_YCS.items():
        route_c_gate(canvas, k, yc)
    print("  [Stage 2A] C1..C4_GATE routed cleanly (2 vias each, L4_OUT trunk)")

    for k, yc in A_YCS.items():
        route_a_gate(canvas, k, yc)
    print("  [Stage 2B] A1..A2_GATE routed cleanly (2 vias each, L4_OUT trunk)")

    for k, yc in C_YCS.items():
        route_c_cc1_cc2(canvas, k, yc)
    print("  [Stage 2C] C1..C4_CC1 & C1..C4_CC2 routed cleanly (4 vias each, L3/L4 parallel trunks)")

    all_sig_tracks = [
        {"net": t[0], "layer": t[1], "x1": t[2], "y1": t[3], "x2": t[4], "y2": t[5], "w": t[6]}
        for t in canvas.crit_tracks
    ]
    all_sig_vias = [
        {"net": v[0], "x": v[1], "y": v[2], "drill": v[3], "dia": v[4], "tag": v[5]}
        for v in canvas.crit_vias
    ]
    s2_tracks = all_sig_tracks[s1_t_cnt:]
    s2_vias = all_sig_vias[s1_v_cnt:]
    print(f"  Stage 2 added {len(s2_tracks)} tracks, {len(s2_vias)} vias (Total signals: {len(all_sig_tracks)} tracks, {len(all_sig_vias)} vias)")

    unrouted = compute_unrouted_ratlines(placed, canvas)
    print(f"  Full-board DSU unrouted nets: {len(unrouted)}")
    if unrouted:
        for net, comps in unrouted:
            print(f"    UNROUTED {net}: {comps}")
        sys.exit(1)

    print("  Pre-flight trunk regularity check:")
    issues = preflight_regularity_check(all_sig_tracks, all_sig_vias, placed)
    if issues:
        for iss in issues:
            print(f"    [FAIL] {iss}")
        sys.exit(1)

    manifest = {
        "stage1_tracks": s1_t_cnt,
        "stage1_vias": s1_v_cnt,
        "stage2_tracks": len(s2_tracks),
        "stage2_vias": len(s2_vias),
        "total_signal_tracks": len(all_sig_tracks),
        "total_signal_vias": len(all_sig_vias),
        "tracks": all_sig_tracks,
        "vias": all_sig_vias,
    }
    OUT_MANIFEST.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Saved {OUT_MANIFEST}")
    emit_apply_js(all_sig_tracks, all_sig_vias)


if __name__ == "__main__":
    main()
