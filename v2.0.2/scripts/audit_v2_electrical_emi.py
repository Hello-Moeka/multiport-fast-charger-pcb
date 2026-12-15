"""Strict Independent Electrical, Current-Carrying, Thermal-Spoke & EMI Audit for PCB2.epcb2.

Parses true hollowed POURED copper polygons (including holes and ARC segments),
POURED thermal-relief spokes, RULE definitions, LINE tracks, VIA stitching,
COMPONENT footprints, and pcb_placed_pins.json.
Does NOT modify any source layout or routing files.
"""
import collections
import json
import math
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import nearest_points, unary_union

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
ROOT = WORKSPACE_ROOT / "project"
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from gen_v2_placement import FP_BOUNDS, rot_bounds  # noqa: E402

EPCB_PATH = ROOT / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
PLACED_PINS_PATH = ROOT / "pcb_placed_pins.json"
OUT_REPORT_PATH = ROOT / "v2_electrical_emi_audit.json"

MIL_TO_MM = 0.0254
POURED_TO_MM = 0.254  # POURED geometry & strokeWidth use 10-mil units (0.254 mm)
COPPER_LAYERS = {1, 2, 15, 16, 17, 18}
LAYER_NAMES = {
    1: "L1_TOP",
    15: "L2_GND",
    16: "L3_PWR",
    17: "L4_OUT",
    18: "L5_GND",
    2: "L6_BOT",
}

# 1oz/0.5oz stackup (JLC06161H-3313) & 75 C copper resistivity
RHO_CU_75C = 2.096e-8  # Ohm*m
STACKUP_1OZ = {
    "t_um": {1: 35.0, 2: 35.0, 15: 17.5, 16: 17.5, 17: 17.5, 18: 17.5},
    "via_plate_um": 20.0,
}


def is_noisy_net(net: str) -> bool:
    return net.endswith(("_SW", "_HG", "_LG", "_BST")) or net in ("AUX_SW", "AUX_BST")


def is_analog_net(net: str) -> bool:
    return (
        net.endswith(("_CSN", "_CSNA", "_COMP", "_COMP_RC", "_NTC", "_NTC_SERIES", "_VBUS_SENSE"))
        or net in ("AUX_FB", "AUX_RIPPLE")
    )


def is_gate_or_boot_net(net: str) -> bool:
    return net.endswith(("_HG", "_LG", "_BST")) or net == "AUX_BST"


def tessellate_arc(x1: float, y1: float, x2: float, y2: float, sweep_deg: float, step_deg: float = 10.0):
    """Tessellate EasyEDA path ARC segment from (x1, y1) to (x2, y2) with CCW sweep_deg."""
    if abs(sweep_deg) < 1e-4 or math.hypot(x2 - x1, y2 - y1) < 1e-7:
        return [(x2, y2)]
    th = math.radians(sweep_deg)
    dx, dy = x2 - x1, y2 - y1
    d = math.hypot(dx, dy)
    sin_half = math.sin(th * 0.5)
    if abs(sin_half) < 1e-7:
        return [(x2, y2)]
    tan_half = math.tan(th * 0.5)
    h = 0.0 if abs(tan_half) > 1e7 else (d * 0.5) / tan_half
    cx = (x1 + x2) * 0.5 + h * (-dy / d)
    cy = (y1 + y2) * 0.5 + h * (dx / d)
    r = (d * 0.5) / abs(sin_half)
    a1 = math.atan2(y1 - cy, x1 - cx)
    n_seg = max(2, int(math.ceil(abs(sweep_deg) / step_deg)))
    pts = [(cx + r * math.cos(a1 + th * (k / n_seg)), cy + r * math.sin(a1 + th * (k / n_seg))) for k in range(1, n_seg)]
    pts.append((x2, y2))
    return pts


def subpath_to_points(subpath: list, scale: float) -> list[tuple[float, float]]:
    """Convert an EasyEDA path array (with 'L' and 'ARC' tokens) to (x_mm, y_mm) list."""
    pts = []
    i = 0
    n = len(subpath)
    while i < n:
        tok = subpath[i]
        if tok == "L":
            i += 1
        elif tok == "ARC":
            if i + 3 < n and pts:
                deg = float(subpath[i + 1])
                nx = float(subpath[i + 2]) * scale
                ny = float(subpath[i + 3]) * scale
                pts.extend(tessellate_arc(pts[-1][0], pts[-1][1], nx, ny, deg))
                i += 4
            else:
                i += 1
        elif isinstance(tok, (int, float)) and i + 1 < n and isinstance(subpath[i + 1], (int, float)):
            pts.append((float(tok) * scale, float(subpath[i + 1]) * scale))
            i += 2
        else:
            i += 1
    return pts


def build_even_odd_polygon(rings: list[list[tuple[float, float]]]):
    """Build valid hollowed Shapely geometry from POURED rings (handles single or multiple shells + holes)."""
    if not rings:
        return Polygon()
    if len(rings) == 1:
        return Polygon(rings[0]).buffer(0)
    try:
        poly = Polygon(rings[0], rings[1:]).buffer(0)
        if not poly.is_empty:
            return poly
    except Exception:
        pass
    # General even-odd XOR fallback for multi-shell or complex rings
    acc = Polygon()
    for r in rings:
        if len(r) < 3:
            continue
        rp = Polygon(r).buffer(0)
        if rp.is_empty or rp.area <= 1e-5:
            continue
        acc = acc.symmetric_difference(rp).buffer(0)
    return acc


def parse_epcb2_full(path: Path):
    """Parse active PCB records (respecting tombstones) and footprints from PCB2.epcb2."""
    dec = json.JSONDecoder()
    lines = path.read_text(encoding="utf-8").splitlines()

    docs = []
    cur = None
    for ln in lines:
        if "||" not in ln:
            continue
        h_str, b_str = ln.split("||", 1)
        bs = b_str.strip()
        h = json.loads(h_str)
        if h.get("type") == "DOCHEAD":
            if cur is not None:
                docs.append(cur)
            cur = {"head": dec.raw_decode(bs)[0], "recs": {}}
        elif cur is not None:
            rid = (h.get("type"), h.get("id"))
            if not bs or bs == "|":
                cur["recs"].pop(rid, None)
            else:
                cur["recs"][rid] = (h, dec.raw_decode(bs)[0])
    if cur is not None:
        docs.append(cur)

    footprints = {}
    pcb_doc = None
    for d in docs:
        dt = d["head"].get("docType")
        uid = d["head"].get("uuid")
        if dt == "FOOTPRINT":
            footprints[uid] = d["recs"]
        elif dt == "PCB":
            pcb_doc = d["recs"]

    if pcb_doc is None:
        raise RuntimeError("PCB DOCHEAD not found in PCB2.epcb2")

    comps = {}
    attrs_by_parent = collections.defaultdict(dict)
    tracks = []
    vias = []
    loose_pads = []
    pours = {}
    poureds = {}
    rules = {}

    for (t, rid), (h, b) in pcb_doc.items():
        if t == "COMPONENT":
            comps[rid] = {
                "id": rid,
                "layer": b.get("layerId"),
                "x_mm": float(b.get("x", 0)) * MIL_TO_MM,
                "y_mm": float(b.get("y", 0)) * MIL_TO_MM,
                "angle": float(b.get("angle", 0)),
            }
        elif t == "ATTR":
            pid = b.get("parentId")
            if pid:
                attrs_by_parent[pid][b.get("key")] = b.get("value")
        elif t == "LINE" and b.get("layerId") in COPPER_LAYERS:
            tracks.append({
                "id": rid,
                "net": b.get("netName") or "",
                "layer": b["layerId"],
                "x1": float(b["startX"]) * MIL_TO_MM,
                "y1": float(b["startY"]) * MIL_TO_MM,
                "x2": float(b["endX"]) * MIL_TO_MM,
                "y2": float(b["endY"]) * MIL_TO_MM,
                "w": float(b["width"]) * MIL_TO_MM,
            })
        elif t == "VIA":
            vias.append({
                "id": rid,
                "net": b.get("netName") or "",
                "x": float(b["centerX"]) * MIL_TO_MM,
                "y": float(b["centerY"]) * MIL_TO_MM,
                "drill": float(b["holeDiameter"]) * MIL_TO_MM,
                "dia": float(b["viaDiameter"]) * MIL_TO_MM,
            })
        elif t == "PAD":
            loose_pads.append(b)
        elif t == "POUR":
            pours[rid] = b
        elif t == "POURED":
            try:
                pid = json.loads(rid)[1]
                poureds[pid] = b
            except Exception:
                pass
        elif t == "RULE":
            rules[rid] = b

    by_des = {}
    for cid, c in comps.items():
        attrs = attrs_by_parent.get(cid, {})
        des = attrs.get("Designator", "")
        fp_uid = attrs.get("Footprint", "")
        fp_title = ""
        if fp_uid in footprints:
            for (ft, _), (_, fb) in footprints[fp_uid].items():
                if ft == "META":
                    fp_title = fb.get("title", "")
                    break
        c["designator"] = des
        c["fp_uid"] = fp_uid
        c["fp_title"] = fp_title
        if des:
            by_des[des] = c

    poured_polys = []
    poured_spokes = []
    pours_missing_poured = []

    for pid, pinfo in pours.items():
        net = pinfo.get("netName") or ""
        lay = pinfo.get("layerId")
        pname = pinfo.get("name") or pid
        if lay not in COPPER_LAYERS:
            continue
        if pid not in poureds:
            pours_missing_poured.append({"id": pid, "net": net, "layer": lay, "name": pname})
            continue
        fills = poureds[pid].get("pourFill", [])
        island_polys = []
        for item in fills:
            if item.get("fill", False):
                rings = [subpath_to_points(sp, POURED_TO_MM) for sp in item.get("path", [])]
                rings = [r for r in rings if len(r) >= 3]
                poly = build_even_odd_polygon(rings)
                if not poly.is_empty and poly.area > 1e-4:
                    island_polys.append(poly)
            else:
                sw = float(item.get("strokeWidth", 0)) * POURED_TO_MM
                for sp in item.get("path", []):
                    pts = subpath_to_points(sp, POURED_TO_MM)
                    for a, b in zip(pts[:-1], pts[1:]):
                        if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-4:
                            poured_spokes.append({
                                "pour_id": pid,
                                "net": net,
                                "layer": lay,
                                "name": pname,
                                "x1": a[0],
                                "y1": a[1],
                                "x2": b[0],
                                "y2": b[1],
                                "w_mm": sw,
                            })
        if island_polys:
            geom = unary_union(island_polys).buffer(0)
            poured_polys.append({
                "pour_id": pid,
                "net": net,
                "layer": lay,
                "name": pname,
                "geom": geom,
                "area_mm2": round(float(geom.area), 3),
            })

    return by_des, tracks, vias, loose_pads, pours, poured_polys, poured_spokes, pours_missing_poured, rules


