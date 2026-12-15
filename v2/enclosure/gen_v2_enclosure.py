"""Parametric 3-Piece Zero-Support FDM Enclosure Generator, Topological Verifier & Renderer.

Outputs in v2/enclosure/:
  - v2_enclosure_bottom.stl      (Base tray, flat bottom-down, 0 supports)
  - v2_enclosure_top_canopy.stl  (Power canopy + 6010/6015 honeycomb fan mount, flat top-down, 0 supports)
  - v2_enclosure_usb_bezel.stl   (Dual-stepped C/A USB terrace + engraved labels, flat bottom-down, 0 supports)
  - v2_enclosure.scad            (Matching parametric OpenSCAD source)
  - v2_enclosure_report.json     (Topological watertightness + 3D collision/clearance checks)

Outputs in v2/renders/:
  - enclosure_assembly_3d.png
  - enclosure_sections_clearance.png
  - enclosure_exploded_parts.png
"""
import collections
import json
import math
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from shapely import constrained_delaunay_triangles, unary_union
from shapely.geometry import GeometryCollection, MultiPolygon, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import polygonize

OUT_DIR = Path(r"e:\OpenCode\多口快充模块pcb设计\v2\enclosure")
RENDER_DIR = Path(r"e:\OpenCode\多口快充模块pcb设计\v2\renders")
OUT_DIR.mkdir(parents=True, exist_ok=True)
RENDER_DIR.mkdir(parents=True, exist_ok=True)

# =============================================================================
# ENCLOSURE PARAMETRIC DIMENSIONS (mm, Origin (0,0,0) = PCB SW corner Top face)
# =============================================================================
PCB_W = 100.0
PCB_H = 100.0
PCB_T = 1.6

XY_CLR = 0.40          # Per-side PCB-to-wall clearance -> inner pocket -0.4..100.4
WALL_T = 2.40          # Outer wall thickness
FLOOR_T = 2.00         # Bottom retention lip thickness under 80x80x7mm heatsink
ROOF_T = 2.40          # Top canopy roof thickness
R_OUT = 5.00           # Outer corner fillet radius

X_MIN = -XY_CLR - WALL_T   # -2.80
X_MAX = PCB_W + XY_CLR + WALL_T   # 102.80
Y_MIN = -XY_CLR - WALL_T   # -2.80
Y_MAX = PCB_H + XY_CLR + WALL_T   # 102.80
X_SPLIT = 85.00        # Canopy (left) / USB Bezel (right) split plane

# Embedded 80x80x7mm cross-cut pin-fin aluminum heatsink + 4.0mm->3.5mm fiberglass-reinforced thermal pad
STANDOFF_H = 3.50      # Compresses 4.0mm fiberglass pad to 3.5mm; clears -3.2mm THT leads by >=1.9mm!
HS_W = 80.00
HS_D = 80.00
HS_H = 7.00            # 2.5mm baseplate + 4.5mm cross-cut pin fins
HS_CLR = 0.30          # Per-side FDM pocket clearance -> 80.60 x 80.60mm cradle
HS_CX = 52.00
HS_CY = 50.00
HS_X0 = HS_CX - HS_W / 2.0 - HS_CLR   # 11.70
HS_X1 = HS_CX + HS_W / 2.0 + HS_CLR   # 92.30
HS_Y0 = HS_CY - HS_D / 2.0 - HS_CLR   # 9.70
HS_Y1 = HS_CY + HS_D / 2.0 + HS_CLR   # 90.30
HS_LIP = 2.50          # Bottom retention shelf cradling outer pin-fin tips -> 75.0x75.0mm open window

Z_PCB_BOT = -PCB_T                    # -1.60
Z_HS_TOP = Z_PCB_BOT - STANDOFF_H     # -5.10 (also standoff base)
Z_HS_BOT = Z_HS_TOP - HS_H            # -12.10
Z_BOT = Z_HS_BOT - FLOOR_T            # -14.10 (total H = 44.00mm before stick-on feet)
Z_CHAMFER_BOT = 1.20
Z_SEAM = 5.40          # Top rim of bottom tray / bottom seating plane of canopy & USB bezel
Z_CANOPY_CEIL = 27.50  # Clears real 25.0-26.0mm C1404/C1405 by >=1.5mm; fits 12V 6010 fan (Z=17.5..27.5, +4.5mm over 13mm solid caps)
Z_TOP = Z_CANOPY_CEIL + ROOF_T         # 29.90
Z_CHAMFER_TOP = 1.60

Z_DECK_C = 7.40        # Flush with 7.46mm USB4145-03-0070-C lip
Z_DECK_A = 9.90        # Flush with 10.00mm USB-125-W-CU-5A lip
Y_STEP_CA = 41.50      # Boundary between A1/A2 (south) and C1..C4 (north)

M3_HOLES = [(4.5, 4.5), (95.5, 4.5), (4.5, 95.5), (95.5, 95.5)]
FAN_CX, FAN_CY = 52.0, 52.0
FAN_PITCH = 50.0
FAN_APERTURE_R = 28.0  # 56mm aperture

# USB ports (PCB2 verified)
USB_C_PORTS = [("C1", 94.3, 87.2), ("C2", 94.3, 74.1), ("C3", 94.3, 61.0), ("C4", 94.3, 47.9)]
USB_A_PORTS = [("A1", 94.2, 32.6), ("A2", 94.2, 15.6)]


# =============================================================================
# 2D PRIMITIVES (EXACT DISCRETIZATION)
# =============================================================================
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


def circle_poly(cx, cy, r, n=24):
    pts = [(round(cx + r * math.cos(2 * math.pi * i / n), 5),
            round(cy + r * math.sin(2 * math.pi * i / n), 5)) for i in range(n)]
    return Polygon(pts)


def slot_poly(x0, y0, x1, y1, n_arc=5):
    w, h = x1 - x0, y1 - y0
    r = min(w, h) * 0.48
    return rounded_rect(x0, y0, x1, y1, r=r, n_arc=n_arc)


def hex_poly(cx, cy, flat_r):
    # Regular hexagon with flat-to-flat radius `flat_r`
    vr = flat_r / math.cos(math.pi / 6.0)
    pts = [(round(cx + vr * math.cos(i * math.pi / 3.0), 5),
            round(cy + vr * math.sin(i * math.pi / 3.0), 5)) for i in range(6)]
    return Polygon(pts)


def rect(x0, y0, x1, y1):
    return Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


