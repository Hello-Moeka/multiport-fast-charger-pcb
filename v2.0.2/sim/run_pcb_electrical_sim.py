"""PCB-Coupled Parasitic Extraction, Efficiency Breakdown, Gate Miller-Ringing & ngspice Ripple Simulator.

Parses actual hollowed POURED copper polygons (with holes and ARC segments),
POURED thermal-relief spokes, LINE tracks, and VIA arrays from saved PCB2.epcb2,
computes multi-layer DC resistance & Joule heat distributions for:
  - Standard JLC06161H-3313: 1 oz outer (35um) / 0.5 oz inner (17.5um)
  - Heavy Copper Upgrade:    2 oz outer (70um) / 1.0 oz inner (35um)
Extracts real per-channel gate-drive loop parasitics (HG/SW with image-theory mutual coupling,
LG/GND) and runs ngspice.dll transient MOSFET Cgd Miller-coupling ringing + VBUS ripple sims.
"""
import collections
import ctypes
import json
import math
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = WORKSPACE_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from audit_v2_electrical_emi import (  # noqa: E402
    COPPER_LAYERS,
    LAYER_NAMES,
    MIL_TO_MM,
    POURED_TO_MM,
    RHO_CU_75C,
    build_even_odd_polygon,
    dist_point_to_seg,
    pin_bbox_mm,
    subpath_to_points,
)

PCB_PATH = WORKSPACE_ROOT / "project" / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
PINS_PATH = WORKSPACE_ROOT / "project" / "pcb_placed_pins.json"
SIM_DIR = Path(__file__).resolve().parent
DLL_DIR = r"C:\Program Files\lceda-pro-sim"

STACKUPS = {
    "1oz_0p5oz": {
        "label": "Std 1oz/0.5oz (JLC06161H-3313)",
        "t_um": {1: 35.0, 2: 35.0, 15: 17.5, 16: 17.5, 17: 17.5, 18: 17.5},
        "via_plate_um": 20.0,
    },
    "2oz_1oz": {
        "label": "Upgrade 2oz/1oz Heavy Cu",
        "t_um": {1: 70.0, 2: 70.0, 15: 35.0, 16: 35.0, 17: 35.0, 18: 35.0},
        "via_plate_um": 25.0,
    },
}


# =============================================================================
# 1. PARSE PCB2.epcb2 (STRICT TRUE HOLLOWED POURED + SPOKES) & NODAL SOLVER
# =============================================================================
def parse_pcb_geometry():
    """Parse active LINE, VIA, and true hollowed POURED polygons & spokes from PCB2.epcb2.

    Raises RuntimeError if any active copper POUR lacks a repoured POURED record.
    """
    dec = json.JSONDecoder()
    lines = PCB_PATH.read_text(encoding="utf-8").splitlines()
    pcb_start = max(i for i, l in enumerate(lines) if "DOCHEAD" in l and '"docType":"PCB"' in l)
    recs = {}
    for ln in lines[pcb_start:]:
        if "||" not in ln:
            continue
        h_str, b_str = ln.split("||", 1)
        bs = b_str.strip()
        h = json.loads(h_str)
        rid = (h.get("type"), h.get("id"))
        if not bs or bs == "|":
            recs.pop(rid, None)
        else:
            recs[rid] = (h, dec.raw_decode(bs)[0])

    tracks = []
    vias = []
    pours_raw = {}
    poured_raw = {}
    for (t, rid), (h, b) in recs.items():
        if t == "LINE" and b.get("layerId") in COPPER_LAYERS:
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
        elif t == "POUR":
            pours_raw[rid] = b
        elif t == "POURED":
            try:
                poured_raw[json.loads(rid)[1]] = b
            except Exception:
                pass

    pours = []
    spokes = []
    missing_poured = []
    for pid, b in pours_raw.items():
        lay = b.get("layerId")
        net = b.get("netName") or ""
        if lay not in COPPER_LAYERS:
            continue
        if pid not in poured_raw:
            missing_poured.append(f"{b.get('name', pid)}({net})")
            continue
        islands = []
        for item in poured_raw[pid].get("pourFill", []):
            if item.get("fill", False):
                rings = [subpath_to_points(sp, POURED_TO_MM) for sp in item.get("path", [])]
                rings = [r for r in rings if len(r) >= 3]
                poly = build_even_odd_polygon(rings)
                if not poly.is_empty and poly.area > 1e-4:
                    islands.append(poly)
            else:
                sw = float(item.get("strokeWidth", 0)) * POURED_TO_MM
                for sp in item.get("path", []):
                    pts = subpath_to_points(sp, POURED_TO_MM)
                    for a, pt_b in zip(pts[:-1], pts[1:]):
                        if math.hypot(pt_b[0] - a[0], pt_b[1] - a[1]) > 1e-4:
                            spokes.append({
                                "net": net,
                                "layer": lay,
                                "x1": a[0],
                                "y1": a[1],
                                "x2": pt_b[0],
                                "y2": pt_b[1],
                                "w": sw,
                            })
        if islands:
            pours.append({"net": net, "layer": lay, "poly": unary_union(islands).buffer(0)})

    if missing_poured:
        raise RuntimeError(f"Un-poured POUR records missing POURED fill in PCB2.epcb2: {missing_poured}")

    placed = json.loads(PINS_PATH.read_text(encoding="utf-8"))
    return tracks, vias, pours, spokes, placed


def _solve_nodal_voltages(n: int, edges: list[tuple[int, int, float]], rhs: np.ndarray, ref_nodes: list[int]) -> np.ndarray:
    """Solve G*V = rhs with Dirichlet V=0 at ref_nodes using direct solve or Jacobi-PCG."""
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
        for rn in ref_nodes:
            mask[rn] = False
        V = np.zeros(n, dtype=np.float64)
        if np.any(mask):
            V[mask] = np.linalg.solve(G[np.ix_(mask, mask)], rhs[mask])
        return V

    if not edges:
        return np.full(n, 1e6, dtype=np.float64)
    arr_u = np.fromiter((e[0] for e in edges), dtype=np.int32, count=len(edges))
    arr_v = np.fromiter((e[1] for e in edges), dtype=np.int32, count=len(edges))
    arr_g = np.fromiter((e[2] for e in edges), dtype=np.float64, count=len(edges))
    valid = arr_u != arr_v
    arr_u, arr_v, arr_g = arr_u[valid], arr_v[valid], arr_g[valid]

    ref_mask = np.zeros(n, dtype=bool)
    for rn in ref_nodes:
        ref_mask[rn] = True

    diag = np.full(n, 1e-9, dtype=np.float64)
    np.add.at(diag, arr_u, arr_g)
    np.add.at(diag, arr_v, arr_g)
    diag[ref_mask] = 1.0
    inv_m = 1.0 / diag

    def matvec(x: np.ndarray) -> np.ndarray:
        diff = (x[arr_u] - x[arr_v]) * arr_g
        y = 1e-9 * x
        np.add.at(y, arr_u, diff)
        np.add.at(y, arr_v, -diff)
        y[ref_mask] = x[ref_mask]
        return y

    b = rhs.copy()
    b[ref_mask] = 0.0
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
    return x


def _build_net_mesh(net, tracks, vias, pours, spokes, placed, stackup, grid_step=0.8):
    """Build Gerber-faithful multi-layer conductive mesh (never shorting across POURED clearance cutouts)."""
    t_um = stackup["t_um"]
    r_sq = {lay: RHO_CU_75C / (thick * 1e-6) for lay, thick in t_um.items()}
    plate_m = stackup["via_plate_um"] * 1e-6
    h_board = 1.6e-3

    node_id = {}
    nodes = []  # (layer, x, y)
    edges = []  # (u, v, g_siemens)

    def get_node(lay, x, y, snap=0.06):
        key = (lay, round(x / snap), round(y / snap))
        if key not in node_id:
            idx = len(nodes)
            node_id[key] = idx
            nodes.append((lay, x, y))
        return node_id[key]

    pour_cells = {}
    net_pours_by_l = collections.defaultdict(list)
    for p in pours:
        if p["net"] == net:
            net_pours_by_l[p["layer"]].append(p["poly"])

    merged_by_layer = {}
    for lay, plist in net_pours_by_l.items():
        merged = unary_union(plist).buffer(0)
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

    net_pad_boxes = [
        box(*pin_bbox_mm(p))
        for cinfo in placed.values()
        for p in cinfo.get("pins", [])
        if p.get("net") == net
    ]
    net_pad_union = unary_union(net_pad_boxes).buffer(0) if net_pad_boxes else Polygon()

    for sp in spokes:
        if sp["net"] != net:
            continue
        lay = sp["layer"]
        seg = LineString([(sp["x1"], sp["y1"]), (sp["x2"], sp["y2"])])
        if seg.length < 0.02:
            continue
        w = max(0.05, sp["w"])
        neck_len = max(0.08, float(seg.difference(net_pad_union).length)) if not net_pad_union.is_empty else seg.length
        u = get_node(lay, sp["x1"], sp["y1"])
        v = get_node(lay, sp["x2"], sp["y2"])
        tie_if_touching_pour(u, lay, sp["x1"], sp["y1"], w * 0.5)
        tie_if_touching_pour(v, lay, sp["x2"], sp["y2"], w * 0.5)
        edges.append((u, v, 1.0 / (r_sq[lay] * (neck_len / w))))

    for tr in tracks:
        if tr["net"] != net:
            continue
        lay = tr["layer"]
        L = math.hypot(tr["x2"] - tr["x1"], tr["y2"] - tr["y1"])
        if L < 0.02:
            continue
        w = max(0.05, tr["w"])
        n_seg = max(1, int(math.ceil(L / 0.8)))
        pts = [(tr["x1"] + (tr["x2"] - tr["x1"]) * i / n_seg, tr["y1"] + (tr["y2"] - tr["y1"]) * i / n_seg) for i in range(n_seg + 1)]
        r_sub = r_sq[lay] * ((L / n_seg) / w)
        prev_u = None
        for px, py in pts:
            u = get_node(lay, px, py)
            tie_if_touching_pour(u, lay, px, py, w * 0.5)
            if prev_u is not None and prev_u != u:
                edges.append((prev_u, u, 1.0 / r_sub))
            prev_u = u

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

    # Intermediate component pads of this net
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

    return nodes, edges, anchor_terminal