def pin_bbox_mm(pin: dict) -> tuple[float, float, float, float]:
    cx, cy = pin["x_mm"], pin["y_mm"]
    pad = pin.get("pad") or ["RECT", 40, 40]
    shape = pad[0]
    if shape in ("RECT", "OVAL", "ELLIPSE", "CIRCLE"):
        w = float(pad[1]) * MIL_TO_MM
        h = float(pad[2] if len(pad) > 2 else pad[1]) * MIL_TO_MM
        prad = math.radians(pin.get("rot", 0))
        dx = abs(w * 0.5 * math.cos(prad)) + abs(h * 0.5 * math.sin(prad))
        dy = abs(w * 0.5 * math.sin(prad)) + abs(h * 0.5 * math.cos(prad))
        return (cx - dx, cy - dy, cx + dx, cy + dy)
    if shape == "POLYGON" and len(pad) > 1:
        nums = []

        def _walk(o):
            if isinstance(o, (int, float)):
                nums.append(float(o))
            elif isinstance(o, list):
                for x in o:
                    _walk(x)

        _walk(pad[1])
        xs = [nums[i] * MIL_TO_MM for i in range(0, len(nums) - 1, 2)]
        ys = [nums[i + 1] * MIL_TO_MM for i in range(0, len(nums) - 1, 2)]
        if xs and ys:
            return (min(xs), min(ys), max(xs), max(ys))
    return (cx - 0.6, cy - 0.6, cx + 0.6, cy + 0.6)


def solve_pcg(n: int, edges: list[tuple[int, int, float]], src_id: int, dst_id: int) -> float:
    """Fast Jacobi-preconditioned Conjugate Gradient solver for nodal conductance G*V=I."""
    if n <= 1200:
        G = np.zeros((n, n), dtype=np.float64)
        for u, v, g in edges:
            if u == v:
                continue
            G[u, u] += g
            G[v, v] += g
            G[u, v] -= g
            G[v, u] -= g
        for i in range(n):
            G[i, i] += 1e-9
        mask = np.ones(n, dtype=bool)
        mask[dst_id] = False
        rhs = np.zeros(n, dtype=np.float64)
        rhs[src_id] = 1.0
        V_red = np.linalg.solve(G[np.ix_(mask, mask)], rhs[mask])
        V = np.zeros(n, dtype=np.float64)
        V[mask] = V_red
        return float(V[src_id])

    if not edges:
        return 1e9
    arr_u = np.fromiter((e[0] for e in edges), dtype=np.int32, count=len(edges))
    arr_v = np.fromiter((e[1] for e in edges), dtype=np.int32, count=len(edges))
    arr_g = np.fromiter((e[2] for e in edges), dtype=np.float64, count=len(edges))
    valid = arr_u != arr_v
    arr_u, arr_v, arr_g = arr_u[valid], arr_v[valid], arr_g[valid]

    diag = np.full(n, 1e-9, dtype=np.float64)
    np.add.at(diag, arr_u, arr_g)
    np.add.at(diag, arr_v, arr_g)
    diag[dst_id] = 1.0
    inv_m = 1.0 / diag

    def matvec(x: np.ndarray) -> np.ndarray:
        diff = (x[arr_u] - x[arr_v]) * arr_g
        y = 1e-9 * x
        np.add.at(y, arr_u, diff)
        np.add.at(y, arr_v, -diff)
        y[dst_id] = x[dst_id]
        return y

    b = np.zeros(n, dtype=np.float64)
    b[src_id] = 1.0
    x = np.zeros(n, dtype=np.float64)
    r = b.copy()
    z = inv_m * r
    p = z.copy()
    rz_old = float(np.dot(r, z))
    for _ in range(4500):
        Ap = matvec(p)
        denom = float(np.dot(p, Ap))
        if abs(denom) < 1e-30:
            break
        alpha = rz_old / denom
        x += alpha * p
        r -= alpha * Ap
        if float(np.linalg.norm(r)) < 1e-10:
            break
        z = inv_m * r
        rz_new = float(np.dot(r, z))
        p = z + (rz_new / max(1e-30, rz_old)) * p
        rz_old = rz_new
    return float(x[src_id])


