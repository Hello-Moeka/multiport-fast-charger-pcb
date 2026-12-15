"""Parametric Zero-Support Modular Stackable FDM Enclosure System
for PSU v2.2.1 (850W 220VAC -> 31.5V/27A, 150x100x1.6 mm)
and 6-Port Fast Charger v2.0.2 (760W, 100x100x1.6 mm).

Outputs in enclosure_modular/:
  - stl/                   (9 parts in stacked world coordinates)
  - print_ready/           (9 parts pre-oriented flat-down for zero-support FDM slicing)
  - renders/               (4 high-resolution engineering renders)
  - modular_enclosure.scad (parametric OpenSCAD twin)
  - modular_enclosure_report.json
"""
from __future__ import annotations

import collections
import json
import math
import pathlib
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from shapely import constrained_delaunay_triangles, unary_union
from shapely.geometry import GeometryCollection, MultiPolygon, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import polygonize

ROOT = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计")
OUT_ROOT = ROOT / "enclosure_modular"
STL_DIR = OUT_ROOT / "stl"
PRINT_DIR = OUT_ROOT / "print_ready"
RENDER_DIR = OUT_ROOT / "renders"
for d in (OUT_ROOT, STL_DIR, PRINT_DIR, RENDER_DIR):
    d.mkdir(parents=True, exist_ok=True)

# =============================================================================
# SHARED STACKED WORLD COORDINATES (Origin = PSU PCB SW corner Top face)
# =============================================================================
Y_MIN = -2.40
Y_MAX = 102.40
WALL_T = 2.00
R_OUT = 4.60
XY_CLR = 0.40

# Compact 45-deg self-supporting dovetail rail geometry (deepened for M3 flathead clearance)
DOVE_Y1 = 4.70
DOVE_Y2 = 95.30
DOVE_NECK_W = 6.40     # Female slot mouth width
DOVE_BASE_W = 9.60     # Female slot bottom width (taper = 1.60 mm/side)
DOVE_H = 3.00          # Female slot depth (1.65mm straight + 1.35mm 45-deg)
DOVE_SLIP_XY = 0.25    # Per-side XY clearance -> male neck 5.90, male base 9.10
DOVE_SLIP_Z = 0.20     # Z clearance -> male height 2.80

# Interlock M3 ear at left terrace (clear of 8010 fan Y=10..90 & XT60)
INTERLOCK_X = 42.50
INTERLOCK_Y = 94.50

# =============================================================================
# MODULE A: PSU v2.2.1 ULTRA-COMPACT ENCLOSURE PARAMETERS (X = 0..150, Y = 0..100)
# =============================================================================
PSU_W = 150.00
PSU_H = 100.00
PSU_T = 1.60
PSU_X_MIN = -XY_CLR - WALL_T   # -2.40 (no external closure bosses -> 154.80mm!)
PSU_X_MAX = PSU_W + XY_CLR + WALL_T  # 152.40
PSU_PCB_POCKET_X0 = -XY_CLR
PSU_PCB_POCKET_X1 = PSU_W + XY_CLR
PSU_PCB_POCKET_Y0 = -XY_CLR
PSU_PCB_POCKET_Y1 = PSU_H + XY_CLR

PSU_Z_PCB_BOT = -PSU_T         # -1.60
PSU_STANDOFF_H = 8.00          # Standard floor clearance; L601/C705 sit over 1.5mm local pockets!
PSU_Z_FLOOR_TOP = PSU_Z_PCB_BOT - PSU_STANDOFF_H  # -9.60
PSU_FLOOR_T = 3.00             # 3.0mm floor -> leaves 1.50mm solid under 1.5mm L601/C705 pockets!
PSU_Z_BOT = PSU_Z_FLOOR_TOP - PSU_FLOOR_T         # -12.60
PSU_Z_SEAM = 14.00
PSU_Z_CEIL = 56.80             # Clears 45mm C201/C202 by 1.8mm + 8010 fan (Z=46.8..56.8)
PSU_ROOF_T = 3.00              # Coplanar honeycomb center + 3.0mm side dovetail channels!
PSU_Z_TOP_BASE = PSU_Z_CEIL    # 56.80 (coplanar ceiling; dovetail floor skirt Z=55.0..56.8 outside fan)
PSU_Z_TOP = PSU_Z_CEIL + PSU_ROOF_T               # 59.80 (standalone H = 72.40mm!)