# Simple crisp block stroke polygons for engraved port labels (Y-up in mm)
GLYPHS = {
    "C": [[(0.85, 0.85), (0.15, 0.85), (0.0, 0.70), (0.0, 0.15), (0.15, 0.0), (0.85, 0.0),
           (0.85, 0.18), (0.20, 0.18), (0.20, 0.67), (0.85, 0.67)]],
    "A": [[(0.0, 0.0), (0.35, 0.85), (0.55, 0.85), (0.90, 0.0), (0.70, 0.0), (0.61, 0.23),
           (0.29, 0.23), (0.20, 0.0)],
          [(0.34, 0.38), (0.56, 0.38), (0.45, 0.66)]],  # hole handled below
    "1": [[(0.20, 0.65), (0.42, 0.85), (0.58, 0.85), (0.58, 0.0), (0.76, 0.0), (0.76, -0.01),
           (0.20, -0.01), (0.20, 0.14), (0.40, 0.14), (0.40, 0.63), (0.20, 0.49)]],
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
    # Two chars centered around (cx, cy)
    total_w = len(label) * (0.9 * h_mm) + (len(label) - 1) * spacing
    x_cur = cx - total_w / 2.0
    y_bot = cy - h_mm / 2.0
    for ch in label:
        g = GLYPHS[ch]
        outer = Polygon([(round(x_cur + x * h_mm, 4), round(y_bot + y * h_mm, 4)) for x, y in g[0]])
        holes = [[(round(x_cur + x * h_mm, 4), round(y_bot + y * h_mm, 4)) for x, y in hr] for hr in g[1:]]
        p = Polygon(outer.exterior.coords, holes).buffer(0)
        polys.append(p)
        x_cur += 0.9 * h_mm + spacing
    return unary_union(polys)


# =============================================================================
# WATERTIGHT MANIFOLD 2.5D SLAB + CHAMFER MESH BUILDER
# =============================================================================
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


def build_watertight_slab_mesh(slabs, chamfer_frustums=None):
    """Build 100% watertight manifold triangle mesh from stacked Z-slabs + optional edge chamfers.

    slabs: list of (z0, z1, shapely_geom) contiguous/ordered in Z.
    chamfer_frustums: list of (z0, z1, ring_pts_z0_ccw, ring_pts_z1_ccw) with equal len rings
      where the outer wall tapers smoothly between ring_pts_z0 and ring_pts_z1, while any internal
      holes inside [z0, z1] are handled by passing the inner ring/solid separately or keeping
      chamfer zone free of outer-edge boolean splits.
    """
    # Snap boundary lines across all slabs into a conformal planar subdivision
    all_bounds = []
    for _, _, g in slabs:
        for poly in to_multipolygon(g):
            all_bounds.append(poly.exterior)
            for hole in poly.interiors:
                all_bounds.append(hole)
    # Also include frustum rings so interface edges align 1:1
    for z0, z1, r0, r1 in (chamfer_frustums or []):
        all_bounds.append(Polygon(r0).exterior)
        all_bounds.append(Polygon(r1).exterior)

    merged_lines = unary_union(all_bounds, grid_size=1e-4)
    cells = [orient(c, sign=1.0) for c in polygonize(merged_lines) if c.area > 1e-6]

    def qpt(p):
        return (round(p[0], 4), round(p[1], 4))

    # Precompute point-in-slab and 2D triangles for every conformal cell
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
                    a2 = abs((coords[1][0]-coords[0][0])*(coords[2][1]-coords[0][1]) - (coords[2][0]-coords[0][0])*(coords[1][1]-coords[0][1]))
                    if a2 > 1e-6:
                        coords = orient_ccw(coords)
                        cell_tris.append(coords)
        tris_by_cell.append(cell_tris)

    # Map every oriented half-edge (rounded key) in cell boundaries to which cells border it
    edge_cells = collections.defaultdict(list)
    for ci, cell in enumerate(cells):
        rings = [list(cell.exterior.coords)] + [list(h.coords) for h in cell.interiors]
        for rg in rings:
            for k in range(len(rg) - 1):
                a, b = qpt(rg[k]), qpt(rg[k + 1])
                if a != b:
                    edge_cells[(a, b)].append(ci)

    # Ensure outer ring orientation of each cell exterior is CCW, holes CW
    # Check each edge (a,b) in each slab: emit wall quad if slab membership differs across twin (b,a)
    mesh_tris = []

    def emit_tri(p1, p2, p3):
        mesh_tris.append((
            (round(p1[0], 4), round(p1[1], 4), round(p1[2], 4)),
            (round(p2[0], 4), round(p2[1], 4), round(p2[2], 4)),
            (round(p3[0], 4), round(p3[1], 4), round(p3[2], 4)),
        ))

    # Build z-level lookup for adjacent slabs
    for si, (z0, z1, _) in enumerate(slabs):
        # Find neighbor slabs touching z0 below and z1 above
        prev_si = next((j for j, (pz0, pz1, _) in enumerate(slabs) if abs(pz1 - z0) < 1e-6), None)
        next_si = next((j for j, (nz0, nz1, _) in enumerate(slabs) if abs(nz0 - z1) < 1e-6), None)

        # Horizontal caps
        for ci, c_tris in enumerate(tris_by_cell):
            if not in_slab[si][ci]:
                continue
            has_below = prev_si is not None and in_slab[prev_si][ci]
            has_above = next_si is not None and in_slab[next_si][ci]
            if not has_below:
                for p0, p1, p2 in c_tris:
                    # Downward -Z normal -> CW from top = (p0, p2, p1)
                    emit_tri((p0[0], p0[1], z0), (p2[0], p2[1], z0), (p1[0], p1[1], z0))
            if not has_above:
                for p0, p1, p2 in c_tris:
                    # Upward +Z normal -> CCW from top = (p0, p1, p2)
                    emit_tri((p0[0], p0[1], z1), (p1[0], p1[1], z1), (p2[0], p2[1], z1))

        # Vertical walls for slab si
        for (a, b), owners in edge_cells.items():
            # Cell `ci` owns directed edge a->b (CCW around `ci` interior, CW around holes -> interior is ALWAYS on the LEFT of a->b!)
            inside_here = any(in_slab[si][ci] for ci in owners)
            twin_owners = edge_cells.get((b, a), [])
            inside_other = any(in_slab[si][ci] for ci in twin_owners)
            if inside_here and not inside_other:
                # Outward normal points RIGHT of a->b -> (a@z0, b@z0, b@z1, a@z1)
                emit_tri((a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1))
                emit_tri((a[0], a[1], z0), (b[0], b[1], z1), (a[0], a[1], z1))

    # Optional frustum/chamfer replacement: if used, chamfer_frustums are separate closed shell rings or merged cleanly
    # Here we build bevels as fine 4-step planar chamfer slabs directly inside `slabs`? No! Look:
    # A separate frustum ring `(r0@z0, r1@z1)` can instead be capped directly if z0/z1 is clean, OR
    # wait: why not simply include the 45° bevel as a single watertight frustum skirt when we omit the outer slab wall?
    # Even simpler: 3D watertightness of frustum-chamfered box works identically if we add frustum quads directly as a CLOSED chamfer sleeve? No, wait:
    # In our build_watertight_slab_mesh above, if we instead slice each chamfer into 4 crisp 0.30/0.40mm Z-slabs (matching 0.2mm FDM print layers!),
    # ALL chamfer layers participate in `polygonize(unary_union(all_bounds))` automatically -> 100% ZERO chance of mismatched edges!
    return mesh_tris


def write_binary_stl(path: Path, tris, name: str = "part"):
    hdr = f"V2_ENCLOSURE {name}".encode("ascii", "replace")[:80].ljust(80, b"\x00")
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


def verify_watertight_stl(path: Path):
    with open(path, "rb") as f:
        _ = f.read(80)
        n_tris = struct.unpack("<I", f.read(4))[0]
        half_edges = collections.Counter()
        vol6 = 0.0
        xs, ys, zs = [], [], []
        for _ in range(n_tris):
            data = struct.unpack("<12fH", f.read(50))
            p1 = (round(data[3], 4), round(data[4], 4), round(data[5], 4))
            p2 = (round(data[6], 4), round(data[7], 4), round(data[8], 4))
            p3 = (round(data[9], 4), round(data[10], 4), round(data[11], 4))
            for p in (p1, p2, p3):
                xs.append(p[0]); ys.append(p[1]); zs.append(p[2])
            half_edges[(p1, p2)] += 1
            half_edges[(p2, p3)] += 1
            half_edges[(p3, p1)] += 1
            # Signed volume * 6 = dot(p1, cross(p2, p3))
            cx = p2[1] * p3[2] - p2[2] * p3[1]
            cy = p2[2] * p3[0] - p2[0] * p3[2]
            cz = p2[0] * p3[1] - p2[1] * p3[0]
            vol6 += p1[0] * cx + p1[1] * cy + p1[2] * cz

    open_edges = 0
    non_manifold = 0
    for (u, v), cnt in half_edges.items():
        if cnt != 1:
            non_manifold += 1
        if half_edges.get((v, u), 0) != cnt:
            open_edges += 1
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
        "watertight": (open_edges == 0 and non_manifold == 0 and vol6 > 0),
    }


