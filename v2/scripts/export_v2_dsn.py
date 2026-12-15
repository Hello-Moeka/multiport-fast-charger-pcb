import collections
import json
import math
import pathlib

PLACED_PINS_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\pcb_placed_pins.json")
POWER_MANIFEST_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_power_routing_manifest.json")
CRIT_MANIFEST_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_critical_links_manifest.json")
REMAINING_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_remaining_ratlines.json")
OUT_DSN = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_board.dsn")

MIL_TO_MM = 0.0254
MM_TO_UM = 1000.0
MIL_TO_UM = 25.4

LAYER_ID_TO_NAME = {
    1: "L1_TOP",
    15: "L2_GND",
    16: "L3_PWR",
    17: "L4_OUT",
    18: "L5_GND",
    2: "L6_BOT",
}
ALL_LAYERS = ["L1_TOP", "L2_GND", "L3_PWR", "L4_OUT", "L5_GND", "L6_BOT"]
M3_CENTERS = [(4.5, 4.5), (95.5, 4.5), (4.5, 95.5), (95.5, 95.5)]


def um(v_mm: float) -> int:
    return int(round(v_mm * MM_TO_UM))


def q(s: str) -> str:
    return f'"{s}"' if (not s or any(c in s for c in ' ()"\t\n') or s[0].isdigit()) else s


def is_noisy_net(net: str) -> bool:
    return net.endswith(("_HG", "_LG", "_SW", "_BST")) or net in ("AUX_SW", "AUX_BST")


def is_analog_net(net: str) -> bool:
    return (
        net.endswith(("_COMP", "_COMP_RC", "_NTC", "_NTC_SERIES", "_CSN", "_CSNA", "_VBUS_SENSE"))
        or net in ("AUX_FB", "AUX_RIPPLE")
    )


def poly_bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def point_in_poly(x, y, poly):
    inside = False
    for i in range(len(poly) - 1):
        x1, y1 = poly[i]
        x2, y2 = poly[i + 1]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-15) + x1):
            inside = not inside
    return inside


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


def dist_point_to_rect(px, py, rect):
    x0, y0, x1, y1 = rect
    return math.hypot(max(x0 - px, 0.0, px - x1), max(y0 - py, 0.0, py - y1))


def dist_seg_to_rect(ax, ay, bx, by, rect):
    x0, y0, x1, y1 = rect
    if (x0 <= ax <= x1 and y0 <= ay <= y1) or (x0 <= bx <= x1 and y0 <= by <= y1):
        return 0.0
    edges = [
        (x0, y0, x1, y0),
        (x1, y0, x1, y1),
        (x1, y1, x0, y1),
        (x0, y1, x0, y0),
    ]
    return min(dist_seg_to_seg(ax, ay, bx, by, ex1, ey1, ex2, ey2) for ex1, ey1, ex2, ey2 in edges)


def point_near_poly(x, y, poly, bbox, margin):
    x0, y0, x1, y1 = bbox
    if not (x0 - margin <= x <= x1 + margin and y0 - margin <= y <= y1 + margin):
        return False
    if point_in_poly(x, y, poly):
        return True
    for i in range(len(poly) - 1):
        if dist_seg_to_point(poly[i][0], poly[i][1], poly[i + 1][0], poly[i + 1][1], x, y) <= margin:
            return True
    return False


def circle_oct_pts(cx_mm, cy_mm, r_mm, n=12):
    pts = []
    for i in range(n):
        a = 2.0 * math.pi * i / n
        pts.extend([um(cx_mm + r_mm * math.cos(a)), um(cy_mm + r_mm * math.sin(a))])
    return " ".join(str(v) for v in pts)