PSU_M3_PCB = [(4.5, 4.5), (145.5, 4.5), (4.5, 95.5), (145.5, 95.5)]  # NYLON ONLY!
PSU_FAN_CX, PSU_FAN_CY = 78.00, 50.00  # 8010 12V fan (<=0.25A), pitch 71.5mm, aperture Ø76mm
PSU_FAN_PITCH = 71.50
PSU_FAN_R = 38.00

# =============================================================================
# MODULE B: ULTRA-THIN MID THERMAL-DUCT ADAPTER (X = 45.0..152.4)
# =============================================================================
DUCT_X0 = 45.00
DUCT_X1 = PSU_X_MAX    # 152.40
DUCT_Z0 = PSU_Z_TOP - (DOVE_H - DOVE_SLIP_Z)       # 57.00 (male rail bottom)
DUCT_Z_BASE = PSU_Z_TOP                           # 59.20 (seating on PSU top)
PLENUM_H = 9.00
DUCT_Z_SEPTUM_BOT = DUCT_Z_BASE + PLENUM_H        # 68.20
SEPTUM_T = 1.80
DUCT_Z_SEPTUM_TOP = DUCT_Z_SEPTUM_BOT + SEPTUM_T  # 70.00
DUCT_Z_TOP = DUCT_Z_SEPTUM_TOP + DOVE_H           # 72.40 (top female dovetail deck)
DUCT_STOP_X = 47.60    # Left stop for Charger dock rails (X_world = 50.0 + (-2.4) = 47.6)

SNAP_X_SLOT_END = 149.50
SNAP_X_BASE = 132.00

# =============================================================================
# MODULE C: CHARGER v2.0.2 ULTRA-COMPACT ENCLOSURE (X_world = X_local + 50.0)
# =============================================================================
CHG_DX = 50.00
CHG_W = 100.00
CHG_H = 100.00
CHG_T = 1.60
CHG_X_MIN = -XY_CLR - WALL_T         # -2.40 local
CHG_X_MAX = CHG_W + XY_CLR + WALL_T  # 102.40 local -> 152.40 world (flush!)
CHG_X_SPLIT = 85.00

CHG_STANDOFF_H = 3.50
CHG_HS_W = 80.00
CHG_HS_D = 80.00
CHG_HS_H = 7.00
CHG_HS_CLR = 0.30
CHG_HS_CX = 52.00
CHG_HS_CY = 50.00
CHG_HS_X0 = CHG_HS_CX - CHG_HS_W / 2.0 - CHG_HS_CLR  # 11.70
CHG_HS_X1 = CHG_HS_CX + CHG_HS_W / 2.0 + CHG_HS_CLR  # 92.30
CHG_HS_Y0 = CHG_HS_CY - CHG_HS_D / 2.0 - CHG_HS_CLR  # 9.70
CHG_HS_Y1 = CHG_HS_CY + CHG_HS_D / 2.0 + CHG_HS_CLR  # 90.30
CHG_HS_LIP = 2.50

CHG_Z_PCB_BOT = -CHG_T                          # -1.60 local
CHG_Z_HS_TOP = CHG_Z_PCB_BOT - CHG_STANDOFF_H   # -5.10 local
CHG_Z_HS_BOT = CHG_Z_HS_TOP - CHG_HS_H          # -12.10 local
CHG_FLOOR_T = 1.80
CHG_Z_BOT = CHG_Z_HS_BOT - CHG_FLOOR_T          # -13.90 local
CHG_Z_SEAM = 5.40                               # local
CHG_Z_CANOPY_CEIL = 24.00                       # local (fits final BOM 20mm C1404/5 + 12.5mm solid caps + 6010 fan Z=14..24)
CHG_ROOF_T = 1.80
CHG_Z_TOP = CHG_Z_CANOPY_CEIL + CHG_ROOF_T      # 25.80 local
CHG_Z_DECK_C = 7.40
CHG_Z_DECK_A = 9.90
CHG_Y_STEP_CA = 41.50