# =============================================================================
# BUILD THE 3 ENCLOSURE PARTS
# =============================================================================
def build_bottom_tray():
    outer = rounded_rect(X_MIN, Y_MIN, X_MAX, Y_MAX, R_OUT, n_arc=6)
    inner_pocket = rounded_rect(-XY_CLR, -XY_CLR, PCB_W + XY_CLR, PCB_H + XY_CLR, 2.6, n_arc=4)

    # Embedded 80x80x7mm heatsink cradle + 75x75mm bottom window (leaving 2.5mm lip cradling outer fin tips)
    hs_pocket = rounded_rect(HS_X0, HS_Y0, HS_X1, HS_Y1, 0.8, n_arc=4)
    hs_window = rounded_rect(
        HS_CX - (HS_W / 2.0 - HS_LIP),
        HS_CY - (HS_D / 2.0 - HS_LIP),
        HS_CX + (HS_W / 2.0 - HS_LIP),
        HS_CY + (HS_D / 2.0 - HS_LIP),
        2.0,
        n_arc=4,
    )

    # Bottom rubber foot alignment recesses (Ø10.4 x 0.6mm for stick-on Ø10x4-5mm silicone feet)
    feet = unary_union([
        circle_poly(cx, cy, 5.2, n=22)
        for cx, cy in [(17.0, 4.5), (83.0, 4.5), (17.0, 95.5), (83.0, 95.5)]
    ])
    # M3 bottom countersinks (Ø6.4mm) & through bores (Ø3.4mm)
    m3_cs = unary_union([circle_poly(mx, my, 3.2, n=20) for mx, my in M3_HOLES])
    m3_bore = unary_union([circle_poly(mx, my, 1.7, n=18) for mx, my in M3_HOLES])
    # 2.5mm Standoffs (Ø6.8mm OD minus Ø3.4mm bore -> clears J701 PH2.0 plug)
    standoffs = unary_union([circle_poly(mx, my, 3.4, n=20) for mx, my in M3_HOLES]).difference(m3_bore)

    # 4-way side convection ducts aligned with the 4.5mm pin-fin zone (Z = -10.50 .. -6.80)
    fb_hs_ducts = unary_union([
        rect(x - 4.0, Y_MIN - 0.5, x + 4.0, HS_Y0 + 0.5)
        for x in (24, 35, 46, 57, 68, 79)
    ]).union(unary_union([
        rect(x - 4.0, HS_Y1 - 0.5, x + 4.0, Y_MAX + 0.5)
        for x in (24, 35, 46, 57, 68, 79)
    ]))
    lr_hs_ducts = unary_union([
        rect(X_MIN - 0.5, y - 4.0, HS_X0 + 0.5, y + 4.0)
        for y in (22, 33, 44, 55, 66, 77)
    ]).union(unary_union([
        rect(HS_X1 - 0.5, y - 4.0, X_MAX + 0.5, y + 4.0)
        for y in (22, 33, 44, 55, 66, 77)
    ]))
    hs_side_ducts = fb_hs_ducts.union(lr_hs_ducts)

    # Left wall XT60 lower cutout (Y=41.6..58.4, Z=-0.4..5.4)
    xt60_cut = rect(X_MIN - 0.5, 41.6, 0.2, 58.4)
    # Front/back lower PCB-level exhaust slots (X=22..78, every 8mm)
    fb_vents = unary_union([
        rect(x - 2.2, Y_MIN - 0.5, x + 2.2, Y_MAX + 0.5)
        for x in range(25, 78, 8)
    ])

    # Crisp 4-step 45° bottom chamfer over Z = -13.1 .. -11.9 (0.3mm per step)
    slabs = []
    chamfer_steps = 4
    dz_c = Z_CHAMFER_BOT / chamfer_steps
    for i in range(chamfer_steps):
        ins = Z_CHAMFER_BOT * (1.0 - (i + 0.5) / chamfer_steps)
        z0 = Z_BOT + i * dz_c
        z1 = z0 + dz_c
        sh = rounded_rect(X_MIN + ins, Y_MIN + ins, X_MAX - ins, Y_MAX - ins, max(1.0, R_OUT - ins), n_arc=6)
        g = sh.difference(m3_cs).difference(hs_window)
        if i < 2:
            g = g.difference(feet)  # 0.6mm recess for stick-on Ø10x4-5mm rubber feet
        slabs.append((z0, z1, g))

    # Remaining bottom retention lip up to Z_HS_BOT (-11.9 .. -11.1)
    slabs.append((Z_BOT + Z_CHAMFER_BOT, Z_HS_BOT, outer.difference(m3_cs).difference(hs_window)))
    # Lower heatsink sill (Z_HS_BOT .. Z_HS_BOT+0.60)
    z_duct_lo = round(Z_HS_BOT + 0.60, 4)
    z_duct_mid = round(Z_HS_BOT + 2.30, 4)
    z_duct_hi = round(Z_HS_BOT + 4.30, 4)
    slabs.append((Z_HS_BOT, z_duct_lo, outer.difference(hs_pocket).difference(m3_cs)))
    # Heatsink pin-fin side convection ducts band with M3 countersink
    slabs.append((z_duct_lo, z_duct_mid, outer.difference(hs_pocket).difference(hs_side_ducts).difference(m3_cs)))
    # Heatsink pin-fin side convection ducts band with M3 bore
    slabs.append((z_duct_mid, z_duct_hi, outer.difference(hs_pocket).difference(hs_side_ducts).difference(m3_bore)))
    # Solid upper heatsink collar clamping 2.5mm aluminum baseplate on all 4 sides
    slabs.append((z_duct_hi, Z_HS_TOP, outer.difference(hs_pocket).difference(m3_bore)))

    # 3.5mm Standoff + integrated 1.2mm XT60 dielectric shield & thermal-pad stop (-5.1 .. -1.6)
    wall_ring = outer.difference(inner_pocket)
    xt60_shield = Polygon([
        (-XY_CLR, 35.0),
        (11.70, 35.0),
        (18.00, 41.30),
        (18.00, 58.70),
        (11.70, 65.0),
        (-XY_CLR, 65.0),
    ]).buffer(0)
    # Z=-5.10..-4.70: 0.40mm slip clearance above heatsink top for angled insertion
    slabs.append((Z_HS_TOP, -4.70, wall_ring.union(standoffs)))
    # Z=-4.70..-3.50: 1.20mm solid dielectric shield isolating XT60 pins (15.4, 46.4/53.6) from aluminum heatsink
    slabs.append((-4.70, -3.50, wall_ring.union(standoffs).union(xt60_shield)))
    # Z=-3.50..-1.60: 1.90mm vertical pin pocket above shield for XT60 solder stubs (down to Z=-3.3mm)
    slabs.append((-3.50, Z_PCB_BOT, wall_ring.union(standoffs)))
    # PCB edge ring (-1.6 .. -0.4)
    slabs.append((Z_PCB_BOT, -0.40, wall_ring))
    # Side wall (-0.4 .. +0.6) with XT60 cutout
    slabs.append((-0.40, 0.60, wall_ring.difference(xt60_cut)))
    # Side wall (+0.6 .. +4.2) with XT60 + Front/Back exhaust louvers
    slabs.append((0.60, 4.20, wall_ring.difference(xt60_cut).difference(fb_vents)))
    # Side wall rim (+4.2 .. +5.4) bridging over F/B louvers, XT60 still open
    slabs.append((4.20, Z_SEAM, wall_ring.difference(xt60_cut)))

    tris = build_watertight_slab_mesh(slabs)
    return tris, slabs