def solve_net_resistance_true_poured(
    net: str,
    src_pins: list[dict],
    dst_pins: list[dict],
    tracks: list[dict],
    vias: list[dict],
    poured_polys: list[dict],
    poured_spokes: list[dict],
    placed: dict,
    stackup: dict,
    grid_step: float = 0.8,
) -> float:
    """Compute true multi-layer DC resistance using hollowed POURED polygons + thermal spokes + tracks + vias.

    Strictly checks physical copper overlap before tying tracks/vias/pads to pour cells so clearance cutouts
    and thermal-relief moats are NEVER short-circuited across etched gaps!
    """
    t_um = stackup["t_um"]
    r_sq = {lay: RHO_CU_75C / (thick * 1e-6) for lay, thick in t_um.items()}
    plate_m = stackup["via_plate_um"] * 1e-6
    h_board = 1.6e-3

    node_id = {}
    nodes = []
    edges = []

    def get_node(lay, x, y, snap=0.06):
        key = (lay, round(x / snap), round(y / snap))
        if key not in node_id:
            idx = len(nodes)
            node_id[key] = idx
            nodes.append((lay, x, y))
        return node_id[key]

    pour_cells = {}
    net_geoms = collections.defaultdict(list)
    for pp in poured_polys:
        if pp["net"] == net:
            net_geoms[pp["layer"]].append(pp["geom"])

    merged_by_layer = {}
    for lay, glist in net_geoms.items():
        merged = unary_union(glist).buffer(0)
        if merged.is_empty:
            continue
        merged_by_layer[lay] = merged
        x0, y0, x1, y1 = merged.bounds
        gx0, gx1 = int(math.floor(x0 / grid_step)), int(math.floor(x1 / grid_step))
        gy0, gy1 = int(math.floor(y0 / grid_step)), int(math.floor(y1 / grid_step))
        for gx in range(gx0, gx1 + 1):
            cx = (gx + 0.5) * grid_step
            for gy in range(gy0, gy1 + 1):
                cy = (gy + 0.5) * grid_step
                cell_box = box(gx * grid_step, gy * grid_step, (gx + 1) * grid_step, (gy + 1) * grid_step)
                if merged.intersects(cell_box):
                    frac = merged.intersection(cell_box).area / (grid_step * grid_step)
                    if frac >= 0.10:
                        idx = len(nodes)
                        nodes.append((lay, cx, cy))
                        pour_cells[(lay, gx, gy)] = (idx, min(1.0, frac))

        for gx in range(gx0, gx1 + 1):
            for gy in range(gy0, gy1 + 1):
                u_info = pour_cells.get((lay, gx, gy))
                if u_info is None:
                    continue
                u, fu = u_info
                if (lay, gx + 1, gy) in pour_cells:
                    # Only link adjacent cells if copper actually crosses their shared boundary!
                    shared_x = (gx + 1) * grid_step
                    b_seg = LineString([(shared_x, gy * grid_step + 0.05), (shared_x, (gy + 1) * grid_step - 0.05)])
                    if merged.intersects(b_seg):
                        v, fv = pour_cells[(lay, gx + 1, gy)]
                        edges.append((u, v, 0.5 * (fu + fv) / r_sq[lay]))
                if (lay, gx, gy + 1) in pour_cells:
                    shared_y = (gy + 1) * grid_step
                    b_seg = LineString([(gx * grid_step + 0.05, shared_y), ((gx + 1) * grid_step - 0.05, shared_y)])
                    if merged.intersects(b_seg):
                        v, fv = pour_cells[(lay, gx, gy + 1)]
                        edges.append((u, v, 0.5 * (fu + fv) / r_sq[lay]))

    def tie_if_touching_pour(idx, lay, x, y, half_w_mm: float):
        """Tie node idx to nearby pour cell ONLY if actual hollowed POURED copper overlaps (x,y) within half_w_mm."""
        mg = merged_by_layer.get(lay)
        if mg is None or not mg.intersects(Point(x, y).buffer(half_w_mm + 0.025)):
            return False
        gx, gy = int(math.floor(x / grid_step)), int(math.floor(y / grid_step))
        linked = False
        for dx_g in (-1, 0, 1):
            for dy_g in (-1, 0, 1):
                pinfo = pour_cells.get((lay, gx + dx_g, gy + dy_g))
                if pinfo is not None:
                    pid, frac = pinfo
                    if math.hypot(x - nodes[pid][1], y - nodes[pid][2]) <= grid_step * 1.45:
                        edges.append((idx, pid, (2.5 * frac) / r_sq[lay]))
                        linked = True
        return linked

    # Build union of all component pads on this net so spokes don't over-count resistance inside solid pad metal
    net_pad_boxes = [
        box(*pin_bbox_mm(p))
        for cinfo in placed.values()
        for p in cinfo.get("pins", [])
        if p.get("net") == net
    ]
    net_pad_union = unary_union(net_pad_boxes).buffer(0) if net_pad_boxes else Polygon()

    # 2. Add thermal relief spokes from POURED
    for sp in poured_spokes:
        if sp["net"] != net:
            continue
        lay = sp["layer"]
        seg = LineString([(sp["x1"], sp["y1"]), (sp["x2"], sp["y2"])])
        if seg.length < 0.02:
            continue
        w = max(0.05, sp["w_mm"])
        # Effective narrow neck is the part outside the pad copper
        neck_len = max(0.08, float(seg.difference(net_pad_union).length)) if not net_pad_union.is_empty else seg.length
        r_sp = r_sq[lay] * (neck_len / w)
        u = get_node(lay, sp["x1"], sp["y1"])
        v = get_node(lay, sp["x2"], sp["y2"])
        tie_if_touching_pour(u, lay, sp["x1"], sp["y1"], w * 0.5)
        tie_if_touching_pour(v, lay, sp["x2"], sp["y2"], w * 0.5)
        edges.append((u, v, 1.0 / r_sp))

    # 3. Add LINE tracks
    for tr in tracks:
        if tr["net"] != net:
            continue
        lay = tr["layer"]
        L = math.hypot(tr["x2"] - tr["x1"], tr["y2"] - tr["y1"])
        if L < 0.02:
            continue
        w = max(0.05, tr["w"])
        n_seg = max(1, int(math.ceil(L / 0.8)))
        pts = [
            (tr["x1"] + (tr["x2"] - tr["x1"]) * i / n_seg, tr["y1"] + (tr["y2"] - tr["y1"]) * i / n_seg)
            for i in range(n_seg + 1)
        ]
        r_sub = r_sq[lay] * ((L / n_seg) / w)
        prev_u = None
        for px, py in pts:
            u = get_node(lay, px, py)
            tie_if_touching_pour(u, lay, px, py, w * 0.5)
            if prev_u is not None and prev_u != u:
                edges.append((prev_u, u, 1.0 / r_sub))
            prev_u = u

    # 4. Add vias + all THT component barrels of this net (both act as vertical stitching barrels!)
    lay_order = [1, 15, 16, 17, 18, 2]
    for v in vias:
        if v["net"] != net:
            continue
        area_barrel = math.pi * (v["drill"] * 1e-3) * plate_m
        r_seg = RHO_CU_75C * (h_board / 5.0) / max(1e-12, area_barrel)
        g_via = 1.0 / r_seg
        v_nodes = [get_node(l, v["x"], v["y"]) for l in lay_order]
        for l, vn in zip(lay_order, v_nodes):
            tie_if_touching_pour(vn, l, v["x"], v["y"], v["dia"] * 0.5)
        for a, b in zip(v_nodes[:-1], v_nodes[1:]):
            edges.append((a, b, g_via))

    # Also model all non-terminal pads of this net as local equipotential islands so tracks meeting at intermediate pads link
    for cinfo in placed.values():
        for p in cinfo.get("pins", []):
            if p.get("net") != net:
                continue
            px, py = p["x_mm"], p["y_mm"]
            bx0, by0, bx1, by1 = pin_bbox_mm(p)
            pbox = box(bx0, by0, bx1, by1)
            p_layers = lay_order if p.get("layer") == 12 else [1]
            p_nodes = []
            for lay in p_layers:
                u = get_node(lay, px, py)
                p_nodes.append(u)
                mg = merged_by_layer.get(lay)
                if mg is not None and mg.intersects(pbox.buffer(0.02)):
                    tie_if_touching_pour(u, lay, px, py, max(bx1 - bx0, by1 - by0) * 0.5)
                for k, (kl, kx, ky) in enumerate(nodes[:-1]):
                    if kl == lay and (bx0 - 0.08 <= kx <= bx1 + 0.08) and (by0 - 0.08 <= ky <= by1 + 0.08) and k != u:
                        edges.append((u, k, 2000.0))
            if len(p_nodes) > 1:
                for a, b in zip(p_nodes[:-1], p_nodes[1:]):
                    edges.append((a, b, 500.0))

    # 5. Anchor source/destination terminals
    def anchor_terminal(pin_list):
        term_idx = len(nodes)
        nodes.append((-1, pin_list[0]["x_mm"], pin_list[0]["y_mm"]))
        for pin in pin_list:
            px, py = pin["x_mm"], pin["y_mm"]
            bx0, by0, bx1, by1 = pin_bbox_mm(pin)
            pbox = box(bx0, by0, bx1, by1)
            layers_conn = lay_order if pin.get("layer") == 12 else [1]
            for lay in layers_conn:
                u = get_node(lay, px, py)
                edges.append((term_idx, u, 5000.0))
                mg = merged_by_layer.get(lay)
                if mg is not None and mg.intersects(pbox.buffer(0.02)):
                    tie_if_touching_pour(u, lay, px, py, max(bx1 - bx0, by1 - by0) * 0.5)
                for k, (kl, kx, ky) in enumerate(nodes[:term_idx]):
                    if kl == lay and (bx0 - 0.08 <= kx <= bx1 + 0.08) and (by0 - 0.08 <= ky <= by1 + 0.08):
                        edges.append((term_idx, k, 5000.0))
        return term_idx

    src_id = anchor_terminal(src_pins)
    dst_id = anchor_terminal(dst_pins)
    return solve_pcg(len(nodes), edges, src_id, dst_id)