CHG_M3_HOLES = [(4.5, 4.5), (95.5, 4.5), (4.5, 95.5), (95.5, 95.5)]
CHG_FAN_CX, CHG_FAN_CY = 52.00, 52.00
CHG_FAN_PITCH = 50.00
CHG_FAN_R = 28.00
CHG_USB_C = [("C1", 94.3, 87.2), ("C2", 94.3, 74.1), ("C3", 94.3, 61.0), ("C4", 94.3, 47.9)]
CHG_USB_A = [("A1", 94.2, 32.6), ("A2", 94.2, 15.6)]

# Charger dock rail: zero spacer neck! Male dovetail directly under CHG_Z_BOT (-13.5 -> -15.7)
RAIL_H_FOOT = 0.00
RAIL_H_DOVE = DOVE_H - DOVE_SLIP_Z               # 2.20 male dovetail height (-13.5 -> -15.7)
# World Z: Charger local Z_BOT (-13.50) seats right on DUCT_Z_TOP (71.60)!
# Male dovetail (-15.70 .. -13.50) sits inside DUCT top female groove (69.20+0.20 .. 71.60) -> CHG_WORLD_Z0 = 71.60 + 13.50 = 85.10!
CHG_WORLD_Z0 = DUCT_Z_SEPTUM_TOP + DOVE_SLIP_Z + RAIL_H_DOVE + RAIL_H_FOOT - CHG_Z_BOT  # 85.10 -> Total Z_max = 110.90 -> H = 123.50mm!


# =============================================================================
# 2D PRIMITIVES & WATERTIGHT MESH ENGINE
# =============================================================================
def rect(x0, y0, x1, y1):
    return Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def rounded_rect_pts(x0, y0, x1, y1, r, n_arc=6):
    r = min(r, 0.45 * (x1 - x0), 0.45 * (y1 - y0))
    pts = []
    corners = [
        (x1 - r, y1 - r, 0.0, math.pi / 2),
        (x0 + r, y1 - r, math.pi / 2, math.pi),
        (x0 + r, y0 + r, math.pi, 1.5 * math.pi),
        (x1 - r, y0 + r, 1.5 * math.pi, 2.0 * math.pi),
    ]
    for cx, cy, a0, a1 in corners:
        for i in range(n_arc + 1):
            a = a0 + (a1 - a0) * i / n_arc
            pts.append((round(cx + r * math.cos(a), 5), round(cy + r * math.sin(a), 5)))
    return pts


def rounded_rect(x0, y0, x1, y1, r=0.5, n_arc=6):
    return Polygon(rounded_rect_pts(x0, y0, x1, y1, r, n_arc))


def half_rounded_rect(x0, y0, x1, y1, r, round_left=True, round_right=True, n_arc=6):
    r = min(r, 0.45 * (x1 - x0), 0.45 * (y1 - y0))
    pts = []
    # Top-right, top-left, bottom-left, bottom-right
    if round_right:
        pts.extend([(round(x1 - r + r * math.cos(a), 5), round(y1 - r + r * math.sin(a), 5))
                    for a in [math.pi * (0.0 + 0.5 * i / n_arc) for i in range(n_arc + 1)]])
    else:
        pts.append((x1, y1))
    if round_left:
        pts.extend([(round(x0 + r + r * math.cos(a), 5), round(y1 - r + r * math.sin(a), 5))
                    for a in [math.pi * (0.5 + 0.5 * i / n_arc) for i in range(n_arc + 1)]])
        pts.extend([(round(x0 + r + r * math.cos(a), 5), round(y0 + r + r * math.sin(a), 5))
                    for a in [math.pi * (1.0 + 0.5 * i / n_arc) for i in range(n_arc + 1)]])
    else:
        pts.extend([(x0, y1), (x0, y0)])
    if round_right:
        pts.extend([(round(x1 - r + r * math.cos(a), 5), round(y0 + r + r * math.sin(a), 5))
                    for a in [math.pi * (1.5 + 0.5 * i / n_arc) for i in range(n_arc + 1)]])
    else:
        pts.append((x1, y0))
    return Polygon(pts).buffer(0)


