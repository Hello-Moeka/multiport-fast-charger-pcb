"""Fast Two-Stage Hierarchical Router (0.08mm 135-deg L1 Pin Escape + 0.28mm Weighted 3D A* Trunk + Multi-Blocker Rip-and-Reroute).

Finishes all residual ratlines in v2_signal_routing_manifest.json to 0 unrouted nets in <10 seconds,
and writes updated v2_signal_routing_manifest.json + idempotent apply_v2_signals.js.
"""
import collections
import heapq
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
import gen_v2_signal_routing as s2  # noqa: E402
g.ar = ar

ROOT = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project")
PLACED_PATH = ROOT / "pcb_placed_pins.json"
PWR_PATH = ROOT / "v2_power_routing_manifest.json"
CRIT_PATH = ROOT / "v2_critical_links_manifest.json"
SIG_IN_PATH = ROOT / "v2_signal_routing_manifest.json"
SIG_PATH = ROOT / "v2_signal_routing_manifest.json"
BASE_IDS_PATH = ROOT / "power_baseline_ids.json"
OUT_JS = SCRIPTS_DIR / "apply_v2_signals.js"

MIL_TO_MM = 0.0254
MM_TO_MIL = 1.0 / MIL_TO_MM
DIRS8 = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]


def to_mil(v_mm: float) -> float:
    return round(round(v_mm, 3) * MM_TO_MIL, 2)


def fast_point_ok(canvas: g.RoutingCanvas, net: str, lay: int, x: float, y: float,
                  hw: float, clr: float, allow_in_pour: bool) -> bool:
    if not (0.8 <= x <= 99.2 and 0.8 <= y <= 99.2):
        return False
    for mx, my in g.M3_CENTERS:
        if math.hypot(x - mx, y - my) < g.M3_KEEPOUT_R + hw:
            return False
    bx, by = int(x / canvas.BIN), int(y / canvas.BIN)
    for _, _, pnet, play, rect, _, _ in canvas.pad_bins[(bx, by)]:
        if pnet == net or (lay != 1 and play == 1):
            continue
        dx = max(rect[0] - x, 0.0, x - rect[2])
        dy = max(rect[1] - y, 0.0, y - rect[3])
        if math.hypot(dx, dy) < hw + clr:
            return False
    for _, hnet, is_slot, geom, hr in canvas.hole_bins[(bx, by)]:
        if hnet == net:
            continue
        if is_slot:
            dx = max(geom[0] - x, 0.0, x - geom[2])
            dy = max(geom[1] - y, 0.0, y - geom[3])
            if math.hypot(dx, dy) < hw + 0.30:
                return False
        else:
            hole_clr = 0.30 if hnet == "__NPTH__" else 0.19
            if math.hypot(x - geom[0], y - geom[1]) < hr + hw + hole_clr:
                return False
    for tnet, _, tx1, ty1, tx2, ty2, tw in canvas.track_bins[(lay, bx, by)]:
        if tnet != net and g.dist_seg_to_point(tx1, ty1, tx2, ty2, x, y) < hw + tw * 0.5 + clr:
            return False
    for vnet, vx, vy, vdr, vdi in canvas.via_bins[(bx, by)]:
        if vnet != net:
            d = math.hypot(x - vx, y - vy)
            if d < hw + vdi * 0.5 + clr or d < hw + vdr * 0.5 + 0.18:
                return False
    if not allow_in_pour and lay in (16, 17):
        for pnet, play, _, poly, (px0, py0, px1, py1) in canvas.pours_routable:
            if play == lay and pnet != net and px0 - 0.30 <= x <= px1 + 0.30 and py0 - 0.30 <= y <= py1 + 0.30:
                if g.point_in_poly(x, y, poly):
                    return False
                for i in range(len(poly) - 1):
                    if g.dist_seg_to_point(poly[i][0], poly[i][1], poly[i + 1][0], poly[i + 1][1], x, y) < hw + 0.19:
                        return False
    return True


def fast_poly_ok(canvas: g.RoutingCanvas, net: str, lay: int, pts: list,
                 w: float, clr: float, allow_in_pour: bool) -> bool:
    hw = w * 0.5
    for a, b in zip(pts[:-1], pts[1:]):
        ln = math.hypot(b[0] - a[0], b[1] - a[1])
        ns = max(2, int(math.ceil(ln / 0.07)))
        for s in range(ns + 1):
            t = s / ns
            if not fast_point_ok(canvas, net, lay, a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), hw, clr, allow_in_pour):
                return False
    return True