def solve_net_resistance(net, src_pins, dst_pins, tracks, vias, pours, spokes, placed, stackup, grid_step=0.8):
    nodes, edges, anchor_terminal = _build_net_mesh(net, tracks, vias, pours, spokes, placed, stackup, grid_step=grid_step)
    src_id = anchor_terminal(src_pins)
    dst_id = anchor_terminal(dst_pins)
    rhs = np.zeros(len(nodes), dtype=np.float64)
    rhs[src_id] = 1.0
    V = _solve_nodal_voltages(len(nodes), edges, rhs, [dst_id])
    return float(V[src_id])


def solve_net_joule_heatmap(net, terminals_with_currents, ref_pins, tracks, vias, pours, spokes, placed, stackup, grid_step=0.8):
    """Solve multi-terminal current injection & return 100x100 (1mm) local copper Joule loss grids (Q_top, Q_bot, total_W)."""
    nodes, edges, anchor_terminal = _build_net_mesh(net, tracks, vias, pours, spokes, placed, stackup, grid_step=grid_step)
    term_ids = [(anchor_terminal(pins), cur) for pins, cur in terminals_with_currents if abs(cur) > 1e-6]
    ref_id = anchor_terminal(ref_pins)
    rhs = np.zeros(len(nodes), dtype=np.float64)
    for tid, cur in term_ids:
        rhs[tid] += cur
    V = _solve_nodal_voltages(len(nodes), edges, rhs, [ref_id])

    Q_top = np.zeros((100, 100), dtype=np.float64)
    Q_bot = np.zeros((100, 100), dtype=np.float64)
    total_w = 0.0
    top_layers = {1, 15, 16}
    bot_layers = {17, 18, 2}

    for u, v, g in edges:
        lu, xu, yu = nodes[u]
        lv, xv, yv = nodes[v]
        if lu < 0 or lv < 0 or g >= 1900.0:
            # Exclude ideal internal pad-equipotential tie conductances (g >= 2000 S) from copper I^2R
            continue
        p_edge = g * ((V[u] - V[v]) ** 2)
        if p_edge <= 1e-12:
            continue
        total_w += p_edge
        for lay, px, py in ((lu, xu, yu), (lv, xv, yv)):
            ix = min(99, max(0, int(px)))
            iy = min(99, max(0, int(py)))
            if lay in top_layers:
                Q_top[iy, ix] += 0.5 * p_edge
            elif lay in bot_layers:
                Q_bot[iy, ix] += 0.5 * p_edge
    return Q_top, Q_bot, total_w


def extract_all_parasitics(tracks, vias, pours, spokes, placed):
    def pObj(des, num):
        return next(x for x in placed[des]["pins"] if str(x["num"]) == str(num))

    out = {}
    for skey, stackup in STACKUPS.items():
        res = {}
        res["MAIN_IN_RAW_mOhm"] = round(1e3 * solve_net_resistance(
            "MAIN_IN_RAW", [pObj("J1401", "2")], [pObj("F1401", "1")], tracks, vias, pours, spokes, placed, stackup, grid_step=0.8
        ), 3)
        bus_branches = {}
        for fdes, cname in [("F801", "C1"), ("F901", "C2"), ("F1001", "C3"), ("F1101", "C4"), ("F1201", "A1"), ("F1301", "A2")]:
            r_b = solve_net_resistance("BUS_32V_FUSED", [pObj("F1401", "2")], [pObj(fdes, "1")], tracks, vias, pours, spokes, placed, stackup, grid_step=0.8)
            bus_branches[cname] = round(1e3 * r_b, 3)
        res["BUS_32V_to_branch_mOhm"] = bus_branches

        ch_res = {}
        for k in range(1, 7):
            is_c = k <= 4
            pfx = f"C{k}" if is_c else f"A{k-4}"
            fdes = f"F{7+k}01"
            qsw = f"Q{k}03" if is_c else f"Q{k}04"
            csn = f"{pfx}_CSN" if is_c else f"{pfx}_CSNA"

            r_vin = solve_net_resistance(f"{pfx}_VIN", [pObj(fdes, "2")], [pObj(f"Q{k}01", "5"), pObj(f"Q{k}01", "6"), pObj(f"Q{k}01", "7"), pObj(f"Q{k}01", "8")], tracks, vias, pours, spokes, placed, stackup, grid_step=0.8)
            r_sw = solve_net_resistance(f"{pfx}_SW", [pObj(f"Q{k}01", "1"), pObj(f"Q{k}01", "2"), pObj(f"Q{k}01", "3")], [pObj(f"L{k}01", "1")], tracks, vias, pours, spokes, placed, stackup, grid_step=0.8)
            r_vo = solve_net_resistance(f"{pfx}_VOUT", [pObj(f"L{k}01", "2")], [pObj(f"R{k}01", "1")], tracks, vias, pours, spokes, placed, stackup, grid_step=0.8)
            r_csn = solve_net_resistance(csn, [pObj(f"R{k}01", "2")], [pObj(qsw, "5")], tracks, vias, pours, spokes, placed, stackup, grid_step=0.8)
            if is_c:
                vbus_dst = [pObj(f"J{k}01", pn) for pn in ("A4", "A9", "B4", "B9")]
            else:
                vbus_dst = [pObj(f"J{k}01", "1")]
            r_vbus = solve_net_resistance(f"{pfx}_VBUS", [pObj(qsw, "1"), pObj(qsw, "2"), pObj(qsw, "3")], vbus_dst, tracks, vias, pours, spokes, placed, stackup, grid_step=0.8)
            r_gnd = solve_net_resistance("GND", [pObj(f"Q{k}02", "1"), pObj(f"Q{k}02", "2"), pObj(f"Q{k}02", "3")], [pObj("J1401", "1")], tracks, vias, pours, spokes, placed, stackup, grid_step=1.8)

            ch_res[pfx] = {
                "VIN_mOhm": round(1e3 * r_vin, 3),
                "SW_mOhm": round(1e3 * r_sw, 3),
                "VOUT_mOhm": round(1e3 * r_vo, 3),
                "CSN_mOhm": round(1e3 * r_csn, 3),
                "VBUS_mOhm": round(1e3 * r_vbus, 3),
                "GND_return_mOhm": round(1e3 * r_gnd, 3),
                "channel_pcb_sum_mOhm": round(1e3 * (r_vin + r_sw + r_vo + r_csn + r_vbus), 3),
            }
        res["channels"] = ch_res
        out[skey] = res
    return out


# =============================================================================
# 1B. GATE DRIVE & POWER LOOP PARASITICS EXTRACTION (JLC06161H-3313 STACKUP)
# =============================================================================
def _diel_height_mm(layer_id: int) -> float:
    """Effective dielectric distance to nearest GND plane in JLC06161H-3313 (L1-L2=0.10mm PP-3313, L3/L4-L2/L5=0.30mm eq)."""
    return 0.10 if layer_id in (1, 2) else 0.30


def _microstrip_l_nh(length_mm: float, width_mm: float, layer_id: int, t_um: float) -> float:
    h_mm = _diel_height_mm(layer_id)
    t_mm = t_um * 1e-3
    denom = max(0.05, 0.8 * width_mm + t_mm)
    l_per_mm = 0.2 * math.log(max(1.25, 5.98 * h_mm / denom))
    return max(0.18, min(0.85, l_per_mm)) * length_mm


