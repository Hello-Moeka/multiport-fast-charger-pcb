"""Part Builders for Ultra-Compact Modular Stackable Enclosure (Scheme 2 < 2.0L)."""
from __future__ import annotations

import math
from shapely import unary_union
from shapely.geometry import Polygon

from enclosure_core import (
    CHG_DX, CHG_FAN_CX, CHG_FAN_CY, CHG_FAN_R, CHG_H, CHG_HS_D, CHG_HS_LIP, CHG_HS_W,
    CHG_HS_X0, CHG_HS_X1, CHG_HS_Y0, CHG_HS_Y1, CHG_HS_CX, CHG_HS_CY,
    CHG_M3_HOLES, CHG_ROOF_T, CHG_USB_A, CHG_USB_C, CHG_W, CHG_X_MAX, CHG_X_MIN,
    CHG_X_SPLIT, CHG_Y_STEP_CA, CHG_Z_BOT, CHG_Z_CANOPY_CEIL, CHG_Z_DECK_A,
    CHG_Z_DECK_C, CHG_Z_HS_BOT, CHG_Z_HS_TOP, CHG_Z_PCB_BOT, CHG_Z_SEAM, CHG_Z_TOP,
    DOVE_BASE_W, DOVE_H, DOVE_NECK_W, DOVE_SLIP_XY, DOVE_SLIP_Z, DOVE_Y1, DOVE_Y2,
    DUCT_STOP_X, DUCT_X0, DUCT_X1, DUCT_Z0, DUCT_Z_BASE, DUCT_Z_SEPTUM_BOT,
    DUCT_Z_SEPTUM_TOP, DUCT_Z_TOP, INTERLOCK_X, INTERLOCK_Y, PSU_FAN_CX, PSU_FAN_CY,
    PSU_FAN_PITCH, PSU_FAN_R, PSU_H, PSU_M3_PCB, PSU_PCB_POCKET_X0,
    PSU_PCB_POCKET_X1, PSU_PCB_POCKET_Y0, PSU_PCB_POCKET_Y1, PSU_W,
    PSU_X_MAX, PSU_X_MIN, PSU_Z_BOT, PSU_Z_CEIL, PSU_Z_FLOOR_TOP, PSU_Z_PCB_BOT,
    PSU_Z_SEAM, PSU_Z_TOP, R_OUT, RAIL_H_DOVE, RAIL_H_FOOT,
    WALL_T, XY_CLR, Y_MAX, Y_MIN,
    build_watertight_slab_mesh, circle_poly, flip_tris_if_negative_det,
    half_rounded_rect, hex_poly, rect, rounded_rect, text_cutouts, transform_tris,
)