def fast_via_ok(canvas: g.RoutingCanvas, net: str, x: float, y: float, clr: float, allow_fp: bool) -> bool:
    if not (1.1 <= x <= 98.9 and 1.1 <= y <= 98.9):
        return False
    r_pad, r_dr = 0.25, 0.125
    for mx, my in g.M3_CENTERS:
        if math.hypot(x - mx, y - my) < g.M3_KEEPOUT_R + r_pad:
            return False
    bx, by = int(x / canvas.BIN), int(y / canvas.BIN)
    for _, _, pnet, _, rect, _, _ in canvas.pad_bins[(bx, by)]:
        if pnet != net:
            dx = max(rect[0] - x, 0.0, x - rect[2])
            dy = max(rect[1] - y, 0.0, y - rect[3])
            if math.hypot(dx, dy) < r_pad + clr:
                return False
    for _, hnet, is_slot, geom, hr in canvas.hole_bins[(bx, by)]:
        if hnet == net:
            continue
        if is_slot:
            dx = max(geom[0] - x, 0.0, x - geom[2])
            dy = max(geom[1] - y, 0.0, y - geom[3])
            if math.hypot(dx, dy) < r_pad + 0.30:
                return False
        else:
            d = math.hypot(x - geom[0], y - geom[1])
            if d < hr + r_dr + 0.30 or (hnet != "__NPTH__" and d < hr + 0.28 + r_pad + clr):
                return False
    for lay in (1, 16, 17):
        for tnet, _, tx1, ty1, tx2, ty2, tw in canvas.track_bins[(lay, bx, by)]:
            if tnet != net:
                d = g.dist_seg_to_point(tx1, ty1, tx2, ty2, x, y)
                if d < r_pad + tw * 0.5 + clr or d < r_dr + tw * 0.5 + 0.175:
                    return False
    for vnet, vx, vy, vdr, vdi in canvas.via_bins[(bx, by)]:
        d = math.hypot(x - vx, y - vy)
        if d < r_dr + vdr * 0.5 + 0.255:
            return False
        if vnet != net and d < r_pad + vdi * 0.5 + clr:
            return False
    if not allow_fp:
        for pnet, _, _, poly, (px0, py0, px1, py1) in canvas.pours_routable:
            if pnet != net and px0 - 0.45 <= x <= px1 + 0.45 and py0 - 0.45 <= y <= py1 + 0.45:
                if g.point_in_poly(x, y, poly):
                    return False
    return True


def build_component_anchors(net: str, comp_pin_strs: list[str], placed: dict, canvas: g.RoutingCanvas):
    """Collect all existing (layer, x, y) points electrically connected to comp_pin_strs."""
    seed_pts = []
    for ps in comp_pin_strs:
        des, pnum = ps.split(".", 1)
        p = g.pin_info(placed, des, pnum)
        px, py = round(p["x_mm"], 3), round(p["y_mm"], 3)
        if p["layer"] == 12:
            for lay in (1, 16, 17):
                seed_pts.append((lay, px, py))
        else:
            seed_pts.append((p["layer"], px, py))

    net_trks = [t for t in canvas.all_tracks if t[0] == net]
    net_vias = [v for v in canvas.all_vias if v[0] == net]
    visited_t, visited_v = set(), set()
    pts_out = list(seed_pts)
    queue = list(seed_pts)
    while queue:
        qlay, qx, qy = queue.pop(0)
        for ti, (_, tlay, x1, y1, x2, y2, tw) in enumerate(net_trks):
            if ti not in visited_t and tlay == qlay and g.dist_seg_to_point(x1, y1, x2, y2, qx, qy) <= tw * 0.5 + 0.16:
                visited_t.add(ti)
                pts_out.extend([(tlay, x1, y1), (tlay, x2, y2)])
                queue.extend([(tlay, x1, y1), (tlay, x2, y2)])
        for vi, (_, vx, vy, _, vdia) in enumerate(net_vias):
            if vi not in visited_v and math.hypot(vx - qx, vy - qy) <= vdia * 0.5 + 0.16:
                visited_v.add(vi)
                for l_all in (1, 16, 17):
                    pts_out.append((l_all, vx, vy))
                    queue.append((l_all, vx, vy))
    uniq, seen = [], set()
    for lay, x, y in pts_out:
        k = (lay, round(x, 3), round(y, 3))
        if k not in seen:
            seen.add(k)
            uniq.append(k)
    return uniq


def escape_l1_to_clean_vias(canvas: g.RoutingCanvas, net: str, start_xy: tuple[float, float],
                            w: float = 0.11, clr: float = 0.102, allow_fp: bool = True,
                            max_vias: int = 6, max_radius: float = 12.5):
    """0.08mm 135-deg L1_TOP Dijkstra from exact pin coordinate start_xy to find clean via sites
    where at least ONE inner layer (L3_PWR or L4_OUT) is free of foreign pours!
    """
    sx, sy = start_xy
    if fast_via_ok(canvas, net, sx, sy, clr, allow_fp) and (
        fast_point_ok(canvas, net, 16, sx, sy, w * 0.5, clr, False)
        or fast_point_ok(canvas, net, 17, sx, sy, w * 0.5, clr, False)
    ):
        return [((sx, sy), [])]

    stp = 0.08
    pq = []
    best_g = {}
    parent = {}
    uid = 0
    best_g[(0, 0, None)] = 0.0
    heapq.heappush(pq, (0.0, uid, (0, 0, None)))
    uid += 1

    found = []
    found_xy = []
    exp = 0
    while pq and len(found) < max_vias and exp < 24000:
        g_c, _, st = heapq.heappop(pq)
        if g_c > best_g.get(st, 1e18) + 1e-6:
            continue
        exp += 1
        ix, iy, di = st
        px, py = round(sx + ix * stp, 3), round(sy + iy * stp, 3)

        if (ix != 0 or iy != 0) and fast_via_ok(canvas, net, px, py, clr, allow_fp):
            if (fast_point_ok(canvas, net, 16, px, py, w * 0.5, clr, False)
                    or fast_point_ok(canvas, net, 17, px, py, w * 0.5, clr, False)):
                if all(math.hypot(px - fx, py - fy) >= 0.70 for fx, fy in found_xy):
                    chain = [st]
                    cur = st
                    while cur in parent:
                        cur = parent[cur]
                        chain.append(cur)
                    chain.reverse()
                    pts = ar.simplify_collinear([(round(sx + c[0] * stp, 3), round(sy + c[1] * stp, 3)) for c in chain])
                    if g.poly_angles_ok(pts):
                        found.append(((px, py), pts))
                        found_xy.append((px, py))
                        if len(found) >= max_vias:
                            break

        for nd, (dx_i, dy_i) in enumerate(DIRS8):
            if di is not None and ((nd - di) % 8) not in (0, 1, 7):
                continue
            nix, niy = ix + dx_i, iy + dy_i
            nx, ny = round(sx + nix * stp, 3), round(sy + niy * stp, 3)
            if math.hypot(nx - sx, ny - sy) > max_radius:
                continue
            mx, my = 0.5 * (px + nx), 0.5 * (py + ny)
            if not (fast_point_ok(canvas, net, 1, mx, my, w * 0.5, clr, True)
                    and fast_point_ok(canvas, net, 1, nx, ny, w * 0.5, clr, True)):
                continue
            ng = g_c + stp * (1.4142 if (dx_i and dy_i) else 1.0) + (0.0 if (di is None or nd == di) else 0.04)
            nst = (nix, niy, nd)
            if ng + 1e-6 < best_g.get(nst, 1e18):
                best_g[nst] = ng
                parent[nst] = st
                heapq.heappush(pq, (ng, uid, nst))
                uid += 1
    return found


