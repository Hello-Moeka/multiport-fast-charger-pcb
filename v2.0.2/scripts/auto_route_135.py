"""Fast Octilinear (135-deg obtuse-only) A* Pathfinder + Channel Y-Shift Cloner for PCB2 v2.

Features:
- Strictly enforces 45-deg direction transitions (135-deg interior obtuse angles; 0 acute, 0 90-deg).
- Heavy bend penalty eliminates staircase artifacts -> straight trunks + clean 45-deg doglegs.
- Exact continuous `RoutingCanvas.poly_clear_reason` check on start/end pad-snap stubs and simplified polyline.
- Includes automatic clean-via + L1 fanout finder (`find_via_and_l1_stub`) and channel ΔY cloner (`clone_slice_dy`).
"""
import heapq
import math
import re
from typing import List, Optional, Set, Tuple

DIRS_8 = [
    (1, 0, 1.0),
    (1, 1, math.sqrt(2.0)),
    (0, 1, 1.0),
    (-1, 1, math.sqrt(2.0)),
    (-1, 0, 1.0),
    (-1, -1, math.sqrt(2.0)),
    (0, -1, 1.0),
    (1, -1, math.sqrt(2.0)),
]


def simplify_collinear(pts: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    if len(pts) <= 2:
        return pts
    out = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) < 1e-4:
            continue
        if len(out) >= 2:
            ax, ay = out[-2]
            bx, by = out[-1]
            cx, cy = p
            v1x, v1y = bx - ax, by - ay
            v2x, v2y = cx - bx, cy - by
            l1 = math.hypot(v1x, v1y)
            l2 = math.hypot(v2x, v2y)
            if l1 > 1e-5 and l2 > 1e-5:
                cross = abs(v1x * v2y - v1y * v2x) / (l1 * l2)
                dot = (v1x * v2x + v1y * v2y) / (l1 * l2)
                if cross < 1e-3 and dot > 0.99:
                    out[-1] = p
                    continue
        out.append(p)
    return out


def oct_snap_stub(p_exact: Tuple[float, float], p_grid: Tuple[float, float], g_mod) -> List[Tuple[float, float]]:
    """Connect exact pin/via coordinate `p_exact` to grid node `p_grid` using 1-2 octilinear segments."""
    ex, ey = round(p_exact[0], 3), round(p_exact[1], 3)
    gx, gy = round(p_grid[0], 3), round(p_grid[1], 3)
    dx, dy = gx - ex, gy - ey
    adx, ady = abs(dx), abs(dy)
    if math.hypot(dx, dy) < 0.02:
        return [(ex, ey)]
    if adx < 0.01 or ady < 0.01 or abs(adx - ady) < 0.01:
        return [(ex, ey), (gx, gy)]
    if adx > ady:
        mx = round(ex + math.copysign(adx - ady, dx), 3)
        return [(ex, ey), (mx, ey), (gx, gy)]
    my = round(ey + math.copysign(ady - adx, dy), 3)
    return [(ex, ey), (ex, my), (gx, gy)]