# =============================================================================
# MODULE A: PSU v2.2.1 ULTRA-COMPACT ENCLOSURE (154.8 x 104.8 x 71.8 mm)
# =============================================================================
def build_psu_bottom_tray():
    outer = rounded_rect(PSU_X_MIN, Y_MIN, PSU_X_MAX, Y_MAX, R_OUT, n_arc=6)
    inner_pocket = rounded_rect(
        PSU_PCB_POCKET_X0, PSU_PCB_POCKET_Y0, PSU_PCB_POCKET_X1, PSU_PCB_POCKET_Y1, 1.8, n_arc=4
    )
    wall_ring = outer.difference(inner_pocket)

    # 4 corner Nylon-only M3 PCB/closure standoffs (OD 6.8mm, bore 3.3mm, bottom countersink 6.2mm)
    pcb_cs = unary_union([circle_poly(mx, my, 3.1, n=20) for mx, my in PSU_M3_PCB])
    pcb_bore = unary_union([circle_poly(mx, my, 1.65, n=18) for mx, my in PSU_M3_PCB])
    pcb_standoffs = unary_union([circle_poly(mx, my, 3.4, n=20) for mx, my in PSU_M3_PCB]).difference(pcb_bore)

    # Bottom silicone feet recesses (Ø10.4 x 0.6 mm)
    feet_pts = [(12.0, 12.0), (138.0, 12.0), (12.0, 88.0), (138.0, 88.0)]
    feet = unary_union([circle_poly(fx, fy, 5.2, n=20) for fx, fy in feet_pts])

    # Local 1.50mm upward blind pockets directly beneath L601 (76.5,51.0, 8.0mm) & C705 (138.0,64.0, 7.7mm)
    # Leaves >= 1.50mm solid dielectric floor below (-12.60 .. -11.10) + >= 1.50mm air gap above!
    blind_pockets = unary_union([
        rounded_rect(76.5 - 8.0, 51.0 - 8.0, 76.5 + 8.0, 51.0 + 8.0, 1.5, n_arc=4),
        rounded_rect(138.0 - 5.25, 64.0 - 5.25, 138.0 + 5.25, 64.0 + 5.25, 1.5, n_arc=4),
    ])

    # Primary-Secondary reinforced dielectric barrier rib on floor (X=103.8..105.8, Y=4..96)
    # Height 2.50mm (Z=-9.60 .. -7.10), clears bottom U502/U504 (Z=-3.90) by 3.20mm!
    hv_rib = rect(103.8, 4.0, 105.8, 96.0)

    # Compact AC strain-relief base block (widened to 8.4mm: X=-10.8..-2.4, Y=65.0..87.0)
    ac_base = half_rounded_rect(-10.8, 65.0, PSU_X_MIN + 1.5, 87.0, 2.5, round_left=True, round_right=False)
    ac_screw_bores = unary_union([circle_poly(-6.6, 68.0, 1.85, n=16), circle_poly(-6.6, 84.0, 1.85, n=16)])
    ac_wire_channel = rect(-11.5, 71.2, 0.2, 80.8)

    # Widened DC strain-relief base block (8.4mm: X=112.5..141.5, Y=-10.8..-2.4)
    # 2 symmetric 7.0mm dual-wire channels (V+ left 117.5..124.5, GND right 129.5..136.5) with 5.0mm solid HV/polar divider!
    dc_base = half_rounded_rect(112.5, -10.8, 141.5, Y_MIN + 1.5, 2.5, round_left=True, round_right=True)
    dc_screw_bores = unary_union([circle_poly(116.0, -6.6, 1.85, n=16), circle_poly(138.0, -6.6, 1.85, n=16)])
    dc_wire_slots = rect(117.5, -11.5, 124.5, 0.2).union(rect(129.5, -11.5, 136.5, 0.2))

    slabs = []
    # 3-step 45-deg bottom chamfer (Z = -12.60 .. -11.70, 0.30mm/step)
    chamfer_h = 0.90
    c_steps = 3
    dz = chamfer_h / c_steps
    for i in range(c_steps):
        ins = chamfer_h * (1.0 - (i + 0.5) / c_steps)
        z0 = PSU_Z_BOT + i * dz
        z1 = z0 + dz
        sh = rounded_rect(PSU_X_MIN + ins, Y_MIN + ins, PSU_X_MAX - ins, Y_MAX - ins, max(1.0, R_OUT - ins), n_arc=6)
        g = sh.difference(pcb_cs)
        if i < 2:
            g = g.difference(feet)
        slabs.append((z0, z1, g))

    # Solid 0.60mm dielectric floor bridge (-11.70 .. -11.10) + 45-deg corbels starting at -11.70!
    def clamp_corbels(z_mid):
        frac = min(1.0, max(0.0, (z_mid - (PSU_Z_BOT + chamfer_h)) / 8.40))
        ext = 8.40 * frac
        ac_c = half_rounded_rect(PSU_X_MIN - ext, 65.0, PSU_X_MIN + 1.5, 87.0, 2.5, round_left=True, round_right=False)
        dc_c = half_rounded_rect(112.5, Y_MIN - ext, 141.5, Y_MIN + 1.5, 2.5, round_left=True, round_right=True)
        return ac_c.union(dc_c)

    for k in range(2):
        z0 = (PSU_Z_BOT + chamfer_h) + k * 0.30
        z1 = z0 + 0.30
        slabs.append((z0, z1, outer.difference(pcb_cs).union(clamp_corbels(0.5 * (z0 + z1)))))

    # Floor top with 1.50mm blind pockets under L601 & C705 (-11.10 .. -9.60, 3 steps)
    for k in range(3):
        z0 = -11.10 + k * 0.50
        z1 = z0 + 0.50
        slabs.append((z0, z1, outer.difference(blind_pockets).difference(pcb_cs).union(clamp_corbels(0.5 * (z0 + z1)))))

    # Lower interior (-9.60 .. -7.10): walls + standoffs + 2.5mm HV rib + corbels (5 steps, 0.20mm sacrificial membrane at -9.60..-9.40)
    pcb_standoffs_solid = unary_union([circle_poly(mx, my, 3.4, n=20) for mx, my in PSU_M3_PCB])
    slabs.append((-9.60, -9.40, wall_ring.union(pcb_standoffs_solid).union(hv_rib).union(clamp_corbels(-9.50))))
    slabs.append((-9.40, -9.10, wall_ring.union(pcb_standoffs).union(hv_rib).union(clamp_corbels(-9.25))))
    for k in range(1, 5):
        z0 = -9.60 + k * 0.50
        z1 = z0 + 0.50
        slabs.append((z0, z1, wall_ring.union(pcb_standoffs).union(hv_rib).union(clamp_corbels(0.5 * (z0 + z1)))))

    # Mid interior (-7.10 .. -4.20): solid 45-deg corbels reaching ~7.5mm without bore cutouts
    for k in range(6):
        z0 = -7.10 + k * (2.90 / 6.0)
        z1 = z0 + (2.90 / 6.0)
        cb = clamp_corbels(0.5 * (z0 + z1))
        slabs.append((z0, z1, wall_ring.union(pcb_standoffs).union(cb)))

    # Transition (-4.20 .. -3.30): finish 45-deg corbel to 8.4mm width + start 10.2mm deep M3 screw bores (-4.2..+6.0)
    for k in range(2):
        z0 = -4.20 + k * 0.45
        z1 = z0 + 0.45
        cb = clamp_corbels(0.5 * (z0 + z1))
        slabs.append((z0, z1, wall_ring.union(pcb_standoffs).union(cb).difference(ac_screw_bores).difference(dc_screw_bores)))

    # Upper interior (-3.30 .. -1.60): full AC/DC clamp bases + screw bores
    slabs.append((-3.30, PSU_Z_PCB_BOT,
                  wall_ring.union(pcb_standoffs).union(ac_base).union(dc_base)
                  .difference(ac_screw_bores).difference(dc_screw_bores)))

    # PCB seating band (-1.60 .. 0.00)
    slabs.append((PSU_Z_PCB_BOT, 0.00,
                  wall_ring.union(ac_base).union(dc_base)
                  .difference(ac_screw_bores).difference(dc_screw_bores)))

    # Wire exit band (0.00 .. +6.00)
    slabs.append((0.00, 6.00,
                  wall_ring.union(ac_base).union(dc_base)
                  .difference(ac_wire_channel).difference(dc_wire_slots)
                  .difference(ac_screw_bores).difference(dc_screw_bores)))

    # Upper side walls (+6.00 .. +12.80)
    slabs.append((6.00, 12.80,
                  wall_ring.difference(ac_wire_channel).difference(dc_wire_slots)))

    # Seam lip (+12.80 .. +14.00)
    seam_outer = rounded_rect(PSU_X_MIN + 1.0, Y_MIN + 1.0, PSU_X_MAX - 1.0, Y_MAX - 1.0, R_OUT - 1.0, n_arc=6)
    seam_lip = seam_outer.difference(inner_pocket).difference(ac_wire_channel).difference(dc_wire_slots)
    slabs.append((12.80, PSU_Z_SEAM, seam_lip))

    tris = build_watertight_slab_mesh(slabs)
    return tris, slabs


def build_psu_cable_clamp_ac():
    # Widened to 8.4mm, no countersink -> >=2.50mm wall around M3 pan-head bores!
    base = half_rounded_rect(-10.8, 65.0, PSU_X_MIN, 87.0, 2.5, round_left=True, round_right=False)
    bores = unary_union([circle_poly(-6.6, 68.0, 1.7, n=16), circle_poly(-6.6, 84.0, 1.7, n=16)])
    arch_cut = rect(-11.5, 72.0, PSU_X_MIN + 0.5, 80.0)
    teeth = unary_union([rect(x - 0.8, 72.5, x + 0.8, 79.5) for x in (-8.8, -6.6, -4.4)])
    slabs = [
        (6.00, 7.20, base.difference(arch_cut).union(teeth.intersection(base)).difference(bores)),
        (7.20, 12.00, base.difference(bores)),
    ]
    tris = build_watertight_slab_mesh(slabs)
    return tris, slabs


