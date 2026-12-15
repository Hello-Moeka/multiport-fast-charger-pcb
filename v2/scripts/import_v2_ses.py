import collections
import json
import math
import pathlib

PLACED_PINS_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\pcb_placed_pins.json")
POWER_MANIFEST_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_power_routing_manifest.json")
CRIT_MANIFEST_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_critical_links_manifest.json")
REMAINING_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_remaining_ratlines.json")
SES_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_board.ses")
OUT_MANIFEST = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_signal_routing_manifest.json")
OUT_JS = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\scripts\apply_v2_signals.js")

MIL_TO_MM = 0.0254
MM_TO_MIL = 1.0 / MIL_TO_MM

NAME_TO_LAYER_ID = {
    "L1_TOP": 1,
    "L2_GND": 15,
    "L3_PWR": 16,
    "L4_OUT": 17,
    "L5_GND": 18,
    "L6_BOT": 2,
}
M3_CENTERS = [(4.5, 4.5), (95.5, 4.5), (4.5, 95.5), (95.5, 95.5)]


def to_mil(v_mm: float) -> float:
    return round(round(v_mm, 3) * MM_TO_MIL, 2)


def is_noisy_net(net: str) -> bool:
    return net.endswith(("_HG", "_LG", "_SW", "_BST")) or net in ("AUX_SW", "AUX_BST")


def is_analog_net(net: str) -> bool:
    return (
        net.endswith(("_COMP", "_COMP_RC", "_NTC", "_NTC_SERIES", "_CSN", "_CSNA", "_VBUS_SENSE"))
        or net in ("AUX_FB", "AUX_RIPPLE")
    )


def in_3w_collar(x: float, y: float, placed: dict) -> bool:
    for k in range(1, 7):
        u = placed[f"U{k}01"]
        if math.hypot(x - u["x_mm"], y - u["y_mm"]) <= 2.85:
            return True
    u7 = placed["U701"]
    if math.hypot(x - u7["x_mm"], y - u7["y_mm"]) <= 3.80:
        return True
    r704 = placed["R704"]
    if math.hypot(x - r704["x_mm"], y - r704["y_mm"]) <= 1.85:
        return True
    return False


def parse_sexpr(text: str):
    stack = [[]]
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
        elif ch == "(":
            lst = []
            stack[-1].append(lst)
            stack.append(lst)
            i += 1
        elif ch == ")":
            stack.pop()
            i += 1
        elif ch == '"':
            j = i + 1
            while j < n and text[j] != '"':
                if text[j] == "\\" and j + 1 < n:
                    j += 2
                else:
                    j += 1
            stack[-1].append(text[i + 1:j])
            i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in "()":
                j += 1
            stack[-1].append(text[i:j])
            i = j
    return stack[0][0] if stack[0] else []


def find_sub(node, head: str):
    if not isinstance(node, list):
        return None
    for item in node:
        if isinstance(item, list) and item and item[0] == head:
            return item
    return None


def find_all_sub(node, head: str):
    if not isinstance(node, list):
        return []
    return [item for item in node if isinstance(item, list) and item and item[0] == head]


def unit_scale_to_mm(res_node) -> float:
    if not res_node or len(res_node) < 3:
        return 0.001  # um 1 default
    u = str(res_node[1]).lower()
    denom = float(res_node[2])
    if u == "um":
        return 0.001 / denom
    if u == "mil":
        return 0.0254 / denom
    if u == "mm":
        return 1.0 / denom
    if u == "inch":
        return 25.4 / denom
    return 0.001 / denom


def dist_point_to_rect(px, py, r):
    x0, y0, x1, y1 = r
    return math.hypot(max(x0 - px, 0.0, px - x1), max(y0 - py, 0.0, py - y1))


def dist_seg_to_point(ax, ay, bx, by, px, py):
    vx, vy = bx - ax, by - ay
    l2 = vx * vx + vy * vy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / l2))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def dist_seg_to_seg(ax, ay, bx, by, cx, cy, dx, dy):
    def ccw(p1x, p1y, p2x, p2y, p3x, p3y):
        return (p3y - p1y) * (p2x - p1x) > (p2y - p1y) * (p3x - p1x)
    if (ccw(ax, ay, cx, cy, dx, dy) != ccw(bx, by, cx, cy, dx, dy) and
            ccw(ax, ay, bx, by, cx, cy) != ccw(ax, ay, bx, by, dx, dy)):
        return 0.0
    return min(
        dist_seg_to_point(ax, ay, bx, by, cx, cy),
        dist_seg_to_point(ax, ay, bx, by, dx, dy),
        dist_seg_to_point(cx, cy, dx, dy, ax, ay),
        dist_seg_to_point(cx, cy, dx, dy, bx, by),
    )