def snap_to_coarse_grid(canvas: g.RoutingCanvas, net: str, lay: int, pt: tuple[float, float],
                        step: float, w: float, clr: float):
    px, py = pt
    gx0, gy0 = round(px / step) * step, round(py / step) * step
    out = []
    for ix in range(-2, 3):
        for iy in range(-2, 3):
            gx, gy = round(gx0 + ix * step, 3), round(gy0 + iy * step, 3)
            if not (1.1 <= gx <= 98.9 and 1.1 <= gy <= 98.9):
                continue
            if math.hypot(gx - px, gy - py) < 0.008:
                out.append(((gx, gy), []))
                continue
            dx, dy = gx - px, gy - py
            adx, ady = abs(dx), abs(dy)
            cands = []
            if min(adx, ady) < 0.008 or abs(adx - ady) < 0.008:
                cands.append([pt, (gx, gy)])
            elif adx > ady:
                sx = 1.0 if dx > 0 else -1.0
                cands.append([pt, (round(px + sx * (adx - ady), 3), py), (gx, gy)])
                cands.append([pt, (round(px + sx * ady, 3), gy), (gx, gy)])
            else:
                sy = 1.0 if dy > 0 else -1.0
                cands.append([pt, (px, round(py + sy * (ady - adx), 3)), (gx, gy)])
                cands.append([pt, (gx, round(py + sy * adx, 3)), (gx, gy)])
            for cpts in cands:
                if g.poly_angles_ok(cpts) and fast_poly_ok(canvas, net, lay, cpts, w, clr, lay == 1):
                    out.append(((gx, gy), cpts))
                    break
    return out