def build_psu_cable_clamp_dc():
    # Widened 8.4mm clamp with 2 symmetric 7.0mm dual-wire slots + 5.0mm solid center divider + transverse grip teeth
    base = half_rounded_rect(112.5, -10.8, 141.5, Y_MIN, 2.5, round_left=True, round_right=True)
    bores = unary_union([circle_poly(116.0, -6.6, 1.7, n=16), circle_poly(138.0, -6.6, 1.7, n=16)])
    arch_cut = rect(117.5, -11.5, 124.5, Y_MIN + 0.5).union(rect(129.5, -11.5, 136.5, Y_MIN + 0.5))
    teeth = unary_union([
        rect(117.5, y - 0.6, 124.5, y + 0.6).union(rect(129.5, y - 0.6, 136.5, y + 0.6))
        for y in (-8.6, -6.6, -4.6)
    ])
    slabs = [
        (6.00, 7.20, base.difference(arch_cut).union(teeth.intersection(base)).difference(bores)),
        (7.20, 12.00, base.difference(bores)),
    ]
    tris = build_watertight_slab_mesh(slabs)
    return tris, slabs


def build_psu_top_shell():
    outer = rounded_rect(PSU_X_MIN, Y_MIN, PSU_X_MAX, Y_MAX, R_OUT, n_arc=6)
    inner_pocket = rounded_rect(
        PSU_PCB_POCKET_X0, PSU_PCB_POCKET_Y0, PSU_PCB_POCKET_X1, PSU_PCB_POCKET_Y1, 1.8, n_arc=4
    )
    wall_ring = outer.difference(inner_pocket)

    # 4 corner direct Nylon-screw closure pillars (OD 6.6mm, tap bore Ø2.8mm from Z=0.20..12.20, solid above)
    # Plus 3.2mm L-shaped corner gusset webs (Z=14..56.8) tying each pillar solidly to outer walls!
    nylon_tap_bores = unary_union([circle_poly(mx, my, 1.40, n=18) for mx, my in PSU_M3_PCB])
    nylon_pillars_tapped = unary_union([circle_poly(mx, my, 3.30, n=20) for mx, my in PSU_M3_PCB]).difference(nylon_tap_bores)
    nylon_pillars_solid = unary_union([circle_poly(mx, my, 3.30, n=20) for mx, my in PSU_M3_PCB])
    pillar_webs = unary_union([
        rect(-0.6, 2.9, 4.5, 6.1), rect(2.9, -0.6, 6.1, 4.5),
        rect(145.5, 2.9, 150.6, 6.1), rect(143.9, -0.6, 147.1, 4.5),
        rect(-0.6, 93.9, 4.5, 97.1), rect(2.9, 95.5, 6.1, 100.6),
        rect(145.5, 93.9, 150.6, 97.1), rect(143.9, 95.5, 147.1, 100.6),
    ])

    # Seam overlap wall (Z=12.8..14.0)
    seam_inner = rounded_rect(PSU_X_MIN + 1.20, Y_MIN + 1.20, PSU_X_MAX - 1.20, Y_MAX - 1.20, R_OUT - 1.20, n_arc=6)
    seam_skirt = outer.difference(seam_inner)

    # Finger-safe cooling louvers (<= 3.0mm wide; stopped at X<=137.5 so right corner pillars stay 100% intact!)
    fb_louvers = unary_union([
        rect(x - 1.5, Y_MIN - 0.5, x + 1.5, Y_MAX + 0.5)
        for x in list(range(12, 92, 6)) + list(range(118, 139, 6))
    ])
    right_louvers = unary_union([
        rect(PSU_X_MAX - 3.0, y - 1.5, PSU_X_MAX + 0.5, y + 1.5)
        for y in range(20, 84, 6)
    ])
    left_louvers = unary_union([
        rect(PSU_X_MIN - 0.5, y - 1.5, PSU_X_MIN + 3.0, y + 1.5)
        for y in range(18, 56, 6)
    ])
    led_slot = rect(128.5, PSU_PCB_POCKET_Y1 - 0.5, 131.5, Y_MAX + 0.5)

    # 8010 Fan honeycomb intake (center 78, 50, Ø76mm) -> phase-aligned full hexes with 1.80mm ribs!
    aperture = circle_poly(PSU_FAN_CX, PSU_FAN_CY, PSU_FAN_R, n=48)
    fan_pts = [(PSU_FAN_CX - PSU_FAN_PITCH / 2, PSU_FAN_CY - PSU_FAN_PITCH / 2),
               (PSU_FAN_CX + PSU_FAN_PITCH / 2, PSU_FAN_CY - PSU_FAN_PITCH / 2),
               (PSU_FAN_CX - PSU_FAN_PITCH / 2, PSU_FAN_CY + PSU_FAN_PITCH / 2),
               (PSU_FAN_CX + PSU_FAN_PITCH / 2, PSU_FAN_CY + PSU_FAN_PITCH / 2)]
    fan_bores = unary_union([circle_poly(fx, fy, 1.70, n=18) for fx, fy in fan_pts])
    fan_cs = unary_union([circle_poly(fx, fy, 3.20, n=18) for fx, fy in fan_pts])
    fan_pads = unary_union([circle_poly(fx, fy, 4.60, n=18) for fx, fy in fan_pts])
    il_pad = circle_poly(INTERLOCK_X, INTERLOCK_Y, 4.80, n=18)
    hex_cells = []
    dx = 8.4
    dy = dx * math.sqrt(3) / 2.0
    for row in range(-6, 7):
        cy_h = PSU_FAN_CY + row * dy
        x_off = (dx / 2.0) if (row % 2) else 0.0
        for col in range(-6, 7):
            cx_h = PSU_FAN_CX + col * dx + x_off
            h = hex_poly(cx_h, cy_h, 3.30)
            if aperture.contains(h) and h.distance(fan_pads) >= 1.50 and h.distance(il_pad) >= 1.50:
                hex_cells.append(h)
    grille_holes = unary_union(hex_cells)

    # Interlock M3 heat-set insert boss at (42.5, 94.5) in solid roof zone (outside 8010 fan Y=10..90!)
    il_bore = circle_poly(INTERLOCK_X, INTERLOCK_Y, 1.85, n=18)
    il_boss = circle_poly(INTERLOCK_X, INTERLOCK_Y, 4.20, n=20).difference(il_bore)

    # Coplanar dovetail rim (Z = 56.80 .. 59.20) + 1.40mm closed bottom skirt (Z = 55.40 .. 56.80) ONLY under side strips
    # Strips Y = [-2.4 .. +9.8] and [90.2 .. 102.4] sit OUTSIDE 8010 fan (Y=10..90)!
    slot_x0 = DUCT_X0  # 45.00
    slot_x1 = PSU_X_MAX + 0.5

    def female_dovetail_cut(w):
        hw = w / 2.0
        return unary_union([
            rect(slot_x0, DOVE_Y1 - hw, slot_x1, DOVE_Y1 + hw),
            rect(slot_x0, DOVE_Y2 - hw, slot_x1, DOVE_Y2 + hw),
        ])

    dovetail_floor_strips = outer.intersection(
        rect(slot_x0 - 2.0, Y_MIN - 0.5, PSU_X_MAX + 0.5, 9.8).union(
            rect(slot_x0 - 2.0, 90.2, PSU_X_MAX + 0.5, Y_MAX + 0.5)
        )
    )

    snap_pockets = unary_union([
        rect(144.5, DOVE_Y1 + DOVE_BASE_W / 2.0 - 0.3, 148.0, DOVE_Y1 + DOVE_BASE_W / 2.0 + 1.5),
        rect(144.5, DOVE_Y2 - DOVE_BASE_W / 2.0 - 1.5, 148.0, DOVE_Y2 - DOVE_BASE_W / 2.0 + 0.3),
    ])

    slabs = [
        (0.20, 12.80, nylon_pillars_tapped),
        (12.80, PSU_Z_SEAM, seam_skirt.union(nylon_pillars_solid)),
        (PSU_Z_SEAM, 18.00, wall_ring.union(nylon_pillars_solid).union(pillar_webs)),
        (18.00, 44.00, wall_ring.union(nylon_pillars_solid).union(pillar_webs).difference(fb_louvers).difference(right_louvers).difference(left_louvers).difference(led_slot)),
        (44.00, 53.00, wall_ring.union(nylon_pillars_solid).union(pillar_webs)),
        (53.00, 55.00, wall_ring.union(nylon_pillars_solid).union(pillar_webs).union(il_boss)),
        # Dovetail closed floor strips (55.00..56.80, 1.80mm thick) -> clears 8010 fan (Y=10..90) completely!
        (55.00, PSU_Z_CEIL, wall_ring.union(nylon_pillars_solid).union(pillar_webs).union(dovetail_floor_strips).union(il_boss).difference(il_bore)),
        # Coplanar roof + straight dovetail pocket base (56.80..58.25, height 1.45mm, width 9.60mm)
        (PSU_Z_CEIL, PSU_Z_CEIL + 1.45,
         outer.difference(grille_holes).difference(fan_bores).difference(il_bore)
         .difference(female_dovetail_cut(DOVE_BASE_W)).difference(snap_pockets)),
    ]

    # 6-step 45-deg dovetail taper (58.25..59.80, width 9.60 down to 6.40) + 0.20mm sacrificial fan countersink membrane
    t_steps = 6
    dt = 1.55 / t_steps
    for i in range(t_steps):
        frac = i / t_steps
        w_cur = DOVE_BASE_W - (DOVE_BASE_W - DOVE_NECK_W) * frac
        z0 = PSU_Z_CEIL + 1.45 + i * dt
        z1 = z0 + dt
        if i == 0:
            z_mem = round(z1 - 0.20, 4)
            g_low = (outer.difference(grille_holes)
                     .difference(fan_bores)
                     .difference(il_bore)
                     .difference(female_dovetail_cut(w_cur))
                     .difference(snap_pockets))
            g_mem = (outer.difference(grille_holes)
                     .difference(il_bore)
                     .difference(female_dovetail_cut(w_cur))
                     .difference(snap_pockets))
            slabs.append((z0, z_mem, g_low))
            slabs.append((z_mem, z1, g_mem))
        else:
            g = (outer.difference(grille_holes)
                 .difference(fan_cs)
                 .difference(il_bore)
                 .difference(female_dovetail_cut(w_cur)))
            if i < 2:
                g = g.difference(snap_pockets)
            slabs.append((z0, z1, g))

    tris = build_watertight_slab_mesh(slabs)
    return tris, slabs