def seg_dir_vec(x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    return (0.0, 0.0) if L < 1e-9 else (dx / L, dy / L)


def seg_angle_ok(x1, y1, x2, y2, tol_deg=1.5) -> bool:
    dx, dy = abs(x2 - x1), abs(y2 - y1)
    if max(dx, dy) < 0.015:
        return True
    ang = math.degrees(math.atan2(dy, dx))
    return min(ang, abs(ang - 45.0), abs(ang - 90.0)) <= tol_deg


def point_in_poly(x, y, poly):
    inside = False
    for i in range(len(poly) - 1):
        x1, y1 = poly[i]
        x2, y2 = poly[i + 1]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-15) + x1):
            inside = not inside
    return inside


def poly_bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def same_seg(a, b, tol=0.025) -> bool:
    # a, b: (net, layer, x1, y1, x2, y2)
    if a[0] != b[0] or a[1] != b[1]:
        return False
    d_fwd = math.hypot(a[2] - b[2], a[3] - b[3]) + math.hypot(a[4] - b[4], a[5] - b[5])
    d_rev = math.hypot(a[2] - b[4], a[3] - b[5]) + math.hypot(a[4] - b[2], a[5] - b[3])
    return min(d_fwd, d_rev) <= tol


def main():
    assert SES_PATH.exists(), f"Missing FreeRouting output {SES_PATH}"
    placed = json.loads(PLACED_PINS_PATH.read_text(encoding="utf-8"))
    pwr = json.loads(POWER_MANIFEST_PATH.read_text(encoding="utf-8"))
    crit = json.loads(CRIT_MANIFEST_PATH.read_text(encoding="utf-8"))
    rem_rls = json.loads(REMAINING_PATH.read_text(encoding="utf-8"))
    active_nets = {r["net"] for r in rem_rls if not r["net"].endswith(("_DP", "_DM"))}

    root = parse_sexpr(SES_PATH.read_text(encoding="utf-8"))
    routes = find_sub(root, "routes")
    assert routes, "Invalid SES: missing (routes)"
    scale = unit_scale_to_mm(find_sub(routes, "resolution") or find_sub(find_sub(root, "placement"), "resolution"))
    net_out = find_sub(routes, "network_out")
    assert net_out, "Invalid SES: missing (network_out)"

    pwr_tracks = [(t["net"], t["layer"], t["x1"], t["y1"], t["x2"], t["y2"], t["w"]) for t in pwr["tracks"]]
    pwr_vias = [(v["net"], v["x"], v["y"], v["drill"], v["dia"]) for v in pwr["vias"]]

    # Index power segments per (net, layer) for exact deduplication
    pwr_by_nl = collections.defaultdict(list)
    for t in pwr_tracks:
        pwr_by_nl[(t[0], t[1])].append(t)

    pwr_vias_by_net = collections.defaultdict(list)
    for v in pwr_vias:
        pwr_vias_by_net[v[0]].append((v[1], v[2]))

    # Track list initialized with locked critical links (diff pairs + companion GND vias + Kelvin taps)
    new_tracks = []
    new_vias = []
    seen_seg_set = set()
    seen_via_set = set()

    def push_track(net, lay, x1, y1, x2, y2, w):
        if math.hypot(x2 - x1, y2 - y1) < 0.005:
            return
        p1, p2 = (round(x1, 3), round(y1, 3)), (round(x2, 3), round(y2, 3))
        sk = (net, lay, min(p1, p2), max(p1, p2))
        if sk in seen_seg_set:
            return
        seen_seg_set.add(sk)
        new_tracks.append((net, lay, p1[0], p1[1], p2[0], p2[1], round(w, 3)))

    def push_via(net, x, y, drill, dia):
        rx, ry = round(x, 3), round(y, 3)
        vk = (net, rx, ry)
        if vk in seen_via_set:
            return
        seen_via_set.add(vk)
        new_vias.append((net, rx, ry, drill, dia))

    for t in crit["tracks"]:
        push_track(t["net"], t["layer"], t["x1"], t["y1"], t["x2"], t["y2"], t["w"])
    for v in crit["vias"]:
        push_via(v["net"], v["x"], v["y"], v["drill"], v["dia"])

    # Bridge L3_PWR SW/VBUS/CSNA anchors up to L1_TOP copper islands
    sw_anchor_vias = [
        ("C1_SW", 44.60, 87.20),
        ("C2_SW", 44.60, 74.10),
        ("C3_SW", 44.60, 61.00),
        ("C4_SW", 44.60, 47.90),
        ("A1_SW", 45.70, 32.60),
        ("A2_SW", 45.70, 15.60),
        ("A1_VBUS", 91.00, 37.70),
        ("A2_VBUS", 91.00, 20.70),
    ]
    for snet, sx, sy in sw_anchor_vias:
        if snet in active_nets:
            push_via(snet, sx, sy, 0.25, 0.50)

    ses_vias_added = 0
    ses_tracks_added = 0
    forbidden_layer_tracks = 0

    for net_node in find_all_sub(net_out, "net"):
        net_name = net_node[1]
        if net_name not in active_nets:
            continue

        # Vias first
        for v_node in find_all_sub(net_node, "via"):
            ps_name = str(v_node[1])
            vx_mm = round(float(v_node[2]) * scale, 3)
            vy_mm = round(float(v_node[3]) * scale, 3)
            # Skip protected power via echoed in SES
            if any(math.hypot(vx_mm - px, vy_mm - py) <= 0.03 for px, py in pwr_vias_by_net[net_name]):
                continue
            # Parse Via_250_500 -> drill/dia
            dr, di = 0.25, 0.50
            parts = ps_name.split("_")
            if len(parts) >= 3 and parts[1].isdigit() and parts[2].isdigit():
                dr = round(int(parts[1]) / 1000.0, 3)
                di = round(int(parts[2]) / 1000.0, 3)
            push_via(net_name, vx_mm, vy_mm, dr, di)
            ses_vias_added += 1

        # Wires
        for w_node in find_all_sub(net_node, "wire"):
            path_node = find_sub(w_node, "path")
            if not path_node or len(path_node) < 7:
                continue
            lay_name = str(path_node[1])
            lay_id = NAME_TO_LAYER_ID.get(lay_name)
            if lay_id not in (1, 16, 17):
                forbidden_layer_tracks += 1
                print(f"  FORBIDDEN LAYER WIRE in SES: {net_name} on {lay_name}")
                continue
            w_mm = round(float(path_node[2]) * scale, 3)
            # Never drop FreeRouting fine-pitch neck-down wires; clamp to safe JLCPCB min width >= 0.105 mm
            if w_mm < 0.105:
                w_mm = 0.105
            coords = [float(v) * scale for v in path_node[3:]]
            pts = [(round(coords[i], 3), round(coords[i + 1], 3)) for i in range(0, len(coords) - 1, 2)]
            for a, b in zip(pts[:-1], pts[1:]):
                if math.hypot(b[0] - a[0], b[1] - a[1]) < 0.005:
                    continue
                # Skip pre-existing protected power tracks echoed back in SES
                if any(same_seg((net_name, lay_id, a[0], a[1], b[0], b[1]), pt) for pt in pwr_by_nl[(net_name, lay_id)]):
                    continue
                push_track(net_name, lay_id, a[0], a[1], b[0], b[1], w_mm)
                ses_tracks_added += 1

    print(f"Parsed SES: +{ses_tracks_added} new tracks, +{ses_vias_added} new vias "
          f"(merged total: {len(new_tracks)} tracks, {len(new_vias)} vias), forbidden_layers={forbidden_layer_tracks}")
    assert forbidden_layer_tracks == 0

    # =========================================================================
    # CONTINUOUS PRE-FLIGHT STANDARDS CHECK
    # =========================================================================
    all_tracks = pwr_tracks + new_tracks
    all_vias = pwr_vias + new_vias
    pad_via_centers = set()
    pads = []
    for des, info in placed.items():
        for p in info["pins"]:
            pad_via_centers.add((round(p["x_mm"], 3), round(p["y_mm"], 3)))
            ps = p["pad"] or ["RECT", 20, 20]
            if ps[0] == "POLYGON":
                ns = [v for v in ps[1] if isinstance(v, (int, float))]
                xs = [p["x_mm"] + ns[i] * MIL_TO_MM for i in range(0, len(ns) - 1, 2)]
                ys = [p["y_mm"] + ns[i + 1] * MIL_TO_MM for i in range(0, len(ns) - 1, 2)]
                rect = (min(xs), min(ys), max(xs), max(ys))
            else:
                pw = float(ps[1]) * MIL_TO_MM
                ph = float(ps[2] if len(ps) > 2 else ps[1]) * MIL_TO_MM
                rad = math.radians(p.get("rot", 0))
                dx = abs(pw / 2.0 * math.cos(rad)) + abs(ph / 2.0 * math.sin(rad))
                dy = abs(pw / 2.0 * math.sin(rad)) + abs(ph / 2.0 * math.cos(rad))
                rect = (p["x_mm"] - dx, p["y_mm"] - dy, p["x_mm"] + dx, p["y_mm"] + dy)
            pads.append((des, str(p["num"]), p["net"], p["layer"], rect))
    for v in all_vias:
        pad_via_centers.add((round(v[1], 3), round(v[2], 3)))

    # Clean up any acute bends (<75 deg, e.g. via-in-pad hairpins) emitted by FreeRouting
    crit_keys = {(t["net"], t["layer"], min((round(t["x1"], 3), round(t["y1"], 3)), (round(t["x2"], 3), round(t["y2"], 3))),
                  max((round(t["x1"], 3), round(t["y1"], 3)), (round(t["x2"], 3), round(t["y2"], 3))))
                 for t in crit["tracks"]}

    def is_crit_seg(net, lay, p1, p2):
        return (net, lay, min(p1, p2), max(p1, p2)) in crit_keys

    def seg_rect_dist(sx1, sy1, sx2, sy2, r):
        x0, y0, x1, y1 = r
        slen = math.hypot(sx2 - sx1, sy2 - sy1)
        ns = max(6, int(math.ceil(slen / 0.08)))
        md = min(dist_point_to_rect(sx1 + (i / ns) * (sx2 - sx1), sy1 + (i / ns) * (sy2 - sy1), r) for i in range(ns + 1))
        for rx, ry in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            md = min(md, dist_seg_to_point(sx1, sy1, sx2, sy2, rx, ry))
        return md

    def dogleg_clear(net, lay, segs_chk, exclude_idxs):
        for sx1, sy1, sx2, sy2 in segs_chk:
            if not seg_angle_ok(sx1, sy1, sx2, sy2):
                return False
            for idx_t, (on, ol, ox1, oy1, ox2, oy2, ow) in enumerate(new_tracks):
                if idx_t in exclude_idxs or ol != lay or on == net:
                    continue
                if dist_seg_to_seg(sx1, sy1, sx2, sy2, ox1, oy1, ox2, oy2) - (0.075 + ow / 2.0) < 0.162:
                    return False
            for on, ol, ox1, oy1, ox2, oy2, ow in pwr_tracks:
                if ol != lay or on == net:
                    continue
                if dist_seg_to_seg(sx1, sy1, sx2, sy2, ox1, oy1, ox2, oy2) - (0.075 + ow / 2.0) < 0.162:
                    return False
            for vn, vx, vy, _, vdia in all_vias:
                if vn == net:
                    continue
                if dist_seg_to_point(sx1, sy1, sx2, sy2, vx, vy) - (0.075 + vdia / 2.0) < 0.162:
                    return False
            for _, _, pnet, play, prect in pads:
                if pnet == net or (play != 12 and play != lay):
                    continue
                if seg_rect_dist(sx1, sy1, sx2, sy2, prect) - 0.075 < 0.165:
                    return False
        return True

    adj_acute = collections.defaultdict(list)
    for idx, (net, lay, x1, y1, x2, y2, w) in enumerate(new_tracks):
        adj_acute[(net, lay, x1, y1)].append((idx, (x2, y2)))
        adj_acute[(net, lay, x2, y2)].append((idx, (x1, y1)))
    handled_hairpin = set()
    hp_remove = set()
    hp_add = []
    for (net, lay, px, py), inc in list(adj_acute.items()):
        if len(inc) != 2 or (px, py) in pad_via_centers:
            continue
        (i1, (ax, ay)), (i2, (bx, by)) = inc
        if i1 in handled_hairpin or i2 in handled_hairpin:
            continue
        if is_crit_seg(net, lay, (px, py), (ax, ay)) or is_crit_seg(net, lay, (px, py), (bx, by)):
            continue
        v1 = seg_dir_vec(px, py, ax, ay)
        v2 = seg_dir_vec(px, py, bx, by)
        ang = math.degrees(math.acos(max(-1.0, min(1.0, v1[0] * v2[0] + v1[1] * v2[1]))))
        if ang >= 75.0:
            continue
        # Walk both arms to endpoints (pad/via/branch/crit)
        chain_idxs = {i1, i2}
        arm_ends = []
        for start_pt, first_idx in [((ax, ay), i1), ((bx, by), i2)]:
            curr = start_pt
            prev_idx = first_idx
            while True:
                nbrs = adj_acute[(net, lay, curr[0], curr[1])]
                if len(nbrs) != 2 or curr in pad_via_centers:
                    break
                nxt = [x for x in nbrs if x[0] != prev_idx]
                if not nxt:
                    break
                ni, npt = nxt[0]
                if ni in chain_idxs or is_crit_seg(net, lay, curr, npt):
                    break
                chain_idxs.add(ni)
                prev_idx = ni
                curr = npt
            arm_ends.append(curr)
        (ex1, ey1), (ex2, ey2) = arm_ends
        if math.hypot(ex2 - ex1, ey2 - ey1) > 2.5:
            continue
        dx, dy = ex2 - ex1, ey2 - ey1
        candidates = []
        if abs(dx) >= abs(dy) and abs(dy) >= 0.002:
            sx = 1.0 if dx >= 0 else -1.0
            candidates.append([(ex1, ey1), (round(ex1 + sx * abs(dy), 3), round(ey2, 3)), (ex2, ey2)])
            candidates.append([(ex1, ey1), (round(ex2 - sx * abs(dy), 3), round(ey1, 3)), (ex2, ey2)])
        elif abs(dy) > abs(dx) and abs(dx) >= 0.002:
            sy = 1.0 if dy >= 0 else -1.0
            candidates.append([(ex1, ey1), (round(ex2, 3), round(ey1 + sy * abs(dx), 3)), (ex2, ey2)])
            candidates.append([(ex1, ey1), (round(ex1, 3), round(ey2 - sy * abs(dx), 3)), (ex2, ey2)])
        w_hp = new_tracks[i1][6]
        for pts_c in candidates:
            pts_clean = [pts_c[0]]
            for p_c in pts_c[1:]:
                if math.hypot(p_c[0] - pts_clean[-1][0], p_c[1] - pts_clean[-1][1]) >= 0.002:
                    pts_clean.append(p_c)
            segs_c = [(pts_clean[k][0], pts_clean[k][1], pts_clean[k + 1][0], pts_clean[k + 1][1])
                      for k in range(len(pts_clean) - 1)]
            if segs_c and dogleg_clear(net, lay, segs_c, chain_idxs):
                hp_remove |= chain_idxs
                handled_hairpin |= chain_idxs
                for sx1, sy1, sx2, sy2 in segs_c:
                    hp_add.append((net, lay, sx1, sy1, sx2, sy2, w_hp))
                break
    if hp_remove:
        new_tracks = [t for idx, t in enumerate(new_tracks) if idx not in hp_remove] + hp_add

    # Chamfer any isolated 90-deg mid-trace bends emitted by FreeRouting on active nets

    for _pass in range(2):
        adj_tmp = collections.defaultdict(list)
        for idx, (net, lay, x1, y1, x2, y2, w) in enumerate(new_tracks):
            adj_tmp[(net, lay, x1, y1)].append((idx, (x2, y2)))
            adj_tmp[(net, lay, x2, y2)].append((idx, (x1, y1)))
        chamfered_any = False
        remove_idxs = set()
        add_segs = []
        used_idx = set()
        for (net, lay, px, py), inc in adj_tmp.items():
            if len(inc) != 2 or (px, py) in pad_via_centers:
                continue
            (i1, (ax, ay)), (i2, (bx, by)) = inc
            if i1 in used_idx or i2 in used_idx or i1 == i2:
                continue
            k1 = (net, lay, min((px, py), (ax, ay)), max((px, py), (ax, ay)))
            k2 = (net, lay, min((px, py), (bx, by)), max((px, py), (bx, by)))
            if k1 in crit_keys or k2 in crit_keys:
                continue
            v1 = seg_dir_vec(px, py, ax, ay)
            v2 = seg_dir_vec(px, py, bx, by)
            ang = math.degrees(math.acos(max(-1.0, min(1.0, v1[0] * v2[0] + v1[1] * v2[1]))))
            if ang >= 122.0 or ang < 75.0:
                continue
            L1 = math.hypot(ax - px, ay - py)
            L2 = math.hypot(bx - px, by - py)
            d = round(min(0.15, 0.45 * min(L1, L2)), 3)
            if d < 0.005:
                continue
            c1 = (round(px + v1[0] * d, 3), round(py + v1[1] * d, 3))
            c2 = (round(px + v2[0] * d, 3), round(py + v2[1] * d, 3))
            if not (seg_angle_ok(c1[0], c1[1], c2[0], c2[1])
                    and seg_angle_ok(ax, ay, c1[0], c1[1])
                    and seg_angle_ok(c2[0], c2[1], bx, by)):
                continue
            w_seg = new_tracks[i1][6]
            remove_idxs.add(i1)
            remove_idxs.add(i2)
            used_idx.add(i1)
            used_idx.add(i2)
            add_segs.append((net, lay, ax, ay, c1[0], c1[1], w_seg))
            add_segs.append((net, lay, c1[0], c1[1], c2[0], c2[1], w_seg))
            add_segs.append((net, lay, c2[0], c2[1], bx, by, w_seg))
            chamfered_any = True
        if not chamfered_any:
            break
        new_tracks = [t for idx, t in enumerate(new_tracks) if idx not in remove_idxs] + add_segs

    oblique_cnt = 0
    edge_adj = collections.defaultdict(list)
    l3_len = {"H": 0.0, "V": 0.0, "D": 0.0}
    l4_len = {"H": 0.0, "V": 0.0, "D": 0.0}

    for net, lay, x1, y1, x2, y2, w in new_tracks:
        if not seg_angle_ok(x1, y1, x2, y2):
            oblique_cnt += 1
        edge_adj[(net, lay, x1, y1)].append((x2, y2))
        edge_adj[(net, lay, x2, y2)].append((x1, y1))
        dx, dy = abs(x2 - x1), abs(y2 - y1)
        seg_l = math.hypot(dx, dy)
        kind = "D" if min(dx, dy) > 0.02 and abs(dx - dy) < max(dx, dy) * 0.25 else ("H" if dx >= dy else "V")
        if lay == 16:
            l3_len[kind] += seg_l
        elif lay == 17:
            l4_len[kind] += seg_l

    bad_bends = []
    for (net, lay, px, py), nbrs in edge_adj.items():
        if len(nbrs) == 2 and (px, py) not in pad_via_centers:
            v1 = seg_dir_vec(px, py, nbrs[0][0], nbrs[0][1])
            v2 = seg_dir_vec(px, py, nbrs[1][0], nbrs[1][1])
            ang = math.degrees(math.acos(max(-1.0, min(1.0, v1[0] * v2[0] + v1[1] * v2[1]))))
            if ang < 122.0:
                bad_bends.append(f"{net} L{lay} ({px},{py}) ang={ang:.1f}")

    # Spatial bins for quick clearance + 3W check
    BIN = 2.5
    trk_bins = collections.defaultdict(list)
    for t in all_tracks:
        pm = t[6] / 2.0 + 0.8
        for bx in range(int((min(t[2], t[4]) - pm) / BIN), int((max(t[2], t[4]) + pm) / BIN) + 1):
            for by in range(int((min(t[3], t[5]) - pm) / BIN), int((max(t[3], t[5]) + pm) / BIN) + 1):
                trk_bins[(t[1], bx, by)].append(t)

    clr_viols = []
    w3_viols = []
    # Index pads & vias into spatial bins for fast 6-mil (0.152 mm) pre-flight clearance checks
    pad_bins = collections.defaultdict(list)
    for des, pnum, pnet, play, prect in pads:
        x0, y0, x1, y1 = prect
        for bx in range(int((x0 - 0.8) / BIN), int((x1 + 0.8) / BIN) + 1):
            for by in range(int((y0 - 0.8) / BIN), int((y1 + 0.8) / BIN) + 1):
                pad_bins[(bx, by)].append((des, pnum, pnet, play, prect))
    via_bins = collections.defaultdict(list)
    for av in all_vias:
        vx, vy = av[1], av[2]
        for bx in range(int((vx - 0.8) / BIN), int((vx + 0.8) / BIN) + 1):
            for by in range(int((vy - 0.8) / BIN), int((vy + 0.8) / BIN) + 1):
                via_bins[(bx, by)].append(av)

    for net, lay, x1, y1, x2, y2, w in new_tracks:
        hw = w / 2.0
        seen_ot = set()
        seen_op = set()
        seen_ov = set()
        steps = max(2, int(math.ceil(math.hypot(x2 - x1, y2 - y1) / 0.20)))
        for bx in range(int((min(x1, x2) - 0.8) / BIN), int((max(x1, x2) + 0.8) / BIN) + 1):
            for by in range(int((min(y1, y2) - 0.8) / BIN), int((max(y1, y2) + 0.8) / BIN) + 1):
                for ot in trk_bins[(lay, bx, by)]:
                    if ot[0] == net or id(ot) in seen_ot:
                        continue
                    seen_ot.add(id(ot))
                    onet, _, ox1, oy1, ox2, oy2, ow = ot
                    gap = dist_seg_to_seg(x1, y1, x2, y2, ox1, oy1, ox2, oy2) - hw - ow / 2.0
                    min_clr = 0.145 if (net[:3] == onet[:3] and net.endswith(("_DP", "_DM")) and onet.endswith(("_DP", "_DM"))) else 0.151
                    if gap < min_clr:
                        clr_viols.append(f"T2T {net} vs {onet} L{lay} gap={gap:.3f}mm")
                    if (is_noisy_net(net) and is_analog_net(onet)) or (is_analog_net(net) and is_noisy_net(onet)):
                        req_3w = max(3.0 * w, 3.0 * min(ow, 0.25), 0.60) - 0.02
                        if gap < req_3w:
                            for s in range(steps + 1):
                                sx = x1 + (s / steps) * (x2 - x1)
                                sy = y1 + (s / steps) * (y2 - y1)
                                if in_3w_collar(sx, sy, placed):
                                    continue
                                if dist_seg_to_point(ox1, oy1, ox2, oy2, sx, sy) - hw - ow / 2.0 < req_3w:
                                    vox, voy = ox2 - ox1, oy2 - oy1
                                    ol2 = vox * vox + voy * voy
                                    to = 0.0 if ol2 < 1e-12 else max(0.0, min(1.0, ((sx - ox1) * vox + (sy - oy1) * voy) / ol2))
                                    qx, qy = ox1 + to * vox, oy1 + to * voy
                                    if not in_3w_collar(qx, qy, placed):
                                        w3_viols.append(f"{net} vs {onet} L{lay} gap={gap:.3f}mm")
                                        break
                for op in pad_bins[(bx, by)]:
                    if id(op) in seen_op:
                        continue
                    seen_op.add(id(op))
                    des, pnum, pnet, play, prect = op
                    if pnet == net or (play != 12 and play != lay):
                        continue
                    pgap = seg_rect_dist(x1, y1, x2, y2, prect) - hw
                    if pgap < 0.151:
                        clr_viols.append(f"T2P {net} L{lay} vs {des}.{pnum}({pnet}) gap={pgap:.3f}mm")
                for ov in via_bins[(bx, by)]:
                    if id(ov) in seen_ov or ov[0] == net:
                        continue
                    seen_ov.add(id(ov))
                    vgap = dist_seg_to_point(x1, y1, x2, y2, ov[1], ov[2]) - hw - ov[4] / 2.0
                    hgap = dist_seg_to_point(x1, y1, x2, y2, ov[1], ov[2]) - hw - ov[3] / 2.0
                    if vgap < 0.151 or hgap < 0.175:
                        clr_viols.append(f"T2V {net} L{lay} vs {ov[0]}@({ov[1]},{ov[2]}) gap={vgap:.3f}mm/h={hgap:.3f}mm")

    for net, vx, vy, vdr, vdia in new_vias:
        seen_op, seen_ov = set(), set()
        for bx in range(int((vx - 0.8) / BIN), int((vx + 0.8) / BIN) + 1):
            for by in range(int((vy - 0.8) / BIN), int((vy + 0.8) / BIN) + 1):
                for op in pad_bins[(bx, by)]:
                    if id(op) in seen_op:
                        continue
                    seen_op.add(id(op))
                    des, pnum, pnet, play, prect = op
                    if pnet == net:
                        continue
                    pgap = dist_point_to_rect(vx, vy, prect) - vdia / 2.0
                    if pgap < 0.151:
                        clr_viols.append(f"V2P {net}@({vx},{vy}) vs {des}.{pnum}({pnet}) gap={pgap:.3f}mm")
                for ov in via_bins[(bx, by)]:
                    if id(ov) in seen_ov:
                        continue
                    seen_ov.add(id(ov))
                    d_cc = math.hypot(vx - ov[1], vy - ov[2])
                    if d_cc < 0.01:
                        continue
                    h2h = d_cc - (vdr + ov[3]) / 2.0
                    if h2h < 0.302:
                        clr_viols.append(f"H2H {net}@({vx},{vy}) vs {ov[0]}@({ov[1]},{ov[2]}) h2h={h2h:.3f}mm")
                    if ov[0] != net:
                        vgap = d_cc - (vdia + ov[4]) / 2.0
                        if vgap < 0.151:
                            clr_viols.append(f"V2V {net}@({vx},{vy}) vs {ov[0]}@({ov[1]},{ov[2]}) gap={vgap:.3f}mm")

    l3_tot = sum(l3_len.values()) or 1.0
    l4_tot = sum(l4_len.values()) or 1.0
    print(f"Pre-flight -> Oblique: {oblique_cnt}, Bad bends: {len(bad_bends)}, Clr (<0.151mm): {len(clr_viols)}, 3W: {len(w3_viols)}")
    print(f"Orthogonality -> L3: H={100*l3_len['H']/l3_tot:.1f}% D={100*l3_len['D']/l3_tot:.1f}% V={100*l3_len['V']/l3_tot:.1f}% | "
          f"L4: V={100*l4_len['V']/l4_tot:.1f}% D={100*l4_len['D']/l4_tot:.1f}% H={100*l4_len['H']/l4_tot:.1f}%")
    for msg in bad_bends[:10]:
        print("  BAD_BEND:", msg)
    for msg in clr_viols[:10]:
        print("  CLR_VIOL:", msg)
    for msg in w3_viols[:10]:
        print("  3W_VIOL:", msg)

    manifest_sig = {
        "source": "Hybrid: Locked Critical Links + FreeRouting SES",
        "tracks": [{"net": n, "layer": l, "x1": x1, "y1": y1, "x2": x2, "y2": y2, "w": w} for n, l, x1, y1, x2, y2, w in new_tracks],
        "vias": [{"net": n, "x": x, "y": y, "drill": dr, "dia": di} for n, x, y, dr, di in new_vias],
    }
    OUT_MANIFEST.write_text(json.dumps(manifest_sig, ensure_ascii=False, indent=2), encoding="utf-8")

    # Verify offline ratline connectivity (and auto-bridge any residual ratline pair!) before emitting JS
    import sys as _sys
    _sys.path.insert(0, str(pathlib.Path(__file__).parent))
    import auto_route_135 as _ar
    import gen_v2_critical_links as _g
    import gen_v2_signal_routing as _s2
    _g.ar = _ar
    _chk_canvas = _g.RoutingCanvas(placed, pwr)
    for n, l, x1, y1, x2, y2, w in new_tracks:
        _chk_canvas.add_track(n, l, x1, y1, x2, y2, w)
    for n, x, y, dr, di in new_vias:
        _chk_canvas.add_via(n, x, y, tag="ses", dr=dr, di=di)
    _unrouted = _s2.compute_unrouted_ratlines(placed, _chk_canvas)
    print(f"Initial unrouted nets after SES merge: {len(_unrouted)} -> {[(u[0], u[1]) for u in _unrouted]}")

    if _unrouted:
        for _unet, _comps in _unrouted:
            for _ci in range(len(_comps) - 1):
                _pa = _comps[_ci][0]
                _pb = _comps[_ci + 1][0]
                _da, _na = _pa.split(".", 1)
                _db, _nb = _pb.split(".", 1)
                _p1 = _g.pin_xy(placed, _da, _na)
                _p2 = _g.pin_xy(placed, _db, _nb)
                _bx = (max(1.2, min(_p1[0], _p2[0]) - 8.0), max(1.2, min(_p1[1], _p2[1]) - 8.0),
                       min(98.8, max(_p1[0], _p2[0]) + 8.0), min(98.8, max(_p1[1], _p2[1]) + 8.0))
                _bridged = False
                if math.hypot(_p2[0] - _p1[0], _p2[1] - _p1[1]) <= 22.0:
                    _l1p = _ar.route_1layer_135(_chk_canvas, _g, _unet, 1, _p1, _p2, 0.12, step=0.16, bbox=_bx, bend_penalty=2.5, max_bends=16, emi_isolate=False, clr_pad=0.105, clr_trk=0.105)
                    if _l1p:
                        for _a, _b in zip(_l1p[:-1], _l1p[1:]):
                            _chk_canvas.add_track(_unet, 1, _a[0], _a[1], _b[0], _b[1], 0.12)
                            push_track(_unet, 1, _a[0], _a[1], _b[0], _b[1], 0.12)
                        _bridged = True
                        print(f"  [Post-Bridge] Connected {_unet} ({_pa}->{_pb}) on L1_TOP!")
                if not _bridged:
                    def _get_end_via(_pt):
                        for _vn, _vx, _vy, _, _, _ in _chk_canvas.crit_vias:
                            if _vn == _unet and math.hypot(_vx - _pt[0], _vy - _pt[1]) <= 3.2:
                                return (_vx, _vy), []
                        _sb = (max(1.4, _pt[0] - 3.2), max(1.4, _pt[1] - 3.2), min(98.6, _pt[0] + 3.2), min(98.6, _pt[1] + 3.2))
                        _rv = _ar.find_via_and_l1_stub(_chk_canvas, _g, _unet, _pt, _sb, pref_xy=_pt, w_l1=0.115, via_step=0.20, l1_step=0.14, allow_in_foreign_pour=False, emi_isolate=False, clr_pad=0.105)
                        if not _rv:
                            _rv = _ar.find_via_and_l1_stub(_chk_canvas, _g, _unet, _pt, _sb, pref_xy=_pt, w_l1=0.115, via_step=0.20, l1_step=0.14, allow_in_foreign_pour=True, emi_isolate=False, clr_pad=0.105)
                        return _rv if _rv else (None, None)
                    _v1, _s1 = _get_end_via(_p1)
                    _v2, _s2_pts = _get_end_via(_p2)
                    if _v1 and _v2:
                        for _mlay in (17, 16):
                            for _stp in (0.35, 0.20, 0.14):
                                _mp = _ar.route_1layer_135(_chk_canvas, _g, _unet, _mlay, _v1, _v2, 0.12, step=_stp, bbox=_bx, margin=12.0, bend_penalty=2.5, max_bends=24, max_expansions=220000, emi_isolate=False, clr_pad=0.110, clr_trk=0.108)
                                if _mp:
                                    for _a, _b in zip(_s1[:-1], _s1[1:]):
                                        _chk_canvas.add_track(_unet, 1, _a[0], _a[1], _b[0], _b[1], 0.115)
                                        push_track(_unet, 1, _a[0], _a[1], _b[0], _b[1], 0.115)
                                    _chk_canvas.add_via(_unet, _v1[0], _v1[1], tag="post")
                                    push_via(_unet, _v1[0], _v1[1], 0.25, 0.50)
                                    for _a, _b in zip(_mp[:-1], _mp[1:]):
                                        _chk_canvas.add_track(_unet, _mlay, _a[0], _a[1], _b[0], _b[1], 0.12)
                                        push_track(_unet, _mlay, _a[0], _a[1], _b[0], _b[1], 0.12)
                                    _chk_canvas.add_via(_unet, _v2[0], _v2[1], tag="post")
                                    push_via(_unet, _v2[0], _v2[1], 0.25, 0.50)
                                    for _a, _b in zip(_s2_pts[:-1], _s2_pts[1:]):
                                        _chk_canvas.add_track(_unet, 1, _a[0], _a[1], _b[0], _b[1], 0.115)
                                        push_track(_unet, 1, _a[0], _a[1], _b[0], _b[1], 0.115)
                                    _bridged = True
                                    print(f"  [Post-Bridge] Connected {_unet} ({_pa}->{_pb}) on L{_mlay}!")
                                    break
                            if _bridged:
                                break
        manifest_sig["tracks"] = [{"net": n, "layer": l, "x1": x1, "y1": y1, "x2": x2, "y2": y2, "w": w} for n, l, x1, y1, x2, y2, w in new_tracks]
        manifest_sig["vias"] = [{"net": n, "x": x, "y": y, "drill": dr, "dia": di} for n, x, y, dr, di in new_vias]
        OUT_MANIFEST.write_text(json.dumps(manifest_sig, ensure_ascii=False, indent=2), encoding="utf-8")
        _unrouted = _s2.compute_unrouted_ratlines(placed, _chk_canvas)
        print(f"Final unrouted nets after Post-Bridge: {len(_unrouted)} -> {[(u[0], u[1]) for u in _unrouted]}")

    baseline_ids = json.loads((PLACED_PINS_PATH.parent / "power_baseline_ids.json").read_text(encoding="utf-8"))
    js_vias = [[n, to_mil(x), to_mil(y), to_mil(dr), to_mil(di)] for n, x, y, dr, di in new_vias]
    js_tracks = [[n, l, to_mil(x1), to_mil(y1), to_mil(x2), to_mil(y2), to_mil(w)] for n, l, x1, y1, x2, y2, w in new_tracks]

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

// CRITICAL: Create VIAS BEFORE TRACKS so inner-layer tracks bind immediately to vias!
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
    print(f"Generated {OUT_JS}")


if __name__ == "__main__":
    main()