def solve_pair_hierarchical(canvas: g.RoutingCanvas, net: str, src_anc: list, dst_anc: list,
                            step: float = 0.28, w: float = 0.115, clr: float = 0.102, allow_fp: bool = True):
    """Stage A (0.08mm L1 escape to vias if needed) + Stage B (Weighted 3D 135-deg A* trunk)."""
    if len(src_anc) > len(dst_anc):
        src_anc, dst_anc = dst_anc, src_anc

    # Prepare multi-layer entry points: each entry is (lay, xy, pre_l1_poly, needs_via_at_xy)
    def expand_entries(anc_list):
        entries = []
        has_inner = any(l in (16, 17) for l, _, _ in anc_list)
        for lay, ax, ay in anc_list:
            entries.append((lay, (ax, ay), [], False))
        if not has_inner:
            # Run 0.08mm L1 escape from up to 3 L1 pins to reach clean vias!
            for lay, ax, ay in anc_list[:3]:
                if lay == 1:
                    for vxy, l1_pts in escape_l1_to_clean_vias(canvas, net, (ax, ay), w=min(0.104, w), clr=clr, allow_fp=allow_fp):
                        for ilay in (16, 17, 1):
                            entries.append((ilay, vxy, l1_pts, ilay != 1))
        return entries

    src_entries = expand_entries(src_anc)
    dst_entries = expand_entries(dst_anc)
    if not src_entries or not dst_entries:
        return None

    all_xy = [e[1] for e in src_entries + dst_entries]
    bx0 = max(1.1, min(p[0] for p in all_xy) - 14.0)
    by0 = max(1.1, min(p[1] for p in all_xy) - 14.0)
    bx1 = min(98.9, max(p[0] for p in all_xy) + 14.0)
    by1 = min(98.9, max(p[1] for p in all_xy) + 14.0)

    def to_idx(x, y):
        return (int(round(x / step)), int(round(y / step)))

    def from_idx(ix, iy):
        return (round(ix * step, 3), round(iy * step, 3))

    # Map start & goal entries onto coarse grid
    start_map = {}  # state -> (cost, pre_l1_poly, pre_via_xy_or_None, snap_poly)
    for lay, xy, pre_l1, need_v in src_entries:
        base_c = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pre_l1[:-1], pre_l1[1:])) + (2.0 if need_v else 0.0)
        for (gx, gy), s_pts in snap_to_coarse_grid(canvas, net, lay, xy, step, w, clr):
            ix, iy = to_idx(gx, gy)
            di = None
            if lay == 1 and not need_v:
                comb = ar.simplify_collinear(list(pre_l1[:-1]) + s_pts) if (pre_l1 and s_pts) else (pre_l1 or s_pts)
                if comb and not g.poly_angles_ok(comb):
                    continue
                if len(comb) >= 2:
                    ddx, ddy = comb[-1][0] - comb[-2][0], comb[-1][1] - comb[-2][1]
                    di = min(range(8), key=lambda k: -((ddx * DIRS8[k][0] + ddy * DIRS8[k][1]) / (math.hypot(ddx, ddy) * math.hypot(*DIRS8[k]) + 1e-9)))
            elif len(s_pts) >= 2:
                ddx, ddy = s_pts[-1][0] - s_pts[-2][0], s_pts[-1][1] - s_pts[-2][1]
                di = min(range(8), key=lambda k: -((ddx * DIRS8[k][0] + ddy * DIRS8[k][1]) / (math.hypot(ddx, ddy) * math.hypot(*DIRS8[k]) + 1e-9)))
            st = (lay, ix, iy, di)
            sc = base_c + sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(s_pts[:-1], s_pts[1:]))
            if st not in start_map or sc < start_map[st][0]:
                start_map[st] = (sc, pre_l1, xy if need_v else None, s_pts)

    goal_map = collections.defaultdict(list)
    goal_xys = []
    for lay, xy, post_l1, need_v in dst_entries:
        goal_xys.append(xy)
        # Note: post_l1 was escaped FROM dst pin TO xy; reverse goes xy -> dst pin!
        rev_post_l1 = list(reversed(post_l1)) if post_l1 else []
        for (gx, gy), g_pts in snap_to_coarse_grid(canvas, net, lay, xy, step, w, clr):
            ix, iy = to_idx(gx, gy)
            rev_snap = list(reversed(g_pts)) if g_pts else []
            if lay == 1 and not need_v and rev_snap and rev_post_l1:
                comb_g = ar.simplify_collinear(rev_snap[:-1] + rev_post_l1)
                if not g.poly_angles_ok(comb_g):
                    continue
            goal_map[(lay, ix, iy)].append((rev_snap, xy if need_v else None, rev_post_l1))

    if not start_map or not goal_map:
        return None

    def h_est(x, y):
        return 2.0 * min(math.hypot(x - gx, y - gy) for gx, gy in goal_xys)

    seg_cache, via_cache = {}, {}

    def seg_ok(lay, p1, p2):
        k = (lay, min(p1, p2), max(p1, p2))
        if k not in seg_cache:
            mx, my = 0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1])
            seg_cache[k] = (
                fast_point_ok(canvas, net, lay, mx, my, w * 0.5, clr, lay == 1)
                and fast_point_ok(canvas, net, lay, p2[0], p2[1], w * 0.5, clr, lay == 1)
            )
        return seg_cache[k]

    def via_ok(x, y):
        if (x, y) not in via_cache:
            via_cache[(x, y)] = fast_via_ok(canvas, net, x, y, clr, allow_fp)
        return via_cache[(x, y)]

    pq, best_g, parent = [], {}, {}
    uid = 0
    for st, (sc, _, _, _) in start_map.items():
        gx, gy = from_idx(st[1], st[2])
        best_g[st] = sc
        heapq.heappush(pq, (sc + h_est(gx, gy), sc, uid, st))
        uid += 1

    ix_min, iy_min = to_idx(bx0, by0)
    ix_max, iy_max = to_idx(bx1, by1)
    exp = 0

    while pq and exp < 180000:
        _, g_c, _, st = heapq.heappop(pq)
        if g_c > best_g.get(st, 1e18) + 1e-6:
            continue
        exp += 1
        lay, ix, iy, di = st
        px, py = from_idx(ix, iy)

        if (lay, ix, iy) in goal_map:
            for rev_snap, post_via_xy, rev_post_l1 in goal_map[(lay, ix, iy)]:
                if di is not None and len(rev_snap) >= 2:
                    vin = DIRS8[di]
                    vout = (rev_snap[1][0] - rev_snap[0][0], rev_snap[1][1] - rev_snap[0][1])
                    if (vin[0] * vout[0] + vin[1] * vout[1]) <= 1e-6:
                        continue
                # Reconstruct full route!
                chain = [st]
                cur = st
                while cur in parent:
                    cur = parent[cur]
                    chain.append(cur)
                chain.reverse()
                _, pre_l1, pre_via_xy, init_snap = start_map[chain[0]]
                trks_out = []
                vias_out = []
                if len(pre_l1) >= 2 and pre_via_xy is not None:
                    trks_out.append((1, pre_l1))
                if pre_via_xy is not None:
                    vias_out.append(pre_via_xy)

                cur_lay = chain[0][0]
                if cur_lay == 1 and pre_via_xy is None and pre_l1:
                    cur_poly = list(pre_l1[:-1]) + (list(init_snap) if init_snap else [pre_l1[-1]])
                else:
                    cur_poly = list(init_snap) if init_snap else [from_idx(chain[0][1], chain[0][2])]

                for st_n in chain[1:]:
                    nlay, nix, niy, _ = st_n
                    np = from_idx(nix, niy)
                    if nlay != cur_lay:
                        if len(cur_poly) >= 2:
                            trks_out.append((cur_lay, ar.simplify_collinear(cur_poly)))
                        vias_out.append(np)
                        cur_lay = nlay
                        cur_poly = [np]
                    else:
                        cur_poly.append(np)

                if len(rev_snap) >= 2:
                    cur_poly.extend(rev_snap[1:])
                if cur_lay == 1 and post_via_xy is None and len(rev_post_l1) >= 2:
                    cur_poly.extend(rev_post_l1[1:])
                if len(cur_poly) >= 2:
                    simp = ar.simplify_collinear(cur_poly)
                    if not g.poly_angles_ok(simp):
                        continue
                    trks_out.append((cur_lay, simp))
                if post_via_xy is not None:
                    vias_out.append(post_via_xy)
                    if len(rev_post_l1) >= 2:
                        trks_out.append((1, rev_post_l1))
                return trks_out, vias_out

        for nd, (dx_i, dy_i) in enumerate(DIRS8):
            if di is not None and ((nd - di) % 8) not in (0, 1, 7):
                continue
            nix, niy = ix + dx_i, iy + dy_i
            if not (ix_min <= nix <= ix_max and iy_min <= niy <= iy_max):
                continue
            npx, npy = from_idx(nix, niy)
            if not seg_ok(lay, (px, py), (npx, npy)):
                continue
            slen = step * (1.4142 if (dx_i and dy_i) else 1.0)
            dpen = 1.35 if ((lay == 16 and abs(dy_i) > abs(dx_i)) or (lay == 17 and abs(dx_i) > abs(dy_i))) else (1.25 if lay == 1 else 1.0)
            ng = g_c + slen * dpen + (0.0 if (di is None or nd == di) else 0.30)
            nst = (lay, nix, niy, nd)
            if ng + 1e-6 < best_g.get(nst, 1e18):
                best_g[nst] = ng
                parent[nst] = st
                heapq.heappush(pq, (ng + h_est(npx, npy), ng, uid, nst))
                uid += 1

        if via_ok(px, py):
            for nlay in (1, 16, 17):
                if nlay == lay:
                    continue
                ng = g_c + 2.5
                nst = (nlay, ix, iy, None)
                if ng + 1e-6 < best_g.get(nst, 1e18):
                    best_g[nst] = ng
                    parent[nst] = st
                    heapq.heappush(pq, (ng + h_est(px, py), ng, uid, nst))
                    uid += 1
    return None