# =============================================================================
# MODULE B: ULTRA-THIN MID THERMAL-DUCT ADAPTER (X = 45.0..152.4, dZ = 12.4mm)
# =============================================================================
def build_mid_thermal_duct():
    def yz(y0, z0, y1, z1):
        return rect(y0, z0, y1, z1)

    def male_dove_yz(yc, z_neck, z_base, neck_w, base_w, taper_h):
        hn, hb = neck_w / 2.0, base_w / 2.0
        if z_base < z_neck:
            zt = z_base + taper_h
            return Polygon([
                (yc - hb, z_base), (yc + hb, z_base),
                (yc + hb, zt), (yc + hn, z_neck),
                (yc - hn, z_neck), (yc - hb, zt),
            ]).buffer(0)
        else:
            zt = z_base - taper_h
            return Polygon([
                (yc - hn, z_neck), (yc + hn, z_neck),
                (yc + hb, zt), (yc + hb, z_base),
                (yc - hb, z_base), (yc - hb, zt),
            ]).buffer(0)

    mw_neck = DOVE_NECK_W - 2 * DOVE_SLIP_XY   # 5.90
    mw_base = DOVE_BASE_W - 2 * DOVE_SLIP_XY   # 9.10
    male_rails_yz = unary_union([
        male_dove_yz(DOVE_Y1, DUCT_Z_BASE, DUCT_Z0, mw_neck, mw_base, 1.40),
        male_dove_yz(DOVE_Y2, DUCT_Z_BASE, DUCT_Z0, mw_neck, mw_base, 1.40),
    ])

    bot_flanges_yz = unary_union([
        yz(Y_MIN, DUCT_Z_BASE, 10.5, DUCT_Z_BASE + 1.6),
        yz(89.5, DUCT_Z_BASE, Y_MAX, DUCT_Z_BASE + 1.6),
    ])
    side_walls_yz = unary_union([
        yz(Y_MIN, DUCT_Z_BASE, Y_MIN + 2.4, DUCT_Z_SEPTUM_BOT),
        yz(Y_MAX - 2.4, DUCT_Z_BASE, Y_MAX, DUCT_Z_SEPTUM_BOT),
    ])
    septum_yz = yz(Y_MIN, DUCT_Z_SEPTUM_BOT, Y_MAX, DUCT_Z_SEPTUM_TOP)

    top_deck_full_yz = yz(Y_MIN, DUCT_Z_SEPTUM_TOP, Y_MAX, DUCT_Z_TOP)
    top_groove_y1 = Polygon([
        (DOVE_Y1 - DOVE_BASE_W / 2.0, DUCT_Z_SEPTUM_TOP),
        (DOVE_Y1 + DOVE_BASE_W / 2.0, DUCT_Z_SEPTUM_TOP),
        (DOVE_Y1 + DOVE_BASE_W / 2.0, DUCT_Z_SEPTUM_TOP + 1.40),
        (DOVE_Y1 + DOVE_NECK_W / 2.0, DUCT_Z_TOP),
        (DOVE_Y1 - DOVE_NECK_W / 2.0, DUCT_Z_TOP),
        (DOVE_Y1 - DOVE_BASE_W / 2.0, DUCT_Z_SEPTUM_TOP + 1.40),
    ]).buffer(0)
    top_groove_y2 = Polygon([
        (DOVE_Y2 - DOVE_BASE_W / 2.0, DUCT_Z_SEPTUM_TOP),
        (DOVE_Y2 + DOVE_BASE_W / 2.0, DUCT_Z_SEPTUM_TOP),
        (DOVE_Y2 + DOVE_BASE_W / 2.0, DUCT_Z_SEPTUM_TOP + 1.40),
        (DOVE_Y2 + DOVE_NECK_W / 2.0, DUCT_Z_TOP),
        (DOVE_Y2 - DOVE_NECK_W / 2.0, DUCT_Z_TOP),
        (DOVE_Y2 - DOVE_BASE_W / 2.0, DUCT_Z_SEPTUM_TOP + 1.40),
    ]).buffer(0)
    top_female_yz = top_deck_full_yz.difference(top_groove_y1).difference(top_groove_y2)

    # 3 side intake windows per side (height 6.40mm inside 9.00mm plenum, 45-deg top taper down to 1.60mm)
    def window_cut_yz_inset(inset):
        return unary_union([
            yz(Y_MIN - 0.5, DUCT_Z_BASE + 1.30 + inset, Y_MIN + 3.0, DUCT_Z_SEPTUM_BOT - 1.30 - inset),
            yz(Y_MAX - 3.0, DUCT_Z_BASE + 1.30 + inset, Y_MAX + 0.5, DUCT_Z_SEPTUM_BOT - 1.30 - inset),
        ])

    # Snap-fit detent bumps/pockets at X = 144.8 .. 147.4 (+ 45-deg lead-in ramp on +X side 147.4..148.6)
    def snap_bump_profile(ext):
        return unary_union([
            yz(DOVE_Y1 + mw_base / 2.0 - 0.2, DUCT_Z0 + 0.2, DOVE_Y1 + mw_base / 2.0 + ext, DUCT_Z0 + 1.4),
            yz(DOVE_Y2 - mw_base / 2.0 - ext, DUCT_Z0 + 0.2, DOVE_Y2 - mw_base / 2.0 + 0.2, DUCT_Z0 + 1.4),
        ])

    snap_bump_bot_yz = snap_bump_profile(1.2)
    snap_pocket_top_yz = unary_union([
        yz(DOVE_Y1 + DOVE_BASE_W / 2.0 - 0.3, DUCT_Z_SEPTUM_TOP, DOVE_Y1 + DOVE_BASE_W / 2.0 + 1.4, DUCT_Z_SEPTUM_TOP + 1.6),
        yz(DOVE_Y2 - DOVE_BASE_W / 2.0 - 1.4, DUCT_Z_SEPTUM_TOP, DOVE_Y2 - DOVE_BASE_W / 2.0 + 0.3, DUCT_Z_SEPTUM_TOP + 1.6),
    ])

    # Interlock M3 ear at (42.5, 94.5) spanning Z = 59.80 .. 73.40 (flush with DUCT_Z_BASE -> zero overhang!)
    ear_top_z = DUCT_Z_TOP - 0.20
    ear_base_yz = yz(INTERLOCK_Y - 4.4, DUCT_Z_BASE, INTERLOCK_Y + 4.4, ear_top_z)
    ear_bore_yz = yz(INTERLOCK_Y - 1.75, DUCT_Z_BASE - 0.5, INTERLOCK_Y + 1.75, ear_top_z + 0.5)

    core_open_yz = unary_union([male_rails_yz, bot_flanges_yz, side_walls_yz, septum_yz, top_female_yz])
    core_stop_top_yz = unary_union([male_rails_yz, bot_flanges_yz, side_walls_yz, septum_yz, top_deck_full_yz])

    x_slabs = []
    # 1. Left M3 Interlock Ear (X = 38.5 .. 45.5) -> bore centered at X = 42.5 (40.75..44.25)
    x_slabs.append((38.50, 40.75, ear_base_yz))
    x_slabs.append((40.75, 44.25, ear_base_yz.difference(ear_bore_yz)))
    x_slabs.append((44.25, 45.50, ear_base_yz))

    # 2. Left stop zone (X = 45.50 .. DUCT_STOP_X = 47.60)
    x_slabs.append((45.50, DUCT_STOP_X, core_stop_top_yz))

    # 3. Main body (X = 47.60 .. 152.40): 3 clean symmetric side windows + snap latches (XT60 clips removed)
    win_spans = [(51.0, 77.0), (83.0, 109.0), (115.0, 143.0)]
    snap_ramp_bps = [147.40, 148.00, 148.60]

    bps = {DUCT_STOP_X, 144.80, 147.40, 148.60, DUCT_X1}
    for a, b in win_spans:
        bps.add(a); bps.add(b)
        for k in range(1, 7):
            bps.add(round(a + k * 0.40, 4))
    for x in snap_ramp_bps:
        bps.add(x)
    bps = sorted(bps)

    for x0, x1 in zip(bps[:-1], bps[1:]):
        xm = 0.5 * (x0 + x1)
        g = core_open_yz
        matched_win = next(((a, b) for a, b in win_spans if a <= xm <= b), None)
        if matched_win is not None:
            a_w, _ = matched_win
            if xm < a_w + 2.40:
                step_idx = min(6, max(1, int((a_w + 2.40 - xm) / 0.40) + 1))
                inset = round(step_idx * 0.40, 4)
                g = g.difference(window_cut_yz_inset(inset))
            else:
                g = g.difference(window_cut_yz_inset(0.0))
        if 144.80 <= xm <= 147.40:
            g = g.union(snap_bump_bot_yz).difference(snap_pocket_top_yz)
        elif 147.40 < xm < 148.60:
            frac = (148.60 - xm) / 1.20
            g = g.union(snap_bump_profile(1.2 * frac))
        x_slabs.append((x0, x1, g))

    tris_uvw = build_watertight_slab_mesh(x_slabs)
    tris_xyz = transform_tris(tris_uvw, lambda u, v, w: (w, u, v))
    tris_xyz = flip_tris_if_negative_det(tris_xyz)
    return tris_xyz, x_slabs