def main():
    placed = json.loads(PLACED_PINS_PATH.read_text(encoding="utf-8"))
    pwr = json.loads(POWER_MANIFEST_PATH.read_text(encoding="utf-8"))
    crit = json.loads(CRIT_MANIFEST_PATH.read_text(encoding="utf-8"))
    rem_rls = json.loads(REMAINING_PATH.read_text(encoding="utf-8"))

    # Active unrouted nets (excluding locked USB DP/DM and already-routed VIN/HG/SW/LG/BST power-gate nets)
    active_nets = sorted({
        r["net"] for r in rem_rls
        if not r["net"].endswith(("_DP", "_DM", "_VIN", "_HG", "_LG", "_SW"))
    })
    kelvin_taps = crit["kelvin_taps"]  # net -> {x, y, anchor_layer, r_des}
    poured_nets = {pr["net"] for pr in pwr["pours"] if pr["layer"] in (16, 17)}

    # Build padstacks and component images (1 unique image per designator at origin (0,0)!)
    padstacks = {}  # ps_name -> list of shape lines
    images = {}     # des -> list of (pin_id, ps_name, x_um, y_um, orig_net, layer_id, x_mm, y_mm)

    def get_via_ps(drill_mm: float, dia_mm: float, single_layer: str = None) -> str:
        if single_layer:
            name = f"Via_{int(round(drill_mm*1000))}_{int(round(dia_mm*1000))}_{single_layer}"
            if name not in padstacks:
                d_um = um(dia_mm)
                padstacks[name] = [f"(shape (circle {single_layer} {d_um}))"]
            return name
        name = f"Via_{int(round(drill_mm*1000))}_{int(round(dia_mm*1000))}"
        if name not in padstacks:
            d_um = um(dia_mm)
            padstacks[name] = [f"(shape (circle {ln} {d_um}))" for ln in ALL_LAYERS]
        return name

    # Pre-register standard vias
    routable_via_ps = get_via_ps(0.25, 0.50)
    get_via_ps(0.30, 0.60)
    get_via_ps(0.30, 0.55)
    get_via_ps(0.30, 0.50)
    kelvin_ps = routable_via_ps

    pin_rects = {}  # (des, pin_id) -> (rect_mm, is_tht)
    for des, info in sorted(placed.items()):
        pin_entries = []
        used_pin_ids = collections.Counter()
        for idx, p in enumerate(info["pins"]):
            raw_num = str(p["num"]).strip() or f"NC_{idx}"
            used_pin_ids[raw_num] += 1
            pin_id = raw_num if used_pin_ids[raw_num] == 1 else f"{raw_num}_{used_pin_ids[raw_num]}"
            px_mm, py_mm = round(p["x_mm"], 3), round(p["y_mm"], 3)
            px_um, py_um = um(px_mm), um(py_mm)
            is_tht = (p["layer"] == 12)
            target_layers = ALL_LAYERS if is_tht else ["L1_TOP"]

            ps = p["pad"] or ["RECT", 20, 20]
            if ps[0] == "POLYGON":
                ns = [v for v in ps[1] if isinstance(v, (int, float))]
                xs_mm = [ns[i] * MIL_TO_MM for i in range(0, len(ns) - 1, 2)]
                ys_mm = [ns[i + 1] * MIL_TO_MM for i in range(0, len(ns) - 1, 2)]
                bx0, by0, bx1, by1 = min(xs_mm), min(ys_mm), max(xs_mm), max(ys_mm)
                # For VSON-8 / PDFN5x6 output switches (Q*03 / Q*04), trim concave Drain bbox away from Gate Pin 4
                # so FreeRouting's 45-deg convex bounding octagon NEVER buries Pin 4!
                gate_pins = [gp for gp in info["pins"] if str(gp["num"]) == "4" and gp is not p] if des.endswith(("03", "04")) else []
                if gate_pins:
                    gx, gy = gate_pins[0]["x_mm"], gate_pins[0]["y_mm"]
                    if abs(gy - by1) < abs(gx - bx1) and gy > py_mm:
                        by1 = min(by1, gy - 0.95)
                    elif abs(gy - by0) < abs(gx - bx0) and gy < py_mm:
                        by0 = max(by0, gy + 0.95)
                    elif gx > px_mm:
                        bx1 = min(bx1, gx - 0.95)
                    else:
                        bx0 = max(bx0, gx + 0.95)
                    cx_r, cy_r = 0.5 * (bx0 + bx1), 0.5 * (by0 + by1)
                    px_mm, py_mm = round(cx_r, 3), round(cy_r, 3)
                    px_um, py_um = um(px_mm), um(py_mm)
                    pin_rects[(des, pin_id)] = ((bx0, by0, bx1, by1), is_tht)
                    hx, hy = max(100, um(bx1 - bx0) // 2), max(100, um(by1 - by0) // 2)
                    ps_name = f"R_{2*hx}x{2*hy}_L1"
                    if ps_name not in padstacks:
                        padstacks[ps_name] = [f"(shape (rect {ln} {-hx} {-hy} {hx} {hy}))" for ln in target_layers]
                else:
                    coords = []
                    for i in range(0, len(ns) - 1, 2):
                        coords.append(int(round(ns[i] * MIL_TO_UM)) - px_um)
                        coords.append(int(round(ns[i + 1] * MIL_TO_UM)) - py_um)
                    pin_rects[(des, pin_id)] = ((bx0, by0, bx1, by1), is_tht)
                    ps_name = f"Poly_{des}_{pin_id}"
                    padstacks[ps_name] = [
                        f"(shape (polygon {ln} 0 {' '.join(str(c) for c in coords)}))"
                        for ln in target_layers
                    ]
            else:
                w_mm = float(ps[1]) * MIL_TO_MM
                h_mm = float(ps[2] if len(ps) > 2 else ps[1]) * MIL_TO_MM
                rot = int(round(p.get("rot", 0))) % 360
                if rot in (90, 270):
                    w_mm, h_mm = h_mm, w_mm
                pin_rects[(des, pin_id)] = ((px_mm - w_mm / 2.0, py_mm - h_mm / 2.0, px_mm + w_mm / 2.0, py_mm + h_mm / 2.0), is_tht)
                w_um, h_um = um(w_mm), um(h_mm)
                if ps[0] == "ELLIPSE" and abs(w_um - h_um) <= 15:
                    ps_name = f"C_{w_um}_{'THT' if is_tht else 'L1'}"
                    if ps_name not in padstacks:
                        padstacks[ps_name] = [f"(shape (circle {ln} {w_um}))" for ln in target_layers]
                else:
                    ps_name = f"R_{w_um}x{h_um}_{'THT' if is_tht else 'L1'}"
                    if ps_name not in padstacks:
                        hx, hy = w_um // 2, h_um // 2
                        padstacks[ps_name] = [f"(shape (rect {ln} {-hx} {-hy} {hx} {hy}))" for ln in target_layers]

            pin_entries.append((pin_id, ps_name, px_um, py_um, p["net"], p["layer"], px_mm, py_mm))
        images[des] = pin_entries

    # Add 6 virtual Kelvin L3 anchor components so CSN/CSNA route strictly from R101..R601 inner edges
    for net_csn, kt in sorted(kelvin_taps.items()):
        vdes = f"KELVIN_{kt['r_des']}"
        images[vdes] = [("1", kelvin_ps, um(kt["x"]), um(kt["y"]), net_csn, 16, kt["x"], kt["y"])]
        pin_rects[(vdes, "1")] = ((kt["x"] - 0.25, kt["y"] - 0.25, kt["x"] + 0.25, kt["y"] + 0.25), False)

    # Add pour/SW anchor pins for active power-rail control nets (Ck_VIN, Ak_VIN, Ak_VBUS, Ck_SW, Ak_SW)
    # so U101..U601 route directly into their pours/SW copper while existing power islands stay *_PWR!
    pour_anchor_ps_l3 = get_via_ps(0.25, 0.50, "L3_PWR")
    pour_anchor_ps_l34 = "Via_250_500_L34"
    padstacks[pour_anchor_ps_l34] = ["(shape (circle L3_PWR 540))", "(shape (circle L4_OUT 540))"]
    pour_active_nets = set()
    anchor_coords = {
        "C1_VIN": (40.95, 89.20, pour_anchor_ps_l3, 16),
        "C2_VIN": (40.95, 76.10, pour_anchor_ps_l3, 16),
        "C3_VIN": (40.95, 63.00, pour_anchor_ps_l3, 16),
        "C4_VIN": (40.95, 49.90, pour_anchor_ps_l3, 16),
        "A1_VIN": (42.05, 34.60, pour_anchor_ps_l3, 16),
        "A2_VIN": (42.05, 17.60, pour_anchor_ps_l3, 16),
        "A1_VBUS": (91.00, 37.70, routable_via_ps, 16),
        "A2_VBUS": (91.00, 20.70, routable_via_ps, 16),
        "C1_SW": (44.60, 87.20, pour_anchor_ps_l34, 16),
        "C2_SW": (44.60, 74.10, pour_anchor_ps_l34, 16),
        "C3_SW": (44.60, 61.00, pour_anchor_ps_l34, 16),
        "C4_SW": (44.60, 47.90, pour_anchor_ps_l34, 16),
        "A1_SW": (45.70, 32.60, pour_anchor_ps_l34, 16),
        "A2_SW": (45.70, 15.60, pour_anchor_ps_l34, 16),
    }
    for anet, (ax, ay, aps, alay) in anchor_coords.items():
        if anet in active_nets:
            pour_active_nets.add(anet)
            vdes = f"ANCHOR_{anet}"
            images[vdes] = [("1", aps, um(ax), um(ay), anet, alay, ax, ay)]
            pin_rects[(vdes, "1")] = ((ax - 0.25, ay - 0.25, ax + 0.25, ay + 0.25), False)

    # Map every pad -> DSN net name:
    # - East-side power pins (px_mm > 50.0) on kelvin_taps (A1/A2_VOUT, A1/A2_CSNA) -> *_PWR
    # - Non-(U, R507, R607, ANCHOR_) east-side pins on pour_active_nets -> *_PWR
    raw_net_pins = collections.defaultdict(list)  # dsn_net -> list of (des, pin_id, rect, is_tht, lay_id)
    for des, pins in images.items():
        for pin_id, ps_name, px_um, py_um, net, lay, px_mm, py_mm in pins:
            if not net:
                continue
            dsn_net = net
            if net in kelvin_taps and not des.startswith("KELVIN_") and px_mm > 50.0:
                dsn_net = f"{net}_PWR"
            elif net in pour_active_nets and not des.startswith(("U", "ANCHOR_")) and des not in ("R507", "R607") and px_mm > 50.0:
                dsn_net = f"{net}_PWR"
            prect, is_tht = pin_rects[(des, pin_id)]
            raw_net_pins[dsn_net].append((des, pin_id, prect, is_tht, lay))

    def l34_keepout_pts(pr):
        pts = list(pr["pts_mm"])
        if pr["net"] == "A2_VIN":
            xmax_trim = round(max(p[0] for p in pts) - 1.35, 3)
            return [
                (20.85, 14.30),
                (22.60, 14.30),
                (22.60, 10.40),
                (xmax_trim, 10.40),
                (xmax_trim, 21.20),
                (20.85, 21.20),
            ]
        elif pr["net"].endswith("_VIN"):
            xmax = max(p[0] for p in pts)
            return [(round(xmax - 1.35, 3) if abs(p[0] - xmax) < 0.05 else p[0], p[1]) for p in pts[:-1]]
        return [tuple(pt) for pt in pts[:-1]]

    # Inner L3/L4 pour polygons matching emitted wire_keepouts (closed for point_near_poly)
    l34_pours = []
    for pr in pwr["pours"]:
        if pr["layer"] in (16, 17):
            kpts = l34_keepout_pts(pr)
            kclosed = kpts + [kpts[0]]
            l34_pours.append((pr["net"], pr["layer"], kclosed, poly_bbox(kclosed), kpts))

    def clip_track_outside_same_net_pour(net, lay_id, x1, y1, x2, y2, w):
        same_pours = [(ppoly, pb) for pnet, play, ppoly, pb, _ in l34_pours if pnet == net and play == lay_id]
        if not same_pours:
            return [(x1, y1, x2, y2)]
        seg_len = math.hypot(x2 - x1, y2 - y1)
        if seg_len < 1e-6:
            return []
        margin = 0.22 + w / 2.0

        def is_near(px, py):
            return any(point_near_poly(px, py, ppoly, pb, margin) for ppoly, pb in same_pours)

        n_steps = max(40, int(math.ceil(seg_len / 0.03)))
        ts = [i / n_steps for i in range(n_steps + 1)]
        outside = [not is_near(x1 + t * (x2 - x1), y1 + t * (y2 - y1)) for t in ts]
        if all(outside):
            return [(x1, y1, x2, y2)]
        if not any(outside):
            return []

        def refine_boundary(t_in, t_out):
            a, b = t_in, t_out
            for _ in range(16):
                mid = 0.5 * (a + b)
                if not is_near(x1 + mid * (x2 - x1), y1 + mid * (y2 - y1)):
                    b = mid
                else:
                    a = mid
            return b

        kept = []
        i = 0
        while i <= n_steps:
            if not outside[i]:
                i += 1
                continue
            j = i
            while j + 1 <= n_steps and outside[j + 1]:
                j += 1
            t0 = 0.0 if i == 0 else refine_boundary(ts[i - 1], ts[i])
            t1 = 1.0 if j == n_steps else refine_boundary(ts[j + 1], ts[j])
            nx1, ny1 = round(x1 + t0 * (x2 - x1), 3), round(y1 + t0 * (y2 - y1), 3)
            nx2, ny2 = round(x1 + t1 * (x2 - x1), 3), round(y1 + t1 * (y2 - y1), 3)
            if math.hypot(nx2 - nx1, ny2 - ny1) >= 0.15 and not is_near(0.5 * (nx1 + nx2), 0.5 * (ny1 + ny2)):
                if is_near(nx1, ny1):
                    t0 = min(t1, t0 + 0.004 / max(seg_len, 0.01))
                    nx1, ny1 = round(x1 + t0 * (x2 - x1), 3), round(y1 + t0 * (y2 - y1), 3)
                if is_near(nx2, ny2):
                    t1 = max(t0, t1 - 0.004 / max(seg_len, 0.01))
                    nx2, ny2 = round(x1 + t1 * (x2 - x1), 3), round(y1 + t1 * (y2 - y1), 3)
                if math.hypot(nx2 - nx1, ny2 - ny1) >= 0.15 and not is_near(nx1, ny1) and not is_near(nx2, ny2):
                    kept.append((nx1, ny1, nx2, ny2))
            i = j + 1
        return kept

    raw_prot_wires = []  # (dsn_net, lay_name, w_um, pts_um, pts_mm, w_mm)
    raw_prot_vias = []   # (dsn_net, vps, vx_um, vy_um, vx_mm, vy_mm, dia_mm)

    for tr in pwr["tracks"]:
        n = tr["net"]
        segs = (clip_track_outside_same_net_pour(n, tr["layer"], tr["x1"], tr["y1"], tr["x2"], tr["y2"], tr["w"])
                if tr["layer"] in (16, 17) else [(tr["x1"], tr["y1"], tr["x2"], tr["y2"])])
        dsn_net = f"{n}_PWR" if (n in kelvin_taps or n in pour_active_nets) else n
        lay_name = LAYER_ID_TO_NAME[tr["layer"]]
        for sx1, sy1, sx2, sy2 in segs:
            raw_prot_wires.append((dsn_net, lay_name, um(tr["w"]),
                                   [(um(sx1), um(sy1)), (um(sx2), um(sy2))],
                                   (sx1, sy1, sx2, sy2), tr["w"]))

    for vr in pwr["vias"]:
        n = vr["net"]
        dsn_net = f"{n}_PWR" if (n in kelvin_taps or n in pour_active_nets) else n
        vps = get_via_ps(vr["drill"], vr["dia"])
        raw_prot_vias.append((dsn_net, vps, um(vr["x"]), um(vr["y"]), vr["x"], vr["y"], vr["dia"]))

    for tr in crit["tracks"]:
        n = tr["net"]
        dsn_n = n
        if n in kelvin_taps and max(tr["x1"], tr["x2"]) > 50.0:
            # Skip L3 segment touching KELVIN_* anchor; keep L1 east segment as *_PWR
            kt = kelvin_taps[n]
            if tr["layer"] == 16 and min(math.hypot(tr["x1"] - kt["x"], tr["y1"] - kt["y"]), math.hypot(tr["x2"] - kt["x"], tr["y2"] - kt["y"])) < 0.15:
                continue
            dsn_n = f"{n}_PWR"
        lay_name = LAYER_ID_TO_NAME[tr["layer"]]
        raw_prot_wires.append((dsn_n, lay_name, um(tr["w"]),
                               [(um(tr["x1"]), um(tr["y1"])), (um(tr["x2"]), um(tr["y2"]))],
                               (tr["x1"], tr["y1"], tr["x2"], tr["y2"]), tr["w"]))

    for vr in crit["vias"]:
        n = vr["net"]
        dsn_n = n
        if n in kelvin_taps and vr["x"] > 50.0:
            kt = kelvin_taps[n]
            if math.hypot(vr["x"] - kt["x"], vr["y"] - kt["y"]) < 0.15:
                continue
            dsn_n = f"{n}_PWR"
        vps = get_via_ps(vr["drill"], vr["dia"])
        raw_prot_vias.append((dsn_n, vps, um(vr["x"]), um(vr["y"]), vr["x"], vr["y"], vr["dia"]))

    # Split non-GND protected nets into physically connected islands so FreeRouting never sees
    # phantom unrouted connections across omitted L3/L4 pours or multi-island power traces!
    net_pins = collections.defaultdict(list)
    protected_wires = []
    protected_vias = []
    split_origin = {}  # final_net_name -> base_net_name
    island_count = 0

    all_raw_nets = sorted(set(raw_net_pins.keys()) | {w[0] for w in raw_prot_wires} | {v[0] for v in raw_prot_vias})
    for base_net in all_raw_nets:
        pins_n = raw_net_pins.get(base_net, [])
        wires_n = [w for w in raw_prot_wires if w[0] == base_net]
        vias_n = [v for v in raw_prot_vias if v[0] == base_net]

        if base_net in active_nets:
            for p in pins_n:
                net_pins[base_net].append(f"{p[0]}-{p[1]}")
            for _, ln, w_um, pts_um, _, _ in wires_n:
                protected_wires.append((base_net, ln, w_um, pts_um))
            for _, vps, vx_um, vy_um, _, _, _ in vias_n:
                protected_vias.append((base_net, vps, vx_um, vy_um))
            split_origin[base_net] = base_net
            continue

        # DSU over [pins..., vias..., wires...]
        n_p, n_v, n_w = len(pins_n), len(vias_n), len(wires_n)
        tot = n_p + n_v + n_w
        parent = list(range(tot))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        # Pad <-> Wire & Pad <-> Via (strict physical overlap -0.005mm so FreeRouting NEVER sees phantom ratlines!)
        for ip, (_, _, prect, is_tht, play) in enumerate(pins_n):
            p_lay = "THT" if is_tht else LAYER_ID_TO_NAME.get(play, "L1_TOP")
            for iv, (_, vps_n, _, _, vx, vy, vdia) in enumerate(vias_n):
                if vps_n.endswith("_L3_PWR") and not is_tht and p_lay != "L3_PWR":
                    continue
                if dist_point_to_rect(vx, vy, prect) <= vdia / 2.0 - 0.005:
                    union(ip, n_p + iv)
            for iw, (_, wln, _, _, (wx1, wy1, wx2, wy2), ww) in enumerate(wires_n):
                if is_tht or wln == p_lay:
                    if dist_seg_to_rect(wx1, wy1, wx2, wy2, prect) <= ww / 2.0 - 0.005:
                        union(ip, n_p + n_v + iw)

        # Via <-> Wire & Via <-> Via
        for iv, (_, vps_n, _, _, vx, vy, vdia) in enumerate(vias_n):
            for iv2 in range(iv + 1, n_v):
                vx2, vy2, vdia2 = vias_n[iv2][4], vias_n[iv2][5], vias_n[iv2][6]
                if math.hypot(vx - vx2, vy - vy2) <= (vdia + vdia2) / 2.0 - 0.005:
                    union(n_p + iv, n_p + iv2)
            for iw, (_, wln, _, _, (wx1, wy1, wx2, wy2), ww) in enumerate(wires_n):
                if vps_n.endswith("_L3_PWR") and wln != "L3_PWR":
                    continue
                if dist_seg_to_point(wx1, wy1, wx2, wy2, vx, vy) <= (vdia + ww) / 2.0 - 0.005:
                    union(n_p + iv, n_p + n_v + iw)

        # Wire <-> Wire (same layer)
        for iw1 in range(n_w):
            ln1 = wires_n[iw1][1]
            x1a, y1a, x1b, y1b = wires_n[iw1][4]
            w1 = wires_n[iw1][5]
            for iw2 in range(iw1 + 1, n_w):
                if wires_n[iw2][1] != ln1:
                    continue
                x2a, y2a, x2b, y2b = wires_n[iw2][4]
                w2 = wires_n[iw2][5]
                if dist_seg_to_seg(x1a, y1a, x1b, y1b, x2a, y2a, x2b, y2b) <= (w1 + w2) / 2.0 - 0.005:
                    union(n_p + n_v + iw1, n_p + n_v + iw2)

        comp_pins = collections.defaultdict(list)
        comp_vias = collections.defaultdict(list)
        comp_wires = collections.defaultdict(list)
        for ip in range(n_p):
            comp_pins[find(ip)].append(pins_n[ip])
        for iv in range(n_v):
            comp_vias[find(n_p + iv)].append(vias_n[iv])
        for iw in range(n_w):
            comp_wires[find(n_p + n_v + iw)].append(wires_n[iw])

        pin_roots = sorted(comp_pins.keys())
        root_to_name = {}
        for idx_c, r in enumerate(pin_roots):
            sub_name = base_net if len(pin_roots) == 1 and not comp_vias and not comp_wires else f"{base_net}__i{idx_c}"
            root_to_name[r] = sub_name
            split_origin[sub_name] = base_net
            for p in comp_pins[r]:
                net_pins[sub_name].append(f"{p[0]}-{p[1]}")
            island_count += 1

        for r, vs in comp_vias.items():
            target_n = root_to_name.get(r, f"{base_net}__vw{r}")
            split_origin.setdefault(target_n, base_net)
            for _, vps, vx_um, vy_um, _, _, _ in vs:
                protected_vias.append((target_n, vps, vx_um, vy_um))
        for r, ws in comp_wires.items():
            target_n = root_to_name.get(r, f"{base_net}__vw{r}")
            split_origin.setdefault(target_n, base_net)
            for _, ln, w_um, pts_um, _, _ in ws:
                protected_wires.append((target_n, ln, w_um, pts_um))

    # Classify nets for FreeRouting rules
    cls_noisy = []
    cls_noisy_prot = []
    cls_analog = []
    cls_pwr_ctrl = []
    cls_default = []
    cls_protected = []
    cls_gnd = []

    all_dsn_nets = sorted(set(net_pins.keys()) | set(split_origin.keys()))
    for n in all_dsn_nets:
        orig = split_origin.get(n, n)
        if n == "GND":
            cls_gnd.append(n)
        elif n not in active_nets:
            if orig.endswith("_SW_PWR") or is_noisy_net(orig):
                cls_noisy_prot.append(n)
            else:
                cls_protected.append(n)
        elif is_noisy_net(n):
            cls_noisy.append(n)
        elif is_analog_net(n):
            cls_analog.append(n)
        elif n.endswith(("_VIN", "_VBUS", "_GATE")):
            cls_pwr_ctrl.append(n)
        else:
            cls_default.append(n)

    # Assemble Specctra .dsn
    lines = []
    a = lines.append
    a('(pcb "v2_board.dsn"')
    a('  (parser')
    a('    (string_quote ")')
    a('    (space_in_quoted_tokens on)')
    a('    (host_cad "JLCEDA_Pro")')
    a('    (host_version "4.1.117")')
    a('  )')
    a('  (resolution um 1)')
    a('  (unit um)')
    a('  (structure')
    a('    (layer L1_TOP (type signal) (property (index 0)))')
    a('    (layer L2_GND (type signal) (property (index 1)))')
    a('    (layer L3_PWR (type signal) (direction horizontal) (property (index 2)))')
    a('    (layer L4_OUT (type signal) (direction vertical) (property (index 3)))')
    a('    (layer L5_GND (type signal) (property (index 4)))')
    a('    (layer L6_BOT (type signal) (property (index 5)))')
    a('    (boundary (rect pcb 0 0 100000 100000))')

    # Board-edge 0.8 mm copper keepout strips on active signal layers (L2/L5/L6 are type power -> unroutable natively)
    for sig_lay in ("L1_TOP", "L3_PWR", "L4_OUT"):
        a(f'    (keepout "" (rect {sig_lay} 0 0 100000 800))')
        a(f'    (keepout "" (rect {sig_lay} 0 99200 100000 100000))')
        a(f'    (keepout "" (rect {sig_lay} 0 0 800 100000))')
        a(f'    (keepout "" (rect {sig_lay} 99200 0 100000 100000))')

    # M3 mechanical hole & USB4145 NPTH keepouts + via_keepouts
    for sig_lay in ("L1_TOP", "L3_PWR", "L4_OUT"):
        for mx, my in M3_CENTERS:
            oct_str = circle_oct_pts(mx, my, 3.25, n=12)
            a(f'    (keepout "" (polygon {sig_lay} 0 {oct_str}))')
            a(f'    (via_keepout "" (polygon {sig_lay} 0 {oct_str}))')
        for k in range(1, 5):
            jx, jy = placed[f"J{k}01"]["x_mm"], placed[f"J{k}01"]["y_mm"]
            oct_l = circle_oct_pts(jx - 4.00, jy, 0.55, n=8)
            oct_r = circle_oct_pts(jx + 4.00, jy, 0.65, n=8)
            a(f'    (keepout "" (polygon {sig_lay} 0 {oct_l}))')
            a(f'    (via_keepout "" (polygon {sig_lay} 0 {oct_l}))')
            a(f'    (keepout "" (polygon {sig_lay} 0 {oct_r}))')
            a(f'    (via_keepout "" (polygon {sig_lay} 0 {oct_r}))')

    # Inner L3/L4 power pour wire_keepouts (allows through-vias to punch clean antipads, blocks foreign wires!)
    for _, play, _, _, pts_poly in l34_pours:
        lay_name = LAYER_ID_TO_NAME[play]
        poly_str = " ".join(f"{um(px)} {um(py)}" for px, py in pts_poly)
        a(f'    (wire_keepout "" (polygon {lay_name} 0 {poly_str}))')

    a(f'    (via {routable_via_ps})')
    a('    (control (via_at_smd off))')
    a('    (rule')
    a('      (width 120)')
    a('      (clearance 108)')
    a('      (clearance 105 (type default_smd))')
    a('      (clearance 105 (type smd_smd))')
    a('      (clearance 125 (type smd_via))')
    a('      (clearance 135 (type via_via))')
    a('      (clearance 125 (type wire_via))')
    a('    )')
    a('    (autoroute_settings')
    a('      (fanout off)')
    a('      (autoroute on)')
    a('      (postroute on)')
    a('      (vias on)')
    a('      (via_costs 8)')
    a('      (plane_via_costs 5)')
    a('      (start_ripup_costs 100)')
    a('      (start_pass_no 1)')
    a('      (layer_rule L1_TOP (active on) (preferred_direction horizontal) (preferred_direction_trace_costs 2.8) (against_preferred_direction_trace_costs 3.2))')
    a('      (layer_rule L2_GND (active off) (preferred_direction horizontal) (preferred_direction_trace_costs 10.0) (against_preferred_direction_trace_costs 10.0))')
    a('      (layer_rule L3_PWR (active on) (preferred_direction horizontal) (preferred_direction_trace_costs 1.0) (against_preferred_direction_trace_costs 2.8))')
    a('      (layer_rule L4_OUT (active on) (preferred_direction vertical) (preferred_direction_trace_costs 1.0) (against_preferred_direction_trace_costs 2.8))')
    a('      (layer_rule L5_GND (active off) (preferred_direction vertical) (preferred_direction_trace_costs 10.0) (against_preferred_direction_trace_costs 10.0))')
    a('      (layer_rule L6_BOT (active off) (preferred_direction vertical) (preferred_direction_trace_costs 10.0) (against_preferred_direction_trace_costs 10.0))')
    a('    )')
    a('  )')

    # Placement
    a('  (placement')
    for des in sorted(images.keys()):
        a(f'    (component {q(des)} (place {q(des)} 0 0 front 0))')
    a('  )')

    # Library (Images + Padstacks)
    a('  (library')
    for des, pins in sorted(images.items()):
        a(f'    (image {q(des)}')
        for pin_id, ps_name, px_um, py_um, _, _, _, _ in pins:
            a(f'      (pin {q(ps_name)} {q(pin_id)} {px_um} {py_um})')
        a('    )')
    for ps_name, shape_lines in sorted(padstacks.items()):
        a(f'    (padstack {q(ps_name)}')
        for sl in shape_lines:
            a(f'      {sl}')
        a('      (attach off)')
        a('    )')
    a('  )')

    # Network & Classes + 3W class_class rule
    a('  (network')
    for n in all_dsn_nets:
        if net_pins[n]:
            pins_str = " ".join(q(p) for p in net_pins[n])
            a(f'    (net {q(n)} (pins {pins_str}))')
        else:
            a(f'    (net {q(n)})')

    if cls_default:
        a(f'    (class cls_default {" ".join(q(n) for n in cls_default)} (circuit (use_via {routable_via_ps})) (rule (width 120) (clearance 108)))')
    if cls_noisy:
        a(f'    (class cls_noisy {" ".join(q(n) for n in cls_noisy)} (circuit (use_via {routable_via_ps})) (rule (width 135) (clearance 115)))')
    if cls_analog:
        a(f'    (class cls_analog {" ".join(q(n) for n in cls_analog)} (circuit (use_via {routable_via_ps})) (rule (width 120) (clearance 108)))')
    if cls_pwr_ctrl:
        a(f'    (class cls_pwr_ctrl {" ".join(q(n) for n in cls_pwr_ctrl)} (circuit (use_via {routable_via_ps})) (rule (width 130) (clearance 110)))')
    if cls_noisy_prot:
        a(f'    (class cls_noisy_prot {" ".join(q(n) for n in cls_noisy_prot)} (rule (width 150) (clearance 115)))')
    if cls_gnd:
        a(f'    (class cls_gnd {" ".join(q(n) for n in cls_gnd)} (circuit (use_via {routable_via_ps})) (rule (width 150) (clearance 115)))')
    if cls_protected:
        a(f'    (class cls_protected {" ".join(q(n) for n in cls_protected)} (rule (width 150) (clearance 115)))')

    # Plan A relaxed Tier-2 spacing (200 um = 0.20 mm on L3/L4 so QFN slow signals never choke)
    if cls_noisy and cls_analog:
        a('    (class_class (classes cls_noisy cls_analog)')
        a('      (rule (clearance 155))')
        a('      (layer_rule L3_PWR (rule (clearance 200)))')
        a('      (layer_rule L4_OUT (rule (clearance 200)))')
        a('    )')
    if cls_noisy_prot and cls_analog:
        a('    (class_class (classes cls_noisy_prot cls_analog)')
        a('      (rule (clearance 155))')
        a('      (layer_rule L3_PWR (rule (clearance 200)))')
        a('      (layer_rule L4_OUT (rule (clearance 200)))')
        a('    )')
    a('  )')

    # Protected Pre-Routing
    a('  (wiring')
    for dsn_net, vps, vx_um, vy_um in protected_vias:
        a(f'    (via {q(vps)} {vx_um} {vy_um} (net {q(dsn_net)}) (type protect))')
    for dsn_net, lay_name, w_um, pts in protected_wires:
        coord_str = " ".join(f"{x} {y}" for x, y in pts)
        a(f'    (wire (path {lay_name} {w_um} {coord_str}) (net {q(dsn_net)}) (type protect))')
    a('  )')
    a(')')

    OUT_DSN.write_text("\n".join(lines), encoding="utf-8")
    act_rls = sum(max(0, len(net_pins[n]) - 1) for n in active_nets if n in net_pins)
    print(f"Exported {OUT_DSN}: active_nets={len(active_nets)} (expected_rls={act_rls}), "
          f"protected_islands={island_count}, protected_nets={len(cls_protected)+len(cls_noisy_prot)}, "
          f"images={len(images)}, padstacks={len(padstacks)}, prot_wires={len(protected_wires)}, prot_vias={len(protected_vias)}")


if __name__ == "__main__":
    main()