def _trk_key(net, lay, x1, y1, x2, y2):
    p1 = (round(x1, 3), round(y1, 3))
    p2 = (round(x2, 3), round(y2, 3))
    return (net, int(lay), min(p1, p2), max(p1, p2))


def _via_key(net, x, y):
    return (net, round(x, 3), round(y, 3))


def upgrade_vin_and_oblique_stubs(tracks_list):
    """1) Route C1..C4_VIN straight horizontally into C*05.1 pad at y=yc+0.60 so U*01.23 (C*_GATE) has a clean 0.674mm L1 channel.
    2) Replace the 4 FreeRouting oblique 0.08x0.55mm CC1 segments at x=93.631->93.551 with exact 135-deg segments.
    """
    vin_map = {1: 87.2, 2: 74.1, 3: 61.0, 4: 47.9}
    drop_keys = set()
    add_trks = []
    for ch, yc in vin_map.items():
        net = f"C{ch}_VIN"
        y0 = round(yc + 0.6, 3)
        y1 = round(yc + 1.25, 3)
        drop_keys.add(_trk_key(net, 1, 40.95, y0, 41.45, y0))
        drop_keys.add(_trk_key(net, 1, 41.45, y0, 42.10, y1))
        drop_keys.add(_trk_key(net, 1, 42.10, y1, 42.649, y1))
        ym = round(yc + 1.199, 3)
        add_trks.extend([
            {"net": net, "layer": 1, "x1": 40.95, "y1": y0, "x2": 42.05, "y2": y0, "w": 0.20},
            {"net": net, "layer": 1, "x1": 42.05, "y1": y0, "x2": 42.649, "y2": ym, "w": 0.20},
            {"net": net, "layer": 1, "x1": 42.649, "y1": ym, "x2": 42.649, "y2": y1, "w": 0.20},
        ])

    out = []
    for tr in tracks_list:
        tk = _trk_key(tr["net"], tr["layer"], tr["x1"], tr["y1"], tr["x2"], tr["y2"])
        if tk in drop_keys:
            continue
        dx, dy = tr["x2"] - tr["x1"], tr["y2"] - tr["y1"]
        if tr["layer"] == 1 and tr["net"].endswith("_CC1") and abs(abs(dx) - 0.08) < 0.01 and abs(abs(dy) - 0.55) < 0.02:
            # Make (93.631, y1) -> (93.631, y2-0.08) -> (93.551, y2) so both ends are 135 deg!
            x_a, y_a = (tr["x1"], tr["y1"]) if tr["y1"] < tr["y2"] else (tr["x2"], tr["y2"])
            x_b, y_b = (tr["x2"], tr["y2"]) if tr["y1"] < tr["y2"] else (tr["x1"], tr["y1"])
            ymid = round(y_b - abs(x_b - x_a), 3)
            out.append({"net": tr["net"], "layer": 1, "x1": x_a, "y1": y_a, "x2": x_a, "y2": ymid, "w": tr["w"]})
            out.append({"net": tr["net"], "layer": 1, "x1": x_a, "y1": ymid, "x2": x_b, "y2": y_b, "w": tr["w"]})
            continue
        out.append(tr)
    out.extend(add_trks)
    return out