# =============================================================================
# MODULE C: CHARGER v2.0.2 ULTRA-COMPACT ENCLOSURE (104.8 x 104.8 x 41.5 mm)
# =============================================================================
def build_charger_bottom_tray():
    outer = rounded_rect(CHG_X_MIN, Y_MIN, CHG_X_MAX, Y_MAX, R_OUT, n_arc=6)
    inner_pocket = rounded_rect(-XY_CLR, -XY_CLR, CHG_W + XY_CLR, CHG_H + XY_CLR, 2.6, n_arc=4)

    hs_pocket = rounded_rect(CHG_HS_X0, CHG_HS_Y0, CHG_HS_X1, CHG_HS_Y1, 0.8, n_arc=4)
    hs_window = rounded_rect(
        CHG_HS_CX - (CHG_HS_W / 2.0 - CHG_HS_LIP),
        CHG_HS_CY - (CHG_HS_D / 2.0 - CHG_HS_LIP),
        CHG_HS_CX + (CHG_HS_W / 2.0 - CHG_HS_LIP),
        CHG_HS_CY + (CHG_HS_D / 2.0 - CHG_HS_LIP),
        2.0, n_arc=4,
    )

    m3_bore = unary_union([circle_poly(mx, my, 1.7, n=18) for mx, my in CHG_M3_HOLES])
    standoffs = unary_union([circle_poly(mx, my, 3.4, n=20) for mx, my in CHG_M3_HOLES]).difference(m3_bore)

    rail_keyways = unary_union([
        rect(-0.8, DOVE_Y1 - 2.3, CHG_W + 0.8, DOVE_Y1 + 2.3),
        rect(-0.8, DOVE_Y2 - 2.3, CHG_W + 0.8, DOVE_Y2 + 2.3),
    ])

    def hs_side_ducts_hw(hw):
        fb_hs_ducts = unary_union([
            rect(x - hw, Y_MIN - 0.5, x + hw, CHG_HS_Y0 + 0.5) for x in (24, 35, 46, 57, 68, 79)
        ]).union(unary_union([
            rect(x - hw, CHG_HS_Y1 - 0.5, x + hw, Y_MAX + 0.5) for x in (24, 35, 46, 57, 68, 79)
        ]))
        lr_hs_ducts = unary_union([
            rect(CHG_X_MIN - 0.5, y - hw, CHG_HS_X0 + 0.5, y + hw) for y in (22, 33, 44, 55, 66, 77)
        ]).union(unary_union([
            rect(CHG_HS_X1 - 0.5, y - hw, CHG_X_MAX + 0.5, y + hw) for y in (22, 33, 44, 55, 66, 77)
        ]))
        return fb_hs_ducts.union(lr_hs_ducts)

    xt60_cut = rect(CHG_X_MIN - 0.5, 41.4, 0.2, 58.6)
    fb_vents = unary_union([rect(x - 2.2, Y_MIN - 0.5, x + 2.2, Y_MAX + 0.5) for x in range(25, 78, 8)])

    # Left interlock M3 ear flush at bottom face (Z_local = -13.50 .. -9.50, world Z = 71.60 .. 75.60)
    # Center at local (-7.5, 94.5) == world (42.5, 94.5); zero supports!
    il_local_x = INTERLOCK_X - CHG_DX  # -7.5
    il_ear = half_rounded_rect(il_local_x - 4.4, INTERLOCK_Y - 4.4, CHG_X_MIN + 1.0, INTERLOCK_Y + 4.4, 4.2, round_left=True, round_right=False)
    il_bore = circle_poly(il_local_x, INTERLOCK_Y, 1.75, n=18)
    il_cs = circle_poly(il_local_x, INTERLOCK_Y, 3.20, n=18)

    slabs = []
    chamfer_h = 0.60
    c_steps = 2
    dz_c = chamfer_h / c_steps
    for i in range(c_steps):
        ins = chamfer_h * (1.0 - (i + 0.5) / c_steps)
        z0 = CHG_Z_BOT + i * dz_c
        z1 = z0 + dz_c
        sh = rounded_rect(CHG_X_MIN + ins, Y_MIN + ins, CHG_X_MAX - ins, Y_MAX - ins, max(1.0, R_OUT - ins), n_arc=6)
        g = sh.union(il_ear).difference(m3_bore).difference(hs_window).difference(il_bore)
        if i == 0:
            g = g.difference(rail_keyways)
        slabs.append((z0, z1, g))

    slabs.append((CHG_Z_BOT + chamfer_h, CHG_Z_HS_BOT, outer.union(il_ear).difference(m3_bore).difference(hs_window).difference(il_bore)))
    z_duct_lo = round(CHG_Z_HS_BOT + 0.60, 4)
    slabs.append((CHG_Z_HS_BOT, z_duct_lo, outer.union(il_ear).difference(hs_pocket).difference(m3_bore).difference(il_bore)))
    slabs.append((z_duct_lo, -9.50, outer.union(il_ear).difference(hs_pocket).difference(hs_side_ducts_hw(4.00)).difference(m3_bore).difference(il_cs)))
    slabs.append((-9.50, -8.80, outer.difference(hs_pocket).difference(hs_side_ducts_hw(4.00)).difference(m3_bore)))
    for k in range(7):
        z0_d = round(-8.80 + k * 0.40, 4)
        z1_d = round(z0_d + 0.40, 4)
        hw_d = round(4.00 - (k + 1) * 0.40, 4)
        slabs.append((z0_d, z1_d, outer.difference(hs_pocket).difference(hs_side_ducts_hw(hw_d)).difference(m3_bore)))
    slabs.append((-6.00, CHG_Z_HS_TOP, outer.difference(hs_pocket).difference(m3_bore)))

    wall_ring = outer.difference(inner_pocket)

    slabs.append((CHG_Z_HS_TOP, CHG_Z_PCB_BOT, wall_ring.union(standoffs)))
    slabs.append((CHG_Z_PCB_BOT, -0.40, wall_ring))
    slabs.append((-0.40, 0.60, wall_ring.difference(xt60_cut)))
    slabs.append((0.60, 4.20, wall_ring.difference(xt60_cut).difference(fb_vents)))
    slabs.append((4.20, CHG_Z_SEAM, wall_ring.difference(xt60_cut)))

    tris = build_watertight_slab_mesh(slabs)
    return tris, slabs