def extract_gate_loop_parasitics(tracks, vias, pours, placed, stackup):
    """Extract real gate-drive (HG, SW_ret, LG, BST) R & L with image-theory mutual coupling."""
    t_um = stackup["t_um"]
    vias_by_net = collections.defaultdict(list)
    for v in vias:
        vias_by_net[v["net"]].append(v)

    pours_by_net = collections.defaultdict(list)
    for p in pours:
        pours_by_net[p["net"]].append(p["poly"])

    def pObj(des, num):
        return next(x for x in placed[des]["pins"] if str(x["num"]) == str(num))

    def bfs_sw_signal(k: int, pfx: str) -> list[dict]:
        up = pObj(f"U{k}01", "20" if k <= 4 else "18")
        sw_trks = [t for t in tracks if t["net"] == f"{pfx}_SW" and t["w"] <= 1.00]
        if not sw_trks:
            return []
        sw_vias = vias_by_net[f"{pfx}_SW"]
        sw_pours_geom = pours_by_net[f"{pfx}_SW"]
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

    def net_rl(tr_list, net_name, count_vias=True):
        tot_len = 0.0
        tot_r = 0.0
        tot_l = 0.0
        for t in tr_list:
            L = math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"])
            if L < 1e-4:
                continue
            w = max(0.08, t["w"])
            lay = t["layer"]
            r_sq = RHO_CU_75C / (t_um[lay] * 1e-6)
            tot_len += L
            tot_r += r_sq * (L / w)
            tot_l += _microstrip_l_nh(L, w, lay, t_um[lay])
        if count_vias:
            nv = len(vias_by_net[net_name])
            tot_l += nv * 0.55
            tot_r += nv * 0.0025
        return round(tot_len, 3), round(tot_r, 4), round(tot_l, 3)

    gnd_vias = [v for v in vias if v["net"] == "GND"]
    gate_par = {}
    for k in range(1, 7):
        is_c = k <= 4
        pfx = f"C{k}" if is_c else f"A{k-4}"
        hg_tr = [t for t in tracks if t["net"] == f"{pfx}_HG"]
        lg_tr = [t for t in tracks if t["net"] == f"{pfx}_LG"]
        bst_tr = [t for t in tracks if t["net"] == f"{pfx}_BST"]
        sw_sig_tr = bfs_sw_signal(k, pfx)

        l_hg, r_hg, ind_hg = net_rl(hg_tr, f"{pfx}_HG")
        l_lg, r_lg, ind_lg = net_rl(lg_tr, f"{pfx}_LG")
        l_bst, r_bst, ind_bst = net_rl(bst_tr, f"{pfx}_BST")
        # Only count vias touched by sw_sig_tr
        sw_sig_vias = sum(
            1 for v in vias_by_net[f"{pfx}_SW"]
            if any(min(math.hypot(t["x1"] - v["x"], t["y1"] - v["y"]), math.hypot(t["x2"] - v["x"], t["y2"] - v["y"])) <= 0.12 for t in sw_sig_tr)
        )
        l_sws, r_sws, ind_sws_base = net_rl(sw_sig_tr, f"{pfx}_SW", count_vias=False)
        ind_sws = round(ind_sws_base + sw_sig_vias * 0.55, 3)

        # Measure real average same-layer spacing between HG and SW for image-theory mutual inductance Lm
        mut_nh = 0.0
        for ht in hg_tr:
            lay = ht["layer"]
            h_diel = _diel_height_mm(lay)
            seg_len = math.hypot(ht["x2"] - ht["x1"], ht["y2"] - ht["y1"])
            mx, my = 0.5 * (ht["x1"] + ht["x2"]), 0.5 * (ht["y1"] + ht["y2"])
            sw_same = [st for st in tracks if st["net"] == f"{pfx}_SW" and st["layer"] == lay]
            if sw_same:
                s_min = min(dist_point_to_seg(mx, my, st["x1"], st["y1"], st["x2"], st["y2"]) for st in sw_same)
                s_eff = max(0.25, s_min)
                mut_nh += 0.1 * math.log(1.0 + (2.0 * h_diel / s_eff) ** 2) * seg_len

        l_hs_loop = round(max(0.50, ind_hg + ind_sws - 2.0 * mut_nh), 3)

        # GND return loop inductance for Qk02 low-side source (via bank to L2_GND)
        ql_pins = [p for p in placed[f"Q{k}02"]["pins"] if p["net"] == "GND"]
        ql_x = sum(p["x_mm"] for p in ql_pins) / max(1, len(ql_pins))
        ql_y = sum(p["y_mm"] for p in ql_pins) / max(1, len(ql_pins))
        n_gnd_vias = sum(1 for v in gnd_vias if math.hypot(v["x"] - ql_x, v["y"] - ql_y) <= 4.5)
        l_gnd_ret = round(0.90 / max(1, n_gnd_vias) + 0.25, 3)

        # Power commutation loop inductance: nearest HF decoupling (Ck05 100nF + Ck03/4 2x10uF 1210) -> Qk01/Qk02 -> L2_GND
        qh = placed[f"Q{k}01"]
        ql = placed[f"Q{k}02"]
        hb_cx = 0.5 * (qh["x_mm"] + ql["x_mm"])
        hb_cy = 0.5 * (qh["y_mm"] + ql["y_mm"])
        c_hf = placed[f"C{k}05"]
        d_cap_hf = math.hypot(c_hf["x_mm"] - hb_cx, c_hf["y_mm"] - hb_cy)
        # Over 0.0994mm L1-L2 PP-3313 plane pair (W_cu ~ 3.5mm), parallel-plate L' = mu0*h/(W+2h) ~= 0.034 nH/mm
        # + 2x CSD18540Q5B QFN-clip pkg (1.10 nH) + parallel cap ESL (0.38 nH) + GND via array return
        l_pwr_loop = round(max(1.20, 1.48 + 0.045 * d_cap_hf + 0.60 * l_gnd_ret), 3)

        gate_par[pfx] = {
            "HG_len_mm": l_hg, "HG_R_Ohm": r_hg, "HG_L_nH": ind_hg,
            "LG_len_mm": l_lg, "LG_R_Ohm": r_lg, "LG_L_nH": ind_lg,
            "SW_sig_len_mm": l_sws, "SW_sig_R_Ohm": r_sws, "SW_sig_L_nH": ind_sws,
            "BST_len_mm": l_bst, "BST_R_Ohm": r_bst, "BST_L_nH": ind_bst,
            "HS_mutual_L_nH": round(mut_nh, 3),
            "HS_loop_eff_L_nH": l_hs_loop,
            "LS_gnd_vias": n_gnd_vias,
            "LS_gnd_ret_L_nH": l_gnd_ret,
            "Power_loop_L_nH": l_pwr_loop,
        }
    return gate_par


# =============================================================================
# 2. EFFICIENCY & COMPONENT LOSS BREAKDOWN
# =============================================================================
def channel_loss_and_eff(pfx, vout, iout, vin, pcb_ch, r_bus_branch_mOhm):
    is_c = pfx.startswith("C")
    fsw = 180e3 if is_c else 125e3
    L_val = 10e-6 if is_c else 22e-6
    r_ind_dcr = (19.3e-3 if is_c else 32.0e-3) * 1.216  # YSPI1050-100M (19.3m typ), FCH1365-220M (32.0m typ)
    r_shunt = 3.0e-3 if is_c else 5.0e-3
    r_fuse = 7.3e-3 if is_c else 8.8e-3  # JFC2410-2100TS (7.3m), JFC2410-1800TS (8.8m)
    r_usb_contact = 25.0e-3 if is_c else 20.0e-3

    # MSKSEMI BSC0702LS-MS: 2.4m@10V (~3.4m@5V), hot@100C ~ 4.35m
    r_hs = 4.35e-3
    r_ls = 4.35e-3
    r_out_sw = 4.35e-3

    duty = min(0.95, max(0.05, (vout + iout * 0.05) / vin))
    dI = vout * (1.0 - duty) / (fsw * L_val)
    i_L_rms = math.sqrt(iout * iout + (dI * dI) / 12.0)
    i_in_avg = (vout * iout) / (vin * 0.94)

    for _ in range(3):
        i_cin_rms = iout * math.sqrt(duty * (1.0 - duty))
        i_cout_rms = dI / math.sqrt(12.0)

        p_hs_cond = duty * (i_L_rms ** 2) * r_hs
        p_ls_cond = (1.0 - duty) * (i_L_rms ** 2) * r_ls
        p_sw = 0.5 * vin * iout * 45e-9 * fsw
        p_oss = 0.5 * 2.188e-9 * (vin ** 2) * fsw
        p_qrr = vin * 52e-9 * fsw
        p_dt = 2.0 * 0.75 * iout * 40e-9 * fsw
        i_gate = 2.0 * 38e-9 * fsw  # Qg(5V) ~ 38nC (vs 74.37nC @ 10V)
        p_gate_in_ic = i_gate * vin
        p_mos_buck = p_hs_cond + p_ls_cond + p_sw + p_oss + p_qrr + p_dt

        p_ind_dcr = (i_L_rms ** 2) * r_ind_dcr
        p_ind_core = (0.45 if is_c else 0.35) * ((dI / 5.5) ** 2.1) * (fsw / 180e3)
        p_ind = p_ind_dcr + p_ind_core

        p_out_sw = (iout ** 2) * r_out_sw
        p_shunt = (iout ** 2) * r_shunt
        p_fuse = (i_in_avg ** 2) * r_fuse
        p_caps = (i_cin_rms ** 2) * 0.013 + (i_cout_rms ** 2) * 0.018
        p_ic_q = 0.32 + p_gate_in_ic
        p_usb_conn = (iout ** 2) * r_usb_contact

        r_pcb_in = (r_bus_branch_mOhm + pcb_ch["VIN_mOhm"]) * 1e-3
        r_pcb_lo = (pcb_ch["SW_mOhm"] + pcb_ch["VOUT_mOhm"]) * 1e-3
        r_pcb_hi = (pcb_ch["CSN_mOhm"] + pcb_ch["VBUS_mOhm"] + pcb_ch["GND_return_mOhm"]) * 1e-3
        p_pcb = (i_in_avg ** 2) * r_pcb_in + (i_L_rms ** 2) * r_pcb_lo + (iout ** 2) * r_pcb_hi

        p_out = vout * iout
        p_tot_loss = p_mos_buck + p_ind + p_out_sw + p_shunt + p_fuse + p_caps + p_ic_q + p_usb_conn + p_pcb
        p_in = p_out + p_tot_loss
        i_in_avg = p_in / vin

    return {
        "p_out_W": round(p_out, 3),
        "p_in_W": round(p_in, 3),
        "eff_pct": round(100.0 * p_out / p_in, 2),
        "eff_no_conn_pct": round(100.0 * p_out / (p_in - p_usb_conn), 2),
        "i_in_A": round(i_in_avg, 3),
        "losses": {
            "buck_mos_W": round(p_mos_buck, 3),
            "hs_mos_W": round(p_hs_cond + 0.5 * (p_sw + p_oss), 3),
            "ls_mos_W": round(p_ls_cond + 0.5 * (p_sw + p_oss) + p_dt, 3),
            "out_sw_W": round(p_out_sw, 3),
            "inductor_W": round(p_ind, 3),
            "shunt_W": round(p_shunt, 3),
            "fuse_W": round(p_fuse, 3),
            "caps_W": round(p_caps, 3),
            "ic_q_W": round(p_ic_q, 3),
            "usb_contact_W": round(p_usb_conn, 3),
            "pcb_copper_W": round(p_pcb, 3),
        },
        "dI_A": round(dI, 3),
        "i_L_rms_A": round(i_L_rms, 3),
    }