def route_1layer_135(
    canvas,
    g_mod,
    net: str,
    layer: int,
    start_xy: Tuple[float, float],
    goal_xy: Tuple[float, float],
    w: float,
    step: float = 0.25,
    margin: float = 4.5,
    bbox: Optional[Tuple[float, float, float, float]] = None,
    bend_penalty: float = 2.60,
    max_bends: int = 12,
    max_expansions: int = 55000,
    forbid_rects: Optional[list] = None,
    emi_isolate: bool = False,
    allow_in_pour: bool = False,
    clr_pad: float = 0.160,
    clr_trk: float = 0.140,
    exclude_nets: Optional[Set[str]] = None,
    pre_stub: Optional[List[Tuple[float, float]]] = None,
) -> Optional[List[Tuple[float, float]]]:
    """Octilinear 135-deg A* between exact `start_xy` and `goal_xy` on `layer`."""
    if pre_stub and len(pre_stub) >= 2:
        start_xy = pre_stub[-1]
    sx, sy = start_xy
    gx, gy = goal_xy
    if bbox is None:
        x0 = max(1.2, min(sx, gx) - margin)
        x1 = min(98.8, max(sx, gx) + margin)
        y0 = max(1.2, min(sy, gy) - margin)
        y1 = min(98.8, max(sy, gy) + margin)
    else:
        x0, y0, x1, y1 = bbox

    ox = round(math.floor(x0 / step) * step, 4)
    oy = round(math.floor(y0 / step) * step, 4)
    nx = int(round((x1 - ox) / step)) + 1
    ny = int(round((y1 - oy) / step)) + 1

    def to_xy(ix: int, iy: int) -> Tuple[float, float]:
        return (round(ox + ix * step, 3), round(oy + iy * step, 3))

    s_ix = int(round((sx - ox) / step))
    s_iy = int(round((sy - oy) / step))
    g_ix = int(round((gx - ox) / step))
    g_iy = int(round((gy - oy) / step))

    chk_kw = dict(
        forbid_rects=forbid_rects,
        emi_isolate=emi_isolate,
        allow_in_pour=allow_in_pour,
        clr_pad=clr_pad,
        clr_trk=clr_trk,
        exclude_nets=exclude_nets,
    )

    if not pre_stub:
        for diag_first in (False, True):
            for chf in (0.14, 0.06, 0.0):
                fast_pts = g_mod.build_oct_135([start_xy, goal_xy], diag_first=diag_first, chamfer=chf)
                if g_mod.poly_angles_ok(fast_pts) and canvas.poly_clear_reason(net, layer, fast_pts, w, **chk_kw) is None:
                    return fast_pts

    start_anchors = []
    for di in (-2, -1, 0, 1, 2):
        for dj in (-2, -1, 0, 1, 2):
            ix, iy = s_ix + di, s_iy + dj
            if 0 <= ix < nx and 0 <= iy < ny:
                pxy = to_xy(ix, iy)
                for raw_stub in (
                    oct_snap_stub(start_xy, pxy, g_mod),
                    g_mod.build_oct_135([start_xy, pxy], diag_first=True, chamfer=0.05),
                    g_mod.build_oct_135([start_xy, pxy], diag_first=False, chamfer=0.05),
                ):
                    stub = simplify_collinear(list(pre_stub[:-1]) + list(raw_stub)) if pre_stub else raw_stub
                    if g_mod.poly_angles_ok(stub) and canvas.poly_clear_reason(net, layer, stub, w, **chk_kw) is None:
                        start_anchors.append((ix, iy, stub))
                        break

    goal_anchors = {}
    for di in (-2, -1, 0, 1, 2):
        for dj in (-2, -1, 0, 1, 2):
            ix, iy = g_ix + di, g_iy + dj
            if 0 <= ix < nx and 0 <= iy < ny:
                pxy = to_xy(ix, iy)
                for stub in (
                    oct_snap_stub(pxy, goal_xy, g_mod),
                    g_mod.build_oct_135([pxy, goal_xy], diag_first=True, chamfer=0.05),
                    g_mod.build_oct_135([pxy, goal_xy], diag_first=False, chamfer=0.05),
                ):
                    if g_mod.poly_angles_ok(stub) and canvas.poly_clear_reason(net, layer, stub, w, **chk_kw) is None:
                        goal_anchors[(ix, iy)] = stub
                        break

    if not start_anchors or not goal_anchors:
        return None

    edge_cache = {}

    def edge_ok(ix1: int, iy1: int, ix2: int, iy2: int) -> bool:
        key = (ix1, iy1, ix2, iy2) if (ix1, iy1) < (ix2, iy2) else (ix2, iy2, ix1, iy1)
        res = edge_cache.get(key)
        if res is None:
            p1 = to_xy(ix1, iy1)
            p2 = to_xy(ix2, iy2)
            res = canvas.poly_clear_reason(net, layer, [p1, p2], w, **chk_kw) is None
            edge_cache[key] = res
        return res

    def octile_h(ix: int, iy: int) -> float:
        dx = abs(ix - g_ix)
        dy = abs(iy - g_iy)
        return step * (max(dx, dy) + (math.sqrt(2.0) - 1.0) * min(dx, dy))

    pq = []
    best_g = {}
    parent = {}
    uid = 0

    for ix, iy, stub in start_anchors:
        init_dirs = list(range(8))
        if len(stub) >= 2:
            vx, vy = stub[-1][0] - stub[-2][0], stub[-1][1] - stub[-2][1]
            l1 = math.hypot(vx, vy)
            if l1 > 1e-5:
                init_dirs = [
                    d_idx for d_idx, (ddx, ddy, _) in enumerate(DIRS_8)
                    if (vx * ddx + vy * ddy) / (l1 * math.hypot(ddx, ddy)) >= 0.68
                ]
        base_cost = g_mod.poly_length(stub)
        for d in init_dirs:
            st = (ix, iy, d, 0)
            if base_cost < best_g.get(st, 1e18):
                best_g[st] = base_cost
                parent[st] = (None, stub)
                uid += 1
                heapq.heappush(pq, (base_cost + octile_h(ix, iy), base_cost, uid, st))

    expansions = 0
    while pq and expansions < max_expansions:
        f_cost, g_cost, _, st = heapq.heappop(pq)
        if g_cost > best_g.get(st, 1e18) + 1e-6:
            continue
        ix, iy, d, nb = st
        expansions += 1

        if (ix, iy) in goal_anchors:
            end_stub = goal_anchors[(ix, iy)]
            chain = []
            cur = st
            start_stub = None
            while cur is not None:
                prev_st, s_stub = parent[cur]
                chain.append(to_xy(cur[0], cur[1]))
                if prev_st is None:
                    start_stub = s_stub
                cur = prev_st
            chain.reverse()
            full_pts = simplify_collinear(list(start_stub[:-1]) + chain + list(end_stub[1:]))
            if (
                len(full_pts) - 1 <= max_bends + 4
                and g_mod.poly_angles_ok(full_pts)
                and canvas.poly_clear_reason(net, layer, full_pts, w, **chk_kw) is None
            ):
                return full_pts

        for nd in (d, (d + 1) % 8, (d - 1) % 8):
            n_bends = nb if nd == d else nb + 1
            if n_bends > max_bends:
                continue
            ddx, ddy, mult = DIRS_8[nd]
            nix, niy = ix + ddx, iy + ddy
            if not (0 <= nix < nx and 0 <= niy < ny):
                continue
            if not edge_ok(ix, iy, nix, niy):
                continue
            turn_pen = 0.0 if nd == d else bend_penalty
            ng = g_cost + step * mult + turn_pen
            nst = (nix, niy, nd, n_bends)
            if ng + 1e-6 < best_g.get(nst, 1e18):
                best_g[nst] = ng
                parent[nst] = (st, None)
                uid += 1
                heapq.heappush(pq, (ng + octile_h(nix, niy), ng, uid, nst))

    return None