def build_top_canopy():
    # Covers X = X_MIN .. X_SPLIT (-2.8 .. 85.0), Y = Y_MIN .. Y_MAX (-2.8 .. 102.8)
    outer = rounded_rect(X_MIN, Y_MIN, X_SPLIT, Y_MAX, R_OUT, n_arc=6)
    # Note: Keep right corners at X_SPLIT square (R=0 on right edge) so Canopy mates flush with USB Bezel!
    # Build outer shape with left rounded corners (R=5) and right straight edge at X=85.0
    pts_left_round = [
        (X_SPLIT, Y_MIN), (X_SPLIT, Y_MAX),
        *[(round(X_MIN + R_OUT + R_OUT * math.cos(a), 5), round(Y_MAX - R_OUT + R_OUT * math.sin(a), 5))
          for a in [math.pi * (0.5 + 0.5 * i / 6) for i in range(7)]],
        *[(round(X_MIN + R_OUT + R_OUT * math.cos(a), 5), round(Y_MIN + R_OUT + R_OUT * math.sin(a), 5))
          for a in [math.pi * (1.0 + 0.5 * i / 6) for i in range(7)]],
    ]
    canopy_outer = Polygon(pts_left_round).buffer(0)
    canopy_inner = rect(-XY_CLR, -XY_CLR, X_SPLIT - WALL_T, PCB_H + XY_CLR)
    canopy_wall = canopy_outer.difference(canopy_inner)

    # Left M3 boss pillars descending to Z = +0.20mm (heat-set insert or M3 tap bore ID = 3.6mm, OD = 6.8mm)
    m3_left_bores = unary_union([circle_poly(mx, my, 1.80, n=18) for mx, my in [(4.5, 4.5), (4.5, 95.5)]])
    m3_left_bosses = unary_union([circle_poly(mx, my, 3.40, n=20) for mx, my in [(4.5, 4.5), (4.5, 95.5)]]).difference(m3_left_bores)

    # XT60 upper hood notch (Z=5.4..9.0)
    xt60_cut = rect(X_MIN - 0.5, 41.6, 0.2, 58.4)
    # Upper exhaust louvers on Front/Back (X=22..78) & Left (Y=12..34, 66..88) at Z=11.0..23.0
    fb_vents = unary_union([rect(x - 2.2, Y_MIN - 0.5, x + 2.2, Y_MAX + 0.5) for x in range(25, 78, 8)])
    left_vents = unary_union([
        rect(X_MIN - 0.5, y - 2.2, 0.2, y + 2.2)
        for y in [15, 22, 29, 70, 77, 84]
    ])

    # Honeycomb Fan Grille (centered at 52,52, aperture Ø56mm, hex pitch 8.6mm, flat_r 3.55mm -> 1.5mm ribs!)
    aperture = circle_poly(FAN_CX, FAN_CY, FAN_APERTURE_R, n=36)
    hex_cells = []
    dx = 8.6
    dy = dx * math.sqrt(3) / 2.0
    for row in range(-5, 6):
        cy_h = FAN_CY + row * dy
        x_off = (dx / 2.0) if (row % 2) else 0.0
        for col in range(-5, 6):
            cx_h = FAN_CX + col * dx + x_off
            h = hex_poly(cx_h, cy_h, 3.55)
            if aperture.contains(h.centroid) and aperture.distance(Point(cx_h, cy_h)) >= 0.0:
                hex_cells.append(h.intersection(aperture))
    # Keep 4 fan screw corners solid around (27,27), (77,27), (27,77), (77,77)
    fan_screw_pts = [(FAN_CX - 25.0, FAN_CY - 25.0), (FAN_CX + 25.0, FAN_CY - 25.0),
                     (FAN_CX - 25.0, FAN_CY + 25.0), (FAN_CX + 25.0, FAN_CY + 25.0)]
    fan_bores = unary_union([circle_poly(fx, fy, 1.70, n=18) for fx, fy in fan_screw_pts])
    fan_cs = unary_union([circle_poly(fx, fy, 3.20, n=18) for fx, fy in fan_screw_pts])
    fan_pads = unary_union([circle_poly(fx, fy, 4.40, n=18) for fx, fy in fan_screw_pts])
    grille_holes = unary_union(hex_cells).difference(fan_pads)

    slabs = [
        # Bosses clamp PCB down at Z=+0.2..5.4 (printed upside down, points straight up -> 0 supports!)
        (0.20, Z_SEAM, m3_left_bosses),
        # Canopy lower wall with XT60 upper hood cutout (5.4..9.0)
        (Z_SEAM, 9.00, canopy_wall.union(m3_left_bosses).difference(xt60_cut)),
        # Solid band above XT60 (9.0..11.0)
        (9.00, 11.00, canopy_wall.union(m3_left_bosses)),
        # Upper exhaust vents band (11.0..20.5)
        (11.00, 20.50, canopy_wall.union(m3_left_bosses).difference(fb_vents).difference(left_vents)),
        # Upper wall above vents (20.5..24.5)
        (20.50, Z_CANOPY_CEIL, canopy_wall.union(m3_left_bosses)),
        # Roof base (24.5..25.7): full roof with honeycomb intake + fan M3 bores
        (Z_CANOPY_CEIL, Z_TOP - Z_CHAMFER_TOP + 0.4, canopy_outer.difference(grille_holes).difference(fan_bores)),
    ]
    # Roof chamfer (45° 3-step taper from 30.2 to 31.4)
    c_steps = 3
    dz_t = (Z_TOP - (Z_TOP - Z_CHAMFER_TOP + 0.4)) / c_steps
    for i in range(c_steps):
        ins = (Z_CHAMFER_TOP - 0.4) * ((i + 0.5) / c_steps)
        z0 = (Z_TOP - Z_CHAMFER_TOP + 0.4) + i * dz_t
        z1 = z0 + dz_t
        pts_c = [
            (X_SPLIT - ins * 0.0, Y_MIN + ins), (X_SPLIT - ins * 0.0, Y_MAX - ins),
            *[(round(X_MIN + R_OUT + (R_OUT - ins) * math.cos(a), 5), round(Y_MAX - R_OUT + (R_OUT - ins) * math.sin(a), 5))
              for a in [math.pi * (0.5 + 0.5 * k / 6) for k in range(7)]],
            *[(round(X_MIN + R_OUT + (R_OUT - ins) * math.cos(a), 5), round(Y_MIN + R_OUT + (R_OUT - ins) * math.sin(a), 5))
              for a in [math.pi * (1.0 + 0.5 * k / 6) for k in range(7)]],
        ]
        sh = Polygon(pts_c).buffer(0)
        slabs.append((z0, z1, sh.difference(grille_holes).difference(fan_cs)))

    tris = build_watertight_slab_mesh(slabs)
    return tris, slabs


def build_usb_bezel():
    # Covers X = X_SPLIT .. X_MAX (85.0 .. 102.8), Y = Y_MIN .. Y_MAX (-2.8 .. 102.8)
    pts_right_round = [
        (X_SPLIT, Y_MIN),
        *[(round(X_MAX - R_OUT + R_OUT * math.cos(a), 5), round(Y_MIN + R_OUT + R_OUT * math.sin(a), 5))
          for a in [math.pi * (1.5 + 0.5 * i / 6) for i in range(7)]],
        *[(round(X_MAX - R_OUT + R_OUT * math.cos(a), 5), round(Y_MAX - R_OUT + R_OUT * math.sin(a), 5))
          for a in [math.pi * (0.0 + 0.5 * i / 6) for i in range(7)]],
        (X_SPLIT, Y_MAX),
    ]
    bezel_full = Polygon(pts_right_round).buffer(0)
    # South A1/A2 zone (Y <= Y_STEP_CA = 41.5), North C1..C4 zone (Y >= Y_STEP_CA)
    bezel_a = bezel_full.intersection(rect(X_SPLIT, Y_MIN - 0.1, X_MAX + 0.1, Y_STEP_CA))

    # Hollow inner cavity above SMD components on PCB2 (X=85.0..100.4, Y=-0.4..100.4 -> leaves 2.4mm perimeter rim!)
    inner_cav = rect(X_SPLIT - 0.1, -XY_CLR, PCB_W + XY_CLR, PCB_H + XY_CLR)
    m3_right_bores = unary_union([circle_poly(mx, my, 1.85, n=18) for mx, my in [(95.5, 4.5), (95.5, 95.5)]])
    m3_right_bosses = unary_union([circle_poly(mx, my, 3.70, n=20) for mx, my in [(95.5, 4.5), (95.5, 95.5)]]).difference(m3_right_bores)

    # Cutouts for USB-C (9.6 x 3.8mm) & USB-A (8.0 x 13.7mm)
    c_cuts = unary_union([rounded_rect(ux - 4.80, uy - 1.90, ux + 4.80, uy + 1.90, 0.70, n_arc=4) for _, ux, uy in USB_C_PORTS])
    a_cuts = unary_union([rounded_rect(ux - 4.00, uy - 6.85, ux + 4.00, uy + 6.85, 0.50, n_arc=4) for _, ux, uy in USB_A_PORTS])
    all_cuts = c_cuts.union(a_cuts)

    # Flush engraved port labels (0.4mm deep in top deck at X=87.4mm)
    c_labels = unary_union([text_cutouts(lbl, 87.3, uy, h_mm=2.4) for lbl, _, uy in USB_C_PORTS])
    a_labels = unary_union([text_cutouts(lbl, 87.6, uy, h_mm=2.8) for lbl, _, uy in USB_A_PORTS])

    # Z=5.4..5.9: outer perimeter seating wall + M3 corner bosses (hollow above PCB X=85..100.4 for C519/D101)
    # Z=5.9..7.0: solid deck across C1..C4 and A1..A2 with USB cutouts + M3 bores (clears C519=2.8mm by 3.1mm!)
    # Z=7.0..7.4: C1..C4 top face with engraved C1..C4 labels; A1..A2 still solid
    # Z=7.4..9.5: A1..A2 step wall + deck with A1/A2 cutouts + M3_BR bore
    # Z=9.5..9.9: A1..A2 top face with engraved A1/A2 labels + M3_BR bore
    slabs = [
        (Z_SEAM, 5.90, bezel_full.difference(inner_cav).union(m3_right_bosses).difference(all_cuts)),
        (5.90, Z_DECK_C - 0.40, bezel_full.difference(all_cuts).difference(m3_right_bores)),
        (Z_DECK_C - 0.40, Z_DECK_C, bezel_full.difference(all_cuts).difference(m3_right_bores).difference(c_labels)),
        (Z_DECK_C, Z_DECK_A - 0.40, bezel_a.difference(a_cuts).difference(m3_right_bores)),
        (Z_DECK_A - 0.40, Z_DECK_A, bezel_a.difference(a_cuts).difference(m3_right_bores).difference(a_labels)),
    ]
    tris = build_watertight_slab_mesh(slabs)
    return tris, slabs