def build_charger_top_canopy():
    canopy_right_x = CHG_X_SPLIT - 0.20  # 84.80 (leaves 0.20mm assembly clearance to bezel X=85.0)
    pts_left_round = [
        (canopy_right_x, Y_MIN), (canopy_right_x, Y_MAX),
        *[(round(CHG_X_MIN + R_OUT + R_OUT * math.cos(a), 5), round(Y_MAX - R_OUT + R_OUT * math.sin(a), 5))
          for a in [math.pi * (0.5 + 0.5 * i / 6) for i in range(7)]],
        *[(round(CHG_X_MIN + R_OUT + R_OUT * math.cos(a), 5), round(Y_MIN + R_OUT + R_OUT * math.sin(a), 5))
          for a in [math.pi * (1.0 + 0.5 * i / 6) for i in range(7)]],
    ]
    canopy_outer = Polygon(pts_left_round).buffer(0)
    canopy_inner = rect(-XY_CLR, -XY_CLR, canopy_right_x - WALL_T, CHG_H + XY_CLR)
    canopy_wall = canopy_outer.difference(canopy_inner)

    m3_left_bores = unary_union([circle_poly(mx, my, 1.80, n=18) for mx, my in [(4.5, 4.5), (4.5, 95.5)]])
    m3_left_bosses = unary_union([circle_poly(mx, my, 3.40, n=20) for mx, my in [(4.5, 4.5), (4.5, 95.5)]]).difference(m3_left_bores)
    # 3.0mm L-shaped corner gusset webs tying left bosses to outer walls (clear of J701 X>=8.8 & C1403 X>=8.94!)
    left_boss_webs = unary_union([
        rect(-0.6, 3.0, 4.5, 6.0), rect(3.0, -0.6, 6.0, 4.5),
        rect(-0.6, 94.0, 4.5, 97.0), rect(3.0, 95.5, 6.0, 100.6),
    ])

    xt60_cut = rect(CHG_X_MIN - 0.5, 41.4, 0.2, 58.6)
    fb_vents = unary_union([rect(x - 2.2, Y_MIN - 0.5, x + 2.2, Y_MAX + 0.5) for x in range(25, 78, 8)])
    left_vents = unary_union([rect(CHG_X_MIN - 0.5, y - 2.2, 0.2, y + 2.2) for y in [15, 22, 29, 70, 77, 84]])

    # 6010 Fan honeycomb intake -> phase-aligned full hexes with 1.80mm ribs!
    aperture = circle_poly(CHG_FAN_CX, CHG_FAN_CY, CHG_FAN_R, n=48)
    fan_pts = [(CHG_FAN_CX - 25.0, CHG_FAN_CY - 25.0), (CHG_FAN_CX + 25.0, CHG_FAN_CY - 25.0),
               (CHG_FAN_CX - 25.0, CHG_FAN_CY + 25.0), (CHG_FAN_CX + 25.0, CHG_FAN_CY + 25.0)]
    fan_bores = unary_union([circle_poly(fx, fy, 1.70, n=18) for fx, fy in fan_pts])
    fan_cs = unary_union([circle_poly(fx, fy, 3.20, n=18) for fx, fy in fan_pts])
    fan_pads = unary_union([circle_poly(fx, fy, 4.40, n=18) for fx, fy in fan_pts])
    hex_cells = []
    dx = 8.0
    dy = dx * math.sqrt(3) / 2.0
    for row in range(-5, 6):
        cy_h = CHG_FAN_CY + row * dy
        x_off = (dx / 2.0) if (row % 2) else 0.0
        for col in range(-5, 6):
            cx_h = CHG_FAN_CX + col * dx + x_off
            h = hex_poly(cx_h, cy_h, 3.10)
            if aperture.contains(h) and h.distance(fan_pads) >= 1.50:
                hex_cells.append(h)
    grille_holes = unary_union(hex_cells)

    # 45-deg self-supporting right interlock tongue (Z=5.40..7.00, Y=6..94) clamped under USB bezel!
    slabs = [
        (0.20, CHG_Z_SEAM, m3_left_bosses),
    ]
    for k, ext in enumerate([1.60, 1.20, 0.80, 0.40]):
        z0 = CHG_Z_SEAM + k * 0.40
        z1 = z0 + 0.40
        tongue = rect(canopy_right_x - 0.5, 6.0, canopy_right_x + ext, 94.0)
        slabs.append((z0, z1, canopy_wall.union(m3_left_bosses).union(left_boss_webs).union(tongue).difference(xt60_cut)))

    slabs.extend([
        (7.00, 9.00, canopy_wall.union(m3_left_bosses).union(left_boss_webs).difference(xt60_cut)),
        (9.00, 11.00, canopy_wall.union(m3_left_bosses).union(left_boss_webs)),
        (11.00, 19.50, canopy_wall.union(m3_left_bosses).union(left_boss_webs).difference(fb_vents).difference(left_vents)),
        (19.50, CHG_Z_CANOPY_CEIL, canopy_wall.union(m3_left_bosses).union(left_boss_webs)),
        (CHG_Z_CANOPY_CEIL, round(CHG_Z_TOP - 1.10, 4),
         canopy_outer.difference(grille_holes).difference(fan_bores)),
        (round(CHG_Z_TOP - 1.10, 4), CHG_Z_TOP - 0.90,
         canopy_outer.difference(grille_holes)),
    ])
    c_steps = 3
    dz_t = 0.90 / c_steps
    for i in range(c_steps):
        ins = 0.90 * ((i + 0.5) / c_steps)
        z0 = (CHG_Z_TOP - 0.90) + i * dz_t
        z1 = z0 + dz_t
        pts_c = [
            (canopy_right_x, Y_MIN + ins), (canopy_right_x, Y_MAX - ins),
            *[(round(CHG_X_MIN + R_OUT + (R_OUT - ins) * math.cos(a), 5), round(Y_MAX - R_OUT + (R_OUT - ins) * math.sin(a), 5))
              for a in [math.pi * (0.5 + 0.5 * k / 6) for k in range(7)]],
            *[(round(CHG_X_MIN + R_OUT + (R_OUT - ins) * math.cos(a), 5), round(Y_MIN + R_OUT + (R_OUT - ins) * math.sin(a), 5))
              for a in [math.pi * (1.0 + 0.5 * k / 6) for k in range(7)]],
        ]
        sh = Polygon(pts_c).buffer(0)
        slabs.append((z0, z1, sh.difference(grille_holes).difference(fan_cs)))

    tris = build_watertight_slab_mesh(slabs)
    return tris, slabs