def find_via_and_l1_stub(
    canvas,
    g_mod,
    net: str,
    pin_xy: Tuple[float, float],
    search_box: Tuple[float, float, float, float],
    pref_xy: Optional[Tuple[float, float]] = None,
    w_l1: float = 0.13,
    via_step: float = 0.22,
    l1_step: float = 0.15,
    allow_in_foreign_pour: bool = True,
    emi_isolate: bool = True,
    clr_pad: float = 0.145,
    forbid_rects: Optional[list] = None,
    pre_stub: Optional[List[Tuple[float, float]]] = None,
) -> Optional[Tuple[Tuple[float, float], List[Tuple[float, float]]]]:
    """Find a DRC-clean via inside `search_box` and a clean 135-deg L1_TOP stub from `pin_xy` to that via."""
    x0, y0, x1, y1 = search_box
    px, py = pref_xy if pref_xy is not None else pin_xy
    cands = []
    nx = max(1, int(round((x1 - x0) / via_step)))
    ny = max(1, int(round((y1 - y0) / via_step)))
    for i in range(nx + 1):
        vx = round(x0 + i * via_step, 3)
        for j in range(ny + 1):
            vy = round(y0 + j * via_step, 3)
            if canvas.via_clear(net, vx, vy, emi_isolate=emi_isolate, allow_in_foreign_pour=allow_in_foreign_pour):
                cands.append((math.hypot(vx - px, vy - py), vx, vy))
    cands.sort()
    bbox_l1 = (min(x0, pin_xy[0]) - 1.2, min(y0, pin_xy[1]) - 1.2, max(x1, pin_xy[0]) + 1.2, max(y1, pin_xy[1]) + 1.2)
    for _, vx, vy in cands[:45]:
        if math.hypot(vx - pin_xy[0], vy - pin_xy[1]) < 0.04:
            return ((vx, vy), [pin_xy])
        pts = route_1layer_135(
            canvas, g_mod, net, g_mod.L1_TOP, pin_xy, (vx, vy), w_l1,
            step=l1_step, bbox=bbox_l1, bend_penalty=1.8, max_bends=5, max_expansions=8000,
            forbid_rects=forbid_rects, emi_isolate=emi_isolate, clr_pad=clr_pad, pre_stub=pre_stub,
        )
        if pts is not None:
            return ((vx, vy), pts)
    return None