# =============================================================================
# 3D COLLISION & CLEARANCE VERIFICATION AGAINST PCB COMPONENTS
# =============================================================================
def box_clearances(slabs_all):
    """Verify 3D solid occupancy never intersects critical PCB components, heatsink, thermal pad, or fans."""
    components = [
        ("C1404_Electrolytic",  (11.2 - 6.25, 81.0 - 6.25, 0.0), (11.2 + 6.25, 81.0 + 6.25, 26.0)),
        ("C1405_Electrolytic",  (11.2 - 6.25, 34.5 - 6.25, 0.0), (11.2 + 6.25, 34.5 + 6.25, 26.0)),
        ("C101_SolidCap",       (27.4 - 5.0,  87.2 - 5.0,  0.0), (27.4 + 5.0,  87.2 + 5.0,  13.0)),
        ("C606_SolidCap",       (67.6 - 5.0,  15.6 - 5.0,  0.0), (67.6 + 5.0,  15.6 + 5.0,  12.5)),
        ("L101_Inductor",       (50.2 - 6.0,  87.2 - 5.5,  0.0), (50.2 + 6.0,  87.2 + 5.5,  10.0)),
        ("L501_Inductor",       (54.0 - 6.9,  32.6 - 6.4,  0.0), (54.0 + 6.9,  32.6 + 6.4,   6.5)),
        ("J1401_XT60PW-F",      (0.0,         42.25,      -3.4), (17.15,       57.75,        8.4)),
        ("J101_USB-C_1",        (89.83,       87.2 - 1.58, 0.0), (98.77,       87.2 + 1.58,  7.46)),
        ("J401_USB-C_4",        (89.83,       47.9 - 1.58, 0.0), (98.77,       47.9 + 1.58,  7.46)),
        ("J501_USB-A_1",        (90.5,        32.6 - 6.55,-2.5), (97.9,        32.6 + 6.55, 10.0)),
        ("J601_USB-A_2",        (90.5,        15.6 - 6.55,-2.5), (97.9,        15.6 + 6.55, 10.0)),
        ("J701_PH2.0_Plug",     (8.8,          2.2,       -3.0), (14.8,         6.8,        11.5)),
        ("C519_1210_UnderBzl",  (87.8,        27.0,        0.0), (91.0,        29.6,         2.8)),
        ("Fan_6010_Internal",   (22.0,        22.0, Z_CANOPY_CEIL - 10.0), (82.0, 82.0, Z_CANOPY_CEIL)),
        ("ThermalPad_70x80x3.5",(18.2,        10.0,   Z_HS_TOP), (90.0,        90.0,   Z_PCB_BOT)),
        ("Heatsink_80x80x7_Body",(12.0,       10.0,   Z_HS_BOT), (92.0,        90.0,    Z_HS_TOP)),
    ]

    results = []
    for name, (x0, y0, z0), (x1, y1, z1) in components:
        box2d = rect(x0, y0, x1, y1)
        overlap_vol = 0.0
        for part_name, slabs in slabs_all:
            for sz0, sz1, sgeom in slabs:
                dz = min(z1, sz1) - max(z0, sz0)
                if dz <= 1e-4:
                    continue
                # For connectors extending through cutouts, skip external cutout pass-through check on exact matching outer wall? No: cutout holes are subtracted from sgeom!
                inter = sgeom.intersection(box2d)
                if not inter.is_empty and inter.area > 1e-3:
                    # Exclude PCB edge clamp lip? No, wall pocket is -0.4..100.4 and PCB parts are inside 0..100
                    overlap_vol += inter.area * dz
        results.append({
            "component": name,
            "bbox": [[x0, y0, z0], [x1, y1, z1]],
            "collision_mm3": round(overlap_vol, 4),
            "pass": overlap_vol < 1e-3,
        })
    return results


# =============================================================================
# HIGH-RES 3D & CROSS-SECTION RENDERERS (NUMPY + PIL)
# =============================================================================
def project_iso(pts, yaw_deg=-38.0, pitch_deg=28.0):
    cy, sy = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    cp, sp = math.cos(math.radians(pitch_deg)), math.sin(math.radians(pitch_deg))
    # pts shape (N, 3), centered around (50, 50, 10)
    x = pts[..., 0] - 50.0
    y = pts[..., 1] - 50.0
    z = pts[..., 2] - 10.0
    x1 = x * cy - y * sy
    y1 = x * sy + y * cy
    y2 = y1 * cp - z * sp
    z2 = y1 * sp + z * cp
    return x1, z2, y2  # screen_x, screen_y(up), depth


def draw_shaded_meshes(img, meshes_with_cols, center_px, scale, yaw_deg=-38.0, pitch_deg=28.0, clip_box=None):
    """Painter's-algorithm flat-shaded 3D renderer for crisp industrial CAD previews."""
    draw = ImageDraw.Draw(img, "RGBA")
    light = np.array([-0.45, -0.55, 0.70])
    light /= np.linalg.norm(light)
    tris_to_draw = []
    for tris, base_col, alpha, dz_off, dx_off in meshes_with_cols:
        arr = np.asarray(tris, dtype=np.float64)
        if dx_off or dz_off:
            arr = arr.copy()
            arr[..., 0] += dx_off
            arr[..., 2] += dz_off
        if clip_box is not None:
            # Cutaway filter on centroid
            cent = arr.mean(axis=1)
            mask = ~((cent[:, 0] > clip_box[0]) & (cent[:, 1] < clip_box[1]) & (cent[:, 2] > clip_box[2]))
            arr = arr[mask]
        if len(arr) == 0:
            continue
        v1 = arr[:, 1] - arr[:, 0]
        v2 = arr[:, 2] - arr[:, 0]
        normals = np.cross(v1, v2)
        nlen = np.linalg.norm(normals, axis=1, keepdims=True)
        nlen[nlen < 1e-9] = 1.0
        normals /= nlen
        sx, sy, depth = project_iso(arr, yaw_deg, pitch_deg)
        # Camera view vector in world space
        cy, sy_ = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
        cp, sp = math.cos(math.radians(pitch_deg)), math.sin(math.radians(pitch_deg))
        # Screen Y is z2, depth into screen is y2 (front = negative y2)
        cx_px = center_px[0] + sx * scale
        cy_px = center_px[1] - sy * scale
        z_order = depth.mean(axis=1)
        shade = 0.42 + 0.58 * np.clip(np.abs(normals @ light), 0.0, 1.0)
        for i in range(len(arr)):
            c = tuple(int(min(255, base_col[k] * shade[i])) for k in range(3)) + (alpha,)
            poly_px = [(cx_px[i, 0], cy_px[i, 0]), (cx_px[i, 1], cy_px[i, 1]), (cx_px[i, 2], cy_px[i, 2])]
            tris_to_draw.append((z_order[i], poly_px, c))
    # Sort back-to-front (largest depth first)
    tris_to_draw.sort(key=lambda t: -t[0])
    for _, poly_px, col in tris_to_draw:
        draw.polygon(poly_px, fill=col)


def box_tris(x0, y0, z0, x1, y1, z1, max_step=6.0):
    nx = max(1, int(math.ceil((x1 - x0) / max_step)))
    ny = max(1, int(math.ceil((y1 - y0) / max_step)))
    nz = max(1, int(math.ceil((z1 - z0) / max_step)))
    xs = [x0 + (x1 - x0) * i / nx for i in range(nx + 1)]
    ys = [y0 + (y1 - y0) * i / ny for i in range(ny + 1)]
    zs = [z0 + (z1 - z0) * i / nz for i in range(nz + 1)]
    tris = []
    # Bottom (z0) & Top (z1)
    for i in range(nx):
        for j in range(ny):
            tris.append(((xs[i], ys[j], z0), (xs[i+1], ys[j+1], z0), (xs[i+1], ys[j], z0)))
            tris.append(((xs[i], ys[j], z0), (xs[i], ys[j+1], z0), (xs[i+1], ys[j+1], z0)))
            tris.append(((xs[i], ys[j], z1), (xs[i+1], ys[j], z1), (xs[i+1], ys[j+1], z1)))
            tris.append(((xs[i], ys[j], z1), (xs[i+1], ys[j+1], z1), (xs[i], ys[j+1], z1)))
    # Front (y0) & Back (y1)
    for i in range(nx):
        for k in range(nz):
            tris.append(((xs[i], y0, zs[k]), (xs[i+1], y0, zs[k]), (xs[i+1], y0, zs[k+1])))
            tris.append(((xs[i], y0, zs[k]), (xs[i+1], y0, zs[k+1]), (xs[i], y0, zs[k+1])))
            tris.append(((xs[i], y1, zs[k]), (xs[i+1], y1, zs[k+1]), (xs[i+1], y1, zs[k])))
            tris.append(((xs[i], y1, zs[k]), (xs[i], y1, zs[k+1]), (xs[i+1], y1, zs[k+1])))
    # Left (x0) & Right (x1)
    for j in range(ny):
        for k in range(nz):
            tris.append(((x0, ys[j], zs[k]), (x0, ys[j+1], zs[k+1]), (x0, ys[j+1], zs[k])))
            tris.append(((x0, ys[j], zs[k]), (x0, ys[j], zs[k+1]), (x0, ys[j+1], zs[k+1])))
            tris.append(((x1, ys[j], zs[k]), (x1, ys[j+1], zs[k]), (x1, ys[j+1], zs[k+1])))
            tris.append(((x1, ys[j], zs[k]), (x1, ys[j+1], zs[k+1]), (x1, ys[j], zs[k+1])))
    return tris


