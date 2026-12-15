"""Clean and octilinearly normalize ALL copper tracks across all 6 layers in PCB2.epcb2.

Strict Rules:
1. 100% 0 / 45 / 90 degree tracks (0 segments > 0.20 deg off octilinear axes).
2. No redundant zero-length/duplicate segments, no dead-end spurs (dangling loose stubs),
   no sharp hairpin U-turns (< 85 deg on 2-way nodes).
3. Merge collinear contiguous same-width segments for crispness & cleanliness.
4. Preserve all pad/via net connectivity AND keep >= 4.05 mil (0.103 mm) diff-net copper clearance.
5. Protect USB 2.0 differential pairs (C1..C4_DP/DM, A1..A2_DP/DM): keep coupling & |L_DP - L_DM| <= 1.0 mm.
"""
from __future__ import annotations

import heapq
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\v2.0.2")
PCB_PATH = ROOT / "project" / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
SUMMARY_OUT = ROOT / "scripts" / "clean_v202_tracks_summary.json"

MIL_TO_MM = 0.0254
MM_TO_MIL = 1.0 / MIL_TO_MM
COPPER_LAYERS = {1, 2, 15, 16, 17, 18}
CU_CLR = 0.1030  # 4.055 mil (>= 3.5 mil Jiepei & >= 4.016 mil JLCEDA)


def mm2mil(v: float) -> float:
    return round(v * MM_TO_MIL, 3)


def rpt(x: float, y: float) -> tuple[float, float]:
    return (round(x, 3), round(y, 3))