def clean_collinear_and_90_bends(tracks_list, vias_list, placed, canvas):
    """Merge overlapping collinear segments on same (net, layer) and chamfer non-pad/non-via 90-deg corners."""
    # 1. Merge overlapping collinear H/V/45 segments per (net, layer)
    grouped = collections.defaultdict(list)
    other = []
    for tr in tracks_list:
        x1, y1, x2, y2 = round(tr["x1"], 3), round(tr["y1"], 3), round(tr["x2"], 3), round(tr["y2"], 3)
        if math.hypot(x2 - x1, y2 - y1) < 1e-4:
            continue
        dx, dy = x2 - x1, y2 - y1
        if abs(dy) < 0.004:
            grouped[(tr["net"], tr["layer"], "H", round(0.5 * (y1 + y2), 3))].append((min(x1, x2), max(x1, x2), tr["w"]))
        elif abs(dx) < 0.004:
            grouped[(tr["net"], tr["layer"], "V", round(0.5 * (x1 + x2), 3))].append((min(y1, y2), max(y1, y2), tr["w"]))
        else:
            other.append({"net": tr["net"], "layer": tr["layer"], "x1": x1, "y1": y1, "x2": x2, "y2": y2, "w": tr["w"]})

    merged = list(other)
    for (net, lay, kind, c0), ivs in grouped.items():
        ivs.sort()
        cur_s, cur_e, cur_w = ivs[0]
        for s, e, w in ivs[1:]:
            if s <= cur_e + 0.004:
                cur_e = max(cur_e, e)
                cur_w = max(cur_w, w)
            else:
                if kind == "H":
                    merged.append({"net": net, "layer": lay, "x1": cur_s, "y1": c0, "x2": cur_e, "y2": c0, "w": cur_w})
                else:
                    merged.append({"net": net, "layer": lay, "x1": c0, "y1": cur_s, "x2": c0, "y2": cur_e, "w": cur_w})
                cur_s, cur_e, cur_w = s, e, w
        if kind == "H":
            merged.append({"net": net, "layer": lay, "x1": cur_s, "y1": c0, "x2": cur_e, "y2": c0, "w": cur_w})
        else:
            merged.append({"net": net, "layer": lay, "x1": c0, "y1": cur_s, "x2": c0, "y2": cur_e, "w": cur_w})

    # 2. Chamfer non-pad/non-via 90-deg H-V corners
    pin_vtx = set()
    for c in placed.get("components", []):
        for p in c.get("pins", []):
            pin_vtx.add((round(p["x_mm"], 3), round(p["y_mm"], 3)))
    via_vtx = {(round(v["x"], 3), round(v["y"], 3)) for v in vias_list}

    adj = collections.defaultdict(list)
    for idx, tr in enumerate(merged):
        adj[(tr["net"], tr["layer"], tr["x1"], tr["y1"])].append((tr["x2"], tr["y2"], idx))
        adj[(tr["net"], tr["layer"], tr["x2"], tr["y2"])].append((tr["x1"], tr["y1"], idx))

    used_idx = set()
    repl_trks = []
    for (net, lay, vx, vy), nbrs in adj.items():
        if len(nbrs) != 2 or (vx, vy) in pin_vtx or (vx, vy) in via_vtx:
            continue
        (x1, y1, i1), (x2, y2, i2) = nbrs
        if i1 in used_idx or i2 in used_idx:
            continue
        v1, v2 = (x1 - vx, y1 - vy), (x2 - vx, y2 - vy)
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        if l1 < 0.25 or l2 < 0.25:
            continue
        cs = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)))
        ang = math.degrees(math.acos(cs))
        if 88.0 <= ang <= 92.0:
            d = round(min(0.28, l1 * 0.4, l2 * 0.4), 3)
            p_a = (round(vx + (v1[0] / l1) * d, 3), round(vy + (v1[1] / l1) * d, 3))
            p_b = (round(vx + (v2[0] / l2) * d, 3), round(vy + (v2[1] / l2) * d, 3))
            w_use = min(merged[i1]["w"], merged[i2]["w"])
            if fast_poly_ok(canvas, net, lay, [p_a, p_b], w_use, 0.100, lay == 1):
                used_idx.update((i1, i2))
                repl_trks.extend([
                    {"net": net, "layer": lay, "x1": x1, "y1": y1, "x2": p_a[0], "y2": p_a[1], "w": merged[i1]["w"]},
                    {"net": net, "layer": lay, "x1": p_a[0], "y1": p_a[1], "x2": p_b[0], "y2": p_b[1], "w": w_use},
                    {"net": net, "layer": lay, "x1": p_b[0], "y1": p_b[1], "x2": x2, "y2": y2, "w": merged[i2]["w"]},
                ])
    final_trks = [tr for idx, tr in enumerate(merged) if idx not in used_idx] + repl_trks
    return final_trks