def build_charger_usb_bezel():
    pts_right_round = [
        (CHG_X_SPLIT, Y_MIN),
        *[(round(CHG_X_MAX - R_OUT + R_OUT * math.cos(a), 5), round(Y_MIN + R_OUT + R_OUT * math.sin(a), 5))
          for a in [math.pi * (1.5 + 0.5 * i / 6) for i in range(7)]],
        *[(round(CHG_X_MAX - R_OUT + R_OUT * math.cos(a), 5), round(Y_MAX - R_OUT + R_OUT * math.sin(a), 5))
          for a in [math.pi * (0.0 + 0.5 * i / 6) for i in range(7)]],
        (CHG_X_SPLIT, Y_MAX),
    ]
    bezel_full = Polygon(pts_right_round).buffer(0)
    bezel_a = bezel_full.intersection(rect(CHG_X_SPLIT, Y_MIN - 0.1, CHG_X_MAX + 0.1, CHG_Y_STEP_CA))

    # Solid flat-bottom bezel (0 overhang!) with M3 through-bores (2.40mm clearance to A2!)
    m3_right_bores = unary_union([circle_poly(mx, my, 1.85, n=18) for mx, my in [(95.5, 4.5), (95.5, 95.5)]])

    c_cuts = unary_union([rounded_rect(ux - 4.80, uy - 1.90, ux + 4.80, uy + 1.90, 0.70, n_arc=4) for _, ux, uy in CHG_USB_C])
    a_cuts = unary_union([rounded_rect(ux - 4.00, uy - 6.85, ux + 4.00, uy + 6.85, 0.50, n_arc=4) for _, ux, uy in CHG_USB_A])
    all_cuts = c_cuts.union(a_cuts)

    c_labels = unary_union([text_cutouts(lbl, 87.25, uy, h_mm=1.90, spacing=0.35) for lbl, _, uy in CHG_USB_C])
    a_labels = unary_union([text_cutouts(lbl, 87.60, uy, h_mm=2.20, spacing=0.40) for lbl, _, uy in CHG_USB_A])

    # 45-deg mating interlock pocket along left seam (X=85.0..86.7, Y=5.6..94.4, Z=5.40..7.00)
    slabs = []
    for k, x_cut in enumerate([86.70, 86.30, 85.90, 85.50]):
        z0 = CHG_Z_SEAM + k * 0.40
        z1 = z0 + 0.40
        mate_cut = rect(CHG_X_SPLIT - 0.1, 5.6, x_cut, 94.4)
        slabs.append((z0, z1, bezel_full.difference(mate_cut).difference(all_cuts).difference(m3_right_bores)))

    slabs.extend([
        (CHG_Z_DECK_C - 0.40, CHG_Z_DECK_C, bezel_full.difference(all_cuts).difference(m3_right_bores).difference(c_labels)),
        (CHG_Z_DECK_C, CHG_Z_DECK_A - 0.40, bezel_a.difference(a_cuts).difference(m3_right_bores)),
        (CHG_Z_DECK_A - 0.40, CHG_Z_DECK_A, bezel_a.difference(a_cuts).difference(m3_right_bores).difference(a_labels)),
    ])
    tris = build_watertight_slab_mesh(slabs)
    return tris, slabs