def get_fonts():
    try:
        return (
            ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 34),
            ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 22),
            ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 19),
        )
    except Exception:
        f = ImageFont.load_default()
        return f, f, f


def render_assembly_and_exploded(tris_bot, tris_can, tris_bzl):
    f_lg, f_md, f_sm = get_fonts()

    # Build simplified internal PCB + key components + 80x80x7mm pin-fin heatsink + pad for visualization
    pcb_tris = box_tris(0, 0, -1.6, 100, 100, 0)
    pad_tris = box_tris(18.2, 10.0, Z_HS_TOP, 90.0, 90.0, Z_PCB_BOT, max_step=12.0)
    # 80x80x7mm Heatsink: 2.5mm baseplate (Z=-7.6..-5.1) + cross-cut pin fins (Z=-12.1..-7.6)
    hs_tris = box_tris(12.0, 10.0, Z_HS_TOP - 2.5, 92.0, 90.0, Z_HS_TOP, max_step=12.0)
    for px in range(13, 91, 6):
        for py in range(11, 89, 6):
            hs_tris.extend(box_tris(px, py, Z_HS_BOT, px + 2.4, py + 2.4, Z_HS_TOP - 2.5, max_step=6.0))

    cap_tris = []
    for cx, cy in [(11.2, 81.0), (11.2, 34.5)]:
        cap_tris.extend(box_tris(cx - 6.25, cy - 6.25, 0, cx + 6.25, cy + 6.25, 25.5))
    sc_tris = []
    for cx, cy in [(27.4, 87.2), (61.1, 87.2), (27.4, 74.1), (61.1, 74.1), (27.4, 61.0), (61.1, 61.0),
                   (27.4, 47.9), (61.1, 47.9), (28.5, 32.6), (67.6, 32.6), (28.5, 15.6), (67.6, 15.6)]:
        sc_h = 13.0 if cx < 40.0 else 12.5
        sc_tris.extend(box_tris(cx - 4.5, cy - 4.5, 0, cx + 4.5, cy + 4.5, sc_h))
    ind_tris = []
    for cx, cy in [(50.2, 87.2), (50.2, 74.1), (50.2, 61.0), (50.2, 47.9)]:
        ind_tris.extend(box_tris(cx - 5.8, cy - 5.2, 0, cx + 5.8, cy + 5.2, 10.0))
    for cx, cy in [(54.0, 32.6), (54.0, 15.6)]:
        ind_tris.extend(box_tris(cx - 6.7, cy - 6.2, 0, cx + 6.7, cy + 6.2, 6.5))
    usb_tris = []
    for _, ux, uy in USB_C_PORTS:
        usb_tris.extend(box_tris(ux - 4.47, uy - 1.58, 0, ux + 4.47, uy + 1.58, 7.46))
    for _, ux, uy in USB_A_PORTS:
        usb_tris.extend(box_tris(ux - 3.7, uy - 6.55, 0, ux + 3.7, uy + 6.55, 10.0))
    xt_tris = box_tris(0.0, 42.25, 0, 17.15, 57.75, 8.4)
    fan_tris = box_tris(22.0, 22.0, Z_CANOPY_CEIL - 10.0, 82.0, 82.0, Z_CANOPY_CEIL)

    # 1. Assembly 3D (Left: USB-Right Exterior, Middle: Bottom-Up Heatsink View, Right: Cutaway)
    img1 = Image.new("RGB", (2700, 1080), (14, 19, 25))
    d1 = ImageDraw.Draw(img1)
    d1.text((50, 34), "760W 6-Port Charger v2.0 - Embedded-Heatsink FDM Enclosure (105.6 x 105.6 x 44.0 mm)", fill=(240, 246, 250), font=f_lg)
    d1.text((50, 80), "Zero-Support Printable | 80x80x7mm Heatsink + XT60 Dielectric Shield + 4.0->3.5mm Pad | 12V 6010 Fan (Z=17.5..27.5mm)", fill=(140, 200, 225), font=f_md)

    draw_shaded_meshes(img1, [
        (hs_tris, (30, 34, 42), 255, 0, 0),
        (pcb_tris, (30, 110, 68), 255, 0, 0),
        (xt_tris, (235, 185, 30), 255, 0, 0),
        (usb_tris, (195, 205, 215), 255, 0, 0),
        (tris_bot, (52, 64, 78), 255, 0, 0),
        (tris_bzl, (68, 122, 168), 255, 0, 0),
        (tris_can, (84, 98, 114), 255, 0, 0),
    ], center_px=(460, 580), scale=5.2, yaw_deg=-40.0, pitch_deg=28.0)

    draw_shaded_meshes(img1, [
        (pcb_tris, (30, 110, 68), 255, 0, 0),
        (pad_tris, (24, 155, 145), 255, 0, 0),
        (hs_tris, (30, 34, 42), 255, 0, 0),
        (tris_bot, (60, 74, 90), 255, 0, 0),
        (tris_bzl, (68, 122, 168), 255, 0, 0),
        (tris_can, (84, 98, 114), 255, 0, 0),
    ], center_px=(1350, 560), scale=5.2, yaw_deg=140.0, pitch_deg=-26.0)

    draw_shaded_meshes(img1, [
        (hs_tris, (30, 34, 42), 255, 0, 0),
        (pad_tris, (24, 155, 145), 255, 0, 0),
        (pcb_tris, (30, 110, 68), 255, 0, 0),
        (cap_tris, (45, 70, 130), 255, 0, 0),
        (sc_tris, (165, 175, 185), 255, 0, 0),
        (ind_tris, (90, 95, 102), 255, 0, 0),
        (xt_tris, (235, 185, 30), 255, 0, 0),
        (usb_tris, (210, 220, 230), 255, 0, 0),
        (fan_tris, (70, 185, 205), 115, 0, 0),
        (tris_bot, (52, 64, 78), 255, 0, 0),
        (tris_bzl, (68, 122, 168), 255, 0, 0),
        (tris_can, (84, 98, 114), 195, 0, 0),
    ], center_px=(2240, 580), scale=5.2, yaw_deg=-40.0, pitch_deg=28.0, clip_box=(25.0, 60.0, 6.0))

    d1.text((190, 1005), "USB Terrace + 4-Way Heatsink Ducts", fill=(210, 225, 235), font=f_md)
    d1.text((1055, 1005), "Bottom View: 75x75mm Window + Pin-Fin Heatsink", fill=(210, 225, 235), font=f_md)
    d1.text((1965, 1005), "Cutaway: Pad + 7mm Heatsink + Internal Stack", fill=(210, 225, 235), font=f_md)
    img1.save(RENDER_DIR / "enclosure_assembly_3d.png")

    # 2. Exploded View (with Thermal Pad + 80x80x7mm Heatsink)
    img2 = Image.new("RGB", (2000, 1340), (14, 19, 25))
    d2 = ImageDraw.Draw(img2)
    d2.text((60, 40), "Exploded v2.0 FDM Assembly (105.6 x 105.6 x 44.0 mm, 0 Supports)", fill=(240, 246, 250), font=f_lg)
    d2.text((60, 88), "PETG/ABS Base Cradle (3.5mm Standoffs + 1.2mm XT60 Shield) + 80x80x7mm Heatsink + 4.0->3.5mm Pad + Canopy + Bezel", fill=(140, 200, 225), font=f_md)

    draw_shaded_meshes(img2, [
        (tris_bot, (52, 64, 78), 255, -38.0, 0.0),
        (hs_tris, (32, 38, 46), 255, -22.0, 0.0),
        (pad_tris, (24, 165, 155), 235, -10.0, 0.0),
        (pcb_tris, (30, 115, 72), 255, 2.0, 0.0),
        (cap_tris, (45, 70, 130), 255, 2.0, 0.0),
        (sc_tris, (170, 180, 190), 255, 2.0, 0.0),
        (ind_tris, (95, 100, 108), 255, 2.0, 0.0),
        (xt_tris, (235, 185, 30), 255, 2.0, 0.0),
        (usb_tris, (210, 220, 230), 255, 2.0, 0.0),
        (tris_bzl, (68, 122, 168), 255, 28.0, 16.0),
        (fan_tris, (70, 185, 205), 185, 26.0, 0.0),
        (tris_can, (88, 104, 120), 235, 46.0, -4.0),
    ], center_px=(1020, 740), scale=6.2, yaw_deg=-38.0, pitch_deg=25.0)

    leg = [((88, 104, 120), "1. Top Canopy (6010 Fan Z=17.5..27.5mm, Top Z=29.9mm)"),
           ((68, 122, 168), "2. Dual-Step USB Bezel (C=7.4mm / A=9.9mm)"),
           ((70, 185, 205), "3. 12V 6010 Fan (60x60x10mm, PH2.0 plug)"),
           ((30, 115, 72),  "4. 100x100mm 6-Layer PCB2 (L6_MAIN_IN_RAW <= X=11.0mm)"),
           ((24, 165, 155), "5. 70x80x4.0mm Fiberglass Pad (X=18.2..90mm, compressed to 3.5mm)"),
           ((32, 38, 46),   "6. 80x80x7mm Pin-Fin Aluminum Heatsink (Z=-5.1..-12.1mm)"),
           ((52, 64, 78),   "7. PETG/ABS Base Cradle (3.5mm Standoffs + 1.2mm XT60 Dielectric Shield)")]
    lx, ly = 70, 1040
    for col, txt in leg:
        d2.rectangle([lx, ly, lx + 26, ly + 22], fill=col)
        d2.text((lx + 36, ly - 2), txt, fill=(225, 235, 242), font=f_sm)
        ly += 36
    img2.save(RENDER_DIR / "enclosure_exploded_parts.png")

    # 3. Annotated Cross-Sections (exact parametric Z coordinates!)
    img3 = Image.new("RGB", (2200, 1480), (14, 19, 25))
    d3 = ImageDraw.Draw(img3)
    d3.text((60, 35), "v2.0 Cross-Sections & Height Clearance Verification (105.6 x 105.6 x 44.0 mm)", fill=(240, 246, 250), font=f_lg)
    d3.text((60, 82), "80x80x7mm Heatsink + 1.2mm XT60 Dielectric Shield + 4.0->3.5mm Pad + 3.5mm Standoffs + Z=27.5mm Canopy", fill=(140, 200, 225), font=f_md)

    def draw_xz_panel(ox, oy, sc_x, sc_z):
        def px(x, z):
            return (ox + x * sc_x, oy - z * sc_z)

        d3.text((ox - 30, oy - 36 * sc_z), "A. X-Z Cross-Section (XT60 + 1.2mm Dielectric Shield -> 3.5mm Pad & 80x80x7mm Heatsink -> USB Terrace)", fill=(245, 210, 110), font=f_md)
        d3.rectangle([*px(-2.8, 5.4), *px(-0.4, Z_BOT)], fill=(52, 64, 78), outline=(140, 165, 190))
        d3.rectangle([*px(100.4, 5.4), *px(102.8, Z_BOT)], fill=(52, 64, 78), outline=(140, 165, 190))
        d3.rectangle([*px(-2.8, Z_HS_BOT), *px(14.5, Z_BOT)], fill=(52, 64, 78), outline=(140, 165, 190))
        d3.rectangle([*px(89.5, Z_HS_BOT), *px(102.8, Z_BOT)], fill=(52, 64, 78), outline=(140, 165, 190))
        d3.rectangle([*px(-0.4, Z_HS_TOP), *px(11.7, Z_HS_BOT)], fill=(52, 64, 78), outline=(140, 165, 190))
        d3.rectangle([*px(92.3, Z_HS_TOP), *px(100.4, Z_HS_BOT)], fill=(52, 64, 78), outline=(140, 165, 190))
        d3.rectangle([*px(-2.8, Z_HS_BOT + 4.3), *px(11.7, Z_HS_BOT + 0.6)], fill=(20, 28, 36), outline=(95, 130, 160))
        d3.rectangle([*px(92.3, Z_HS_BOT + 4.3), *px(102.8, Z_HS_BOT + 0.6)], fill=(20, 28, 36), outline=(95, 130, 160))
        for fx in (17.0, 83.0):
            d3.rectangle([*px(fx - 5.0, Z_BOT + 0.6), *px(fx + 5.0, Z_BOT - 4.4)], fill=(38, 42, 48), outline=(120, 130, 140))

        # 3.5mm Standoffs + 1.2mm Integrated XT60 Dielectric Shield (X=-0.4..18.0, Z=-4.7..-3.5)
        for mx in (4.5, 95.5):
            d3.rectangle([*px(mx - 3.4, Z_PCB_BOT), *px(mx + 3.4, Z_HS_TOP)], fill=(70, 86, 104), outline=(180, 200, 220))
        d3.rectangle([*px(-0.4, -3.5), *px(18.0, -4.7)], fill=(215, 125, 45), outline=(255, 205, 130))
        # Thermal Pad (X=18.2..90, Z=-5.1..-1.6)
        d3.rectangle([*px(18.2, Z_PCB_BOT), *px(90.0, Z_HS_TOP)], fill=(24, 165, 155), outline=(120, 240, 225))
        # 80x80x7mm Pin-Fin Heatsink (X=12..92, base Z=-7.6..-5.1, pins Z=-12.1..-7.6)
        d3.rectangle([*px(12.0, Z_HS_TOP), *px(92.0, Z_HS_TOP - 2.5)], fill=(35, 42, 52), outline=(150, 170, 190))
        for pfx in range(13, 91, 4):
            d3.rectangle([*px(pfx, Z_HS_TOP - 2.5), *px(pfx + 1.8, Z_HS_BOT)], fill=(25, 30, 38), outline=(110, 125, 145))

        # PCB & XT60 bottom solder stubs (Z=-1.6..-3.2, isolated by 1.2mm shield above Z=-5.1 heatsink!)
        d3.rectangle([*px(0, 0), *px(100, Z_PCB_BOT)], fill=(34, 130, 82), outline=(90, 210, 140))
        d3.rectangle([*px(9.0, Z_PCB_BOT), *px(16.8, -3.2)], fill=(225, 185, 50))
        # Canopy X=-2.8..85.0 (Z=5.4..29.9, ceil=27.5)
        d3.rectangle([*px(-2.8, Z_TOP), *px(-0.4, 5.4)], fill=(88, 104, 120), outline=(180, 195, 210))
        d3.rectangle([*px(82.6, Z_TOP), *px(85.0, 5.4)], fill=(88, 104, 120), outline=(180, 195, 210))
        d3.rectangle([*px(-2.8, Z_TOP), *px(85.0, Z_CANOPY_CEIL)], fill=(88, 104, 120), outline=(180, 195, 210))
        # Real component heights (C1404/1405 = 25.0mm!)
        d3.rectangle([*px(0.0, 8.4), *px(17.15, 0.0)], fill=(235, 185, 30), outline=(255, 230, 140))
        d3.rectangle([*px(4.95, 25.0), *px(17.45, 0.0)], fill=(50, 85, 165), outline=(150, 190, 255))
        d3.rectangle([*px(24.05, 12.5), *px(34.05, 0.0)], fill=(175, 185, 198), outline=(230, 240, 250))
        d3.rectangle([*px(52.9, 10.0), *px(64.8, 0.0)], fill=(100, 108, 118), outline=(185, 195, 205))
        d3.rectangle([*px(64.55, 12.5), *px(74.55, 0.0)], fill=(175, 185, 198), outline=(230, 240, 250))
        # 6010 fan (Z=17.5..27.5)
        d3.rectangle([*px(22.0, Z_CANOPY_CEIL), *px(82.0, Z_CANOPY_CEIL - 10.0)], fill=(55, 165, 190), outline=(130, 235, 255))
        # USB Bezel & ports
        d3.rectangle([*px(85.0, 7.4), *px(102.8, 5.4)], fill=(68, 122, 168), outline=(150, 205, 250))
        d3.rectangle([*px(89.83, 7.46), *px(98.77, 0.0)], fill=(215, 225, 235), outline=(255, 255, 255))
        # Labels
        d3.text(px(-2.0, 32.8), "C1404/1405 Ø12.5x25mm (+2.5mm clr to Z=27.5mm)", fill=(170, 210, 255), font=f_sm)
        d3.text(px(25.0, 24.0), "12V 6010 Fan (Z=17.5..27.5mm, +5.0mm clr over 12.5mm Cap)", fill=(255, 255, 255), font=f_sm)
        d3.text(px(24.2, 11.5), "12.5mm Cap", fill=(230, 235, 245), font=f_sm)
        d3.text(px(53.2, 12.6), "L101 10mm", fill=(215, 225, 235), font=f_sm)
        d3.text(px(86.0, 12.2), "USB-C 7.46mm\nBezel 7.4mm", fill=(160, 220, 255), font=f_sm)
        d3.text(px(19.5, -2.1), "1.2mm XT60 Shield (X<=18mm) | 4.0->3.5mm Pad (X=18.2..90mm)", fill=(255, 235, 190), font=f_sm)
        d3.text(px(23.0, -16.2), "80x80x7mm Pin-Fin Heatsink (Z=-5.1..-12.1) | 75x75mm Window | >=5mm Feet", fill=(245, 215, 130), font=f_sm)

    def draw_yz_panel(ox, oy, sc_y, sc_z):
        def px(y, z):
            return (ox + y * sc_y, oy - z * sc_z)

        d3.text((ox - 30, oy - 34 * sc_z), "B. Y-Z Cross-Section at USB Axis (X = 94.3 mm) & Heatsink Window Check", fill=(245, 210, 110), font=f_md)
        d3.rectangle([*px(-2.8, 5.4), *px(-0.4, Z_BOT)], fill=(52, 64, 78), outline=(140, 165, 190))
        d3.rectangle([*px(100.4, 5.4), *px(102.8, Z_BOT)], fill=(52, 64, 78), outline=(140, 165, 190))
        d3.rectangle([*px(-2.8, Z_HS_BOT), *px(12.5, Z_BOT)], fill=(52, 64, 78), outline=(140, 165, 190))
        d3.rectangle([*px(87.5, Z_HS_BOT), *px(102.8, Z_BOT)], fill=(52, 64, 78), outline=(140, 165, 190))
        d3.rectangle([*px(-0.4, Z_HS_TOP), *px(9.7, Z_HS_BOT)], fill=(52, 64, 78), outline=(140, 165, 190))
        d3.rectangle([*px(90.3, Z_HS_TOP), *px(100.4, Z_HS_BOT)], fill=(52, 64, 78), outline=(140, 165, 190))
        d3.rectangle([*px(10.0, Z_PCB_BOT), *px(90.0, Z_HS_TOP)], fill=(24, 165, 155), outline=(120, 240, 225))
        d3.rectangle([*px(10.0, Z_HS_TOP), *px(90.0, Z_HS_TOP - 2.5)], fill=(35, 42, 52), outline=(150, 170, 190))
        for pfy in range(11, 89, 4):
            d3.rectangle([*px(pfy, Z_HS_TOP - 2.5), *px(pfy + 1.8, Z_HS_BOT)], fill=(25, 30, 38), outline=(110, 125, 145))
        d3.rectangle([*px(0, 0), *px(100, Z_PCB_BOT)], fill=(34, 130, 82), outline=(90, 210, 140))
        # Stepped Bezel profile
        d3.polygon([px(-2.8, 5.4), px(41.5, 5.4), px(41.5, 9.9), px(-2.8, 9.9)], fill=(68, 122, 168), outline=(150, 205, 250))
        d3.polygon([px(41.5, 5.4), px(102.8, 5.4), px(102.8, 7.4), px(41.5, 7.4)], fill=(68, 122, 168), outline=(150, 205, 250))
        # USB-A J601, J501
        for lbl, _, uy in USB_A_PORTS:
            d3.rectangle([*px(uy - 6.55, 10.0), *px(uy + 6.55, 0.0)], fill=(215, 225, 235), outline=(255, 255, 255))
            d3.text(px(uy - 2.0, 13.5), f"{lbl}\n10.0mm", fill=(255, 230, 150), font=f_sm)
        # USB-C J401..J101
        for lbl, _, uy in USB_C_PORTS:
            d3.rectangle([*px(uy - 1.58, 7.46), *px(uy + 1.58, 0.0)], fill=(140, 230, 255), outline=(255, 255, 255))
            d3.text(px(uy - 1.6, 11.5), f"{lbl}\n7.46", fill=(160, 240, 255), font=f_sm)
        d3.text(px(8.0, 17.5), "A1-A2 Step Terrace: Z = 9.9 mm (flush -0.10 mm)", fill=(160, 215, 255), font=f_sm)
        d3.text(px(47.0, 15.0), "C1-C4 Low Terrace: Z = 7.4 mm (flush -0.06 mm)", fill=(160, 240, 255), font=f_sm)

    draw_xz_panel(180, 580, sc_x=17.2, sc_z=11.0)
    draw_yz_panel(180, 1250, sc_y=17.2, sc_z=11.0)
    img3.save(RENDER_DIR / "enclosure_sections_clearance.png")