def circle_poly(cx, cy, r, n=24):
    return Polygon([(round(cx + r * math.cos(2 * math.pi * i / n), 5),
                     round(cy + r * math.sin(2 * math.pi * i / n), 5)) for i in range(n)])


def hex_poly(cx, cy, flat_r):
    vr = flat_r / math.cos(math.pi / 6.0)
    return Polygon([(round(cx + vr * math.cos(math.pi / 6.0 + i * math.pi / 3.0), 5),
                     round(cy + vr * math.sin(math.pi / 6.0 + i * math.pi / 3.0), 5)) for i in range(6)])


GLYPHS = {
    "C": [[(0.85, 0.85), (0.15, 0.85), (0.0, 0.70), (0.0, 0.15), (0.15, 0.0), (0.85, 0.0),
           (0.85, 0.18), (0.20, 0.18), (0.20, 0.67), (0.85, 0.67)]],
    "A": [[(0.0, 0.0), (0.35, 0.85), (0.55, 0.85), (0.90, 0.0), (0.70, 0.0), (0.61, 0.23),
           (0.29, 0.23), (0.20, 0.0)],
          [(0.34, 0.38), (0.56, 0.38), (0.45, 0.66)]],
    "1": [[(0.20, 0.65), (0.42, 0.85), (0.58, 0.85), (0.58, 0.0), (0.76, 0.0), (0.20, 0.0),
           (0.20, 0.14), (0.40, 0.14), (0.40, 0.63), (0.20, 0.49)]],
    "2": [[(0.05, 0.67), (0.20, 0.85), (0.72, 0.85), (0.88, 0.68), (0.88, 0.48), (0.30, 0.16),
           (0.88, 0.16), (0.88, 0.0), (0.04, 0.0), (0.04, 0.14), (0.68, 0.50), (0.68, 0.67),
           (0.24, 0.67), (0.16, 0.56)]],
    "3": [[(0.08, 0.85), (0.76, 0.85), (0.88, 0.71), (0.88, 0.54), (0.72, 0.44), (0.88, 0.34),
           (0.88, 0.14), (0.74, 0.0), (0.08, 0.0), (0.08, 0.16), (0.68, 0.16), (0.68, 0.34),
           (0.32, 0.34), (0.32, 0.50), (0.68, 0.50), (0.68, 0.69), (0.08, 0.69)]],
    "4": [[(0.58, 0.0), (0.58, 0.22), (0.04, 0.22), (0.04, 0.38), (0.50, 0.85), (0.75, 0.85),
           (0.75, 0.38), (0.90, 0.38), (0.90, 0.22), (0.75, 0.22), (0.75, 0.0)],
          [(0.26, 0.38), (0.58, 0.38), (0.58, 0.68)]],
}


def text_cutouts(label: str, cx: float, cy: float, h_mm: float = 2.6, spacing: float = 0.55):
    polys = []
    total_w = len(label) * (0.9 * h_mm) + (len(label) - 1) * spacing
    x_cur = cx - total_w / 2.0
    y_bot = cy - h_mm / 2.0
    for ch in label:
        g = GLYPHS[ch]
        outer = Polygon([(round(x_cur + x * h_mm, 4), round(y_bot + y * h_mm, 4)) for x, y in g[0]])
        holes = [[(round(x_cur + x * h_mm, 4), round(y_bot + y * h_mm, 4)) for x, y in hr] for hr in g[1:]]
        polys.append(Polygon(outer.exterior.coords, holes).buffer(0))
        x_cur += 0.9 * h_mm + spacing
    return unary_union(polys)


def to_multipolygon(geom):
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom] if geom.area > 1e-8 else []
    if isinstance(geom, (MultiPolygon, GeometryCollection)):
        out = []
        for g in geom.geoms:
            out.extend(to_multipolygon(g))
        return out
    return []


def ring_area_signed(coords):
    a = 0.0
    for i in range(len(coords) - 1):
        x1, y1 = coords[i]
        x2, y2 = coords[i + 1]
        a += x1 * y2 - x2 * y1
    return 0.5 * a