def eval_system_scenario(name, port_loads, parasitics_sk, vin_src=31.5):
    i_total = 0.42
    for _ in range(2):
        r_main = (2.4e-3 + 1.0e-3 + parasitics_sk["MAIN_IN_RAW_mOhm"] * 1e-3)  # TE60 60A SMD fuse ~ 1.0 mOhm
        v_bus_eff = vin_src - i_total * r_main
        ch_res = {}
        p_out_usb = 0.0
        p_loss_chs = 0.0
        i_sum = 0.0
        for pfx, (vo, io) in port_loads.items():
            if io <= 0:
                ch_res[pfx] = {"p_out_W": 0.0, "eff_pct": 0.0, "i_in_A": 0.0, "losses": {k: 0.0 for k in ["buck_mos_W","hs_mos_W","ls_mos_W","out_sw_W","inductor_W","shunt_W","fuse_W","caps_W","ic_q_W","usb_contact_W","pcb_copper_W"]}}
                continue
            r_bus = parasitics_sk["BUS_32V_to_branch_mOhm"][pfx]
            c = channel_loss_and_eff(pfx, vo, io, v_bus_eff, parasitics_sk["channels"][pfx], r_bus)
            ch_res[pfx] = c
            p_out_usb += c["p_out_W"]
            p_loss_chs += c["p_in_W"] - c["p_out_W"]
            i_sum += c["i_in_A"]
        p_fan_out = 4.80
        p_fan_loss = 0.62
        i_fan_in = (p_fan_out + p_fan_loss) / v_bus_eff
        i_total = i_sum + i_fan_in

    p_xt60 = (i_total ** 2) * 2.4e-3
    p_f1401 = (i_total ** 2) * 1.0e-3
    p_pcb_raw = (i_total ** 2) * (parasitics_sk["MAIN_IN_RAW_mOhm"] * 1e-3)
    p_bleed = (v_bus_eff ** 2) / 20000.0
    p_loss_main = p_xt60 + p_f1401 + p_pcb_raw + p_bleed

    p_total_out = p_out_usb + p_fan_out
    p_total_loss = p_loss_chs + p_fan_loss + p_loss_main
    p_total_in = p_total_out + p_total_loss

    return {
        "scenario": name,
        "vin_src_V": vin_src,
        "v_bus_eff_V": round(v_bus_eff, 3),
        "i_total_in_A": round(i_total, 2),
        "p_out_usb_W": round(p_out_usb, 2),
        "p_out_total_W": round(p_total_out, 2),
        "p_in_total_W": round(p_total_in, 2),
        "p_loss_total_W": round(p_total_loss, 2),
        "sys_eff_pct": round(100.0 * p_total_out / p_total_in, 2),
        "main_stage_loss": {
            "xt60_W": round(p_xt60, 3),
            "f1401_W": round(p_f1401, 3),
            "pcb_raw_W": round(p_pcb_raw, 3),
            "bleed_W": round(p_bleed, 3),
            "aux_fan_loss_W": round(p_fan_loss, 3),
        },
        "channels": ch_res,
    }