def write_scad_file():
    scad = f"""// Parametric OpenSCAD Twin of 765W 6-Port Charger Scheme 3B Enclosure (mm)
// Matches v2_enclosure_bottom.stl / v2_enclosure_top_canopy.stl / v2_enclosure_usb_bezel.stl
$fn = 48;
pcb_w = {PCB_W}; pcb_h = {PCB_H}; pcb_t = {PCB_T};
xy_clr = {XY_CLR}; wall = {WALL_T}; floor_t = {FLOOR_T}; roof_t = {ROOF_T}; r_out = {R_OUT};
x_split = {X_SPLIT}; standoff_h = {STANDOFF_H};
hs_w = {HS_W}; hs_d = {HS_D}; hs_h = {HS_H}; hs_cx = {HS_CX}; hs_cy = {HS_CY}; hs_lip = {HS_LIP};
z_bot = {Z_BOT}; z_hs_bot = {Z_HS_BOT}; z_hs_top = {Z_HS_TOP};
z_seam = {Z_SEAM}; z_ceil = {Z_CANOPY_CEIL}; z_top = {Z_TOP};
z_deck_c = {Z_DECK_C}; z_deck_a = {Z_DECK_A}; y_step = {Y_STEP_CA};
fan_cx = {FAN_CX}; fan_cy = {FAN_CY}; fan_pitch = {FAN_PITCH}; fan_r = {FAN_APERTURE_R};
m3_holes = [[4.5,4.5],[95.5,4.5],[4.5,95.5],[95.5,95.5]];
usb_c_y = [87.2, 74.1, 61.0, 47.9];
usb_a_y = [32.6, 15.6];

// NOTE: Ready-to-print watertight binary STLs are generated by gen_v2_enclosure.py directly.
module preview_all() {{
  color("#34404E") import("v2_enclosure_bottom.stl");
  color("#586878") import("v2_enclosure_top_canopy.stl");
  color("#447AA8") import("v2_enclosure_usb_bezel.stl");
}}
preview_all();
"""
    (OUT_DIR / "v2_enclosure.scad").write_text(scad, encoding="utf-8")