def clone_slice_dy(
    canvas,
    src_prefix: str,
    dst_prefix: str,
    dy: float,
    tracks_slice: list,
    vias_slice: list,
    forbid_rects: Optional[list] = None,
    verify: bool = True,
):
    """Clone solved channel tracks & vias by vertical shift `dy` (e.g. -13.1*m for C, -17.0*m for A)."""
    pat = re.compile(rf"^{re.escape(src_prefix)}(_|$)")

    def map_net(n: str) -> str:
        if n == "GND":
            return "GND"
        return pat.sub(f"{dst_prefix}\\1", n)

    cloned_vias = []
    for net, vx, vy, dr, di, tag in vias_slice:
        nnet = map_net(net)
        ny = round(vy + dy, 3)
        cloned_vias.append((nnet, vx, ny, dr, di, tag))

    cloned_tracks = []
    for net, lay, x1, y1, x2, y2, w in tracks_slice:
        nnet = map_net(net)
        ny1, ny2 = round(y1 + dy, 3), round(y2 + dy, 3)
        cloned_tracks.append((nnet, lay, x1, ny1, x2, ny2, w))

    if verify:
        for nnet, lay, x1, ny1, x2, ny2, w in cloned_tracks:
            # Skip cross-coupled diff pair exclusion only if same pair
            excl = None
            if nnet.endswith("_DP"):
                excl = {nnet[:-3] + "_DM"}
            elif nnet.endswith("_DM"):
                excl = {nnet[:-3] + "_DP"}
            r = canvas.seg_clear_reason(
                nnet, lay, x1, ny1, x2, ny2, w,
                clr_pad=0.127, clr_trk=0.125, exclude_nets=excl,
                allow_in_pour=(nnet.endswith("_VBUS") and lay == 17),
            )
            assert r is None, f"Clone track {nnet} L{lay} ({x1},{ny1})->({x2},{ny2}) blocked: {r}"

    for nnet, vx, ny, dr, di, tag in cloned_vias:
        canvas.add_via(nnet, vx, ny, tag=tag, dr=dr, di=di)
    for nnet, lay, x1, ny1, x2, ny2, w in cloned_tracks:
        canvas.add_track(nnet, lay, x1, ny1, x2, ny2, w)