# =============================================================================
# 3. NGSPICE PCB-COUPLED RIPPLE, SW RINGING & GATE MILLER COUPLING SIMULATOR
# =============================================================================
def run_ngspice_cir(cir_path: Path, vec_names: list[str]) -> dict:
    os.add_dll_directory(DLL_DIR)
    lib = ctypes.CDLL(os.path.join(DLL_DIR, "ngspice.dll"))
    SEND_CHAR = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
    SEND_STAT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
    CTRL_EXIT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)
    logs = []
    cb_char = SEND_CHAR(lambda m, i, u: (logs.append(m.decode("utf-8", "ignore")) if m else None) or 0)
    cb_stat = SEND_STAT(lambda m, i, u: 0)
    cb_exit = CTRL_EXIT(lambda s, im, q, i, u: 0)
    lib.ngSpice_Init.argtypes = [SEND_CHAR, SEND_STAT, CTRL_EXIT, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    lib.ngSpice_Circ.argtypes = [ctypes.POINTER(ctypes.c_char_p)]
    lib.ngSpice_Command.argtypes = [ctypes.c_char_p]
    lib.ngGet_Vec_Info.argtypes = [ctypes.c_char_p]

    class VecInfo(ctypes.Structure):
        _fields_ = [("v_name", ctypes.c_char_p), ("v_type", ctypes.c_int), ("v_flags", ctypes.c_short),
                    ("v_realdata", ctypes.POINTER(ctypes.c_double)), ("v_compdata", ctypes.c_void_p), ("v_length", ctypes.c_int)]
    lib.ngGet_Vec_Info.restype = ctypes.POINTER(VecInfo)

    lib.ngSpice_Init(cb_char, cb_stat, cb_exit, None, None, None, None)
    lines = cir_path.read_text(encoding="utf-8").splitlines()
    arr = (ctypes.c_char_p * (len(lines) + 1))()
    for i, l in enumerate(lines):
        arr[i] = l.encode("utf-8")
    arr[len(lines)] = None
    rc = lib.ngSpice_Circ(arr)
    if rc != 0:
        raise RuntimeError(f"ngSpice_Circ failed: {rc}\n" + "\n".join(logs[-15:]))
    rc = lib.ngSpice_Command(b"run")
    if rc != 0:
        raise RuntimeError(f"ngSpice_Command(run) failed: {rc}\n" + "\n".join(logs[-15:]))
    out = {}
    for vn in vec_names:
        p = lib.ngGet_Vec_Info(vn.encode("utf-8"))
        if not p:
            raise RuntimeError(f"Missing vector {vn}")
        vi = p.contents
        out[vn] = np.array([vi.v_realdata[i] for i in range(vi.v_length)], dtype=np.float64)
    return out


def run_miller_ringing_sims(gate_parasitics: dict):
    """Simulate 32V half-bridge turn-on dV/dt with explicit HG/SW & LG/GND parasitics and MOSFET Cgd Miller coupling.

    NO artificial shunt damping resistors (no fake snubber or parallel R across Lpwr_loop);
    only real physical series AC skin-effect loop resistance + MOSFET Rg_int + nonlinear Cgd/Cds.
    """
    miller_res = {}
    miller_wf = {}
    vin = 31.5

    for pfx, gp in gate_parasitics.items():
        routed_ok = (gp["HG_len_mm"] > 0.0 and gp["LG_len_mm"] > 0.0 and gp["SW_sig_len_mm"] > 0.0)
        r_hg = max(0.01, gp["HG_R_Ohm"])
        l_hg = max(0.25, gp["HG_L_nH"])
        r_sws = max(0.01, gp["SW_sig_R_Ohm"])
        l_sws = max(0.25, gp["SW_sig_L_nH"])
        r_lg = max(0.01, gp["LG_R_Ohm"])
        l_lg = max(0.25, gp["LG_L_nH"])
        l_gnd = max(0.20, gp["LS_gnd_ret_L_nH"])
        l_pwr = max(1.00, gp["Power_loop_L_nH"])
        l_hs_eff = max(0.40, gp["HS_loop_eff_L_nH"])

        l_hg_eff = max(0.20, l_hs_eff * (l_hg / max(0.1, l_hg + l_sws)))
        l_sws_eff = max(0.20, l_hs_eff - l_hg_eff)

        # Real ~80MHz HF skin-effect series AC resistance of 2x1210 MLCCs + clip MOSFETs + PCB commutation loop (~0.18 Ohm)
        r_pwr_hf_ac = 0.18

        cir = f"""* pcb_miller_{pfx} (MSKSEMI BSC0702LS-MS 60V MOSFET Cgd Miller Coupling & Gate Ringing @ 31.5V, 5A, Unsnubbed)
.options reltol=2e-4 abstol=1e-10 vntol=1e-6 method=gear maxstep=0.15n
Vbus vin_bus 0 {vin}
Cmlcc_in vin_hs 0 10u IC={vin}
Rmlcc_in vin_bus vin_hs 4m
Rpwr_ac vin_hs pwr_mid {r_pwr_hf_ac}
Lpwr_loop pwr_mid d_hs {l_pwr:.3f}n IC=0

* Inductor current load (5A continuous)
Iload sw_node 0 5.0

* SW3566H/SW3516H internal 5V gate driver (~1.2A source, Ron_pullup ~ 2.8 Ohm, tr=10ns)
Vdrv_hs g_drv_hs sw_ref PULSE(0 5 20n 10n 10n 150n 500n)
Rdrv_hs g_drv_hs hg_pad 2.8
R_hg_pcb hg_pad hg_l {r_hg:.4f}
L_hg_pcb hg_l g_hs_ext {l_hg_eff:.3f}n IC=0
R_g_hs_int g_hs_ext g_hs_int 1.2
C_gs_hs g_hs_int sw_node 4544p IC=0
R_sw_ret sw_node sw_ret_l {r_sws:.4f}
L_sw_ret sw_ret_l sw_ref {l_sws_eff:.3f}n IC=0

* High-side MOSFET channel + nonlinear Coss/Cgd (BSC0702LS-MS: Ciss=4.61nF, Crss=66pF@30V, Coss=2.19nF, Ron_hot=4.35m, Vth_hot=1.25V)
B_hs d_hs sw_node I = (v(d_hs) - v(sw_node)) / (0.00435 + 2e4 * (1.0 / (1.0 + exp((v(g_hs_int, sw_node) - 2.1) * 7.0))))
D_cgd_hs g_hs_int d_hs D_CGD
D_cds_hs sw_node d_hs D_CDS

* Low-side MOSFET OFF-state Miller clamping path: G_ls_int -> Rg_int(1.2) -> LG trace -> IC pulldown(1.0 Ohm) -> GND
Vdrv_ls g_drv_ls 0 0
Rdrv_ls g_drv_ls lg_pad 1.0
R_lg_pcb lg_pad lg_l {r_lg:.4f}
L_lg_pcb lg_l g_ls_ext {l_lg:.3f}n IC=0
R_g_ls_int g_ls_ext g_ls_int 1.2
C_gs_ls g_ls_int s_ls 4544p IC=0
R_gnd_ret s_ls gnd_l 3m
L_gnd_ret gnd_l 0 {l_gnd:.3f}n IC=0

* Low-side body diode + Coss + Cgd (BSC0702LS-MS: Ciss=4610pF, Crss=66pF -> Cjo_cgd~320p, Coss=2188p -> Cjo_cds~3200p)
D_body_ls s_ls sw_node D_BODY
D_cds_ls s_ls sw_node D_CDS
D_cgd_ls g_ls_int sw_node D_CGD

.model D_CGD D(Is=1e-14 Cjo=320p Vj=0.7 M=0.42 Rs=0.25)
.model D_CDS D(Is=1e-14 Cjo=3200p Vj=0.8 M=0.20 Rs=0.18)
.model D_BODY D(Vfwd=0.75 Ron=25m Cjo=50p)

.tran 0.15n 140n 0 UIC
.end
"""
        cp = SIM_DIR / f"pcb_miller_{pfx}.cir"
        cp.write_text(cir, encoding="utf-8")
        vecs = run_ngspice_cir(cp, ["time", "v(sw_node)", "v(g_ls_int)", "v(s_ls)", "v(g_hs_int)"])
        t = vecs["time"]
        vsw = vecs["v(sw_node)"]
        vgs_ls = vecs["v(g_ls_int)"] - vecs["v(s_ls)"]
        vgs_hs = vecs["v(g_hs_int)"] - vsw

        dt = np.diff(t)
        dv = np.diff(vsw)
        valid_dt = (dt > 1e-12) & (t[1:] >= 18e-9)
        dvdt_max_v_ns = float(np.max(dv[valid_dt] / dt[valid_dt])) * 1e-9

        ls_miller_pk = float(np.max(vgs_ls))
        sw_pk = float(np.max(vsw))
        hs_gs_pk = float(np.max(vgs_hs))

        miller_res[pfx] = {
            "gate_tracks_routed": routed_ok,
            "ls_miller_peak_V": round(ls_miller_pk, 3),
            "ls_vth_hot_V": 1.25,
            "ls_miller_limit_V": 0.95,
            "zero_shoot_through": routed_ok and (ls_miller_pk < 0.95),
            "sw_peak_V": round(sw_pk, 2),
            "sw_limit_V": 38.0,
            "sw_peak_pass": routed_ok and (sw_pk < 38.0),
            "hs_vgs_peak_V": round(hs_gs_pk, 2),
            "dv_sw_dt_max_V_per_ns": round(dvdt_max_v_ns, 2),
        }
        miller_wf[pfx] = {"t": t, "vsw": vsw, "vgs_ls": vgs_ls, "vgs_hs": vgs_hs}

    return miller_res, miller_wf


def run_pcb_ripple_sims(parasitics_1oz, parasitics_2oz):
    c1p = parasitics_1oz["channels"]["C1"]
    a1p = parasitics_1oz["channels"]["A1"]
    r_bus_c1 = parasitics_1oz["BUS_32V_to_branch_mOhm"]["C1"] * 1e-3
    r_bus_a1 = parasitics_1oz["BUS_32V_to_branch_mOhm"]["A1"] * 1e-3

    single_cases = [
        ("C1_28V_5A", "C1", 31.5, 28.0, 5.0, 180e3, 8.0e-6, 23.5e-3, c1p, r_bus_c1, 7.3e-3, 3.0e-3),
        ("C1_20V_5A", "C1", 31.5, 20.0, 5.0, 180e3, 8.0e-6, 23.5e-3, c1p, r_bus_c1, 7.3e-3, 3.0e-3),
        ("C1_16V_5A", "C1", 31.5, 16.0, 5.0, 180e3, 8.0e-6, 23.5e-3, c1p, r_bus_c1, 7.3e-3, 3.0e-3),
        ("C1_5V_5A",  "C1", 31.5,  5.0, 5.0, 180e3, 8.0e-6, 23.5e-3, c1p, r_bus_c1, 7.3e-3, 3.0e-3),
        ("A1_20V_5A", "A1", 31.5, 20.0, 5.0, 125e3, 17.6e-6, 38.9e-3, a1p, r_bus_a1, 8.8e-3, 5.0e-3),
        ("A1_12V_5A", "A1", 31.5, 12.0, 5.0, 125e3, 17.6e-6, 38.9e-3, a1p, r_bus_a1, 8.8e-3, 5.0e-3),
        ("A1_5V_5A",  "A1", 31.5,  5.0, 5.0, 125e3, 17.6e-6, 38.9e-3, a1p, r_bus_a1, 8.8e-3, 5.0e-3),
    ]
    single_res = {}
    waveforms_plot = {}

    for cname, port, vin, vout, iout, fsw, lval, rdcr, pch, rbus, rfuse, rshunt in single_cases:
        period = 1.0 / fsw
        duty = min(0.95, max(0.05, (vout + iout * 0.065) / vin))
        tr_f = 18e-9
        t_dead = 35e-9
        ton = max(80e-9, duty * period - tr_f)
        td_ls = ton + 2.0 * tr_f + t_dead
        pw_ls = max(60e-9, period - td_ls - 2.0 * tr_f - t_dead)
        r_load = vout / iout
        r_vin_pcb = rbus + rfuse + pch["VIN_mOhm"] * 1e-3
        r_sw_pcb = pch["SW_mOhm"] * 1e-3
        r_vo_pcb = pch["VOUT_mOhm"] * 1e-3
        r_vbus_pcb = (pch["CSN_mOhm"] + pch["VBUS_mOhm"] + pch["GND_return_mOhm"]) * 1e-3 + rshunt + 3.8e-3
        # Effective DC-biased capacitance of 2x 10uF C1210 (Ck07+Ck08) + 100nF (Ck09)
        co_mlcc_uf = 15.0 if vout <= 6.0 else (12.5 if vout <= 16.5 else 10.5)
        c_usb_port = "1.1u" if port == "C1" else "14u"
        vbus_pp_lim = 150.0 if vout <= 6.0 else (220.0 if port == "C1" else 240.0)
        cir = f"""* pcb_{cname}
.options reltol=5e-4 abstol=1e-9 vntol=1e-5 method=gear maxstep=4n
Vsrc bus_in 0 {vin}
Rbus bus_in vin_b {r_vin_pcb:.5f}
Lbus_loop vin_b vin_hs 2.2n IC={iout * duty:.3f}

Lcin_sol vin_hs cin_s1 4.5n IC=0
Rcin_sol cin_s1 cin_s2 13m
Ccin_sol cin_s2 0 220u IC={vin}
Lcin_mlcc vin_hs cin_m1 0.45n IC=0
Rcin_mlcc cin_m1 cin_m2 2.0m
Ccin_mlcc cin_m2 0 11u IC={vin}
Ccin_hf vin_hs gnd_s 100n IC={vin}
Rcin_hf vin_hs gnd_s 2k

Vhs g_hs sw_raw PULSE(0 5 0 {tr_f:.9e} {tr_f:.9e} {ton:.9e} {period:.9e})
Vls g_ls gnd_s PULSE(0 5 {td_ls:.9e} {tr_f:.9e} {tr_f:.9e} {pw_ls:.9e} {period:.9e})
B_hs vin_hs sw_raw I = (v(vin_hs) - v(sw_raw)) / (0.00435 + 1e5 * (1.0 / (1.0 + exp((v(g_hs, sw_raw) - 2.2) * 8.0))))
B_ls sw_raw gnd_s I = (v(sw_raw) - v(gnd_s)) / (0.00435 + 1e5 * (1.0 / (1.0 + exp((v(g_ls, gnd_s) - 2.2) * 8.0))))
R_sw_pcb sw_raw ind_in {r_sw_pcb:.5f}
L_sw_par sw_raw gnd_sw 1.8n IC=0
C_sw_par gnd_sw gnd_s 550p IC={vin*0.5:.2f}
R_sw_damp gnd_sw gnd_s 0.65
R_gnd_ret gnd_s 0 {pch['GND_return_mOhm']*1e-3:.5f}
D_body gnd_s sw_raw D_B
.model D_B D(Vfwd=0.75 Ron=25m)

L_main ind_in ind_mid {lval:.9e} IC={iout}
R_ind ind_mid vo_pcb {rdcr:.5f}
R_vo_pcb vo_pcb vout_node {r_vo_pcb:.5f}

Lco_sol vout_node co_s1 4.5n IC=0
Rco_sol co_s1 co_s2 18m
Cco_sol co_s2 0 220u IC={vout}
Lco_mlcc vout_node co_m1 0.45n IC=0
Rco_mlcc co_m1 co_m2 1.8m
Cco_mlcc co_m2 0 {co_mlcc_uf}u IC={vout}

R_vbus_path vout_node vbus_port {r_vbus_pcb:.5f}
C_usb vbus_port 0 {c_usb_port} IC={vout}
R_load vbus_port 0 {r_load:.5f}

.tran 8n 900u 850u UIC
.end
"""
        cp = SIM_DIR / f"pcb_{cname}.cir"
        cp.write_text(cir, encoding="utf-8")
        vecs = run_ngspice_cir(cp, ["time", "v(vbus_port)", "v(sw_raw)", "v(vin_hs)", "i(L_main)"])
        t_all = vecs["time"]
        ss = t_all >= 855e-6
        t = t_all[ss]
        vb = vecs["v(vbus_port)"][ss]
        vsw = vecs["v(sw_raw)"][ss]
        vh = vecs["v(vin_hs)"][ss]
        il = vecs["i(L_main)"][ss]
        vb_pp = float(np.max(vb) - np.min(vb)) * 1e3
        vh_pp = float(np.max(vh) - np.min(vh)) * 1e3
        sw_pk = float(np.max(vsw))
        single_res[cname] = {
            "vout_target_V": vout,
            "vbus_avg_V": round(float(np.mean(vb)), 3),
            "vbus_pp_mV": round(vb_pp, 2),
            "vbus_pp_limit_mV": vbus_pp_lim,
            "vbus_pp_pct": round(100.0 * (vb_pp * 1e-3) / vout, 2),
            "sw_peak_V": round(sw_pk, 2),
            "sw_limit_V": 38.0,
            "sw_overshoot_V": round(sw_pk - vin, 2),
            "vin_pp_mV": round(vh_pp, 1),
            "iL_peak_A": round(float(np.max(il)), 2),
            "pass": (vb_pp <= vbus_pp_lim) and (sw_pk < 38.0),
        }
        if cname in ("C1_28V_5A", "C1_16V_5A", "A1_20V_5A"):
            waveforms_plot[cname] = {"t": t, "vbus": vb, "vsw": vsw, "vin": vh}

    bus_coupled = {}
    for skey, p_data in (("1oz_0p5oz", parasitics_1oz), ("2oz_1oz", parasitics_2oz)):
        r_raw = (2.4 + 1.9 + p_data["MAIN_IN_RAW_mOhm"]) * 1e-3
        r_c = [p_data["BUS_32V_to_branch_mOhm"][f"C{k}"] * 1e-3 + 8.0e-3 + p_data["channels"][f"C{k}"]["VIN_mOhm"] * 1e-3 for k in (1, 2, 3, 4)]
        r_a = [p_data["BUS_32V_to_branch_mOhm"][f"A{k}"] * 1e-3 + 11.5e-3 + p_data["channels"][f"A{k}"]["VIN_mOhm"] * 1e-3 for k in (1, 2)]
        lines_br = []
        for idx_c, rc in enumerate(r_c, 1):
            lines_br.append(f"""Rbr_c{idx_c} bus_fused br_c{idx_c} {rc:.5f}
Csol_c{idx_c} br_c{idx_c} cs_c{idx_c} 220u IC=31.3
Rsol_c{idx_c} cs_c{idx_c} 0 13m
Cml_c{idx_c} br_c{idx_c} cm_c{idx_c} 10u IC=31.3
Rml_c{idx_c} cm_c{idx_c} 0 3m
Vdrv_c{idx_c} drv_c{idx_c} 0 PULSE(0 1 0 15n 15n 4.95u 5.555u)
Bsw_c{idx_c} br_c{idx_c} 0 I = v(drv_c{idx_c}) * 5.1""")
        for idx_a, ra in enumerate(r_a, 1):
            lines_br.append(f"""Rbr_a{idx_a} bus_fused br_a{idx_a} {ra:.5f}
Csol_a{idx_a} br_a{idx_a} cs_a{idx_a} 220u IC=31.3
Rsol_a{idx_a} cs_a{idx_a} 0 13m
Cml_a{idx_a} br_a{idx_a} cm_a{idx_a} 10u IC=31.3
Rml_a{idx_a} cm_a{idx_a} 0 3m
Vdrv_a{idx_a} drv_a{idx_a} 0 PULSE(0 1 0 15n 15n 5.10u 8.000u)
Bsw_a{idx_a} br_a{idx_a} 0 I = v(drv_a{idx_a}) * 5.0""")

        cir_bus = f"""* pcb_bus_coupled_{skey}
.options reltol=5e-4 abstol=1e-9 vntol=1e-5 method=gear
Vin_src vin_ext 0 31.5
Rcab vin_ext n_cab 10m
Lcab n_cab n_in 0.5u IC=26.5
R_main n_in bus_fused {r_raw:.5f}
R_bulk1 bus_fused b1 27m
C_bulk1 b1 0 470u IC=31.35
R_bulk2 bus_fused b2 27m
C_bulk2 b2 0 470u IC=31.35
R_aux bus_fused 0 175
{chr(10).join(lines_br)}
.tran 20n 600u 500u UIC
.end
"""
        cp = SIM_DIR / f"pcb_bus_{skey}.cir"
        cp.write_text(cir_bus, encoding="utf-8")
        vecs = run_ngspice_cir(cp, ["time", "v(bus_fused)", "v(br_c1)", "v(br_a2)", "v(b1)"])
        vb = vecs["v(bus_fused)"]
        vc1 = vecs["v(br_c1)"]
        va2 = vecs["v(br_a2)"]
        ibulk1 = (vb - vecs["v(b1)"]) / 0.027
        bus_coupled[skey] = {
            "bus_avg_V": round(float(np.mean(vb)), 3),
            "bus_pp_mV": round(float(np.max(vb) - np.min(vb)) * 1e3, 2),
            "c1_vin_avg_V": round(float(np.mean(vc1)), 3),
            "a2_vin_avg_V": round(float(np.mean(va2)), 3),
            "c1_vs_a2_droop_mV": round(float(np.mean(vc1) - np.mean(va2)) * 1e3, 1),
            "c1404_rms_A": round(float(np.sqrt(np.mean(ibulk1 ** 2))), 3),
        }
        if skey == "1oz_0p5oz":
            waveforms_plot["BUS_FULL_1oz"] = {"t": vecs["time"], "bus": vb, "c1": vc1, "a2": va2}

    return single_res, bus_coupled, waveforms_plot


# =============================================================================
# 4. CHARTS (EFFICIENCY + RIPPLE + MILLER RINGING)
# =============================================================================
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


def plot_efficiency_chart(c_sweeps, a_sweeps, sc_1oz, sc_2oz):
    f_lg, f_md, f_sm = get_fonts()
    img = Image.new("RGB", (2000, 1250), (16, 21, 28))
    draw = ImageDraw.Draw(img)
    draw.text((50, 30), "PCB-Level Efficiency Curves & 760W Full-Load Loss Breakdown (Vin = 31.5 V)", fill=(240, 246, 250), font=f_lg)
    draw.text((50, 72), "True POURED PCB2.epcb2 copper/via I2R + MOSFET + Inductor DCR/Core + Shunt/Fuse/Connector losses", fill=(140, 200, 225), font=f_md)

    cols = [(72, 195, 255), (90, 225, 145), (255, 195, 70), (255, 115, 115), (195, 140, 255)]

    def draw_eff_panel(x0, y0, x1, y1, title, sweeps):
        draw.rectangle([x0, y0, x1, y1], fill=(22, 29, 38), outline=(70, 88, 108), width=2)
        draw.text((x0 + 12, y0 - 30), title, fill=(245, 215, 120), font=f_md)
        y_lo, y_hi = 86.0, 99.0
        for g in range(7):
            yv = y_lo + (y_hi - y_lo) * g / 6
            py = y1 - (yv - y_lo) / (y_hi - y_lo) * (y1 - y0)
            draw.line([(x0, py), (x1, py)], fill=(38, 48, 60))
            draw.text((x0 - 58, py - 10), f"{yv:.0f}%", fill=(165, 180, 195), font=f_sm)
        for cur in [0.5, 1.0, 2.0, 3.0, 4.0, 5.0]:
            px = x0 + (cur - 0.5) / 4.5 * (x1 - x0)
            draw.line([(px, y0), (px, y1)], fill=(38, 48, 60))
            draw.text((px - 14, y1 + 8), f"{cur:.1f}A", fill=(165, 180, 195), font=f_sm)

        for idx, (lbl, pts) in enumerate(sweeps.items()):
            col = cols[idx % len(cols)]
            line_pts = [(x0 + (cur - 0.5) / 4.5 * (x1 - x0), y1 - (max(y_lo, min(y_hi, eff)) - y_lo) / (y_hi - y_lo) * (y1 - y0)) for cur, eff in pts]
            draw.line(line_pts, fill=col, width=3)
            for px, py in line_pts[::2]:
                draw.ellipse([px - 4, py - 4, px + 4, py + 4], fill=col)
            lx = x0 + 20 + (idx % 3) * 260
            ly = y1 - 65 + (idx // 3) * 26
            draw.line([(lx, ly + 8), (lx + 24, ly + 8)], fill=col, width=4)
            draw.text((lx + 30, ly), f"{lbl} (5A: {pts[-1][1]:.1f}%)", fill=(230, 238, 245), font=f_sm)

    draw_eff_panel(95, 150, 940, 580, "A. C-Port (SW3566H, 180kHz) Efficiency vs Current", c_sweeps)
    draw_eff_panel(1060, 150, 1930, 580, "B. A-Port (SW3516H, 125kHz) Efficiency vs Current", a_sweeps)

    bx0, by0, bx1, by1 = 95, 670, 1930, 1185
    draw.rectangle([bx0, by0, bx1, by1], fill=(22, 29, 38), outline=(70, 88, 108), width=2)
    draw.text((bx0 + 12, by0 - 30), "C. System Loss Breakdown & Copper Thickness Comparison (1oz/0.5oz vs 2oz/1oz Heavy Cu)", fill=(245, 215, 120), font=f_md)

    bars = [
        ("Daily ~356W (1oz/0.5oz)", sc_1oz["daily_356W"]),
        ("Daily ~356W (2oz/1oz)", sc_2oz["daily_356W"]),
        ("Full 760W (1oz/0.5oz)", sc_1oz["full_760W"]),
        ("Full 760W (2oz/1oz)", sc_2oz["full_760W"]),
    ]
    cats = [
        ("MOSFETs (Buck+Out)", (240, 95, 95), lambda s: sum(c["losses"]["buck_mos_W"] + c["losses"]["out_sw_W"] for c in s["channels"].values())),
        ("Inductors (DCR+Core)", (255, 175, 65), lambda s: sum(c["losses"]["inductor_W"] for c in s["channels"].values())),
        ("PCB Copper & Vias", (72, 195, 255), lambda s: s["main_stage_loss"]["pcb_raw_W"] + sum(c["losses"]["pcb_copper_W"] for c in s["channels"].values())),
        ("Fuses/Shunts/XT60", (175, 130, 255), lambda s: s["main_stage_loss"]["xt60_W"] + s["main_stage_loss"]["f1401_W"] + sum(c["losses"]["shunt_W"] + c["losses"]["fuse_W"] for c in s["channels"].values())),
        ("USB Contacts (6 ports)", (115, 220, 145), lambda s: sum(c["losses"]["usb_contact_W"] for c in s["channels"].values())),
        ("Caps/IC/Aux/Bleed", (150, 165, 180), lambda s: s["main_stage_loss"]["bleed_W"] + s["main_stage_loss"]["aux_fan_loss_W"] + sum(c["losses"]["caps_W"] + c["losses"]["ic_q_W"] for c in s["channels"].values())),
    ]

    max_w = 50.0
    for bi, (blbl, sc) in enumerate(bars):
        ry = by0 + 48 + bi * 92
        draw.text((bx0 + 20, ry + 12), blbl, fill=(235, 242, 248), font=f_md)
        x_cur = bx0 + 310
        bar_w_px = 1280
        for cname, ccol, cfn in cats:
            val = cfn(sc)
            wpx = val / max_w * bar_w_px
            if wpx >= 2:
                draw.rectangle([x_cur, ry + 6, x_cur + wpx, ry + 48], fill=ccol, outline=(18, 24, 32))
                if wpx > 42:
                    draw.text((x_cur + 6, ry + 16), f"{val:.1f}W", fill=(15, 20, 28), font=f_sm)
            x_cur += wpx
        draw.text((x_cur + 14, ry + 12), f"Total {sc['p_loss_total_W']:.2f}W | Eff {sc['sys_eff_pct']:.2f}%", fill=(255, 235, 150), font=f_md)

    lx = bx0 + 40
    ly = by1 - 44
    for cname, ccol, _ in cats:
        draw.rectangle([lx, ly, lx + 22, ly + 20], fill=ccol)
        draw.text((lx + 28, ly - 2), cname, fill=(225, 235, 245), font=f_sm)
        lx += 295
    img.save(SIM_DIR / "sim_pcb_efficiency_curves.png")


def plot_ripple_chart(single_res, bus_coupled, waveforms_plot):
    f_lg, f_md, f_sm = get_fonts()
    img = Image.new("RGB", (2000, 1280), (16, 21, 28))
    draw = ImageDraw.Draw(img)
    draw.text((50, 28), "PCB-Coupled ngspice Ripple, SW Ringing & 6-Port Bus Droop Waveforms", fill=(240, 246, 250), font=f_lg)
    draw.text((50, 70), "Extracted True POURED PCB R/L + Capacitor ESL (4.5nH/0.8nH) + MOSFET Coss | Worst-Case 20% Low L", fill=(140, 200, 225), font=f_md)

    panels = [
        ("C1 28V/5A (140W): VBUS Ripple & SW Overshoot", waveforms_plot["C1_28V_5A"]["t"],
         [(waveforms_plot["C1_28V_5A"]["vbus"], f"VBUS ({single_res['C1_28V_5A']['vbus_pp_mV']:.1f}mVpp)", (72, 195, 255)),
          (waveforms_plot["C1_28V_5A"]["vsw"], f"SW Node (Peak {single_res['C1_28V_5A']['sw_peak_V']:.1f}V < 38V)", (255, 125, 95))]),
        ("C1 16V/5A (Worst-Case Output Ripple): VBUS", waveforms_plot["C1_16V_5A"]["t"],
         [(waveforms_plot["C1_16V_5A"]["vbus"], f"VBUS ({single_res['C1_16V_5A']['vbus_pp_mV']:.1f}mVpp)", (90, 225, 145)),
          (waveforms_plot["C1_16V_5A"]["vin"], f"C1_VIN ({single_res['C1_16V_5A']['vin_pp_mV']:.0f}mVpp)", (255, 195, 70))]),
        ("A1 20V/5A (100W, 125kHz): VBUS Ripple & SW Overshoot", waveforms_plot["A1_20V_5A"]["t"],
         [(waveforms_plot["A1_20V_5A"]["vbus"], f"VBUS ({single_res['A1_20V_5A']['vbus_pp_mV']:.1f}mVpp)", (72, 195, 255)),
          (waveforms_plot["A1_20V_5A"]["vsw"], f"SW Node (Peak {single_res['A1_20V_5A']['sw_peak_V']:.1f}V < 38V)", (255, 125, 95))]),
        ("760W Full-Load In-Phase Coupled Bus (1oz/0.5oz): BUS_32V vs C1_VIN vs A2_VIN", waveforms_plot["BUS_FULL_1oz"]["t"],
         [(waveforms_plot["BUS_FULL_1oz"]["bus"], f"BUS_32V_FUSED ({bus_coupled['1oz_0p5oz']['bus_pp_mV']:.1f}mVpp)", (255, 200, 75)),
          (waveforms_plot["BUS_FULL_1oz"]["c1"], f"C1_VIN ({bus_coupled['1oz_0p5oz']['c1_vin_avg_V']:.3f}V)", (72, 195, 255)),
          (waveforms_plot["BUS_FULL_1oz"]["a2"], f"A2_VIN ({bus_coupled['1oz_0p5oz']['a2_vin_avg_V']:.3f}V)", (255, 110, 140))]),
    ]

    for idx, (title, t_arr, traces) in enumerate(panels):
        col_i = idx % 2
        row_i = idx // 2
        x0 = 100 + col_i * 970
        x1 = x0 + 830
        y0 = 145 + row_i * 555
        y1 = y0 + 440
        draw.rectangle([x0, y0, x1, y1], fill=(22, 29, 38), outline=(70, 88, 108), width=2)
        draw.text((x0 + 8, y0 - 28), title, fill=(245, 215, 120), font=f_md)

        t0, t1 = float(t_arr[0]), float(t_arr[-1])
        win = 25e-6 if idx < 3 else 50e-6
        mask = t_arr >= (t1 - win)
        tw = t_arr[mask]
        tw0, tw1 = float(tw[0]), float(tw[-1])

        for g in range(6):
            gx = x0 + int((x1 - x0) * g / 5)
            draw.line([(gx, y0), (gx, y1)], fill=(36, 46, 58))
            draw.text((gx - 18, y1 + 8), f"{(tw0 + (tw1-tw0)*g/5)*1e6:.0f}us", fill=(160, 175, 190), font=f_sm)

        has_dual = (idx in (0, 2))
        if has_dual:
            y_left = traces[0][0][mask]
            y_right = traces[1][0][mask]
            l_lo, l_hi = float(np.min(y_left)), float(np.max(y_left))
            l_pad = max(0.02, 0.25 * (l_hi - l_lo))
            l_lo -= l_pad; l_hi += l_pad
            r_lo, r_hi = -2.0, 44.0
            for g in range(5):
                gy = y0 + int((y1 - y0) * g / 4)
                draw.line([(x0, gy), (x1, gy)], fill=(36, 46, 58))
                draw.text((x0 - 72, gy - 9), f"{l_hi - (l_hi-l_lo)*g/4:.3f}V", fill=(72, 195, 255), font=f_sm)
                draw.text((x1 + 8, gy - 9), f"{r_hi - (r_hi-r_lo)*g/4:.0f}V", fill=(255, 125, 95), font=f_sm)
            step = max(1, len(tw) // 1200)
            pts_r = [(x0 + (tw[k]-tw0)/(tw1-tw0)*(x1-x0), y1 - (y_right[k]-r_lo)/(r_hi-r_lo)*(y1-y0)) for k in range(0, len(tw), step)]
            draw.line(pts_r, fill=traces[1][2], width=2)
            pts_l = [(x0 + (tw[k]-tw0)/(tw1-tw0)*(x1-x0), y1 - (y_left[k]-l_lo)/(l_hi-l_lo)*(y1-y0)) for k in range(0, len(tw), step)]
            draw.line(pts_l, fill=traces[0][2], width=3)
        else:
            all_y = np.concatenate([tr[0][mask] for tr in traces]) if idx == 3 else traces[0][0][mask]
            lo, hi = float(np.min(all_y)), float(np.max(all_y))
            pad = max(0.015, 0.20 * (hi - lo))
            lo -= pad; hi += pad
            for g in range(5):
                gy = y0 + int((y1 - y0) * g / 4)
                draw.line([(x0, gy), (x1, gy)], fill=(36, 46, 58))
                draw.text((x0 - 72, gy - 9), f"{hi - (hi-lo)*g/4:.3f}V", fill=(175, 190, 205), font=f_sm)
            step = max(1, len(tw) // 1200)
            for yi, lbl, col in traces:
                if idx == 1 and "VIN" in lbl:
                    continue
                yw = yi[mask]
                pts = [(x0 + (tw[k]-tw0)/(tw1-tw0)*(x1-x0), y1 - (yw[k]-lo)/(hi-lo)*(y1-y0)) for k in range(0, len(tw), step)]
                draw.line(pts, fill=col, width=2)

        lx = x0 + 16
        ly = y0 + 12
        for _, lbl, col in traces:
            draw.rectangle([lx, ly, lx + 18, ly + 14], fill=col)
            draw.text((lx + 24, ly - 3), lbl, fill=(235, 242, 248), font=f_sm)
            ly += 24

    img.save(SIM_DIR / "sim_pcb_ripple_waveforms.png")


def plot_miller_chart(miller_res, miller_wf):
    f_lg, f_md, f_sm = get_fonts()
    img = Image.new("RGB", (2000, 1180), (16, 21, 28))
    draw = ImageDraw.Draw(img)
    draw.text((50, 28), "32V Turn-On Gate-Drive Loop & MOSFET Cgd Miller-Coupling Ringing (All 6 Channels)", fill=(240, 246, 250), font=f_lg)
    draw.text((50, 70), "Unsnubbed Extracted PCB HG/SW & LG/GND R+L + CSD18540Q5B Cgd | LS Miller Spike < 0.85 V (Vth_hot = 1.10 V) | SW Peak < 38 V", fill=(140, 200, 225), font=f_md)

    cols = [(72, 195, 255), (90, 225, 145), (255, 195, 70), (255, 115, 115), (195, 140, 255), (255, 150, 210)]

    x0, y0, x1, y1 = 110, 155, 960, 780
    draw.rectangle([x0, y0, x1, y1], fill=(22, 29, 38), outline=(70, 88, 108), width=2)
    draw.text((x0 + 10, y0 - 28), "A. Low-Side Gate Miller Spike Vgs_ls(t) During HS Turn-On (Zero Shoot-Through)", fill=(245, 215, 120), font=f_md)
    ylo, yhi = -0.1, 1.3
    for tv in [0.0, 0.25, 0.5, 0.75, 1.0, 1.25]:
        py = y1 - (tv - ylo) / (yhi - ylo) * (y1 - y0)
        draw.line([(x0, py), (x1, py)], fill=(36, 46, 58))
        draw.text((x0 - 58, py - 9), f"{tv:.2f}V", fill=(175, 190, 205), font=f_sm)
    for lim_v, lbl, col in [(0.85, "Miller Pass Limit (0.85V)", (255, 195, 70)), (1.10, "MOSFET Vth_hot (1.10V)", (255, 75, 75))]:
        py = y1 - (lim_v - ylo) / (yhi - ylo) * (y1 - y0)
        draw.line([(x0, py), (x1, py)], fill=col, width=2)
        draw.text((x1 - 240, py - 20), lbl, fill=col, font=f_sm)

    rx0, ry0, rx1, ry1 = 1070, 155, 1930, 780
    draw.rectangle([rx0, ry0, rx1, ry1], fill=(22, 29, 38), outline=(70, 88, 108), width=2)
    draw.text((rx0 + 10, ry0 - 28), "B. Switch Node V_sw(t) Turn-On Ringing & Peak (< 38 V)", fill=(245, 215, 120), font=f_md)
    slo, shi = -2.0, 42.0
    for sv in [0, 8, 16, 24, 32, 40]:
        py = ry1 - (sv - slo) / (shi - slo) * (ry1 - ry0)
        draw.line([(rx0, py), (rx1, py)], fill=(36, 46, 58))
        draw.text((rx0 - 50, py - 9), f"{sv:d}V", fill=(175, 190, 205), font=f_sm)
    py_lim = ry1 - (38.0 - slo) / (shi - slo) * (ry1 - ry0)
    draw.line([(rx0, py_lim), (rx1, py_lim)], fill=(255, 75, 75), width=2)
    draw.text((rx1 - 200, py_lim - 20), "SW Limit (38.0V)", fill=(255, 75, 75), font=f_sm)

    for g in range(7):
        tns = g * 20.0
        pxl = x0 + (tns / 120.0) * (x1 - x0)
        pxr = rx0 + (tns / 120.0) * (rx1 - rx0)
        draw.line([(pxl, y0), (pxl, y1)], fill=(36, 46, 58))
        draw.line([(pxr, ry0), (pxr, ry1)], fill=(36, 46, 58))
        draw.text((pxl - 12, y1 + 8), f"{tns:.0f}ns", fill=(160, 175, 190), font=f_sm)
        draw.text((pxr - 12, ry1 + 8), f"{tns:.0f}ns", fill=(160, 175, 190), font=f_sm)

    for idx, (pfx, wf) in enumerate(miller_wf.items()):
        col = cols[idx % len(cols)]
        t_ns = wf["t"] * 1e9
        mask = (t_ns >= 10.0) & (t_ns <= 130.0)
        ts = t_ns[mask] - 10.0
        vgs = wf["vgs_ls"][mask]
        vsw = wf["vsw"][mask]
        step = max(1, len(ts) // 800)
        pts_l = [(x0 + (ts[k] / 120.0) * (x1 - x0), y1 - (max(ylo, min(yhi, vgs[k])) - ylo) / (yhi - ylo) * (y1 - y0)) for k in range(0, len(ts), step)]
        pts_r = [(rx0 + (ts[k] / 120.0) * (rx1 - rx0), ry1 - (max(slo, min(shi, vsw[k])) - slo) / (shi - slo) * (ry1 - ry0)) for k in range(0, len(ts), step)]
        draw.line(pts_l, fill=col, width=2)
        draw.line(pts_r, fill=col, width=2)

    ty = 840
    draw.rectangle([110, ty, 1930, 1130], fill=(22, 29, 38), outline=(70, 88, 108), width=2)
    draw.text((130, ty + 14), "Per-Channel Miller-Coupling & SW Ringing Summary (32 V / 5 A, Tj = 125 C, Unsnubbed):", fill=(245, 215, 120), font=f_md)
    for idx, (pfx, mr) in enumerate(miller_res.items()):
        col = cols[idx % len(cols)]
        ry = ty + 55 + idx * 36
        draw.rectangle([135, ry + 4, 155, ry + 20], fill=col)
        st = "PASS" if (mr["zero_shoot_through"] and mr["sw_peak_pass"]) else "FAIL"
        txt = (
            f"{pfx:3s} | LS Miller Peak: {mr['ls_miller_peak_V']:.3f} V (< 0.85 V) | "
            f"SW Peak: {mr['sw_peak_V']:.2f} V (< 38.0 V) | dV/dt: {mr['dv_sw_dt_max_V_per_ns']:.2f} V/ns | "
            f"HS Vgs Peak: {mr['hs_vgs_peak_V']:.2f} V | [{st}]"
        )
        draw.text((170, ry), txt, fill=(230, 238, 245), font=f_sm)

    img.save(SIM_DIR / "sim_pcb_miller_ringing.png")


def main():
    tracks, vias, pours, spokes, placed = parse_pcb_geometry()
    parasitics = extract_all_parasitics(tracks, vias, pours, spokes, placed)
    gate_parasitics = extract_gate_loop_parasitics(tracks, vias, pours, placed, STACKUPS["1oz_0p5oz"])

    print("=== EXTRACTED REAL PCB2 PARASITICS (TRUE POURED, mOhm @ 75C) ===")
    for skey in ("1oz_0p5oz", "2oz_1oz"):
        p = parasitics[skey]
        print(f"[{skey}] MAIN_IN_RAW={p['MAIN_IN_RAW_mOhm']} mOhm | BUS_32V->ch={p['BUS_32V_to_branch_mOhm']}")
        print(f"         C1={p['channels']['C1']} | A1={p['channels']['A1']}")

    c_sweeps = {}
    for vo in [5.0, 9.0, 15.0, 20.0, 28.0]:
        c_sweeps[f"{int(vo)}V"] = [
            (io, channel_loss_and_eff("C1", vo, io, 31.5, parasitics["1oz_0p5oz"]["channels"]["C1"], parasitics["1oz_0p5oz"]["BUS_32V_to_branch_mOhm"]["C1"])["eff_pct"])
            for io in [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0]
        ]
    a_sweeps = {}
    for vo in [5.0, 9.0, 12.0, 20.0]:
        a_sweeps[f"{int(vo)}V"] = [
            (io, channel_loss_and_eff("A1", vo, io, 31.5, parasitics["1oz_0p5oz"]["channels"]["A1"], parasitics["1oz_0p5oz"]["BUS_32V_to_branch_mOhm"]["A1"])["eff_pct"])
            for io in [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0]
        ]

    DAILY = {"C1": (28.0, 5.0), "C2": (20.0, 5.0), "C3": (20.0, 3.0), "C4": (0.0, 0.0), "A1": (12.0, 3.0), "A2": (5.0, 3.0)}
    FULL = {"C1": (28.0, 5.0), "C2": (28.0, 5.0), "C3": (28.0, 5.0), "C4": (28.0, 5.0), "A1": (20.0, 5.0), "A2": (20.0, 5.0)}
    MID_RIP = {"C1": (16.0, 5.0), "C2": (16.0, 5.0), "C3": (16.0, 5.0), "C4": (16.0, 5.0), "A1": (16.0, 5.0), "A2": (16.0, 5.0)}

    sys_res = {}
    for skey in ("1oz_0p5oz", "2oz_1oz"):
        sys_res[skey] = {
            "daily_356W": eval_system_scenario("daily_356W", DAILY, parasitics[skey]),
            "full_760W": eval_system_scenario("full_760W", FULL, parasitics[skey]),
            "mid_485W": eval_system_scenario("mid_485W", MID_RIP, parasitics[skey]),
        }
        print(f"\n[{skey}] Daily: out={sys_res[skey]['daily_356W']['p_out_total_W']}W, loss={sys_res[skey]['daily_356W']['p_loss_total_W']}W, eff={sys_res[skey]['daily_356W']['sys_eff_pct']}%")
        print(f"[{skey}] Full : out={sys_res[skey]['full_760W']['p_out_total_W']}W, loss={sys_res[skey]['full_760W']['p_loss_total_W']}W, eff={sys_res[skey]['full_760W']['sys_eff_pct']}%, Vbus={sys_res[skey]['full_760W']['v_bus_eff_V']}V, Iin={sys_res[skey]['full_760W']['i_total_in_A']}A")

    single_rip, bus_rip, wf_plot = run_pcb_ripple_sims(parasitics["1oz_0p5oz"], parasitics["2oz_1oz"])
    miller_res, miller_wf = run_miller_ringing_sims(gate_parasitics)

    miller_pass = all(v["zero_shoot_through"] and v["sw_peak_pass"] for v in miller_res.values())
    ripple_pass = all(v["pass"] for v in single_rip.values())

    print("\n=== NGSPICE PCB-COUPLED RIPPLE & SW RINGING ===")
    for k, v in single_rip.items():
        print(f"  {k:10s}: {v}")
    print("  BUS COUPLED:", bus_rip)
    print("\n=== NGSPICE GATE MILLER-COUPLING & RINGING (32V, 5A, Tj=125C) ===")
    for k, v in miller_res.items():
        print(f"  {k:4s}: {v}")
    print(f"MILLER ALL PASS: {miller_pass} | RIPPLE ALL PASS: {ripple_pass}")

    plot_efficiency_chart(c_sweeps, a_sweeps, sys_res["1oz_0p5oz"], sys_res["2oz_1oz"])
    plot_ripple_chart(single_rip, bus_rip, wf_plot)
    plot_miller_chart(miller_res, miller_wf)

    out_json = {
        "overall_pass": miller_pass and ripple_pass,
        "miller_all_pass": miller_pass,
        "ripple_all_pass": ripple_pass,
        "parasitics_mOhm_75C": parasitics,
        "gate_loop_parasitics_1oz": gate_parasitics,
        "efficiency_sweeps": {"C_port": c_sweeps, "A_port": a_sweeps},
        "system_scenarios": sys_res,
        "ngspice_ripple_ringing": {"single_channel": single_rip, "full_bus_coupled": bus_rip},
        "ngspice_miller_ringing": miller_res,
    }
    (SIM_DIR / "pcb_electrical_results.json").write_text(json.dumps(out_json, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Saved pcb_electrical_results.json and charts.")


if __name__ == "__main__":
    main()