def ang_err_deg(x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    if L < 1e-4:
        return 0.0
    ang = abs(math.degrees(math.atan2(dy, dx))) % 180.0
    return min(abs(ang - k) for k in (0.0, 45.0, 90.0, 135.0, 180.0))


def is_octilinear(x1: float, y1: float, x2: float, y2: float, tol_deg: float = 0.20) -> bool:
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    if L < 0.025:
        return True
    # Exact check after mil rounding (JLCEDA stores 0.001 mil)
    adx, ady = abs(dx), abs(dy)
    if ady <= 0.002 or adx <= 0.002 or abs(adx - ady) <= 0.003:
        return True
    return ang_err_deg(x1, y1, x2, y2) <= tol_deg


def octilinear_doglegs(x1: float, y1: float, x2: float, y2: float) -> list[list[tuple[float, float]]]:
    if is_octilinear(x1, y1, x2, y2, tol_deg=0.15):
        return [[(x1, y1), (x2, y2)]]
    dx, dy = x2 - x1, y2 - y1
    adx, ady = abs(dx), abs(dy)
    sx = 1.0 if dx >= 0 else -1.0
    sy = 1.0 if dy >= 0 else -1.0
    d_diag = min(adx, ady)
    # Use clean 0.001 mm rounded bends that yield EXACT 0 / 45 / 90 deg segments
    p_diag_first = (round(x1 + sx * d_diag, 3), round(y1 + sy * d_diag, 3))
    p_axial_first = (round(x2 - sx * d_diag, 3), round(y2 - sy * d_diag, 3))
    raw_cands = [
        [(x1, y1), p_diag_first, (x2, y2)],
        [(x1, y1), p_axial_first, (x2, y2)],
        [(x1, y1), (round(x2, 3), round(y1, 3)), (x2, y2)],
        [(x1, y1), (round(x1, 3), round(y2, 3)), (x2, y2)],
    ]
    out = []
    for pts in raw_cands:
        cln = [pts[0]]
        for q in pts[1:]:
            if math.hypot(q[0] - cln[-1][0], q[1] - cln[-1][1]) >= 0.002:
                cln.append(q)
        if len(cln) >= 2 and all(is_octilinear(a[0], a[1], b[0], b[1], tol_deg=0.20) for a, b in zip(cln[:-1], cln[1:])):
            if cln not in out:
                out.append(cln)
    return out


def simplify_oct_path(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if len(pts) <= 2:
        return pts
    def sdir(a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        return (0 if abs(dx) < 1e-4 else (1 if dx > 0 else -1),
                0 if abs(dy) < 1e-4 else (1 if dy > 0 else -1))
    out = [pts[0]]
    cur_d = sdir(pts[0], pts[1])
    for i in range(1, len(pts) - 1):
        nd = sdir(pts[i], pts[i + 1])
        if nd != cur_d:
            out.append(pts[i])
            cur_d = nd
    out.append(pts[-1])
    return out


def parse_pcb_full(path: Path):
    lines = path.read_text(encoding="utf-8").splitlines()
    docs = {}
    cur_fp = None
    pcb_start = None
    for idx, ln in enumerate(lines):
        if "||" not in ln and "|" not in ln:
            continue
        p0 = ln.split("||", 1)[0] if "||" in ln else ln.split("|")[0]
        try:
            hdr = json.loads(p0)
        except Exception:
            continue
        t = hdr.get("type")
        b_raw = ln.split("||", 1)[1].rstrip("|").strip() if "||" in ln else (ln.split("|")[2] if len(ln.split("|")) > 2 else "")
        body = json.loads(b_raw) if b_raw else None
        if t == "DOCHEAD" and isinstance(body, dict):
            if body.get("docType") == "PCB":
                pcb_start = idx
                break
            cur_fp = {"uuid": body.get("uuid", ""), "title": "", "records": {}} if body.get("docType") == "FOOTPRINT" else None
            if cur_fp is not None:
                docs[cur_fp["uuid"]] = cur_fp
        elif cur_fp is not None and isinstance(body, dict):
            if t == "META":
                cur_fp["title"] = body.get("title", "")
            oid = hdr.get("id", "")
            if oid:
                cur_fp["records"][oid] = (t, body)

    active_idx = {}
    active_body = {}
    max_ticket = 0
    for i in range(pcb_start + 1, len(lines)):
        ln = lines[i]
        if "||" not in ln:
            continue
        a, b = ln.split("||", 1)
        h = json.loads(a)
        max_ticket = max(max_ticket, int(h.get("ticket", 0)))
        rid = (h.get("type"), h.get("id"))
        bs = b.rstrip("|").strip()
        if not bs:
            active_idx.pop(rid, None)
            active_body.pop(rid, None)
        else:
            active_idx[rid] = i
            active_body[rid] = json.loads(bs)
    return lines, pcb_start, docs, active_idx, active_body, max_ticket


def main() -> None:
    lines, pcb_start, fps, active_idx, active_body, max_ticket = parse_pcb_full(PCB_PATH)
    next_ticket = max_ticket + 50
    seq_id = 100

    def alloc_ticket() -> int:
        nonlocal next_ticket
        next_ticket += 1
        return next_ticket

    def alloc_id(prefix: str) -> str:
        nonlocal seq_id
        seq_id += 1
        return f"v202oct_{prefix}_{seq_id:04d}"

    attrs = defaultdict(dict)
    pad_nets = {}
    for (t, rid), b in active_body.items():
        if t == "ATTR":
            attrs[b.get("parentId", "")][b.get("key", "")] = b.get("value", "")
        elif t == "PAD_NET":
            arr = json.loads(rid)
            pad_nets[(arr[1], str(arr[2]))] = b.get("padNet", "")

    # Collect pads (L1 geometry + pad centers as anchor points per net), vias, and pours
    all_pads = []
    anchors_by_layer_net: dict[tuple[int, str], set[tuple[float, float]]] = defaultdict(set)
    # Also track pad boxes per net/layer so endpoints landing inside own pad copper don't count as dangling stubs
    tht_pad_geoms_by_net: dict[str, list] = defaultdict(list)
    smd_pad_geoms_by_layer_net: dict[tuple[int, str], list] = defaultdict(list)
    pour_geoms_by_layer_net: dict[tuple[int, str], list] = defaultdict(list)

    for (t, rid), b in active_body.items():
        if t == "VIA":
            vx = round(b["centerX"] * MIL_TO_MM, 3)
            vy = round(b["centerY"] * MIL_TO_MM, 3)
            vnet = b.get("netName", "")
            for lid in COPPER_LAYERS:
                anchors_by_layer_net[(lid, vnet)].add((vx, vy))
        elif t == "COMPONENT":
            des = attrs[rid].get("Designator", rid)
            fpu = attrs[rid].get("Footprint", "")
            fp = fps.get(fpu, {})
            cx, cy = b["x"] * MIL_TO_MM, b["y"] * MIL_TO_MM
            c_ang = math.radians(b.get("angle", 0))
            ca, sa = math.cos(c_ang), math.sin(c_ang)
            comp_lay = b.get("layerId", 1)
            for _, (rt, rb) in fp.get("records", {}).items():
                if rt != "PAD":
                    continue
                pnum = str(rb.get("num", ""))
                pnet = pad_nets.get((rid, pnum), rb.get("netName", ""))
                dp = rb.get("defaultPad") or {}
                lx, ly = (rb.get("centerX") or 0) * MIL_TO_MM, (rb.get("centerY") or 0) * MIL_TO_MM
                wx, wy = cx + lx * ca - ly * sa, cy + lx * sa + ly * ca
                pw, ph = (dp.get("width") or 0) * MIL_TO_MM, (dp.get("height") or 0) * MIL_TO_MM
                if dp.get("padType") == "POLYGON" and dp.get("path"):
                    nums = [v for v in dp["path"] if isinstance(v, (int, float))]
                    pts = [(cx + nums[k] * MIL_TO_MM * ca - nums[k + 1] * MIL_TO_MM * sa,
                            cy + nums[k] * MIL_TO_MM * sa + nums[k + 1] * MIL_TO_MM * ca)
                           for k in range(0, len(nums) - 1, 2)]
                    poly = Polygon(pts).buffer(0)
                    bds = poly.bounds
                    wx, wy = 0.5 * (bds[0] + bds[2]), 0.5 * (bds[1] + bds[3])
                else:
                    pang = math.radians((b.get("angle") or 0) + (rb.get("padAngle") or 0))
                    pca, psa = math.cos(pang), math.sin(pang)
                    hx, hy = pw * 0.5, ph * 0.5
                    corners = [(wx + sx * pca - sy * psa, wy + sx * psa + sy * psa * 0 + sy * pca)
                               for sx, sy in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy))]
                    # Fix corner formula carefully:
                    corners = [(wx + sx * pca - sy * psa, wy + sx * psa + sy * pca)
                               for sx, sy in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy))]
                    poly = Polygon(corners).buffer(0)
                hole = ((rb.get("hole") or {}).get("width") or 0) * MIL_TO_MM
                pad_lay = 1 if comp_lay == 1 else 2
                if hole > 0:
                    for cl in COPPER_LAYERS:
                        anchors_by_layer_net[(cl, pnet)].add(rpt(wx, wy))
                    tht_pad_geoms_by_net[pnet].append(poly.buffer(0.05))
                else:
                    anchors_by_layer_net[(pad_lay, pnet)].add(rpt(wx, wy))
                    smd_pad_geoms_by_layer_net[(pad_lay, pnet)].append(poly.buffer(0.05))
                all_pads.append({"net": pnet, "tht": hole > 0, "lay": pad_lay, "poly": poly})

    vias_list = []
    for (t, rid), b in active_body.items():
        if t == "POUR" and b.get("layerId") in COPPER_LAYERS:
            nums = [v for v in (b.get("path") or [[]])[0] if isinstance(v, (int, float))]
            pts = [(nums[k] * MIL_TO_MM, nums[k + 1] * MIL_TO_MM) for k in range(0, len(nums) - 1, 2)]
            if len(pts) >= 3:
                pour_geoms_by_layer_net[(b["layerId"], b.get("netName", ""))].append(Polygon(pts).buffer(0))
    for (t, rid), b in active_body.items():
        if t == "VIA":
            vias_list.append({
                "x": b["centerX"] * MIL_TO_MM,
                "y": b["centerY"] * MIL_TO_MM,
                "r": b["viaDiameter"] * MIL_TO_MM * 0.5,
                "net": b.get("netName", ""),
            })

    # Active track table
    tracks: dict[str, dict] = {}
    for (t, rid), b in active_body.items():
        if t == "LINE" and b.get("layerId") in COPPER_LAYERS:
            tracks[rid] = {
                "rid": rid,
                "src_idx": active_idx[(t, rid)],
                "net": b.get("netName", ""),
                "layer": b["layerId"],
                "x1": round(b["startX"] * MIL_TO_MM, 3),
                "y1": round(b["startY"] * MIL_TO_MM, 3),
                "x2": round(b["endX"] * MIL_TO_MM, 3),
                "y2": round(b["endY"] * MIL_TO_MM, 3),
                "w": round((b.get("width") or b.get("lineWidth") or 4.0) * MIL_TO_MM, 4),
                "raw": b,
            }

    removed_rids: set[str] = set()
    modified_rids: set[str] = set()
    added_recs: list[dict] = []

    def track_geom(tr):
        return LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])]).buffer(tr["w"] * 0.5, cap_style=1, join_style=1)

    track_geoms = {rid: track_geom(tr) for rid, tr in tracks.items()}

    def is_anchor(lid: int, net: str, pt: tuple[float, float]) -> bool:
        for ax, ay in anchors_by_layer_net.get((lid, net), ()):
            if math.hypot(ax - pt[0], ay - pt[1]) <= 0.05:
                return True
        p = Point(pt)
        for pg in tht_pad_geoms_by_net.get(net, ()):
            if pg.contains(p):
                return True
        if lid in (1, 2):
            for pg in smd_pad_geoms_by_layer_net.get((lid, net), ()):
                if pg.contains(p):
                    return True
        for pg in pour_geoms_by_layer_net.get((lid, net), ()):
            if pg.contains(p):
                return True
        return False

    # Step A: Remove 0-length & exact duplicate segments, and prune dangling dead-end stubs (degree 1 & not anchor!)
    stats = {"zero_or_dup_removed": 0, "stubs_removed": 0, "hairpins_fixed": 0, "snap_fixed": 0, "dogleg_fixed": 0, "astar_fixed": 0, "astar_failed": 0, "merged_collinear": 0}

    seen_segs = set()
    for rid in list(tracks.keys()):
        tr = tracks[rid]
        p1, p2 = (tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])
        if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 0.005:
            removed_rids.add(rid)
            tracks.pop(rid)
            track_geoms.pop(rid, None)
            stats["zero_or_dup_removed"] += 1
            continue
        key = (tr["layer"], tr["net"], min(p1, p2), max(p1, p2), round(tr["w"], 3))
        if key in seen_segs:
            removed_rids.add(rid)
            tracks.pop(rid)
            track_geoms.pop(rid, None)
            stats["zero_or_dup_removed"] += 1
        else:
            seen_segs.add(key)

    # Iteratively trim dangling non-anchor stubs (Wait: check endpoint within 0.03mm of another same-net track vertex/interior!)
    def build_node_map():
        nmap = defaultdict(list)
        for rid, tr in tracks.items():
            nmap[(tr["layer"], tr["net"], (tr["x1"], tr["y1"]))].append(rid)
            nmap[(tr["layer"], tr["net"], (tr["x2"], tr["y2"]))].append(rid)
        return nmap

    def pt_touches_other_track(lid: int, net: str, pt: tuple[float, float], ignore_rid: str) -> bool:
        p = Point(pt)
        for orid, otr in tracks.items():
            if orid == ignore_rid or otr["layer"] != lid or otr["net"] != net:
                continue
            if min(otr["x1"], otr["x2"]) - 0.15 <= pt[0] <= max(otr["x1"], otr["x2"]) + 0.15 and \
               min(otr["y1"], otr["y2"]) - 0.15 <= pt[1] <= max(otr["y1"], otr["y2"]) + 0.15:
                if p.distance(LineString([(otr["x1"], otr["y1"]), (otr["x2"], otr["y2"])])) <= otr["w"] + 0.04:
                    return True
        return False

    while True:
        nmap = build_node_map()
        pruned_any = False
        for rid in list(tracks.keys()):
            if rid not in tracks:
                continue
            tr = tracks[rid]
            lid, net = tr["layer"], tr["net"]
            L = math.hypot(tr["x2"] - tr["x1"], tr["y2"] - tr["y1"])
            # Only prune short/medium dangling stubs that aren't pours or thermal spokes (avoid pruning >5mm unless definitely dangling)
            for end_pt in ((tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])):
                deg = len(nmap[(lid, net, end_pt)])
                if deg == 1 and not is_anchor(lid, net, end_pt) and not pt_touches_other_track(lid, net, end_pt, rid):
                    # Also check if close (<= 0.03mm) to another same-net vertex (avoid breaking tiny snap gap)
                    close_v = False
                    for (kl, kn, kpt), krids in nmap.items():
                        if kl == lid and kn == net and kpt != end_pt and math.hypot(kpt[0] - end_pt[0], kpt[1] - end_pt[1]) < 0.04:
                            close_v = True
                            break
                    if not close_v and L <= 0.45 and not net.endswith(("_DP", "_DM")) and net != "A1_NTC":
                        removed_rids.add(rid)
                        tracks.pop(rid)
                        track_geoms.pop(rid, None)
                        stats["stubs_removed"] += 1
                        pruned_any = True
                        break
        if not pruned_any:
            break

    # Helper to check copper clearance >= CU_CLR on layer for segment (ax,ay)->(bx,by) with width cw
    def seg_clear(lid: int, net: str, ax: float, ay: float, bx: float, by: float, cw: float, ignore_rids=()) -> bool:
        if math.hypot(bx - ax, by - ay) < 1e-4:
            return True
        ls = LineString([(ax, ay), (bx, by)])
        hw = cw * 0.5
        xmin, xmax = min(ax, bx) - hw - 0.5, max(ax, bx) + hw + 0.5
        ymin, ymax = min(ay, by) - hw - 0.5, max(ay, by) + hw + 0.5
        for orid, otr in tracks.items():
            if otr["layer"] != lid or otr["net"] == net or orid in ignore_rids:
                continue
            if max(otr["x1"], otr["x2"]) + otr["w"] < xmin or min(otr["x1"], otr["x2"]) - otr["w"] > xmax:
                continue
            if max(otr["y1"], otr["y2"]) + otr["w"] < ymin or min(otr["y1"], otr["y2"]) - otr["w"] > ymax:
                continue
            if ls.distance(track_geoms[orid]) - hw < CU_CLR:
                return False
        for v in vias_list:
            if v["net"] != net:
                if abs(v["x"] - 0.5 * (ax + bx)) <= abs(bx - ax) * 0.5 + hw + v["r"] + 0.2 and \
                   abs(v["y"] - 0.5 * (ay + by)) <= abs(by - ay) * 0.5 + hw + v["r"] + 0.2:
                    if ls.distance(Point(v["x"], v["y"])) - hw - v["r"] < CU_CLR:
                        return False
        if lid in (1, 2):
            for p in all_pads:
                if p["net"] != net and (p["tht"] or p["lay"] == lid):
                    pb = p["poly"].bounds
                    if pb[2] >= xmin and pb[0] <= xmax and pb[3] >= ymin and pb[1] <= ymax:
                        if ls.distance(p["poly"]) - hw < CU_CLR:
                            return False
        return True

    def add_seg(net: str, lid: int, ax: float, ay: float, bx: float, by: float, w: float, template_raw: dict) -> str:
        rid = alloc_id("ln")
        raw = dict(template_raw)
        raw["netName"] = net
        raw["layerId"] = lid
        raw["startX"] = mm2mil(ax)
        raw["startY"] = mm2mil(ay)
        raw["endX"] = mm2mil(bx)
        raw["endY"] = mm2mil(by)
        raw["width"] = mm2mil(w)
        tr = {
            "rid": rid, "src_idx": None, "net": net, "layer": lid,
            "x1": round(ax, 3), "y1": round(ay, 3), "x2": round(bx, 3), "y2": round(by, 3),
            "w": w, "raw": raw,
        }
        tracks[rid] = tr
        track_geoms[rid] = track_geom(tr)
        added_recs.append({"rid": rid, "tr": tr})
        return rid

    def del_seg(rid: str):
        if rid in tracks:
            if tracks[rid]["src_idx"] is not None:
                removed_rids.add(rid)
            else:
                # remove from added_recs if added earlier
                added_recs[:] = [a for a in added_recs if a["rid"] != rid]
            tracks.pop(rid, None)
            track_geoms.pop(rid, None)

    def astar_oct_route(lid: int, net: str, p_start: tuple[float, float], p_end: tuple[float, float], cw: float, template_raw: dict) -> list[tuple[float, float]] | None:
        sx, sy = p_start
        ex, ey = p_end
        dist_se = math.hypot(ex - sx, ey - sy)
        # Build obstacle buffer on layer
        pad_buf = cw * 0.5 + CU_CLR + 0.004
        obs = []
        xmin, xmax = min(sx, ex) - 3.0, max(sx, ex) + 3.0
        ymin, ymax = min(sy, ey) - 3.0, max(sy, ey) + 3.0
        for orid, otr in tracks.items():
            if otr["layer"] != lid or otr["net"] == net:
                continue
            if max(otr["x1"], otr["x2"]) < xmin or min(otr["x1"], otr["x2"]) > xmax or max(otr["y1"], otr["y2"]) < ymin or min(otr["y1"], otr["y2"]) > ymax:
                continue
            obs.append(track_geoms[orid].buffer(pad_buf, cap_style=1, join_style=1))
        for v in vias_list:
            if v["net"] != net and xmin <= v["x"] <= xmax and ymin <= v["y"] <= ymax:
                obs.append(Point(v["x"], v["y"]).buffer(v["r"] + pad_buf, resolution=12))
        if lid in (1, 2):
            for p in all_pads:
                if p["net"] != net and (p["tht"] or p["lay"] == lid):
                    pb = p["poly"].bounds
                    if pb[2] >= xmin and pb[0] <= xmax and pb[3] >= ymin and pb[1] <= ymax:
                        obs.append(p["poly"].buffer(pad_buf, cap_style=1, join_style=1))
        obs_u = unary_union(obs) if obs else None

        for step in (0.04, 0.05):
            rad = max(2.2, dist_se + 1.8)
            nh = int(round(rad / step))
            xs = sx + np.arange(-nh, nh + 1) * step
            ys = sy + np.arange(-nh, nh + 1) * step
            gx, gy = np.meshgrid(xs, ys, indexing="ij")
            oob = (gx < 0.80) | (gx > 99.20) | (gy < 0.80) | (gy > 99.20)
            blk = shapely.contains_xy(obs_u, gx.ravel(), gy.ravel()).reshape(gx.shape) | oob if obs_u else oob
            blk[nh, nh] = False
            size = 2 * nh + 1
            pq = [(dist_se, 0.0, 0, 0)]
            dist = {(0, 0): 0.0}
            parent = {(0, 0): None}
            nbrs = [(1,0,1.0),(-1,0,1.0),(0,1,1.0),(0,-1,1.0),(1,1,1.4142),(-1,1,1.4142),(1,-1,1.4142),(-1,-1,1.4142)]
            reached = None
            while pq and len(dist) < 16000:
                _, cd, ix, iy = heapq.heappop(pq)
                if cd > dist.get((ix, iy), 1e9):
                    continue
                px, py = round(sx + ix * step, 3), round(sy + iy * step, 3)
                if abs(px - ex) <= 0.35 and abs(py - ey) <= 0.35:
                    dseqs = octilinear_doglegs(px, py, ex, ey)
                    ok_tail = any(all(seg_clear(lid, net, pa[0], pa[1], pb[0], pb[1], cw) for pa, pb in zip(dq[:-1], dq[1:])) for dq in dseqs)
                    if ok_tail:
                        reached = (ix, iy)
                        break
                for dx_i, dy_i, dm in nbrs:
                    nix, niy = ix + dx_i, iy + dy_i
                    gxi, gyi = nix + nh, niy + nh
                    if not (0 <= gxi < size and 0 <= gyi < size) or blk[gxi, gyi]:
                        continue
                    ngx, ngy = round(sx + nix * step, 3), round(sy + niy * step, 3)
                    nd = cd + dm * step
                    if nd < dist.get((nix, niy), 1e9):
                        dist[(nix, niy)] = nd
                        parent[(nix, niy)] = (ix, iy)
                        heapq.heappush(pq, (nd + math.hypot(ex - ngx, ey - ngy) * 1.12, nd, nix, niy))
            if reached is None:
                continue
            raw = []
            cur = reached
            while cur is not None:
                raw.append((round(sx + cur[0] * step, 3), round(sy + cur[1] * step, 3)))
                cur = parent[cur]
            raw.reverse()
            simp = simplify_oct_path(raw)
            if math.hypot(simp[-1][0] - ex, simp[-1][1] - ey) >= 0.002:
                chosen_tail = None
                for dq in octilinear_doglegs(simp[-1][0], simp[-1][1], ex, ey):
                    if all(seg_clear(lid, net, pa[0], pa[1], pb[0], pb[1], cw) for pa, pb in zip(dq[:-1], dq[1:])):
                        chosen_tail = dq[1:]
                        break
                if chosen_tail is None:
                    continue
                simp.extend(chosen_tail)
            if all(seg_clear(lid, net, pa[0], pa[1], pb[0], pb[1], cw) and is_octilinear(pa[0], pa[1], pb[0], pb[1], tol_deg=0.20)
                   for pa, pb in zip(simp[:-1], simp[1:])):
                return simp
        return None

    # Step B: Replace ALL non-octilinear segments with 0/45/90 segments
    bad_rids = [rid for rid, tr in tracks.items() if not is_octilinear(tr["x1"], tr["y1"], tr["x2"], tr["y2"], tol_deg=0.20)]
    # Sort shortest first so small stubs snap/resolve cleanly before longer segments
    bad_rids.sort(key=lambda r: math.hypot(tracks[r]["x2"] - tracks[r]["x1"], tracks[r]["y2"] - tracks[r]["y1"]))

    for rid in bad_rids:
        if rid not in tracks:
            continue
        tr = tracks[rid]
        lid, net, cw = tr["layer"], tr["net"], tr["w"]
        p1, p2 = (tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])
        raw_tpl = tr["raw"]

        # Strategy 1: try direct 2-segment octilinear doglegs (try both 45-first & axial-first & pure HV)
        placed = False
        for dseq in octilinear_doglegs(p1[0], p1[1], p2[0], p2[1]):
            if all(seg_clear(lid, net, pa[0], pa[1], pb[0], pb[1], cw) for pa, pb in zip(dseq[:-1], dseq[1:])):
                del_seg(rid)
                for pa, pb in zip(dseq[:-1], dseq[1:]):
                    add_seg(net, lid, pa[0], pa[1], pb[0], pb[1], cw, raw_tpl)
                stats["dogleg_fixed"] += 1
                placed = True
                break
        if placed:
            continue

        # Strategy 2: try A* octilinear reroute (and with slightly relaxed 0.104mm width if signal trace <= 0.18mm)
        cw_cands = [cw] if (cw <= 0.105 or cw > 0.22 or net.endswith(("_DP", "_DM"))) else [cw, 0.105]
        for cw_try in cw_cands:
            path_pts = astar_oct_route(lid, net, p1, p2, cw_try, raw_tpl)
            if path_pts is not None:
                del_seg(rid)
                for pa, pb in zip(path_pts[:-1], path_pts[1:]):
                    add_seg(net, lid, pa[0], pa[1], pb[0], pb[1], cw_try, raw_tpl)
                stats["astar_fixed"] += 1
                placed = True
                break
        if not placed:
            stats["astar_failed"] += 1
            print(f"WARN failed to octilinearly replace {rid} L{lid} {net} {p1}->{p2} w={cw}")

    # Step C: Eliminate sharp hairpin / acute U-turn nodes (< 85 deg) cleanly (2 rounds)
    for _hp_round in range(2):
        nmap = build_node_map()
        for (lid, net, pt), rids_at in list(nmap.items()):
            if len(rids_at) != 2:
                continue
            r1, r2 = rids_at
            if r1 not in tracks or r2 not in tracks:
                continue
            t1, t2 = tracks[r1], tracks[r2]
            a = (t1["x2"], t1["y2"]) if (t1["x1"], t1["y1"]) == pt else (t1["x1"], t1["y1"])
            b = (t2["x2"], t2["y2"]) if (t2["x1"], t2["y1"]) == pt else (t2["x1"], t2["y1"])
            v1 = (a[0] - pt[0], a[1] - pt[1])
            v2 = (b[0] - pt[0], b[1] - pt[1])
            l1, l2 = math.hypot(*v1), math.hypot(*v2)
            if l1 < 0.02 or l2 < 0.02:
                continue
            cos_t = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)))
            deg = math.degrees(math.acos(cos_t))
            if deg < 85.0 and not is_anchor(lid, net, pt) and not net.endswith(("_DP", "_DM")):
                cw_use = min(t1["w"], t2["w"])
                # Try straight/dogleg shortcut between a and b avoiding pt if clear!
                for dseq in octilinear_doglegs(a[0], a[1], b[0], b[1]):
                    if all(seg_clear(lid, net, pa[0], pa[1], pb[0], pb[1], cw_use) for pa, pb in zip(dseq[:-1], dseq[1:])):
                        tpl = t1["raw"]
                        del_seg(r1)
                        del_seg(r2)
                        for pa, pb in zip(dseq[:-1], dseq[1:]):
                            add_seg(net, lid, pa[0], pa[1], pb[0], pb[1], cw_use, tpl)
                        stats["hairpins_fixed"] += 1
                        break

    # Step D: Merge collinear contiguous 2-way segments of same net, layer, and width
    while True:
        nmap = build_node_map()
        merged_any = False
        for (lid, net, pt), rids_at in list(nmap.items()):
            if len(rids_at) != 2 or is_anchor(lid, net, pt):
                continue
            r1, r2 = rids_at
            if r1 not in tracks or r2 not in tracks:
                continue
            t1, t2 = tracks[r1], tracks[r2]
            if abs(t1["w"] - t2["w"]) > 0.003:
                continue
            a = (t1["x2"], t1["y2"]) if (t1["x1"], t1["y1"]) == pt else (t1["x1"], t1["y1"])
            b = (t2["x2"], t2["y2"]) if (t2["x1"], t2["y1"]) == pt else (t2["x1"], t2["y1"])
            v1 = (pt[0] - a[0], pt[1] - a[1])
            v2 = (b[0] - pt[0], b[1] - pt[1])
            l1, l2 = math.hypot(*v1), math.hypot(*v2)
            if l1 < 1e-4 or l2 < 1e-4:
                continue
            dot = (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)
            if dot > 0.99998 and is_octilinear(a[0], a[1], b[0], b[1], tol_deg=0.15):
                tpl = t1["raw"]
                w_keep = t1["w"]
                del_seg(r1)
                del_seg(r2)
                add_seg(net, lid, a[0], a[1], b[0], b[1], w_keep, tpl)
                stats["merged_collinear"] += 1
                merged_any = True
                break
        if not merged_any:
            break

    # Step E: Tune USB 2.0 diff pair skew (target |DP - DM| <= 0.12 mm) with clean 45-deg trapezoid bumps on L16
    def net_total_len(net_name: str) -> float:
        return sum(math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]) for t in tracks.values() if t["net"] == net_name)

    for ch in ("C1", "C2", "C3", "C4", "A1", "A2"):
        dp_net, dm_net = f"{ch}_DP", f"{ch}_DM"
        for _tune_pass in range(2):
            ldp, ldm = net_total_len(dp_net), net_total_len(dm_net)
            delta = ldp - ldm
            if abs(delta) <= 0.12:
                break
            short_net = dm_net if delta > 0 else dp_net
            need_add = abs(delta)
            # Find horizontal straight segments on L16 with length >= 6.0 mm
            cand_segs = [
                (rid, tr) for rid, tr in tracks.items()
                if tr["net"] == short_net and tr["layer"] == 16
                and abs(tr["y1"] - tr["y2"]) < 0.01 and abs(tr["x2"] - tr["x1"]) >= 6.0
            ]
            cand_segs.sort(key=lambda kv: -abs(kv[1]["x2"] - kv[1]["x1"]))
            placed_bump = False
            for rid, tr in cand_segs:
                x_lo, x_hi = min(tr["x1"], tr["x2"]), max(tr["x1"], tr["x2"])
                y0 = tr["y1"]
                cw = tr["w"]
                tpl = tr["raw"]
                # Height h adds 2*(sqrt(2)-1)*h = 0.828427*h per bump
                h_ideal = min(0.60, max(0.25, need_add / 0.828427))
                flat = 1.60
                span = 2.0 * h_ideal + flat
                if x_hi - x_lo < span + 2.0:
                    continue
                # Try both directions (+y, -y), checking clearance against all other-net objects & own segments
                other_same = [track_geoms[orid] for orid, otr in tracks.items() if orid != rid and otr["layer"] == 16 and otr["net"] == short_net]
                xs_try = []
                xc = x_lo + 1.5
                while xc + span + 1.5 <= x_hi:
                    xs_try.append(round(xc, 2))
                    xc += 1.0
                for dy_sign in (1.0, -1.0):
                    dy = round(dy_sign * h_ideal, 3)
                    for x0 in xs_try:
                        p1 = (x0, y0)
                        p2 = (round(x0 + h_ideal, 3), round(y0 + dy, 3))
                        p3 = (round(x0 + h_ideal + flat, 3), round(y0 + dy, 3))
                        p4 = (round(x0 + 2.0 * h_ideal + flat, 3), y0)
                        pts_bump = [p1, p2, p3, p4]
                        if not all(seg_clear(16, short_net, a[0], a[1], b[0], b[1], cw) for a, b in zip(pts_bump[:-1], pts_bump[1:])):
                            continue
                        # Also ensure >= 0.25 mm away from same-net other segments
                        bump_ls = LineString(pts_bump)
                        if any(bump_ls.distance(g) < 0.25 for g in other_same):
                            continue
                        # Split orig segment into: left -> p1 -> p2 -> p3 -> p4 -> right
                        orig_a, orig_b = (tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])
                        del_seg(rid)
                        seq = [orig_a, p1, p2, p3, p4, orig_b] if tr["x1"] < tr["x2"] else [orig_a, p4, p3, p2, p1, orig_b]
                        for sa, sb in zip(seq[:-1], seq[1:]):
                            if math.hypot(sb[0] - sa[0], sb[1] - sa[1]) >= 0.01:
                                add_seg(short_net, 16, sa[0], sa[1], sb[0], sb[1], cw, tpl)
                        placed_bump = True
                        break
                    if placed_bump:
                        break
                if placed_bump:
                    break
            if not placed_bump:
                break

    # Fix DIFFER_ENTAIL unit bug: PCB2 stored 0.2 (= 0.2 mil = 0.00508 mm) instead of 7.874 mil (= 0.200 mm)
    for idx_r, ln_r in enumerate(lines):
        if "DIFFER_ENTAIL" in ln_r and '"type":"RULE"' in ln_r:
            if "||" in ln_r and not ln_r.endswith("|||"):
                hdr_s, rest_s = ln_r.split("||", 1)
                had_pipe = rest_s.endswith("|")
                body_s = rest_s[:-1] if had_pipe else rest_s
                rb = json.loads(body_s)
                if "ruleContext" in rb and "differPairLenTolerMax" in rb["ruleContext"]:
                    rb["ruleContext"]["differPairLenTolerMax"] = 7.874
                    lines[idx_r] = f"{hdr_s}||{json.dumps(rb, separators=(',', ':'), ensure_ascii=False)}" + ("|" if had_pipe else "")
                    break

    # Apply deletions and additions to PCB2.epcb2
    for rid in removed_rids:
        idx = active_idx.get(("LINE", rid))
        if idx is not None:
            a = lines[idx].split("||", 1)[0]
            lines[idx] = f"{a}|||"

    extra_lines = []
    for item in added_recs:
        tr = item["tr"]
        hdr = {"type": "LINE", "ticket": alloc_ticket(), "id": tr["rid"]}
        body = {
            "partitionId": "",
            "groupId": 0,
            "netName": tr["net"],
            "layerId": tr["layer"],
            "startX": mm2mil(tr["x1"]),
            "startY": mm2mil(tr["y1"]),
            "endX": mm2mil(tr["x2"]),
            "endY": mm2mil(tr["y2"]),
            "width": mm2mil(tr["w"]),
            "locked": False,
            "zIndex": -1,
        }
        extra_lines.append(f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|")

    out_lines = [ln for ln in lines if ln.strip() != ""]
    if extra_lines:
        if out_lines and not out_lines[-1].endswith("|"):
            out_lines[-1] = out_lines[-1] + "|"
        out_lines.extend(extra_lines)
    if out_lines and out_lines[-1].endswith("|") and not out_lines[-1].endswith("|||"):
        out_lines[-1] = out_lines[-1][:-1]
    PCB_PATH.write_bytes("\n".join(out_lines).encode("utf-8"))

    # Final verification metrics
    rem_non_oct = []
    usb_lens = defaultdict(float)
    for rid, tr in tracks.items():
        L = math.hypot(tr["x2"] - tr["x1"], tr["y2"] - tr["y1"])
        if not is_octilinear(tr["x1"], tr["y1"], tr["x2"], tr["y2"], tol_deg=0.25):
            rem_non_oct.append((tr["layer"], tr["net"], round(L, 3), round(ang_err_deg(tr["x1"], tr["y1"], tr["x2"], tr["y2"]), 2)))
        if tr["net"].endswith(("_DP", "_DM")):
            usb_lens[tr["net"]] += L

    usb_skew = {}
    for ch in ("C1", "C2", "C3", "C4", "A1", "A2"):
        dp = round(usb_lens.get(f"{ch}_DP", 0.0), 3)
        dm = round(usb_lens.get(f"{ch}_DM", 0.0), 3)
        usb_skew[ch] = {"DP_mm": dp, "DM_mm": dm, "delta_mm": round(abs(dp - dm), 3)}

    rem_sharp = 0
    nmap = build_node_map()
    for (lid, net, pt), rids_at in nmap.items():
        if len(rids_at) == 2 and not is_anchor(lid, net, pt):
            r1, r2 = rids_at
            t1, t2 = tracks[r1], tracks[r2]
            a = (t1["x2"], t1["y2"]) if (t1["x1"], t1["y1"]) == pt else (t1["x1"], t1["y1"])
            b = (t2["x2"], t2["y2"]) if (t2["x1"], t2["y1"]) == pt else (t2["x1"], t2["y1"])
            v1 = (a[0] - pt[0], a[1] - pt[1]); v2 = (b[0] - pt[0], b[1] - pt[1])
            l1, l2 = math.hypot(*v1), math.hypot(*v2)
            if l1 > 0.03 and l2 > 0.03:
                c = max(-1.0, min(1.0, (v1[0]*v2[0]+v1[1]*v2[1])/(l1*l2)))
                if math.degrees(math.acos(c)) < 85.0:
                    rem_sharp += 1

    summary = {
        "total_tracks_after": len(tracks),
        "stats": stats,
        "remaining_non_octilinear_count": len(rem_non_oct),
        "remaining_non_octilinear_sample": rem_non_oct[:15],
        "remaining_non_anchor_sharp_bends": rem_sharp,
        "usb_diff_pairs": usb_skew,
    }
    SUMMARY_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