def build_charger_dock_rail(yc_local: float, y_hole: float):
    """Deepened 2.80mm 45-deg male dovetail rail with full 1.90mm 90-deg countersink for M3 flathead screws."""
    x0, x1 = 0.0, 100.0
    mw_neck = DOVE_NECK_W - 2 * DOVE_SLIP_XY  # 5.90
    mw_base = DOVE_BASE_W - 2 * DOVE_SLIP_XY  # 9.10
    z_dove_bot = CHG_Z_BOT - RAIL_H_FOOT - RAIL_H_DOVE  # -16.70
    z_foot_top = CHG_Z_BOT                              # -13.90

    bores = unary_union([circle_poly(mx, y_hole, 1.70, n=18) for mx in (4.5, 95.5)])

    snap_bump = rect(94.8, yc_local + mw_base / 2.0 - 0.2 if yc_local < 50 else yc_local - mw_base / 2.0 - 1.0,
                     97.4, yc_local + mw_base / 2.0 + 1.0 if yc_local < 50 else yc_local - mw_base / 2.0 + 0.2)

    slabs = []
    # Straight base (1.40mm: -16.70 .. -15.30): flat bottom face (no feet recesses!) + 0.50mm straight Ø6.3mm countersink + 0.90mm 45-deg cone
    base_plate = rounded_rect(x0, yc_local - mw_base / 2.0, x1, yc_local + mw_base / 2.0, 0.5, n_arc=4).union(snap_bump)
    cs_cyl = unary_union([circle_poly(mx, y_hole, 3.15, n=18) for mx in (4.5, 95.5)])
    slabs.append((z_dove_bot, z_dove_bot + 0.50, base_plate.difference(cs_cyl)))
    cs_steps_bot = 3
    for k in range(cs_steps_bot):
        r_c = 3.15 - (3.15 - 2.25) * ((k + 0.5) / cs_steps_bot)
        z0 = z_dove_bot + 0.50 + k * 0.30
        z1 = z0 + 0.30
        cs_k = unary_union([circle_poly(mx, y_hole, r_c, n=18) for mx in (4.5, 95.5)])
        slabs.append((z0, z1, base_plate.difference(cs_k)))

    # 6-step 45-deg taper from 9.10 down to 5.90 over 1.40mm Z (-15.30 .. -13.90), finishing remaining 0.50mm of countersink cone
    t_steps = 6
    dt = 1.40 / t_steps
    for i in range(t_steps):
        frac = (i + 1) / t_steps
        w_cur = mw_base - (mw_base - mw_neck) * frac
        z0 = (z_dove_bot + 1.40) + i * dt
        z1 = z0 + dt
        if i < 2:
            r_c = 2.25 - (2.25 - 1.70) * ((i + 0.5) / 2.0)
            hole_k = unary_union([circle_poly(mx, y_hole, r_c, n=18) for mx in (4.5, 95.5)])
        else:
            hole_k = bores
        g = rounded_rect(x0, yc_local - w_cur / 2.0, x1, yc_local + w_cur / 2.0, 0.5, n_arc=4).difference(hole_k)
        slabs.append((z0, z1, g))

    # Anti-rotation registration key (+0.50mm) fitting into charger_bottom_tray keyway
    key_strip = rect(10.0, yc_local - 2.1, 90.0, yc_local + 2.1)
    slabs.append((z_foot_top, z_foot_top + 0.50, key_strip))

    tris = build_watertight_slab_mesh(slabs)
    return tris, slabs