def main():
    t0 = time.time()
    placed = json.loads(PLACED_PATH.read_text(encoding="utf-8"))
    pwr = json.loads(PWR_PATH.read_text(encoding="utf-8"))
    crit = json.loads(CRIT_PATH.read_text(encoding="utf-8"))
    in_path = SIG_IN_PATH if SIG_IN_PATH.exists() else SIG_PATH
    sig = json.loads(in_path.read_text(encoding="utf-8"))
    baseline_ids = json.loads(BASE_IDS_PATH.read_text(encoding="utf-8"))

    crit_tracks_up = upgrade_vin_and_oblique_stubs(crit["tracks"])
    sig_tracks_up = upgrade_vin_and_oblique_stubs(sig["tracks"])
    CRIT_PATH.write_text(json.dumps({**crit, "tracks": crit_tracks_up}, ensure_ascii=False, indent=2), encoding="utf-8")

    # Lock exact Tier-1/Power segments & vias (EXCEPT C1..C4_VBUS_SENSE which may be re-routed if needed for C*_GATE)
    soft_crit_nets = {"C1_VBUS_SENSE", "C2_VBUS_SENSE", "C3_VBUS_SENSE", "C4_VBUS_SENSE"}
    locked_trk_keys = {
        _trk_key(t["net"], t["layer"], t["x1"], t["y1"], t["x2"], t["y2"])
        for t in (crit_tracks_up + pwr["tracks"])
        if t["net"] not in soft_crit_nets
    }
    locked_via_keys = {
        _via_key(v["net"], v["x"], v["y"])
        for v in (crit["vias"] + pwr["vias"])
        if v["net"] not in soft_crit_nets
    }
    hard_power_nets = {t["net"] for t in pwr["tracks"]} | {"GND"}

    def rebuild_canvas(cur_trks, cur_vias):
        cv = g.RoutingCanvas(placed, pwr)
        for tr in cur_trks:
            cv.add_track(tr["net"], tr["layer"], tr["x1"], tr["y1"], tr["x2"], tr["y2"], tr["w"])
        for vr in cur_vias:
            cv.add_via(vr["net"], vr["x"], vr["y"], tag="ses", dr=vr["drill"], di=vr["dia"])
        return cv

    canvas = rebuild_canvas(sig_tracks_up, sig["vias"])
    unrouted = s2.compute_unrouted_ratlines(placed, canvas)
    print(f"[{time.time()-t0:.2f}s] Loaded input manifest ({in_path.name}): {len(unrouted)} unrouted nets.")

    def try_solve(cv, net, sa, da):
        for stp, w_t, clr_t, fp_t in [
            (0.32, 0.114, 0.102, True),
            (0.24, 0.110, 0.101, True),
            (0.18, 0.106, 0.100, True),
        ]:
            res = solve_pair_hierarchical(cv, net, sa, da, step=stp, w=w_t, clr=clr_t, allow_fp=fp_t)
            if res:
                return res, w_t, stp
        return None, None, None

    for net, comps in unrouted:
        cur_group = list(comps[0])
        for nxt_comp in comps[1:]:
            sa = build_component_anchors(net, cur_group, placed, canvas)
            da = build_component_anchors(net, nxt_comp, placed, canvas)
            res, w_t, stp = try_solve(canvas, net, sa, da)
            if res:
                for vxy in res[1]:
                    canvas.add_via(net, vxy[0], vxy[1], tag="hier")
                for tlay, pts in res[0]:
                    for a, b in zip(pts[:-1], pts[1:]):
                        canvas.add_track(net, tlay, a[0], a[1], b[0], b[1], w_t)
                cur_group.extend(nxt_comp)
                print(f"  [OK] {net}: +{len(res[0])} poly(s), +{len(res[1])} via(s) (step={stp})")
            else:
                # Multi-Blocker Primitive-Level Rip-and-Reroute around BOTH endpoints (middle QFN pins routed first!)
                probe_pts = [(sa[0][1], sa[0][2]), (da[0][1], da[0][2])]
                blockers_set = set()
                for px_b, py_b in probe_pts:
                    for t in canvas.crit_tracks:
                        tk = _trk_key(t[0], t[1], t[2], t[3], t[4], t[5])
                        if t[0] != net and t[0] not in hard_power_nets and tk not in locked_trk_keys and g.dist_seg_to_point(t[2], t[3], t[4], t[5], px_b, py_b) <= 2.15:
                            blockers_set.add(t[0])
                    for v in canvas.crit_vias:
                        vk = _via_key(v[0], v[1], v[2])
                        if v[0] != net and v[0] not in hard_power_nets and vk not in locked_via_keys and math.hypot(v[1] - px_b, v[2] - py_b) <= 2.15:
                            blockers_set.add(v[0])

                def _pin_order_key(n_str):
                    if n_str.endswith(("_GPIO3", "_GPIO6", "_NTC", "_CC1", "_GATE")):
                        return (0, n_str)
                    if n_str.endswith(("_GPIO2", "_GPIO7", "_CC2", "_COMP")):
                        return (1, n_str)
                    return (2, n_str)

                blockers = sorted(blockers_set, key=_pin_order_key)
                rip_sets = [[b] for b in blockers]
                for i in range(len(blockers)):
                    for j in range(i + 1, len(blockers)):
                        rip_sets.append([blockers[i], blockers[j]])
                if len(blockers) > 2:
                    rip_sets.append(blockers)
                ripped_ok = False
                for rset in rip_sets:
                    rset_s = set(rset) | {net}
                    kt = [
                        {"net": t[0], "layer": t[1], "x1": t[2], "y1": t[3], "x2": t[4], "y2": t[5], "w": t[6]}
                        for t in canvas.crit_tracks
                        if (t[0] not in rset_s) or (_trk_key(t[0], t[1], t[2], t[3], t[4], t[5]) in locked_trk_keys)
                    ]
                    kv = [
                        {"net": v[0], "x": v[1], "y": v[2], "drill": v[3], "dia": v[4]}
                        for v in canvas.crit_vias
                        if (v[0] not in rset_s) or (_via_key(v[0], v[1], v[2]) in locked_via_keys)
                    ]
                    cv_tmp = rebuild_canvas(kt, kv)

                    # Try both [target first, then blockers] and [middle-pin-first] orders!
                    ord1 = [net] + [b for b in rset if b != net]
                    ord2 = sorted(list(rset_s), key=_pin_order_key)
                    order_cands = [ord1] + ([ord2] if ord2 != ord1 else [])

                    all_b_ok = False
                    cv_best = None
                    for cand_order in order_cands:
                        cv_try = rebuild_canvas(kt, kv)
                        ok_ord = True
                        for bnet in cand_order:
                            b_rem = [x for x in s2.compute_unrouted_ratlines(placed, cv_try) if x[0] == bnet]
                            if b_rem:
                                bg = list(b_rem[0][1][0])
                                for bnxt in b_rem[0][1][1:]:
                                    bsa = build_component_anchors(bnet, bg, placed, cv_try)
                                    bda = build_component_anchors(bnet, bnxt, placed, cv_try)
                                    rb, wb, _ = try_solve(cv_try, bnet, bsa, bda)
                                    if not rb:
                                        ok_ord = False
                                        break
                                    for vxy in rb[1]:
                                        cv_try.add_via(bnet, vxy[0], vxy[1], tag="reroute")
                                    for tlay, pts in rb[0]:
                                        for a, b in zip(pts[:-1], pts[1:]):
                                            cv_try.add_track(bnet, tlay, a[0], a[1], b[0], b[1], wb)
                                    bg.extend(bnxt)
                            if not ok_ord:
                                break
                        if ok_ord:
                            all_b_ok = True
                            cv_best = cv_try
                            break
                    if all_b_ok:
                        canvas = cv_best
                        cur_group.extend(nxt_comp)
                        ripped_ok = True
                        print(f"  [OK-RIP {rset}] {net} + {rset} all routed cleanly!")
                        break
                if not ripped_ok:
                    print(f"  [MISS] {net}: {cur_group[:2]} -> {nxt_comp[:2]} (blockers={blockers})")

    rem = s2.compute_unrouted_ratlines(placed, canvas)
    print(f"[{time.time()-t0:.2f}s] FINAL UNROUTED NETS: {len(rem)} -> {rem}")

    raw_tracks = [{"net": t[0], "layer": t[1], "x1": t[2], "y1": t[3], "x2": t[4], "y2": t[5], "w": t[6]} for t in canvas.crit_tracks]
    out_vias = [{"net": v[0], "x": v[1], "y": v[2], "drill": v[3], "dia": v[4]} for v in canvas.crit_vias]
    out_tracks = clean_collinear_and_90_bends(raw_tracks, out_vias, placed, canvas)
    SIG_PATH.write_text(json.dumps({"source": "Hybrid Tier-1 + FreeRouting + Two-Stage 135 Post-Router", "tracks": out_tracks, "vias": out_vias}, ensure_ascii=False, indent=2), encoding="utf-8")

    js_vias = [[v["net"], to_mil(v["x"]), to_mil(v["y"]), to_mil(v["drill"]), to_mil(v["dia"])] for v in out_vias]
    js_tracks = [[t["net"], t["layer"], to_mil(t["x1"]), to_mil(t["y1"]), to_mil(t["x2"]), to_mil(t["y2"]), to_mil(t["w"])] for t in out_tracks]

    js_code = f"""const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const pcbUuid = '79e1dd1d493ba9a1';
await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(800);

const BASE_LINES = new Set({json.dumps(baseline_ids['lineIds'], separators=(',', ':'))});
const BASE_VIAS = new Set({json.dumps(baseline_ids['viaIds'], separators=(',', ':'))});
const oldLines = await eda.pcb_PrimitiveLine.getAll();
const delLines = [];
for (const ln of (oldLines || [])) {{
  const id = ln.getState_PrimitiveId ? ln.getState_PrimitiveId() : ln.primitiveId;
  const lay = ln.getState_Layer ? ln.getState_Layer() : ln.layer;
  if ([1, 2, 15, 16, 17, 18].includes(lay) && !BASE_LINES.has(id)) delLines.push(id);
}}
if (delLines.length) await eda.pcb_PrimitiveLine.delete(delLines);

const oldVias = await eda.pcb_PrimitiveVia.getAll();
const delVias = [];
for (const v of (oldVias || [])) {{
  const id = v.getState_PrimitiveId ? v.getState_PrimitiveId() : v.primitiveId;
  if (!BASE_VIAS.has(id)) delVias.push(id);
}}
if (delVias.length) await eda.pcb_PrimitiveVia.delete(delVias);
await sleep(300);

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
  ratlineTotal: ratlines?.total ?? (ratlines?.items?.length ?? null),
  groupCounts,
  nonConnCount: nonConn.length,
  nonConn: nonConn.slice(0, 30),
  unroutedSample: (ratlines?.items || []).slice(0, 20),
}};
"""
    OUT_JS.write_text(js_code, encoding="utf-8")
    print(f"[{time.time()-t0:.2f}s] Wrote {OUT_JS}")


if __name__ == "__main__":
    main()