def orient_ccw(pts):
    return pts if ring_area_signed(pts + [pts[0]]) > 0 else list(reversed(pts))


def build_watertight_slab_mesh(slabs):
    """Build 100% watertight manifold triangle mesh from stacked (s0, s1, shapely_geom_uv) slabs."""
    all_bounds = []
    for _, _, g in slabs:
        for poly in to_multipolygon(g):
            all_bounds.append(poly.exterior)
            for hole in poly.interiors:
                all_bounds.append(hole)

    merged_lines = unary_union(all_bounds, grid_size=1e-4)
    cells = [orient(c, sign=1.0) for c in polygonize(merged_lines) if c.area > 1e-6]

    def qpt(p):
        return (round(p[0], 4), round(p[1], 4))

    tris_by_cell = []
    in_slab = [[False] * len(cells) for _ in slabs]
    for ci, cell in enumerate(cells):
        rp = cell.representative_point()
        for si, (_, _, sg) in enumerate(slabs):
            if sg.covers(rp):
                in_slab[si][ci] = True
        tri_geoms = constrained_delaunay_triangles(cell).geoms
        cell_tris = []
        for tg in tri_geoms:
            if isinstance(tg, Polygon) and tg.area > 1e-6 and cell.covers(tg.representative_point()):
                coords = [qpt(c) for c in list(tg.exterior.coords)[:-1]]
                if len(coords) == 3 and len(set(coords)) == 3:
                    a2 = abs((coords[1][0] - coords[0][0]) * (coords[2][1] - coords[0][1]) -
                             (coords[2][0] - coords[0][0]) * (coords[1][1] - coords[0][1]))
                    if a2 > 1e-6:
                        cell_tris.append(orient_ccw(coords))
        tris_by_cell.append(cell_tris)

    edge_cells = collections.defaultdict(list)
    for ci, cell in enumerate(cells):
        rings = [list(cell.exterior.coords)] + [list(h.coords) for h in cell.interiors]
        for rg in rings:
            for k in range(len(rg) - 1):
                a, b = qpt(rg[k]), qpt(rg[k + 1])
                if a != b:
                    edge_cells[(a, b)].append(ci)

    mesh_tris = []

    def emit_tri(p1, p2, p3):
        mesh_tris.append((
            (round(p1[0], 4), round(p1[1], 4), round(p1[2], 4)),
            (round(p2[0], 4), round(p2[1], 4), round(p2[2], 4)),
            (round(p3[0], 4), round(p3[1], 4), round(p3[2], 4)),
        ))

    for si, (z0, z1, _) in enumerate(slabs):
        prev_si = next((j for j, (_, pz1, _) in enumerate(slabs) if abs(pz1 - z0) < 1e-6), None)
        next_si = next((j for j, (nz0, _, _) in enumerate(slabs) if abs(nz0 - z1) < 1e-6), None)

        for ci, c_tris in enumerate(tris_by_cell):
            if not in_slab[si][ci]:
                continue
            has_below = prev_si is not None and in_slab[prev_si][ci]
            has_above = next_si is not None and in_slab[next_si][ci]
            if not has_below:
                for p0, p1, p2 in c_tris:
                    emit_tri((p0[0], p0[1], z0), (p2[0], p2[1], z0), (p1[0], p1[1], z0))
            if not has_above:
                for p0, p1, p2 in c_tris:
                    emit_tri((p0[0], p0[1], z1), (p1[0], p1[1], z1), (p2[0], p2[1], z1))

        for (a, b), owners in edge_cells.items():
            inside_here = any(in_slab[si][ci] for ci in owners)
            inside_other = any(in_slab[si][ci] for ci in edge_cells.get((b, a), []))
            if inside_here and not inside_other:
                emit_tri((a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1))
                emit_tri((a[0], a[1], z0), (b[0], b[1], z1), (a[0], a[1], z1))

    return mesh_tris


def transform_tris(tris, fn):
    return [(fn(*p1), fn(*p2), fn(*p3)) for p1, p2, p3 in tris]