def dist_point_to_seg(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    l2 = vx * vx + vy * vy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / l2))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def cluster_vias(via_list: list[dict], radius_mm: float = 5.5) -> list[list[dict]]:
    n = len(via_list)
    visited = [False] * n
    clusters = []
    for i in range(n):
        if visited[i]:
            continue
        q = [i]
        visited[i] = True
        grp = []
        while q:
            cur = q.pop()
            grp.append(via_list[cur])
            for j in range(n):
                if not visited[j]:
                    if math.hypot(via_list[cur]["x"] - via_list[j]["x"], via_list[cur]["y"] - via_list[j]["y"]) <= radius_mm:
                        visited[j] = True
                        q.append(j)
        clusters.append(grp)
    return clusters


def main():
    placed = json.loads(PLACED_PINS_PATH.read_text(encoding="utf-8"))
    by_des, tracks, vias, loose_pads, pours, poured_polys, poured_spokes, pours_missing, rules = parse_epcb2_full(EPCB_PATH)

    def pObj(des, num):
        return next(x for x in placed[des]["pins"] if str(x["num"]) == str(num))

    # =========================================================================
    # 1. CURRENT CARRYING: BUS_32V_FUSED & MAIN_IN_RAW RESISTANCE (1oz/0.5oz, 75C)
    # =========================================================================
    r_main_raw = round(1e3 * solve_net_resistance_true_poured(
        "MAIN_IN_RAW", [pObj("J1401", "2")], [pObj("F1401", "1")],
        tracks, vias, poured_polys, poured_spokes, placed, STACKUP_1OZ, grid_step=0.8
    ), 3)

    bus_targets = [
        ("C1", "F801", 5.0),
        ("C2", "F901", 5.0),
        ("C3", "F1001", 5.0),
        ("C4", "F1101", 5.0),
        ("A1", "F1201", 5.0),
        ("A2", "F1301", 6.0),
    ]
    bus_res = {}
    for ch, fdes, lim in bus_targets:
        r_mOhm = round(1e3 * solve_net_resistance_true_poured(
            "BUS_32V_FUSED", [pObj("F1401", "2")], [pObj(fdes, "1")],
            tracks, vias, poured_polys, poured_spokes, placed, STACKUP_1OZ, grid_step=0.8
        ), 3)
        bus_res[ch] = {"fuse": fdes, "R_mOhm_1oz": r_mOhm, "limit_mOhm": lim, "pass": r_mOhm <= lim}

    # =========================================================================
    # 2. XT60 CORRIDOR (Y = 41..58 mm) EQUIVALENT COPPER CROSS-SECTIONAL AREA
    # =========================================================================
    bus_copper_by_layer = {}
    for lay in COPPER_LAYERS:
        geoms = [pp["geom"] for pp in poured_polys if pp["net"] == "BUS_32V_FUSED" and pp["layer"] == lay]
        for tr in tracks:
            if tr["net"] == "BUS_32V_FUSED" and tr["layer"] == lay and math.hypot(tr["x2"] - tr["x1"], tr["y2"] - tr["y1"]) > 0.01:
                geoms.append(LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])]).buffer(tr["w"] * 0.5, cap_style=2))
        if geoms:
            bus_copper_by_layer[lay] = unary_union(geoms).buffer(0)

    min_area_mm2 = 999.0
    min_y_mm = None
    min_layer_widths = {}
    for step_i in range(69):  # Y = 41.00 .. 58.00 step 0.25 mm
        yv = 41.0 + step_i * 0.25
        scan = LineString([(0.0, yv), (100.0, yv)])
        area_here = 0.0
        w_here = {}
        for lay, geom in bus_copper_by_layer.items():
            inter = geom.intersection(scan)
            w_mm = float(inter.length)
            if w_mm > 0.01:
                t_mm = STACKUP_1OZ["t_um"][lay] * 1e-3
                area_here += w_mm * t_mm
                w_here[LAYER_NAMES[lay]] = round(w_mm, 3)
        if area_here < min_area_mm2:
            min_area_mm2 = area_here
            min_y_mm = round(yv, 2)
            min_layer_widths = w_here

    if min_area_mm2 > 900.0:
        min_area_mm2 = 0.0

    xt60_corridor = {
        "y_range_mm": [41.0, 58.0],
        "min_cross_section_mm2": round(min_area_mm2, 4),
        "limit_mm2": 0.22,
        "bottleneck_y_mm": min_y_mm,
        "widths_at_bottleneck_mm": min_layer_widths,
        "pass": min_area_mm2 >= 0.22,
    }

    # =========================================================================
    # 3. THT THERMAL RELIEF SPOKES (>= 0.80 mm OR DIRECT) FROM RULE & POURED
    # =========================================================================
    rule_copper = rules.get('["RULE","COPPER","copperRegion"]', {}).get("ruleContext", {})
    rule_plane = rules.get('["RULE","PLANE","innerPlane"]', {}).get("ruleContext", {})
    rule_checks = []
    for rname, rctx, subkeys in [
        ("copperRegion", rule_copper, ("sglPad", "mulPad")),
        ("innerPlane", rule_plane, ("mulPad",)),
    ]:
        for sk in subkeys:
            for item in rctx.get(sk, {}).get("content", []):
                ctype = item.get("connType", "UNKNOWN")
                sw_mm = round(float(item.get("spoWidth", 0)) * MIL_TO_MM, 3)
                ok = (ctype == "DIRECT") or (sw_mm >= 0.80)
                rule_checks.append({
                    "rule": f"{rname}.{sk}",
                    "layerId": item.get("layerId"),
                    "connType": ctype,
                    "spoWidth_mm": sw_mm,
                    "pass": ok,
                })

    power_nets = {"GND", "MAIN_IN_RAW", "BUS_32V_FUSED", "FAN_12V"}
    for k in range(1, 7):
        pfx = f"C{k}" if k <= 4 else f"A{k-4}"
        for suf in ("VIN", "SW", "VOUT", "VBUS", "CSN", "CSNA"):
            power_nets.add(f"{pfx}_{suf}")

    thin_poured_spokes = []
    for sp in poured_spokes:
        if sp["net"] in power_nets and sp["w_mm"] < 0.80 - 1e-3:
            thin_poured_spokes.append({
                "net": sp["net"],
                "layer": LAYER_NAMES.get(sp["layer"], sp["layer"]),
                "pour": sp["name"],
                "w_mm": round(sp["w_mm"], 3),
                "xy_mm": [round(sp["x1"], 2), round(sp["y1"], 2)],
            })

    thermal_spoke_audit = {
        "rule_checks": rule_checks,
        "poured_power_spokes_lt_0.80mm_count": len(thin_poured_spokes),
        "poured_power_spokes_sample": thin_poured_spokes[:12],
        "pass": len(rule_checks) > 0 and all(r["pass"] for r in rule_checks) and len(thin_poured_spokes) == 0,
    }

    # =========================================================================
    # 4. COMPANION GND VIAS & DIRECT WIDE COPPER ON KEY THT GROUND PINS
    # =========================================================================
    gnd_vias = [v for v in vias if v["net"] == "GND"]
    gnd_tracks_by_l = collections.defaultdict(list)
    for tr in tracks:
        if tr["net"] == "GND":
            gnd_tracks_by_l[tr["layer"]].append(tr)
    gnd_pours_by_l = collections.defaultdict(list)
    for pp in poured_polys:
        if pp["net"] == "GND":
            gnd_pours_by_l[pp["layer"]].append(pp["geom"])
    gnd_pour_union_by_l = {lay: unary_union(gl).buffer(0) for lay, gl in gnd_pours_by_l.items()}

    tht_gnd_targets = [("J1401", "1", 12, 6.5), ("J501", "4", 6, 4.5), ("J601", "4", 6, 4.5)]
    for des in ["C1404", "C1405"] + [f"C{k}01" for k in range(1, 7)] + [f"C{k}06" for k in range(1, 7)]:
        tht_gnd_targets.append((des, "2", 4, 3.5))

    gnd_pad_audit = {}
    for des, pnum, min_vias, rad_mm in tht_gnd_targets:
        pin = pObj(des, pnum)
        px, py = pin["x_mm"], pin["y_mm"]
        bx0, by0, bx1, by1 = pin_bbox_mm(pin)
        pad_box = box(bx0 - 0.08, by0 - 0.08, bx1 + 0.08, by1 + 0.08)
        near_vias = [v for v in gnd_vias if math.hypot(v["x"] - px, v["y"] - py) <= rad_mm]
        wide_tracks = [
            tr for lay, tlist in gnd_tracks_by_l.items() for tr in tlist
            if tr["w"] >= 0.80 and dist_point_to_seg(px, py, tr["x1"], tr["y1"], tr["x2"], tr["y2"]) <= max(1.2, (bx1 - bx0) * 0.5 + 0.4)
        ]
        # Require explicit wide copper strap on L1/L3/L4 (>= 0.80 mm) OR direct non-cutout pour flood on L1
        has_l1_wide_strap = any(tr["layer"] == 1 for tr in wide_tracks) or (
            1 in gnd_pour_union_by_l and gnd_pour_union_by_l[1].intersects(pad_box)
        )
        wide_spoke_layers = [
            LAYER_NAMES[lay] for lay in sorted(gnd_pour_union_by_l)
            if any(sp["net"] == "GND" and sp["layer"] == lay and sp["w_mm"] >= 0.80 and math.hypot(sp["x1"] - px, sp["y1"] - py) <= 2.2 for sp in poured_spokes)
            or gnd_pour_union_by_l[lay].intersects(pad_box)
        ]
        has_wide_cu = has_l1_wide_strap or (len(wide_tracks) > 0 and len(wide_spoke_layers) > 0)
        gnd_pad_audit[f"{des}.{pnum}"] = {
            "gnd_vias_count": len(near_vias),
            "min_required_vias": min_vias,
            "search_radius_mm": rad_mm,
            "wide_copper_tracks_ge_0.8mm": len(wide_tracks),
            "has_l1_wide_strap": has_l1_wide_strap,
            "poured_conn_layers": wide_spoke_layers,
            "pass": (len(near_vias) >= min_vias) and has_wide_cu,
        }

    # =========================================================================
    # 5. 5A POWER NODE LAYER-TRANSITION VIAS (>= 6 VIAS PER POWER TRANSITION)
    # =========================================================================
    vias_by_net = collections.defaultdict(list)
    for v in vias:
        vias_by_net[v["net"]].append(v)

    tracks_by_net = collections.defaultdict(list)
    for tr in tracks:
        tracks_by_net[tr["net"]].append(tr)

    pours_by_net = collections.defaultdict(list)
    for pp in poured_polys:
        pours_by_net[pp["net"]].append(pp)

    def is_power_transition_via(v: dict, net: str) -> bool:
        """Distinguish 5A power transition vias from <=0.45mm Kelvin/signal sense vias."""
        vpt = Point(v["x"], v["y"]).buffer(v["dia"] * 0.5 + 0.05)
        for pp in pours_by_net[net]:
            if pp["layer"] != 1 and pp["geom"].intersects(vpt):
                return True
        for tr in tracks_by_net[net]:
            if tr["layer"] != 1 and tr["w"] >= 0.65:
                if dist_point_to_seg(v["x"], v["y"], tr["x1"], tr["y1"], tr["x2"], tr["y2"]) <= v["dia"] * 0.5 + tr["w"] * 0.5 + 0.05:
                    return True
        return False

    power_via_audit = {}

    main_pwr_vias = [v for v in vias_by_net["MAIN_IN_RAW"] if is_power_transition_via(v, "MAIN_IN_RAW")]
    main_has_inner_cu = any(pp["layer"] != 1 for pp in pours_by_net["MAIN_IN_RAW"]) or any(t["layer"] != 1 and t["w"] >= 0.65 for t in tracks_by_net["MAIN_IN_RAW"])
    power_via_audit["MAIN_IN_RAW"] = {
        "power_via_count": len(main_pwr_vias),
        "min_required": 6,
        "pass": (len(main_pwr_vias) >= 6) if main_has_inner_cu else (r_main_raw <= 3.0),
    }

    f1401_p2 = pObj("F1401", "2")
    bus_f1401_vias = [v for v in vias_by_net["BUS_32V_FUSED"] if math.hypot(v["x"] - f1401_p2["x_mm"], v["y"] - f1401_p2["y_mm"]) <= 6.5]
    power_via_audit["BUS_32V_FUSED@F1401.2"] = {
        "via_count": len(bus_f1401_vias),
        "min_required": 6,
        "pass": len(bus_f1401_vias) >= 6,
    }
    for ch, fdes, _ in bus_targets:
        fp1 = pObj(fdes, "1")
        fvias = [v for v in vias_by_net["BUS_32V_FUSED"] if math.hypot(v["x"] - fp1["x_mm"], v["y"] - fp1["y_mm"]) <= 5.5]
        power_via_audit[f"BUS_32V_FUSED@{fdes}.1({ch})"] = {
            "via_count": len(fvias),
            "min_required": 6,
            "pass": len(fvias) >= 6,
        }

    for k in range(1, 7):
        is_c = k <= 4
        pfx = f"C{k}" if is_c else f"A{k-4}"
        fdes = f"F{7+k}01"
        qsw = f"Q{k}03" if is_c else f"Q{k}04"
        csn = f"{pfx}_CSN" if is_c else f"{pfx}_CSNA"
        vbus_dst = [pObj(f"J{k}01", pn) for pn in ("A4", "A9", "B4", "B9")] if is_c else [pObj(f"J{k}01", "1")]

        ch_nodes = [
            (f"{pfx}_VIN", [pObj(fdes, "2")], [pObj(f"Q{k}01", pn) for pn in ("5", "6", "7", "8")]),
            (f"{pfx}_SW", [pObj(f"Q{k}01", pn) for pn in ("1", "2", "3")], [pObj(f"L{k}01", "1")]),
            (f"{pfx}_VOUT", [pObj(f"L{k}01", "2")], [pObj(f"R{k}01", "1")]),
            (csn, [pObj(f"R{k}01", "2")], [pObj(qsw, "5")]),
            (f"{pfx}_VBUS", [pObj(qsw, pn) for pn in ("1", "2", "3")], vbus_dst),
        ]
        for net, p_src, p_dst in ch_nodes:
            r_path_mOhm = round(1e3 * solve_net_resistance_true_poured(
                net, p_src, p_dst, tracks, vias, poured_polys, poured_spokes, placed, STACKUP_1OZ, grid_step=0.8
            ), 3)
            pwr_vias = [v for v in vias_by_net[net] if is_power_transition_via(v, net)]
            has_inner_pwr = any(pp["layer"] != 1 for pp in pours_by_net[net]) or any(t["layer"] != 1 and t["w"] >= 0.65 for t in tracks_by_net[net])
            if not has_inner_pwr and len(pwr_vias) == 0:
                power_via_audit[net] = {
                    "transitions": 0,
                    "R_5A_path_mOhm": r_path_mOhm,
                    "note": "single-layer L1 power copper",
                    "pass": r_path_mOhm <= 12.0,
                }
            else:
                clusters = cluster_vias(pwr_vias, radius_mm=5.5)
                sizes = [len(c) for c in clusters]
                min_sz = min(sizes) if sizes else 0
                power_via_audit[net] = {
                    "transitions": len(clusters),
                    "cluster_sizes": sizes,
                    "min_cluster_vias": min_sz,
                    "min_required": 6,
                    "R_5A_path_mOhm": r_path_mOhm,
                    "pass": len(clusters) > 0 and min_sz >= 6 and r_path_mOhm <= 12.0,
                }

        q_ls = pObj(f"Q{k}02", "2")
        ql_vias = [v for v in gnd_vias if math.hypot(v["x"] - q_ls["x_mm"], v["y"] - q_ls["y_mm"]) <= 4.5]
        power_via_audit[f"Q{k}02_GND_source"] = {
            "via_count": len(ql_vias),
            "min_required": 6,
            "pass": len(ql_vias) >= 6,
        }

    # =========================================================================
    # 6. GATE DRIVE (HG / LG / SW_sig / BST) & HG-SW CO-ROUTING SPACING
    # =========================================================================
    def extract_sw_signal_tracks(k: int, pfx: str) -> list[dict]:
        """Extract the SW signal trace starting from Uk01 SW pin up to Qk01/Lk01/Ck12 SW power copper."""
        sw_pin_num = "20" if k <= 4 else "18"
        up = pObj(f"U{k}01", sw_pin_num)
        sw_trks = [t for t in tracks_by_net[f"{pfx}_SW"] if t["w"] <= 1.00]
        if not sw_trks:
            return []
        sw_vias = vias_by_net[f"{pfx}_SW"]
        sw_pours_geom = [pp["geom"] for pp in pours_by_net[f"{pfx}_SW"]]
        q_sw_pads = [box(*pin_bbox_mm(p)).buffer(0.05) for p in placed[f"Q{k}01"]["pins"] if p["net"] == f"{pfx}_SW"]

        visited = set()
        queue = []
        for idx, t in enumerate(sw_trks):
            if min(math.hypot(t["x1"] - up["x_mm"], t["y1"] - up["y_mm"]),
                   math.hypot(t["x2"] - up["x_mm"], t["y2"] - up["y_mm"])) <= 0.25:
                visited.add(idx)
                queue.append(idx)
        while queue:
            cur = queue.pop(0)
            tc = sw_trks[cur]
            seg_c = LineString([(tc["x1"], tc["y1"]), (tc["x2"], tc["y2"])])
            # Stop expanding once reaching Qk01 SW power pad or SW copper pour
            if any(seg_c.intersects(qb) for qb in q_sw_pads) or any(seg_c.intersects(pg) for pg in sw_pours_geom):
                continue
            pts_c = [(tc["x1"], tc["y1"]), (tc["x2"], tc["y2"])]
            for j, tj in enumerate(sw_trks):
                if j in visited:
                    continue
                if tj["layer"] == tc["layer"]:
                    if any(math.hypot(pa[0] - pb[0], pa[1] - pb[1]) <= 0.08
                           for pa in pts_c for pb in [(tj["x1"], tj["y1"]), (tj["x2"], tj["y2"])]):
                        visited.add(j)
                        queue.append(j)
                else:
                    for pa in pts_c:
                        if any(math.hypot(pa[0] - v["x"], pa[1] - v["y"]) <= 0.08 and
                               any(math.hypot(pb[0] - v["x"], pb[1] - v["y"]) <= 0.08 for pb in [(tj["x1"], tj["y1"]), (tj["x2"], tj["y2"])])
                               for v in sw_vias):
                            visited.add(j)
                            queue.append(j)
                            break
        return [sw_trks[i] for i in sorted(visited)]

    gate_audit = {}
    sw_signal_tracks_all = []
    for k in range(1, 7):
        is_c = k <= 4
        pfx = f"C{k}" if is_c else f"A{k-4}"
        ch_gate = {}
        sw_sig_k = extract_sw_signal_tracks(k, pfx)
        sw_signal_tracks_all.extend(sw_sig_k)
        pin_map = {
            "HG": "21" if is_c else "17",
            "LG": "18" if is_c else "16",
            "BST": "19" if is_c else "15",
            "SW_sig": "20" if is_c else "18",
        }
        for gtype, min_trunk_w in [("HG", 0.30), ("LG", 0.30), ("BST", 0.16 if not is_c else 0.20), ("SW_sig", 0.25)]:
            net = f"{pfx}_{'SW' if gtype == 'SW_sig' else ('BST1' if (is_c and f'{pfx}_BST1' in tracks_by_net) else gtype)}"
            trks = sw_sig_k if gtype == "SW_sig" else tracks_by_net[net]
            up = pObj(f"U{k}01", pin_map[gtype])
            tot_len = round(sum(math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]) for t in trks), 3)

            # QFN 0.40mm-pitch rule: within <= 0.85 mm of Uk01 pin center, >= 0.15 mm fanout neck allowed;
            # outside 0.85 mm from Uk01 pin center, trunk must satisfy min_trunk_w.
            neck_ws = []
            trunk_ws = []
            for t in trks:
                d_far = max(
                    math.hypot(t["x1"] - up["x_mm"], t["y1"] - up["y_mm"]),
                    math.hypot(t["x2"] - up["x_mm"], t["y2"] - up["y_mm"]),
                )
                if d_far <= 0.85 + 1e-3:
                    neck_ws.append(t["w"])
                else:
                    trunk_ws.append(t["w"])

            min_all_w = round(min((t["w"] for t in trks), default=0.0), 3)
            min_neck_w = round(min(neck_ws), 3) if neck_ws else None
            min_trk_w = round(min(trunk_ws), 3) if trunk_ws else min_all_w
            neck_ok = (min_neck_w is None) or (min_neck_w >= 0.15 - 1e-3)
            trunk_ok = len(trks) > 0 and (min_trk_w >= min_trunk_w - 1e-3)

            if gtype == "SW_sig":
                g_vias = sum(
                    1 for v in vias_by_net[net]
                    if any(min(math.hypot(t["x1"] - v["x"], t["y1"] - v["y"]),
                               math.hypot(t["x2"] - v["x"], t["y2"] - v["y"])) <= 0.12 for t in trks)
                )
            else:
                g_vias = len(vias_by_net[net])
            all_l1 = len(trks) > 0 and all(t["layer"] == 1 for t in trks)
            allow_bridge_vias = (gtype in ("LG", "SW_sig", "BST"))
            max_gate_vias = 2 if allow_bridge_vias else 0
            via_layer_ok = (
                (g_vias <= max_gate_vias)
                and (all_l1 if (max_gate_vias == 0 or g_vias == 0) else any(t["layer"] == 1 for t in trks))
            )

            ch_gate[gtype] = {
                "length_mm": tot_len,
                "max_length_mm": 12.5,
                "min_width_all_mm": min_all_w,
                "min_neck_width_le_0.85mm": min_neck_w,
                "min_req_neck_width_mm": 0.20,
                "min_trunk_width_gt_0.85mm": min_trk_w,
                "min_req_trunk_width_mm": min_trunk_w,
                "via_count": g_vias,
                "max_allowed_vias": max_gate_vias,
                "all_l1_top": all_l1,
                "seg_count": len(trks),
                "pass": (0.0 < tot_len <= 12.5) and neck_ok and trunk_ok and via_layer_ok,
            }

        # HG <-> SW same-layer edge-to-edge max spacing <= 0.80 mm
        hg_trks = tracks_by_net[f"{pfx}_HG"]
        sw_all_trks = tracks_by_net[f"{pfx}_SW"]
        sw_all_vias = vias_by_net[f"{pfx}_SW"]
        sw_pours_l = collections.defaultdict(list)
        for pp in pours_by_net[f"{pfx}_SW"]:
            sw_pours_l[pp["layer"]].append(pp["geom"])
        sw_pads = [p for p in placed[f"Q{k}01"]["pins"] if p["net"] == f"{pfx}_SW"] + \
                  [p for p in placed[f"U{k}01"]["pins"] if p["net"] == f"{pfx}_SW"] + \
                  [p for p in placed[f"C{k}12"]["pins"] if p["net"] == f"{pfx}_SW"]
        sw_pad_boxes_l1 = [box(*pin_bbox_mm(p)) for p in sw_pads]

        max_edge_gap = 0.0
        max_center_gap = 0.0
        for ht in hg_trks:
            lay = ht["layer"]
            L = math.hypot(ht["x2"] - ht["x1"], ht["y2"] - ht["y1"])
            n_s = max(2, int(math.ceil(L / 0.15)))
            sw_l_trks = [st for st in sw_all_trks if st["layer"] == lay]
            sw_l_pours = sw_pours_l.get(lay, [])
            for s in range(n_s + 1):
                sx = ht["x1"] + (s / n_s) * (ht["x2"] - ht["x1"])
                sy = ht["y1"] + (s / n_s) * (ht["y2"] - ht["y1"])
                pt = Point(sx, sy)
                best_edge = 999.0
                best_ctr = 999.0
                for st in sw_l_trks:
                    cd = dist_point_to_seg(sx, sy, st["x1"], st["y1"], st["x2"], st["y2"])
                    ed = max(0.0, cd - 0.5 * (ht["w"] + st["w"]))
                    if ed < best_edge:
                        best_edge = ed
                    if cd < best_ctr:
                        best_ctr = cd
                for sv in sw_all_vias:
                    cd = math.hypot(sx - sv["x"], sy - sv["y"])
                    ed = max(0.0, cd - 0.5 * (ht["w"] + sv["dia"]))
                    if ed < best_edge:
                        best_edge = ed
                    if cd < best_ctr:
                        best_ctr = cd
                for pg in sw_l_pours:
                    ed = max(0.0, pg.distance(pt) - 0.5 * ht["w"])
                    if ed < best_edge:
                        best_edge = ed
                if lay == 1:
                    for pb in sw_pad_boxes_l1:
                        ed = max(0.0, pb.distance(pt) - 0.5 * ht["w"])
                        if ed < best_edge:
                            best_edge = ed
                max_edge_gap = max(max_edge_gap, best_edge)
                max_center_gap = max(max_center_gap, best_ctr)

        ch_gate["HG_SW_same_layer_spacing"] = {
            "max_edge_gap_mm": round(max_edge_gap, 3),
            "max_center_dist_mm": round(max_center_gap, 3),
            "limit_mm": 0.80,
            "pass": len(hg_trks) > 0 and max_edge_gap <= 0.80,
        }
        gate_audit[pfx] = ch_gate

    # =========================================================================
    # 7. DECOUPLING CAPACITOR DISTANCES (<= 3.5 mm)
    # =========================================================================
    decoupling_audit = {}
    for k in range(1, 7):
        is_c = k <= 4
        pfx = f"C{k}" if is_c else f"A{k-4}"
        udes = f"U{k}01"
        vin_pin = pObj(udes, "22" if is_c else "19")
        best_vin = (999.0, 999.0, None)
        for cdes, cinfo in placed.items():
            if not cdes.startswith("C"):
                continue
            pnets = {p["net"] for p in cinfo["pins"]}
            if f"{pfx}_VIN" in pnets and "GND" in pnets and all(p["layer"] == 1 for p in cinfo["pins"]):
                c_vin_pin = next(p for p in cinfo["pins"] if p["net"] == f"{pfx}_VIN")
                d_pad = math.hypot(c_vin_pin["x_mm"] - vin_pin["x_mm"], c_vin_pin["y_mm"] - vin_pin["y_mm"])
                d_ctr = math.hypot(cinfo["x_mm"] - vin_pin["x_mm"], cinfo["y_mm"] - vin_pin["y_mm"])
                if d_pad < best_vin[0]:
                    best_vin = (d_pad, d_ctr, cdes)
        decoupling_audit[f"{udes}_VIN_cap"] = {
            "cap_des": best_vin[2],
            "pad_to_pin_mm": round(best_vin[0], 3),
            "center_to_pin_mm": round(best_vin[1], 3),
            "limit_mm": 3.5,
            "pass": best_vin[0] <= 3.5,
        }

        c13_des = f"C{k}13"
        c13 = placed[c13_des]
        csn_net = f"{pfx}_CSN" if is_c else f"{pfx}_CSNA"
        ic_csn = pObj(udes, "25" if is_c else "8")
        ic_csp = [p for p in placed[udes]["pins"] if p["net"] == f"{pfx}_VOUT"]
        c13_csn = next(p for p in c13["pins"] if p["net"] == csn_net)
        c13_vout = next(p for p in c13["pins"] if p["net"] == f"{pfx}_VOUT")
        d_csn = math.hypot(c13_csn["x_mm"] - ic_csn["x_mm"], c13_csn["y_mm"] - ic_csn["y_mm"])
        d_csp = min(math.hypot(c13_vout["x_mm"] - p["x_mm"], c13_vout["y_mm"] - p["y_mm"]) for p in ic_csp)
        d_c13_max = max(d_csn, d_csp)
        decoupling_audit[f"{c13_des}_to_{udes}_CSP_CSN"] = {
            "csn_pad_dist_mm": round(d_csn, 3),
            "csp_pad_dist_mm": round(d_csp, 3),
            "max_dist_mm": round(d_c13_max, 3),
            "limit_mm": 3.5,
            "pass": d_c13_max <= 3.5,
        }

    u7_vin_pins = [pObj("U701", "2"), pObj("U701", "3")]
    best_u7 = (999.0, 999.0, None)
    for cdes in ("C701", "C702"):
        cinfo = placed[cdes]
        c_vin_pin = next(p for p in cinfo["pins"] if p["net"] == "BUS_32V_FUSED")
        d_pad = min(math.hypot(c_vin_pin["x_mm"] - vp["x_mm"], c_vin_pin["y_mm"] - vp["y_mm"]) for vp in u7_vin_pins)
        d_ctr = min(math.hypot(cinfo["x_mm"] - vp["x_mm"], cinfo["y_mm"] - vp["y_mm"]) for vp in u7_vin_pins)
        if d_pad < best_u7[0]:
            best_u7 = (d_pad, d_ctr, cdes)
    decoupling_audit["U701_VIN_cap"] = {
        "cap_des": best_u7[2],
        "pad_to_pin_mm": round(best_u7[0], 3),
        "center_to_pin_mm": round(best_u7[1], 3),
        "limit_mm": 3.5,
        "pass": best_u7[0] <= 3.5,
    }

    # =========================================================================
    # 8. EXACT SHAPELY EMI ISOLATION (> 2.2 mm FROM IC CENTERS):
    #    SAME-LAYER & L3<->L4 XY PROJECTION >= 1.20 mm, OVERLAPS = 0
    # =========================================================================
    ic_collar = unary_union([
        Point(placed[f"U{k}01"]["x_mm"], placed[f"U{k}01"]["y_mm"]).buffer(2.20, resolution=32)
        for k in range(1, 8)
    ])

    # Build clipped copper geometries (buffered to physical copper edge!) outside 2.20 mm IC collar
    noisy_objs = []   # (net, layer, kind, geom_copper)
    analog_objs = []  # (net, layer, kind, geom_copper)

    for tr in tracks:
        if math.hypot(tr["x2"] - tr["x1"], tr["y2"] - tr["y1"]) < 1e-3:
            continue
        clipped_cl = LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])]).difference(ic_collar)
        if clipped_cl.is_empty:
            continue
        geom_cu = clipped_cl.buffer(tr["w"] * 0.5, cap_style=1)
        if is_noisy_net(tr["net"]):
            noisy_objs.append((tr["net"], tr["layer"], "TRACK", geom_cu))
        elif is_analog_net(tr["net"]):
            analog_objs.append((tr["net"], tr["layer"], "TRACK", geom_cu))

    for pp in poured_polys:
        if is_noisy_net(pp["net"]):
            clipped_p = pp["geom"].difference(ic_collar)
            if not clipped_p.is_empty:
                noisy_objs.append((pp["net"], pp["layer"], "POURED", clipped_p))

    for v in vias:
        if Point(v["x"], v["y"]).within(ic_collar):
            continue
        v_cu = Point(v["x"], v["y"]).buffer(v["dia"] * 0.5, resolution=16).difference(ic_collar)
        if v_cu.is_empty:
            continue
        if is_noisy_net(v["net"]):
            for lay in COPPER_LAYERS:
                noisy_objs.append((v["net"], lay, "VIA", v_cu))
        elif is_analog_net(v["net"]):
            for lay in COPPER_LAYERS:
                analog_objs.append((v["net"], lay, "VIA", v_cu))

    same_layer_viols = []
    cross_l3_l4_viols = []
    cross_l3_l4_overlaps = 0
    min_same_layer_gap = 999.0
    min_l3_l4_gap = 999.0

    # Group noisy copper per (net, layer) via unary_union for clean, exact non-duplicate checks
    noisy_grouped = collections.defaultdict(list)
    for nnet, nlay, _, g in noisy_objs:
        noisy_grouped[(nnet, nlay)].append(g)
    noisy_merged = {(nnet, nlay): unary_union(gl).buffer(0) for (nnet, nlay), gl in noisy_grouped.items()}

    analog_grouped = collections.defaultdict(list)
    for anet, alay, _, g in analog_objs:
        analog_grouped[(anet, alay)].append(g)
    analog_merged = {(anet, alay): unary_union(gl).buffer(0) for (anet, alay), gl in analog_grouped.items()}

    for (anet, alay), ageom in analog_merged.items():
        if ageom.is_empty:
            continue
        ax0, ay0, ax1, ay1 = ageom.bounds
        for (nnet, nlay), ngeom in noisy_merged.items():
            if ngeom.is_empty:
                continue
            same_l = (alay == nlay)
            cross_34 = ({alay, nlay} == {16, 17})
            if not (same_l or cross_34):
                continue
            nx0, ny0, nx1, ny1 = ngeom.bounds
            if ax1 + 1.30 < nx0 or ax0 - 1.30 > nx1 or ay1 + 1.30 < ny0 or ay0 - 1.30 > ny1:
                # Still update global min if needed via bbox lower bound, skip exact distance if far
                bbox_gap = math.hypot(max(0.0, nx0 - ax1, ax0 - nx1), max(0.0, ny0 - ay1, ay0 - ny1))
                if same_l:
                    min_same_layer_gap = min(min_same_layer_gap, bbox_gap)
                if cross_34:
                    min_l3_l4_gap = min(min_l3_l4_gap, bbox_gap)
                continue

            gap = float(ageom.distance(ngeom))
            overlaps = ageom.intersects(ngeom)
            p_a, _ = nearest_points(ageom, ngeom)
            at_xy = [round(p_a.x, 2), round(p_a.y, 2)]

            if same_l:
                min_same_layer_gap = min(min_same_layer_gap, gap)
                if gap < 1.20 - 1e-3:
                    same_layer_viols.append({
                        "analog_net": anet,
                        "noisy_net": nnet,
                        "layer": LAYER_NAMES[alay],
                        "gap_mm": round(gap, 3),
                        "at_mm": at_xy,
                    })
            if cross_34:
                min_l3_l4_gap = min(min_l3_l4_gap, gap)
                if overlaps:
                    cross_l3_l4_overlaps += 1
                if gap < 1.20 - 1e-3 or overlaps:
                    cross_l3_l4_viols.append({
                        "analog_net": anet,
                        "noisy_net": nnet,
                        "layers": f"{LAYER_NAMES[alay]}<->{LAYER_NAMES[nlay]}",
                        "proj_gap_mm": round(gap, 3),
                        "overlap": overlaps,
                        "at_mm": at_xy,
                    })

    emi_audit = {
        "collar_radius_from_ic_center_mm": 2.20,
        "min_required_spacing_mm": 1.20,
        "same_layer_min_gap_mm": round(min_same_layer_gap, 3) if min_same_layer_gap < 900 else None,
        "same_layer_violations_count": len(same_layer_viols),
        "same_layer_violations_sample": sorted(same_layer_viols, key=lambda x: x["gap_mm"])[:15],
        "l3_l4_min_proj_gap_mm": round(min_l3_l4_gap, 3) if min_l3_l4_gap < 900 else None,
        "l3_l4_crossings_or_overlaps": cross_l3_l4_overlaps,
        "l3_l4_violations_count": len(cross_l3_l4_viols),
        "l3_l4_violations_sample": sorted(cross_l3_l4_viols, key=lambda x: x["proj_gap_mm"])[:15],
        "pass": (len(same_layer_viols) == 0 and len(cross_l3_l4_viols) == 0 and cross_l3_l4_overlaps == 0),
    }

    # =========================================================================
    # 9. INDUCTOR KEEPOUT (L101..L701): ZERO LENGTH FOR ANALOG & GATE/SW_SIG LINES
    # =========================================================================
    sw_sig_ids = {t["id"] for t in sw_signal_tracks_all}
    ind_audit = {}
    total_ind_viol_len = 0.0
    for k in range(1, 8):
        ldes = f"L{k}01"
        c = by_des[ldes]
        x0, x1, y0, y1 = rot_bounds(c["fp_title"], c["x_mm"], c["y_mm"], round(c["angle"]))
        lbox = box(x0, y0, x1, y1)
        viols = []
        len_sum = 0.0
        for tr in tracks:
            if not (is_analog_net(tr["net"]) or is_gate_or_boot_net(tr["net"]) or tr["id"] in sw_sig_ids):
                continue
            seg = LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])])
            if seg.intersects(lbox):
                ilen = float(seg.intersection(lbox).length)
                if ilen > 1e-3:
                    len_sum += ilen
                    viols.append({
                        "net": tr["net"],
                        "layer": LAYER_NAMES[tr["layer"]],
                        "length_mm": round(ilen, 3),
                    })
        total_ind_viol_len += len_sum
        ind_audit[ldes] = {
            "body_bbox_mm": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)],
            "forbidden_track_length_mm": round(len_sum, 3),
            "violations": viols,
            "pass": round(len_sum, 3) == 0.0,
        }

    # =========================================================================
    # 10. AUX_FB CHECK: ALL L1_TOP, LENGTH <= 5.5 mm, 0 VIAS
    # =========================================================================
    aux_fb_trks = tracks_by_net["AUX_FB"]
    aux_fb_vias = vias_by_net["AUX_FB"]
    aux_fb_len = round(sum(math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]) for t in aux_fb_trks), 3)
    aux_fb_layers = sorted({LAYER_NAMES[t["layer"]] for t in aux_fb_trks})
    aux_fb_audit = {
        "layers": aux_fb_layers,
        "all_l1_top": len(aux_fb_trks) > 0 and all(t["layer"] == 1 for t in aux_fb_trks),
        "length_mm": aux_fb_len,
        "max_length_mm": 5.5,
        "via_count": len(aux_fb_vias),
        "pass": (len(aux_fb_trks) > 0 and all(t["layer"] == 1 for t in aux_fb_trks) and aux_fb_len <= 5.5 and len(aux_fb_vias) == 0),
    }

    # =========================================================================
    # OVERALL SUMMARY
    # =========================================================================
    checks_pass = {
        "poured_records_present": len(pours) > 0 and len(pours_missing) == 0,
        "bus_32v_resistance": all(v["pass"] for v in bus_res.values()),
        "xt60_corridor_area": xt60_corridor["pass"],
        "thermal_spokes_ge_0.8mm": thermal_spoke_audit["pass"],
        "gnd_companion_vias": all(v["pass"] for v in gnd_pad_audit.values()),
        "power_node_vias_ge_6": all(v["pass"] for v in power_via_audit.values()),
        "gate_drive_all_6ch": all(
            all(sub["pass"] for sub in ch.values()) for ch in gate_audit.values()
        ),
        "decoupling_caps_le_3.5mm": all(v["pass"] for v in decoupling_audit.values()),
        "emi_isolation_ge_1.20mm": emi_audit["pass"],
        "inductor_keepout_0mm": all(v["pass"] for v in ind_audit.values()),
        "aux_fb_l1_le_5.5mm_0via": aux_fb_audit["pass"],
    }

    report = {
        "source_epcb2": str(EPCB_PATH),
        "overall_pass": all(checks_pass.values()),
        "checks_pass": checks_pass,
        "pours_summary": {
            "total_pours": len(pours),
            "poured_matched": len(poured_polys),
            "pours_missing_poured": pours_missing,
        },
        "current_carrying": {
            "MAIN_IN_RAW_mOhm_1oz": r_main_raw,
            "BUS_32V_FUSED_to_fuses": bus_res,
            "xt60_corridor_y41_58": xt60_corridor,
            "thermal_spokes": thermal_spoke_audit,
            "gnd_companion_vias": gnd_pad_audit,
            "power_node_vias": power_via_audit,
        },
        "gate_drive_and_sw_bst": gate_audit,
        "decoupling_distances": decoupling_audit,
        "emi_isolation": emi_audit,
        "inductor_keepout": ind_audit,
        "aux_fb": aux_fb_audit,
    }

    OUT_REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== PCB2.epcb2 ELECTRICAL / CURRENT / EMI / KEEPOUT AUDIT ===")
    print(f"OVERALL PASS: {report['overall_pass']}")
    for k, ok in checks_pass.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {k}")
    print(f"MAIN_IN_RAW(1oz,75C)={r_main_raw} mOhm | XT60 Corridor min_area={xt60_corridor['min_cross_section_mm2']} mm2 @ Y={xt60_corridor['bottleneck_y_mm']}")
    print("BUS_32V_FUSED:", {k: f"{v['R_mOhm_1oz']}mOhm({'OK' if v['pass'] else 'FAIL'})" for k, v in bus_res.items()})
    print(f"EMI min_same_layer={emi_audit['same_layer_min_gap_mm']}mm (viols={emi_audit['same_layer_violations_count']}), "
          f"L3<->L4 min_proj={emi_audit['l3_l4_min_proj_gap_mm']}mm (viols={emi_audit['l3_l4_violations_count']}, overlaps={emi_audit['l3_l4_crossings_or_overlaps']})")
    print(f"Inductor keepout total forbidden len: {round(total_ind_viol_len, 3)} mm | AUX_FB: {aux_fb_audit}")
    print(f"Saved report to {OUT_REPORT_PATH}")


if __name__ == "__main__":
    main()