def main():
    tris_bot, slabs_bot = build_bottom_tray()
    tris_can, slabs_can = build_top_canopy()
    tris_bzl, slabs_bzl = build_usb_bezel()

    p_bot = OUT_DIR / "v2_enclosure_bottom.stl"
    p_can = OUT_DIR / "v2_enclosure_top_canopy.stl"
    p_bzl = OUT_DIR / "v2_enclosure_usb_bezel.stl"

    write_binary_stl(p_bot, tris_bot, "bottom_tray")
    write_binary_stl(p_can, tris_can, "top_canopy")
    write_binary_stl(p_bzl, tris_bzl, "usb_bezel")
    write_scad_file()

    topo = {
        "bottom_tray": verify_watertight_stl(p_bot),
        "top_canopy": verify_watertight_stl(p_can),
        "usb_bezel": verify_watertight_stl(p_bzl),
    }
    collisions = box_clearances([("bottom", slabs_bot), ("canopy", slabs_can), ("usb_bezel", slabs_bzl)])

    render_assembly_and_exploded(tris_bot, tris_can, tris_bzl)

    report = {
        "envelope_mm": {
            "x": [X_MIN, X_MAX],
            "y": [Y_MIN, Y_MAX],
            "z": [Z_BOT, Z_TOP],
            "total_LxWxH": [round(X_MAX - X_MIN, 2), round(Y_MAX - Y_MIN, 2), round(Z_TOP - Z_BOT, 2)],
        },
        "watertight_verification": topo,
        "component_clearance_checks": collisions,
        "all_watertight": all(v["watertight"] for v in topo.values()),
        "zero_collisions": all(c["pass"] for c in collisions),
    }
    (OUT_DIR / "v2_enclosure_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=== ENCLOSURE MESH & CLEARANCE VERIFICATION ===")
    print(f"Envelope: {report['envelope_mm']['total_LxWxH']} mm")
    for k, v in topo.items():
        print(f"  {k:12s}: tris={v['triangles']:5d}, vol={v['volume_cm3']:6.2f}cm3, open={v['open_edges']}, non_man={v['non_manifold_edges']}, watertight={v['watertight']}")
    print("Collisions:", [c for c in collisions if not c["pass"]])
    print("All watertight:", report["all_watertight"], "| Zero collisions:", report["zero_collisions"])
    assert report["all_watertight"], "Mesh watertightness failed!"
    assert report["zero_collisions"], "Component collision detected!"


if __name__ == "__main__":
    main()