def flip_tris_if_negative_det(tris):
    # Ensure positive signed volume
    vol6 = 0.0
    for p1, p2, p3 in tris:
        cx = p2[1] * p3[2] - p2[2] * p3[1]
        cy = p2[2] * p3[0] - p2[0] * p3[2]
        cz = p2[0] * p3[1] - p2[1] * p3[0]
        vol6 += p1[0] * cx + p1[1] * cy + p1[2] * cz
    if vol6 < 0:
        return [(p1, p3, p2) for p1, p2, p3 in tris]
    return tris


def write_binary_stl(path: pathlib.Path, tris, name: str = "part"):
    hdr = f"MODULAR_FDM {name}".encode("ascii", "replace")[:80].ljust(80, b"\x00")
    with open(path, "wb") as f:
        f.write(hdr)
        f.write(struct.pack("<I", len(tris)))
        for p1, p2, p3 in tris:
            ux, uy, uz = p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]
            vx, vy, vz = p3[0] - p1[0], p3[1] - p1[1], p3[2] - p1[2]
            nx = uy * vz - uz * vy
            ny = uz * vx - ux * vz
            nz = ux * vy - uy * vx
            nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            f.write(struct.pack("<12fH", nx / nl, ny / nl, nz / nl,
                                p1[0], p1[1], p1[2], p2[0], p2[1], p2[2], p3[0], p3[1], p3[2], 0))


def verify_watertight_stl(path: pathlib.Path):
    with open(path, "rb") as f:
        _ = f.read(80)
        n_tris = struct.unpack("<I", f.read(4))[0]
        half_edges = collections.Counter()
        vol6 = 0.0
        xs, ys, zs = [], [], []
        vmap = {}
        parent = []

        def vid(p):
            idx = vmap.get(p)
            if idx is None:
                idx = len(parent)
                vmap[p] = idx
                parent.append(idx)
            return idx

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb

        for _ in range(n_tris):
            data = struct.unpack("<12fH", f.read(50))
            p1 = (round(data[3], 3), round(data[4], 3), round(data[5], 3))
            p2 = (round(data[6], 3), round(data[7], 3), round(data[8], 3))
            p3 = (round(data[9], 3), round(data[10], 3), round(data[11], 3))
            for p in (p1, p2, p3):
                xs.append(p[0]); ys.append(p[1]); zs.append(p[2])
            i1, i2, i3 = vid(p1), vid(p2), vid(p3)
            union(i1, i2)
            union(i2, i3)
            p1e = (round(data[3], 4), round(data[4], 4), round(data[5], 4))
            p2e = (round(data[6], 4), round(data[7], 4), round(data[8], 4))
            p3e = (round(data[9], 4), round(data[10], 4), round(data[11], 4))
            half_edges[(p1e, p2e)] += 1
            half_edges[(p2e, p3e)] += 1
            half_edges[(p3e, p1e)] += 1
            cx = p2e[1] * p3e[2] - p2e[2] * p3e[1]
            cy = p2e[2] * p3e[0] - p2e[0] * p3e[2]
            cz = p2e[0] * p3e[1] - p2e[1] * p3e[0]
            vol6 += p1e[0] * cx + p1e[1] * cy + p1e[2] * cz

    open_edges = sum(1 for (u, v), c in half_edges.items() if half_edges.get((v, u), 0) != c)
    non_manifold = sum(1 for c in half_edges.values() if c != 1)
    num_shells = len({find(i) for i in range(len(parent))}) if parent else 0
    return {
        "file": str(path),
        "triangles": n_tris,
        "volume_cm3": round(vol6 / 6000.0, 3),
        "bbox_mm": {
            "x": [round(min(xs), 3), round(max(xs), 3)],
            "y": [round(min(ys), 3), round(max(ys), 3)],
            "z": [round(min(zs), 3), round(max(zs), 3)],
        },
        "open_edges": open_edges,
        "non_manifold_edges": non_manifold,
        "connected_shells": num_shells,
        "single_shell": (num_shells == 1),
        "watertight": (open_edges == 0 and non_manifold == 0 and vol6 > 0),
    }
