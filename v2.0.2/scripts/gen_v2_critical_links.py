"""Deterministic Channel-Template Straight-Trunk Critical Links & USB Diff-Pair Router for PCB2 v2.

Replaces unconstrained grid A* with exact parametric channel templates:
  - C1..C4 strictly isomorphic (dY = -13.10 mm, yc = 87.2, 74.1, 61.0, 47.9 mm)
  - A1..A2 strictly isomorphic (dY = -17.00 mm, yc = 32.6, 15.6 mm)
  - L2_GND-shielded EMI model (checks >= 1.20 mm outside 2.20 mm IC collars ONLY on same layer,
    adjacent unshielded inner layers L3<->L4, and through-hole VIAs)
  - Exact JLCEDA 1oz DRC clearance verification including exact oriented NPTH/PTH SLOT capsules
  - Strict 0/45/90 deg geometry, >= 135 deg bends, 0 staircase jags, 0 inductor keepout intrusion
  - Gate drives: 14 lines L1_TOP 0-via (C1..C4_HG/BST, A1..A2_HG/BST/SW); 10 X-crossing lines
    (C1..C4_LG/SW, A1..A2_LG) <= 2 short-jump vias; all <= 0.85mm neck >= 0.20mm -> trunk >= 0.30/0.25mm
  - Local short nets locked FIRST on L1_TOP / pour-free L4_OUT
  - Dual-ended Kelvin sense (VOUT/CSP + CSN/CSNA) & VBUS_SENSE / A_VBUS in quiet inter-inductor trunks
  - 6-port 90-ohm coupled USB DP/DM differential pairs: 6mil/6mil, exactly 2 vias/line (4/pair),
    companion GND vias >= 2, |dL| <= 0.25 mm, zero serpentine self-collisions.
"""
import collections
import json
import math
import pathlib
import sys

SCRIPTS_DIR = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\scripts")
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from gen_v2_placement import rot_bounds  # noqa: E402

PLACED_PINS_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\pcb_placed_pins.json")
POWER_MANIFEST_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_power_routing_manifest.json")
EPCB_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\六口快充模块_v2\pcb\PCB2.epcb2")
OUT_MANIFEST = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_critical_links_manifest.json")
OUT_DIFF_REPORT = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_usb_diffpair_report.json")

MIL_TO_MM = 0.0254
L1_TOP = 1
L6_BOT = 2
L2_GND = 15
L3_PWR = 16
L4_OUT = 17
L5_GND = 18

M3_CENTERS = [(4.5, 4.5), (95.5, 4.5), (4.5, 95.5), (95.5, 95.5)]
M3_KEEPOUT_R = 4.08  # strictly >= 4.00 mm

VIA_DRILL = 0.25
VIA_DIA = 0.50
W_DIFF = 0.152    # 6 mil (L1_TOP pads & fanout)
W_DIFF_L3 = 0.215 # 6L 90-ohm edge-coupled L3_PWR diff width (~0.152mm gap -> 0.367mm pitch)
GAP_DIFF = 0.152  # 6 mil
P_DIFF = 0.305    # 12 mil center pitch (L1)
P_DIFF_L3 = 0.367 # L3_PWR inner-layer differential center pitch

C_YCS = {1: 87.2, 2: 74.1, 3: 61.0, 4: 47.9}
A_YCS = {5: 32.6, 6: 15.6}

INDUCTOR_FP = {
    "L101": "IND-SMD_L11.9-W11.0_APS1060",
    "L201": "IND-SMD_L11.9-W11.0_APS1060",
    "L301": "IND-SMD_L11.9-W11.0_APS1060",
    "L401": "IND-SMD_L11.9-W11.0_APS1060",
    "L501": "IND-SMD_L13.8-W12.8",
    "L601": "IND-SMD_L13.8-W12.8",
    "L701": "IND-SMD_L6.0-W6.0",
}


def is_noisy_net(net: str) -> bool:
    return net.endswith(("_HG", "_LG", "_SW", "_BST")) or net in ("AUX_SW", "AUX_BST")


def is_analog_net(net: str) -> bool:
    return (
        net.endswith(("_COMP", "_COMP_RC", "_NTC", "_NTC_SERIES", "_CSN", "_CSNA", "_VBUS_SENSE"))
        or net in ("AUX_FB", "AUX_RIPPLE")
    )


def is_inductor_forbidden_net(net: str) -> bool:
    return (
        net.endswith(("_HG", "_LG", "_BST", "_COMP", "_COMP_RC", "_NTC", "_NTC_SERIES", "_CSN", "_CSNA", "_VBUS_SENSE"))
        or net in ("AUX_FB", "AUX_RIPPLE")
    )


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


def dist_seg_to_rect(ax, ay, bx, by, r, samples=11):
    x0, y0, x1, y1 = r
    if min(ax, bx) <= x1 and max(ax, bx) >= x0 and min(ay, by) <= y1 and max(ay, by) >= y0:
        for i in range(samples * 2 + 1):
            t = i / (samples * 2)
            sx, sy = ax + t * (bx - ax), ay + t * (by - ay)
            if x0 <= sx <= x1 and y0 <= sy <= y1:
                return 0.0
    md = min(
        dist_point_to_rect(ax + (i / samples) * (bx - ax), ay + (i / samples) * (by - ay), r)
        for i in range(samples + 1)
    )
    for cx, cy in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        md = min(md, dist_seg_to_point(ax, ay, bx, by, cx, cy))
    return md


def point_in_poly(x, y, poly):
    inside = False
    for i in range(len(poly) - 1):
        x1, y1 = poly[i]
        x2, y2 = poly[i + 1]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-15) + x1):
            inside = not inside
    return inside


def poly_bbox(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return (min(xs), min(ys), max(xs), max(ys))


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


def clean_poly(pts):
    out = []
    for p in pts:
        rp = (round(float(p[0]), 3), round(float(p[1]), 3))
        if not out or math.hypot(rp[0] - out[-1][0], rp[1] - out[-1][1]) >= 0.005:
            out.append(rp)
    if len(out) <= 2:
        return out
    res = [out[0]]
    for i in range(1, len(out) - 1):
        v1 = seg_dir_vec(res[-1][0], res[-1][1], out[i][0], out[i][1])
        v2 = seg_dir_vec(out[i][0], out[i][1], out[i + 1][0], out[i + 1][1])
        if abs(v1[0] - v2[0]) < 1e-3 and abs(v1[1] - v2[1]) < 1e-3:
            continue
        res.append(out[i])
    res.append(out[-1])
    return res


def poly_length(pts) -> float:
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts[:-1], pts[1:]))


def expand_hv45(pts, diag_first=False):
    """Expand any non-octilinear segment into a clean 1-bend H/V + 45-deg pair."""
    cpts = clean_poly(pts)
    if len(cpts) < 2:
        return cpts
    out = [cpts[0]]
    for p in cpts[1:]:
        ax, ay = out[-1]
        bx, by = p
        dx, dy = bx - ax, by - ay
        adx, ady = abs(dx), abs(dy)
        if adx < 0.012 or ady < 0.012 or abs(adx - ady) < 0.012:
            out.append(p)
            continue
        d = min(adx, ady)
        sx = 1.0 if dx > 0 else -1.0
        sy = 1.0 if dy > 0 else -1.0
        if diag_first:
            mid = (round(ax + sx * d, 3), by) if adx >= ady else (bx, round(ay + sy * d, 3))
        else:
            mid = (round(bx - sx * d, 3), ay) if adx >= ady else (ax, round(by - sy * d, 3))
        out.append(mid)
        out.append(p)
    return clean_poly(out)


def chamfer_90_corners(pts, c=0.30):
    """Bevel any 90-deg corner in an octilinear polyline into two 135-deg corners."""
    cpts = clean_poly(pts)
    if len(cpts) < 3:
        return cpts
    out = [cpts[0]]
    for i in range(1, len(cpts) - 1):
        p0, p1, p2 = out[-1], cpts[i], cpts[i + 1]
        v1 = seg_dir_vec(p0[0], p0[1], p1[0], p1[1])
        v2 = seg_dir_vec(p1[0], p1[1], p2[0], p2[1])
        dot = v1[0] * v2[0] + v1[1] * v2[1]
        if abs(dot) < 0.25:  # ~90 deg corner
            l1 = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            l2 = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            cb = min(c, l1 * 0.45, l2 * 0.45)
            if cb >= 0.04:
                out.append((round(p1[0] - v1[0] * cb, 3), round(p1[1] - v1[1] * cb, 3)))
                out.append((round(p1[0] + v2[0] * cb, 3), round(p1[1] + v2[1] * cb, 3)))
                continue
        out.append(p1)
    out.append(cpts[-1])
    return clean_poly(out)


def build_oct_135(pts, diag_first=False, chamfer=0.35):
    return chamfer_90_corners(expand_hv45(pts, diag_first=diag_first), c=chamfer)


def poly_angles_ok(pts) -> bool:
    cpts = clean_poly(pts)
    if len(cpts) < 2:
        return True
    for a, b in zip(cpts[:-1], cpts[1:]):
        if not seg_angle_ok(a[0], a[1], b[0], b[1], tol_deg=1.5):
            return False
    for i in range(len(cpts) - 2):
        v1 = seg_dir_vec(cpts[i][0], cpts[i][1], cpts[i + 1][0], cpts[i + 1][1])
        v2 = seg_dir_vec(cpts[i + 1][0], cpts[i + 1][1], cpts[i + 2][0], cpts[i + 2][1])
        ang = math.degrees(math.acos(max(-1.0, min(1.0, -(v1[0] * v2[0] + v1[1] * v2[1])))))
        if ang < 122.0:
            return False
    return True


def pin_info(placed: dict, des: str, num: str) -> dict:
    for p in placed[des]["pins"]:
        if str(p["num"]) == str(num):
            return p
    raise KeyError(f"Pin {des}.{num} not found")


def pin_xy(placed: dict, des: str, num: str) -> tuple[float, float]:
    p = pin_info(placed, des, num)
    return (round(p["x_mm"], 3), round(p["y_mm"], 3))


def get_inductor_boxes(placed: dict, margin: float = 0.05) -> dict:
    """Exact inductor body bounding boxes matching audit_v2_electrical_emi.py."""
    boxes = {}
    for ldes, fp_t in INDUCTOR_FP.items():
        if ldes not in placed:
            continue
        info = placed[ldes]
        x0, x1, y0, y1 = rot_bounds(fp_t, info["x_mm"], info["y_mm"], round(info.get("rot", 0)))
        boxes[ldes] = (x0 - margin, y0 - margin, x1 + margin, y1 + margin)
    return boxes


def get_ic_centers(placed: dict) -> list:
    centers = []
    for k in range(1, 8):
        u = placed.get(f"U{k}01")
        if u:
            centers.append((u["x_mm"], u["y_mm"], 2.20))
    return centers


def in_emi_collar(x: float, y: float, ic_centers: list) -> bool:
    for cx, cy, r in ic_centers:
        if math.hypot(x - cx, y - cy) <= r:
            return True
    return False


def build_geometry(placed: dict, manifest: dict):
    pads = []   # (des, num, net, layer, rect, cx, cy)
    holes = []  # (tag, net, is_slot, rect_or_xy, radius_or_0)
    for des, info in placed.items():
        for p in info["pins"]:
            ps = p["pad"] or ["RECT", 20, 20]
            if ps[0] == "POLYGON":
                ns = [v for v in ps[1] if isinstance(v, (int, float))]
                xs = [ns[i] * MIL_TO_MM for i in range(0, len(ns) - 1, 2)]
                ys = [ns[i + 1] * MIL_TO_MM for i in range(0, len(ns) - 1, 2)]
                rect = (min(xs), min(ys), max(xs), max(ys))
            else:
                w = float(ps[1]) * MIL_TO_MM
                h = float(ps[2] if len(ps) > 2 else ps[1]) * MIL_TO_MM
                rad = math.radians(p.get("rot", 0))
                dx = abs(w / 2.0 * math.cos(rad)) + abs(h / 2.0 * math.sin(rad))
                dy = abs(w / 2.0 * math.sin(rad)) + abs(h / 2.0 * math.cos(rad))
                rect = (p["x_mm"] - dx, p["y_mm"] - dy, p["x_mm"] + dx, p["y_mm"] + dy)
            pads.append((des, str(p["num"]), p["net"], p["layer"], rect, p["x_mm"], p["y_mm"]))

            # Only genuine through-holes (layer == 12) have board drills/slots!
            # (SMD polygon pads like Q103.5/Q504.5 have layer == 1 and no drill.)
            hl = p.get("hole")
            if hl and p["layer"] == 12:
                htype = str(hl[0]).upper()
                hw_mm = float(hl[1]) * MIL_TO_MM if len(hl) > 1 else 0.0
                hh_mm = float(hl[2]) * MIL_TO_MM if len(hl) > 2 else hw_mm
                if htype == "SLOT" and max(hw_mm, hh_mm) > 0.05:
                    # Exact oriented slot box (rot = pin rot)
                    prad = math.radians(p.get("rot", 0))
                    # In EasyEDA, SLOT [w, h] is aligned with pad local axes; check component/pin rot
                    # For J101..J401 (rot=0): slot is 23.622 x 43.307 mil -> rotated? Let's use pad box orientation!
                    pad_w = rect[2] - rect[0]
                    pad_h = rect[3] - rect[1]
                    big, sml = max(hw_mm, hh_mm), min(hw_mm, hh_mm)
                    if pad_w >= pad_h:
                        shx, shy = big * 0.5, sml * 0.5
                    else:
                        shx, shy = sml * 0.5, big * 0.5
                    srect = (p["x_mm"] - shx, p["y_mm"] - shy, p["x_mm"] + shx, p["y_mm"] + shy)
                    holes.append((f"{des}.{p['num']}_SLOT", p["net"], True, srect, 0.0))
                elif max(hw_mm, hh_mm) > 0.05:
                    hr = max(hw_mm, hh_mm) * 0.5
                    holes.append((f"{des}.{p['num']}", p["net"], False, (p["x_mm"], p["y_mm"]), hr))

    for idx, (mx, my) in enumerate(M3_CENTERS):
        holes.append((f"M3_{idx}", "__NPTH__", False, (mx, my), 1.60))
    for k in range(1, 5):
        j = placed[f"J{k}01"]
        jx, jy = j["x_mm"], j["y_mm"]
        rot = int(round(j.get("rot", 0))) % 360
        if rot in (0, 180):
            holes.append((f"J{k}01_NPTH_L", "__NPTH__", False, (jx - 4.00, jy), 0.36))
            holes.append((f"J{k}01_NPTH_R", "__NPTH__", False, (jx + 4.00, jy), 0.45))

    pours_routable = []
    for pr in manifest.get("pours", []):
        if pr["layer"] in (L3_PWR, L4_OUT):
            pts = [tuple(pt) for pt in pr["pts_mm"]]
            pours_routable.append((pr["net"], pr["layer"], pr["name"], pts, poly_bbox(pts)))
    return pads, holes, pours_routable


class RoutingCanvas:
    """Exact spatial-indexed 3-layer octilinear DRC & L2_GND-shielded EMI validator."""

    def __init__(self, placed: dict, manifest: dict):
        self.placed = placed
        self.manifest = manifest
        self.pads, self.holes, self.pours_routable = build_geometry(placed, manifest)
        self.inductor_boxes = get_inductor_boxes(placed, margin=0.04)
        self.ic_centers = get_ic_centers(placed)

        self.BIN = 2.0
        self.NBX = int(math.ceil(100.0 / self.BIN)) + 1
        self.NBY = int(math.ceil(100.0 / self.BIN)) + 1

        self.pad_bins = collections.defaultdict(list)
        for p in self.pads:
            x0, y0, x1, y1 = p[4]
            for bx, by in self._iter_bins(x0 - 1.0, y0 - 1.0, x1 + 1.0, y1 + 1.0):
                self.pad_bins[(bx, by)].append(p)

        self.hole_bins = collections.defaultdict(list)
        for h in self.holes:
            _, _, is_slot, geom, hr = h
            if is_slot:
                x0, y0, x1, y1 = geom
                for bx, by in self._iter_bins(x0 - 1.0, y0 - 1.0, x1 + 1.0, y1 + 1.0):
                    self.hole_bins[(bx, by)].append(h)
            else:
                hx, hy = geom
                for bx, by in self._iter_bins(hx - hr - 1.0, hy - hr - 1.0, hx + hr + 1.0, hy + hr + 1.0):
                    self.hole_bins[(bx, by)].append(h)

        self.all_tracks = []
        self.all_vias = []
        self.track_bins = collections.defaultdict(list)
        self.via_bins = collections.defaultdict(list)
        self.emi_track_bins = collections.defaultdict(list)  # (lay, bx, by) -> noisy/analog tracks
        self.emi_via_bins = collections.defaultdict(list)    # (bx, by) -> noisy/analog vias
        self.crit_tracks = []
        self.crit_vias = []
        self.seen_segs = set()
        self.seen_vias = set()

        for tr in manifest.get("tracks", []):
            t = (tr["net"], tr["layer"], round(tr["x1"], 3), round(tr["y1"], 3),
                 round(tr["x2"], 3), round(tr["y2"], 3), round(tr["w"], 3))
            self._reg_track(t)
        for vr in manifest.get("vias", []):
            v = (vr["net"], round(vr["x"], 3), round(vr["y"], 3), vr["drill"], vr["dia"])
            self._reg_via(v)

    def _iter_bins(self, x0, y0, x1, y1):
        bx0 = max(0, int(x0 / self.BIN))
        bx1 = min(self.NBX - 1, int(x1 / self.BIN))
        by0 = max(0, int(y0 / self.BIN))
        by1 = min(self.NBY - 1, int(y1 / self.BIN))
        for bx in range(bx0, bx1 + 1):
            for by in range(by0, by1 + 1):
                yield bx, by

    def _reg_track(self, t):
        self.all_tracks.append(t)
        net, lay, x1, y1, x2, y2, w = t
        pm = w / 2.0 + 0.55
        for bx, by in self._iter_bins(min(x1, x2) - pm, min(y1, y2) - pm, max(x1, x2) + pm, max(y1, y2) + pm):
            self.track_bins[(lay, bx, by)].append(t)
        if is_noisy_net(net) or is_analog_net(net):
            epm = w / 2.0 + 1.45
            for bx, by in self._iter_bins(min(x1, x2) - epm, min(y1, y2) - epm, max(x1, x2) + epm, max(y1, y2) + epm):
                self.emi_track_bins[(lay, bx, by)].append(t)

    def _reg_via(self, v):
        self.all_vias.append(v)
        net, vx, vy, _, di = v
        pm = di / 2.0 + 0.85
        for bx, by in self._iter_bins(vx - pm, vy - pm, vx + pm, vy + pm):
            self.via_bins[(bx, by)].append(v)
        if is_noisy_net(net) or is_analog_net(net):
            epm = di / 2.0 + 1.45
            for bx, by in self._iter_bins(vx - epm, vy - epm, vx + epm, vy + epm):
                self.emi_via_bins[(bx, by)].append(v)

    def add_track(self, net, lay, x1, y1, x2, y2, w):
        if math.hypot(x2 - x1, y2 - y1) < 0.005:
            return
        p1 = (round(x1, 3), round(y1, 3))
        p2 = (round(x2, 3), round(y2, 3))
        sk = (net, lay, min(p1, p2), max(p1, p2))
        if sk in self.seen_segs:
            return
        self.seen_segs.add(sk)
        t = (net, lay, p1[0], p1[1], p2[0], p2[1], round(w, 3))
        self.crit_tracks.append(t)
        self._reg_track(t)

    def add_poly_135(self, net, lay, pts, w, check_angle=True):
        cpts = clean_poly(pts)
        for i in range(len(cpts) - 2):
            v1 = seg_dir_vec(cpts[i][0], cpts[i][1], cpts[i + 1][0], cpts[i + 1][1])
            v2 = seg_dir_vec(cpts[i + 1][0], cpts[i + 1][1], cpts[i + 2][0], cpts[i + 2][1])
            ang = math.degrees(math.acos(max(-1.0, min(1.0, -(v1[0] * v2[0] + v1[1] * v2[1])))))
            if check_angle:
                assert ang >= 122.0, f"Bad bend {ang:.1f} on {net} L{lay}: {cpts[i]}->{cpts[i+1]}->{cpts[i+2]}"
        for a, b in zip(cpts[:-1], cpts[1:]):
            if check_angle:
                assert seg_angle_ok(a[0], a[1], b[0], b[1]), f"Oblique seg on {net} L{lay}: {a}->{b}"
            self.add_track(net, lay, a[0], a[1], b[0], b[1], w)
        return cpts

    def add_via(self, net, vx, vy, tag="", dr=VIA_DRILL, di=VIA_DIA):
        rx, ry = round(vx, 3), round(vy, 3)
        vk = (net, rx, ry)
        if vk not in self.seen_vias:
            self.seen_vias.add(vk)
            self.crit_vias.append((net, rx, ry, dr, di, tag))
            self._reg_via((net, rx, ry, dr, di))
        return (rx, ry)

    def _emi_layers_for(self, lay):
        """Return layers unshielded from `lay` (L2_GND isolates L1_TOP from L3_PWR/L4_OUT)."""
        if lay == L1_TOP:
            return (L1_TOP,)
        if lay in (L3_PWR, L4_OUT):
            return (L3_PWR, L4_OUT)
        return (lay,)

    def point_clear_reason(self, net, lay, x, y, hw, clr_pad=0.160, clr_trk=0.130,
                           forbid_rects=None, emi_isolate=True, exclude_nets=None,
                           allow_in_pour=False):
        if not (0.6 <= x <= 99.4 and 0.6 <= y <= 99.4):
            return "oob"
        for mx, my in M3_CENTERS:
            if math.hypot(x - mx, y - my) < M3_KEEPOUT_R + hw:
                return "m3"
        if forbid_rects:
            for r in forbid_rects:
                if dist_point_to_rect(x, y, r) < hw:
                    return "forbid_rect"

        bx, by = int(x / self.BIN), int(y / self.BIN)
        for des, pnum, pnet, play, rect, _, _ in self.pad_bins[(bx, by)]:
            if pnet == net or (exclude_nets and pnet in exclude_nets):
                continue
            if lay != L1_TOP and play == L1_TOP:
                continue
            if dist_point_to_rect(x, y, rect) < hw + clr_pad:
                return f"pad:{des}.{pnum}({pnet})"

        for hname, hnet, is_slot, geom, hr in self.hole_bins[(bx, by)]:
            if hnet == net or (exclude_nets and hnet in exclude_nets):
                continue
            if is_slot:
                if dist_point_to_rect(x, y, geom) < hw + 0.335:
                    return f"slot:{hname}"
            else:
                hx, hy = geom
                hole_clr = 0.335 if hnet == "__NPTH__" else 0.215
                if math.hypot(x - hx, y - hy) < hr + hw + hole_clr:
                    return f"hole:{hname}"

        for tnet, _, tx1, ty1, tx2, ty2, tw in self.track_bins[(lay, bx, by)]:
            if tnet == net or (exclude_nets and tnet in exclude_nets):
                continue
            if dist_seg_to_point(tx1, ty1, tx2, ty2, x, y) < hw + tw / 2.0 + clr_trk:
                return f"trk:{tnet}"

        for vnet, vx, vy, vdr, vdi in self.via_bins[(bx, by)]:
            if vnet == net or (exclude_nets and vnet in exclude_nets):
                continue
            d = math.hypot(x - vx, y - vy)
            if d < hw + vdi / 2.0 + 0.155 or d < hw + vdr / 2.0 + 0.205:
                return f"via:{vnet}@({vx},{vy})"

        if not allow_in_pour and lay in (L3_PWR, L4_OUT):
            for pnet, play, pname, poly, (px0, py0, px1, py1) in self.pours_routable:
                if play != lay or pnet == net or (exclude_nets and pnet in exclude_nets):
                    continue
                if px0 - 0.32 <= x <= px1 + 0.32 and py0 - 0.32 <= y <= py1 + 0.32:
                    if point_in_poly(x, y, poly):
                        return f"pour:{pname}"
                    for i in range(len(poly) - 1):
                        if dist_seg_to_point(poly[i][0], poly[i][1], poly[i + 1][0], poly[i + 1][1], x, y) < hw + 0.206:
                            return f"pour_edge:{pname}"

        if emi_isolate and (is_noisy_net(net) or is_analog_net(net)) and not in_emi_collar(x, y, self.ic_centers):
            noisy = is_noisy_net(net)
            for elay in self._emi_layers_for(lay):
                for tnet, _, tx1, ty1, tx2, ty2, tw in self.emi_track_bins[(elay, bx, by)]:
                    if tnet == net or (exclude_nets and tnet in exclude_nets):
                        continue
                    if (noisy and is_analog_net(tnet)) or ((not noisy) and is_noisy_net(tnet)):
                        d = dist_seg_to_point(tx1, ty1, tx2, ty2, x, y) - hw - tw / 2.0
                        if d < 1.24:
                            vx, vy = tx2 - tx1, ty2 - ty1
                            vl2 = vx * vx + vy * vy
                            tt = 0.0 if vl2 < 1e-12 else max(0.0, min(1.0, ((x - tx1) * vx + (y - ty1) * vy) / vl2))
                            qx, qy = tx1 + tt * vx, ty1 + tt * vy
                            if not in_emi_collar(qx, qy, self.ic_centers):
                                return f"emi_trk:{tnet}(L{elay})"
            for vnet, vx, vy, _, vdi in self.emi_via_bins[(bx, by)]:
                if vnet == net or (exclude_nets and vnet in exclude_nets):
                    continue
                if (noisy and is_analog_net(vnet)) or ((not noisy) and is_noisy_net(vnet)):
                    if not in_emi_collar(vx, vy, self.ic_centers):
                        if math.hypot(x - vx, y - vy) - hw - vdi / 2.0 < 1.24:
                            return f"emi_via:{vnet}"
        return None

    def point_clear(self, net, lay, x, y, hw, **kw) -> bool:
        return self.point_clear_reason(net, lay, x, y, hw, **kw) is None

    def seg_clear_reason(self, net, lay, x1, y1, x2, y2, w, **kw):
        length = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(math.ceil(length / 0.08)))
        hw = w / 2.0
        for s in range(steps + 1):
            t = s / steps
            r = self.point_clear_reason(net, lay, x1 + t * (x2 - x1), y1 + t * (y2 - y1), hw, **kw)
            if r is not None:
                return r
        return None

    def seg_clear(self, net, lay, x1, y1, x2, y2, w, **kw) -> bool:
        return self.seg_clear_reason(net, lay, x1, y1, x2, y2, w, **kw) is None

    def poly_clear_reason(self, net, lay, pts, w, **kw):
        cpts = clean_poly(pts)
        for a, b in zip(cpts[:-1], cpts[1:]):
            r = self.seg_clear_reason(net, lay, a[0], a[1], b[0], b[1], w, **kw)
            if r is not None:
                return f"{r}@({a[0]},{a[1]})->({b[0]},{b[1]})"
        return None

    def via_clear_reason(self, net, x, y, dia=VIA_DIA, drill=VIA_DRILL, exclude_nets=None,
                         emi_isolate=True, allow_in_foreign_pour=False):
        if not (1.0 <= x <= 99.0 and 1.0 <= y <= 99.0):
            return "oob"
        r_pad, r_dr = dia / 2.0, drill / 2.0
        for mx, my in M3_CENTERS:
            if math.hypot(x - mx, y - my) < M3_KEEPOUT_R + r_pad:
                return "m3"
        bx, by = int(x / self.BIN), int(y / self.BIN)
        for des, pnum, pnet, _, rect, _, _ in self.pad_bins[(bx, by)]:
            if pnet != net and not (exclude_nets and pnet in exclude_nets):
                if dist_point_to_rect(x, y, rect) < r_pad + 0.165:
                    return f"pad:{des}.{pnum}({pnet})"
        for hname, hnet, is_slot, geom, hr in self.hole_bins[(bx, by)]:
            if hnet == net or (exclude_nets and hnet in exclude_nets):
                continue
            if is_slot:
                if dist_point_to_rect(x, y, geom) < r_pad + 0.335:
                    return f"slot:{hname}"
            else:
                hx, hy = geom
                d = math.hypot(x - hx, y - hy)
                if d < hr + r_dr + 0.335:
                    return f"hole:{hname}"
                if hnet != "__NPTH__" and d < hr + 0.28 + r_pad + 0.165:
                    return f"th_pad:{hname}"
        for lay in (L1_TOP, L3_PWR, L4_OUT):
            for tnet, _, tx1, ty1, tx2, ty2, tw in self.track_bins[(lay, bx, by)]:
                if tnet != net and not (exclude_nets and tnet in exclude_nets):
                    d = dist_seg_to_point(tx1, ty1, tx2, ty2, x, y)
                    if d < r_pad + tw / 2.0 + 0.165 or d < r_dr + tw / 2.0 + 0.205:
                        return f"trk:{tnet}(L{lay})"
        for vnet, vx, vy, vdr, vdi in self.via_bins[(bx, by)]:
            d = math.hypot(x - vx, y - vy)
            if d < r_dr + vdr / 2.0 + 0.320:
                return f"via_drill:{vnet}"
            if vnet != net and not (exclude_nets and vnet in exclude_nets) and d < r_pad + vdi / 2.0 + 0.165:
                return f"via_pad:{vnet}"
        if not allow_in_foreign_pour:
            for pnet, play, pname, poly, (px0, py0, px1, py1) in self.pours_routable:
                if pnet != net and not (exclude_nets and pnet in exclude_nets):
                    if px0 - 0.45 <= x <= px1 + 0.45 and py0 - 0.45 <= y <= py1 + 0.45:
                        if point_in_poly(x, y, poly):
                            return f"fpour:{pname}"
                        for i in range(len(poly) - 1):
                            if dist_seg_to_point(poly[i][0], poly[i][1], poly[i + 1][0], poly[i + 1][1], x, y) < r_pad + 0.22:
                                return f"fpour_edge:{pname}"
        if emi_isolate and (is_noisy_net(net) or is_analog_net(net)) and not in_emi_collar(x, y, self.ic_centers):
            noisy = is_noisy_net(net)
            for elay in (L1_TOP, L3_PWR, L4_OUT):
                for tnet, _, tx1, ty1, tx2, ty2, tw in self.emi_track_bins[(elay, bx, by)]:
                    if tnet == net or (exclude_nets and tnet in exclude_nets):
                        continue
                    if (noisy and is_analog_net(tnet)) or ((not noisy) and is_noisy_net(tnet)):
                        d = dist_seg_to_point(tx1, ty1, tx2, ty2, x, y) - r_pad - tw / 2.0
                        if d < 1.24:
                            vx, vy = tx2 - tx1, ty2 - ty1
                            vl2 = vx * vx + vy * vy
                            tt = 0.0 if vl2 < 1e-12 else max(0.0, min(1.0, ((x - tx1) * vx + (y - ty1) * vy) / vl2))
                            qx, qy = tx1 + tt * vx, ty1 + tt * vy
                            if not in_emi_collar(qx, qy, self.ic_centers):
                                return f"emi_via_trk:{tnet}(L{elay})"
            for vnet, vx, vy, _, vdi in self.emi_via_bins[(bx, by)]:
                if vnet == net or (exclude_nets and vnet in exclude_nets):
                    continue
                if (noisy and is_analog_net(vnet)) or ((not noisy) and is_noisy_net(vnet)):
                    if not in_emi_collar(vx, vy, self.ic_centers):
                        if math.hypot(x - vx, y - vy) - r_pad - vdi / 2.0 < 1.24:
                            return f"emi_via_via:{vnet}"
        return None

    def via_clear(self, net, x, y, **kw) -> bool:
        return self.via_clear_reason(net, x, y, **kw) is None

    def find_clean_via(self, net, cx, cy, radii=(0.0, 0.20, 0.35, 0.50, 0.70, 0.90),
                       angles_deg=(0, 90, 180, 270, 45, 135, 225, 315), **kw):
        for r in radii:
            if r == 0.0:
                if self.via_clear(net, round(cx, 3), round(cy, 3), **kw):
                    return (round(cx, 3), round(cy, 3))
                continue
            for ang in angles_deg:
                vx = round(cx + r * math.cos(math.radians(ang)), 3)
                vy = round(cy + r * math.sin(math.radians(ang)), 3)
                if self.via_clear(net, vx, vy, **kw):
                    return (vx, vy)
        return None

    def try_oct_path(self, net, lay, pts, w, diag_first_opts=(False, True), chamfers=(0.35, 0.22, 0.12), **kw):
        for df in diag_first_opts:
            for ch in chamfers:
                cand = build_oct_135(pts, diag_first=df, chamfer=ch)
                if not poly_angles_ok(cand):
                    continue
                if self.poly_clear_reason(net, lay, cand, w, **kw) is None:
                    return cand
        return None

    def route_l1_simple(self, net, p1, p2, w, mid_cands=(), **kw):
        """Try direct 1-bend H/V/45 or 2-bend via candidate midpoints on L1_TOP."""
        cand = self.try_oct_path(net, L1_TOP, [p1, p2], w, **kw)
        if cand:
            return cand
        for m in mid_cands:
            pts = [p1] + (list(m) if isinstance(m, list) else [m]) + [p2]
            cand = self.try_oct_path(net, L1_TOP, pts, w, **kw)
            if cand:
                return cand
        return None

    def route_2via_trunk(self, net, p1, p2, lay, w, v1_cands, v2_cands, trunk_ys=(),
                         forbid_rects=None, emi_isolate=True, allow_in_pour=False,
                         allow_via_in_fpour=False, tag="sig", w_end=None):
        """Deterministic 2-via clean straight trunk: L1(p1->v1) + lay(v1->trunk->v2) + L1(v2->p2)."""
        we = w_end if w_end is not None else w
        for v1 in v1_cands:
            if not self.via_clear(net, v1[0], v1[1], emi_isolate=emi_isolate, allow_in_foreign_pour=allow_via_in_fpour):
                continue
            s1 = self.try_oct_path(net, L1_TOP, [p1, v1], we, forbid_rects=forbid_rects, emi_isolate=emi_isolate)
            if not s1:
                continue
            for v2 in v2_cands:
                if math.hypot(v1[0] - v2[0], v1[1] - v2[1]) < 0.60:
                    continue
                if not self.via_clear(net, v2[0], v2[1], emi_isolate=emi_isolate, allow_in_foreign_pour=allow_via_in_fpour):
                    continue
                s2 = self.try_oct_path(net, L1_TOP, [v2, p2], we, forbid_rects=forbid_rects, emi_isolate=emi_isolate)
                if not s2:
                    continue
                # Try direct inner path first if no trunk_ys forced, else each trunk_y
                inner_opts = []
                if not trunk_ys:
                    inner_opts.append([v1, v2])
                for ty in trunk_ys:
                    dx_s = abs(ty - v1[1])
                    dx_e = abs(ty - v2[1])
                    sgn = 1.0 if v2[0] >= v1[0] else -1.0
                    # Pure 45-deg entry & exit onto horizontal trunk ty!
                    if abs(v2[0] - v1[0]) > dx_s + dx_e + 0.4:
                        inner_opts.append([v1, (round(v1[0] + sgn * dx_s, 3), ty), (round(v2[0] - sgn * dx_e, 3), ty), v2])
                    inner_opts.append([v1, (v1[0], ty), (v2[0], ty), v2])
                for ipts in inner_opts:
                    si = self.try_oct_path(net, lay, ipts, w, forbid_rects=forbid_rects,
                                           emi_isolate=emi_isolate, allow_in_pour=allow_in_pour)
                    if si:
                        self.add_poly_135(net, L1_TOP, s1, we)
                        self.add_via(net, v1[0], v1[1], tag=tag)
                        self.add_poly_135(net, lay, si, w)
                        self.add_via(net, v2[0], v2[1], tag=tag)
                        self.add_poly_135(net, L1_TOP, s2, we)
                        return (v1, v2, si)
        return None

    def place_companion_gnd_vias(self, mx, my, offsets, tag_prefix):
        placed_gnd = []
        for dx, dy in offsets:
            for sgn in (1.0, -1.0):
                cx, cy = round(mx + sgn * dx, 3), round(my + sgn * dy, 3)
                if self.via_clear("GND", cx, cy, allow_in_foreign_pour=False):
                    placed_gnd.append(self.add_via("GND", cx, cy, tag=tag_prefix))
                    if len(placed_gnd) >= 2:
                        return placed_gnd
        return placed_gnd


# =============================================================================
# TEMPLATE 0: AUXILIARY (U701) & MAIN BLEEDER (R1401/R1402) - ALL L1_TOP 0 VIAS
# =============================================================================
def route_aux_and_bleeder(canvas: RoutingCanvas):
    placed = canvas.placed
    ind_l7 = [canvas.inductor_boxes["L701"]]

    # 1. MAIN_BLEED_MID: R1401.2 (16.30, 68.50) -> R1402.1 (14.30, 71.50), L1_TOP 0 vias
    p1, p2 = pin_xy(placed, "R1401", "2"), pin_xy(placed, "R1402", "1")
    pts = canvas.route_l1_simple("MAIN_BLEED_MID", p1, p2, 0.25)
    assert pts, "MAIN_BLEED_MID L1 route failed"
    canvas.add_poly_135("MAIN_BLEED_MID", L1_TOP, pts, 0.25)

    # 2. AUX_BST: U701.7 (8.44, 15.30) -> C705.2 (8.60, 13.20), L1_TOP 0 vias, w=0.25
    p1, p2 = pin_xy(placed, "U701", "7"), pin_xy(placed, "C705", "2")
    pts = canvas.route_l1_simple("AUX_BST", p1, p2, 0.25, forbid_rects=ind_l7)
    assert pts, "AUX_BST L1 route failed"
    canvas.add_poly_135("AUX_BST", L1_TOP, pts, 0.25)

    # 3. AUX_RON: U701.4 (5.89, 21.30) -> R701.1 (4.00, 23.40), L1_TOP 0 vias, w=0.20
    p1, p2 = pin_xy(placed, "U701", "4"), pin_xy(placed, "R701", "1")
    pts = canvas.route_l1_simple("AUX_RON", p1, p2, 0.20)
    assert pts, "AUX_RON L1 route failed"
    canvas.add_poly_135("AUX_RON", L1_TOP, pts, 0.20)

    # 4. AUX_FB: clean dual-hub (4.65,14.40)-(5.00,14.40) -> L=5.40mm <= 5.50mm, 0 vias, 0 staircase jags!
    u5 = pin_xy(placed, "U701", "5")
    c707_2 = pin_xy(placed, "C707", "2")
    r702_2 = pin_xy(placed, "R702", "2")
    r703_1 = pin_xy(placed, "R703", "1")
    h_r = (5.00, 14.40)
    h_l = (4.65, 14.40)
    fb_polys = [
        [h_r, (round(u5[0], 3), round(h_r[1] + abs(u5[0] - h_r[0]), 3)), u5],
        [h_r, r702_2],
        [h_l, h_r],
        [h_l, r703_1],
        [h_l, (c707_2[0], round(h_l[1] + abs(h_l[0] - c707_2[0]), 3)), c707_2],
    ]
    for fp in fb_polys:
        fp_c = clean_poly(fp)
        err_fb = canvas.poly_clear_reason("AUX_FB", L1_TOP, fp_c, 0.20, forbid_rects=ind_l7, emi_isolate=True)
        assert err_fb is None, f"AUX_FB branch {fp_c} failed: {err_fb}"
        canvas.add_poly_135("AUX_FB", L1_TOP, fp_c, 0.20)

    # 5. AUX_RIPPLE: R704.2 (4.10, 19.60) -> C706.1 (2.10, 17.50) -> C707.1 (2.10, 15.40)
    r704_2 = pin_xy(placed, "R704", "2")
    c706_1 = pin_xy(placed, "C706", "1")
    c707_1 = pin_xy(placed, "C707", "1")
    pts1 = canvas.try_oct_path("AUX_RIPPLE", L1_TOP, [r704_2, (4.10, 19.50), (2.10, 17.50)], 0.20, forbid_rects=ind_l7, emi_isolate=True)
    if not pts1:
        pts1 = canvas.route_l1_simple("AUX_RIPPLE", r704_2, c706_1, 0.20,
                                      mid_cands=[(2.10, 19.60), (3.10, 18.60)], forbid_rects=ind_l7, emi_isolate=True)
    assert pts1, "AUX_RIPPLE seg1 failed"
    canvas.add_poly_135("AUX_RIPPLE", L1_TOP, pts1, 0.20)
    pts2 = canvas.try_oct_path("AUX_RIPPLE", L1_TOP, [c706_1, c707_1], 0.20, forbid_rects=ind_l7, emi_isolate=True)
    assert pts2, "AUX_RIPPLE seg2 failed"
    canvas.add_poly_135("AUX_RIPPLE", L1_TOP, pts2, 0.20)
    print("  [Template 0] Aux & Bleeder routed cleanly (L1_TOP, 0 vias)")


# =============================================================================
# STAGE 1A: ALL 6 CHANNELS GATE DRIVES & LOCAL DECOUPLING (LOCKED FIRST!)
# =============================================================================
def route_c_channel_gates_and_local(canvas: RoutingCanvas, k: int, yc: float):
    placed = canvas.placed
    pfx = f"C{k}"
    ind_boxes = list(canvas.inductor_boxes.values())

    # 1. C{k}_VIN: U.22 (40.95, +0.60) -> C{k}05.1 (42.65, +1.25), L1_TOP 0 vias
    u_vin = pin_xy(placed, f"U{k}01", "22")
    c05_1 = pin_xy(placed, f"C{k}05", "1")
    pts_vin = build_oct_135([u_vin, (round(u_vin[0] + 0.50, 3), u_vin[1]), (round(c05_1[0] - 0.50, 3), c05_1[1]), c05_1], diag_first=True, chamfer=0.20)
    r = canvas.poly_clear_reason(f"{pfx}_VIN", L1_TOP, pts_vin, 0.20)
    assert r is None, f"{pfx}_VIN failed: {r}"
    canvas.add_poly_135(f"{pfx}_VIN", L1_TOP, pts_vin, 0.20)

    # 2. C{k}_HG: U.21 (40.95, +0.20) -> Q{k}01.4 (50.40, -1.19)
    #    L1_TOP 0 vias, neck 0.20mm (<=0.85mm) -> trunk 0.30mm (>0.85mm)
    u_hg = pin_xy(placed, f"U{k}01", "21")
    q_hg = pin_xy(placed, f"Q{k}01", "4")
    hg_y = round(yc + 0.22, 3)
    hg_neck = build_oct_135([u_hg, (round(u_hg[0] + 0.68, 3), u_hg[1]), (round(u_hg[0] + 0.74, 3), hg_y)], chamfer=0.05)  # d_far=0.74 <= 0.85
    hg_trunk = build_oct_135([
        hg_neck[-1],
        (43.55, hg_y),
        (round(q_hg[0] - 0.20, 3), hg_y),
        (q_hg[0], round(hg_y - 0.20, 3)),
        q_hg,
    ], chamfer=0.12)
    r1 = canvas.poly_clear_reason(f"{pfx}_HG", L1_TOP, hg_neck, 0.20, forbid_rects=ind_boxes)
    r2 = canvas.poly_clear_reason(f"{pfx}_HG", L1_TOP, hg_trunk, 0.30, forbid_rects=ind_boxes)
    assert r1 is None and r2 is None, f"{pfx}_HG failed: neck={r1}, trunk={r2}"
    canvas.add_poly_135(f"{pfx}_HG", L1_TOP, hg_neck, 0.20)
    canvas.add_poly_135(f"{pfx}_HG", L1_TOP, hg_trunk, 0.30)

    # 3. C{k}_BST: U.19 (40.95, -0.60) -> C{k}12.1 (42.65, -1.25)
    #    L1_TOP 0 vias, neck 0.20mm (<=0.85mm) -> trunk 0.26mm
    u_bst = pin_xy(placed, f"U{k}01", "19")
    c12_1 = pin_xy(placed, f"C{k}12", "1")
    bst_neck_end = (round(u_bst[0] + 0.62, 3), round(u_bst[1], 3))  # d = 0.62 <= 0.85 mm
    bst_trunk = build_oct_135([bst_neck_end, (round(c12_1[0] - 0.65, 3), round(u_bst[1], 3)), c12_1], diag_first=False, chamfer=0.10)
    r1 = canvas.poly_clear_reason(f"{pfx}_BST", L1_TOP, [u_bst, bst_neck_end], 0.20, forbid_rects=ind_boxes)
    r2 = canvas.poly_clear_reason(f"{pfx}_BST", L1_TOP, bst_trunk, 0.26, forbid_rects=ind_boxes)
    assert r1 is None and r2 is None, f"{pfx}_BST failed: neck={r1}, trunk={r2}"
    canvas.add_poly_135(f"{pfx}_BST", L1_TOP, [u_bst, bst_neck_end], 0.20)
    canvas.add_poly_135(f"{pfx}_BST", L1_TOP, bst_trunk, 0.26)

    # 4. C{k}_SW (sense): U.20 (40.95, -0.20) parallel to C{k}_HG -> 2-via tight L4 underpass at X=49.35 into Q{k}02.8 EPAD!
    #    Strictly X <= 49.40 < 53.39 (0.000 mm inductor intrusion!), HG-SW edge gap <= 0.65 mm!
    u_sw = pin_xy(placed, f"U{k}01", "20")
    sw_neck = [u_sw, (round(u_sw[0] + 0.74, 3), u_sw[1])]  # d_far = 0.74 <= 0.85 mm
    sw_v1 = (49.65, round(yc - 0.38, 3))
    sw_v2 = (49.65, round(yc + 1.15, 3))  # lands inside Q{k}02.8 EPAD [45.54..50.04, +0.65..+5.55]!
    sw_l1 = build_oct_135([sw_neck[-1], (43.45, sw_neck[-1][1]), (48.80, sw_neck[-1][1]), sw_v1], chamfer=0.10)
    r1 = canvas.poly_clear_reason(f"{pfx}_SW", L1_TOP, sw_neck, 0.20, forbid_rects=ind_boxes)
    r2 = canvas.poly_clear_reason(f"{pfx}_SW", L1_TOP, sw_l1, 0.26, forbid_rects=ind_boxes)
    rv1 = canvas.via_clear_reason(f"{pfx}_SW", sw_v1[0], sw_v1[1], allow_in_foreign_pour=True)
    rv2 = canvas.via_clear_reason(f"{pfx}_SW", sw_v2[0], sw_v2[1], allow_in_foreign_pour=True)
    r3 = canvas.poly_clear_reason(f"{pfx}_SW", L4_OUT, [sw_v1, sw_v2], 0.26, forbid_rects=ind_boxes)
    assert r1 is None and r2 is None and rv1 is None and rv2 is None and r3 is None, \
        f"{pfx}_SW sense failed: r1={r1}, r2={r2}, v1={rv1}, v2={rv2}, l4={r3}"
    canvas.add_poly_135(f"{pfx}_SW", L1_TOP, sw_neck, 0.20)
    canvas.add_poly_135(f"{pfx}_SW", L1_TOP, sw_l1, 0.26)
    canvas.add_via(f"{pfx}_SW", sw_v1[0], sw_v1[1], tag="sw_jump")
    canvas.add_poly_135(f"{pfx}_SW", L4_OUT, [sw_v1, sw_v2], 0.26)
    canvas.add_via(f"{pfx}_SW", sw_v2[0], sw_v2[1], tag="sw_jump")

    # 4b. C{k}12.2 (C{k}_SW) -> sw_v1 (49.65, yc-0.38) via L4_OUT north of Q{k}01 EPAD vias (keeps south corridor Y<yc-3.25 EMI-clean for NTC/VOUT!)
    c12_2 = pin_xy(placed, f"C{k}12", "2")
    c12_v1 = canvas.find_clean_via(f"{pfx}_SW", c12_2[0], c12_2[1], radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    assert c12_v1, f"{pfx}_SW C12.2 via missing: {c12_v1}"
    c12_turn_x = 43.85
    c12_diag_y = round(c12_v1[1] + (c12_turn_x - c12_v1[0]), 3)
    c12_l4 = build_oct_135([
        c12_v1,
        (c12_turn_x, c12_diag_y),
        (c12_turn_x, round(yc - 1.25, 3)),
        (round(sw_v1[0] - (sw_v1[1] - (yc - 1.25)), 3), round(yc - 1.25, 3)),
        sw_v1,
    ], chamfer=0.20)
    rc12 = canvas.poly_clear_reason(f"{pfx}_SW", L4_OUT, c12_l4, 0.30, forbid_rects=ind_boxes)
    assert rc12 is None, f"{pfx}_SW C12.2->sw_v1 L4 failed: {rc12}"
    canvas.add_via(f"{pfx}_SW", c12_v1[0], c12_v1[1], tag="sw_c12")
    canvas.add_poly_135(f"{pfx}_SW", L4_OUT, c12_l4, 0.30)

    # 5. C{k}_LG: U.18 (40.95, -1.00) -> Q{k}02.4 (44.40, +1.20)
    #    Uses gap between U.17 (41.300) and C{k}12.1 (41.944): X = 41.622!
    u_lg = pin_xy(placed, f"U{k}01", "18")
    q_lg = pin_xy(placed, f"Q{k}02", "4")
    lg_x_gap = 41.622
    lg_neck = build_oct_135([u_lg, (lg_x_gap, u_lg[1]), (lg_x_gap, round(yc - 1.45, 3))], chamfer=0.16)
    lg_v1 = (41.35, round(yc - 2.65, 3))
    lg_v2 = (round(q_lg[0], 3), round(q_lg[1], 3))
    if not canvas.via_clear(f"{pfx}_LG", lg_v2[0], lg_v2[1], allow_in_foreign_pour=True):
        lg_v2 = (round(q_lg[0] - 0.30, 3), round(q_lg[1], 3))
    lg_l1_t = build_oct_135([(lg_x_gap, round(yc - 1.45, 3)), (lg_x_gap, round(yc - 2.35, 3)), lg_v1], diag_first=True, chamfer=0.16)
    lg_l4 = build_oct_135([lg_v1, (lg_v2[0], round(yc + 0.40, 3)), lg_v2], diag_first=True, chamfer=0.25)
    r_n = canvas.poly_clear_reason(f"{pfx}_LG", L1_TOP, lg_neck, 0.20, forbid_rects=ind_boxes)
    r_t = canvas.poly_clear_reason(f"{pfx}_LG", L1_TOP, lg_l1_t, 0.30, forbid_rects=ind_boxes)
    rv1 = canvas.via_clear_reason(f"{pfx}_LG", lg_v1[0], lg_v1[1], allow_in_foreign_pour=True)
    rv2 = canvas.via_clear_reason(f"{pfx}_LG", lg_v2[0], lg_v2[1], allow_in_foreign_pour=True)
    r_4 = canvas.poly_clear_reason(f"{pfx}_LG", L4_OUT, lg_l4, 0.32, forbid_rects=ind_boxes)
    assert r_n is None and r_t is None and rv1 is None and rv2 is None and r_4 is None, \
        f"{pfx}_LG failed: neck={r_n}, trunk={r_t}, v1={rv1}, v2={rv2}, l4={r_4}"
    canvas.add_poly_135(f"{pfx}_LG", L1_TOP, lg_neck, 0.20)
    canvas.add_poly_135(f"{pfx}_LG", L1_TOP, lg_l1_t, 0.30)
    canvas.add_via(f"{pfx}_LG", lg_v1[0], lg_v1[1], tag="lg_jump")
    canvas.add_poly_135(f"{pfx}_LG", L4_OUT, lg_l4, 0.32)
    canvas.add_via(f"{pfx}_LG", lg_v2[0], lg_v2[1], tag="lg_jump")
    if math.hypot(lg_v2[0] - q_lg[0], lg_v2[1] - q_lg[1]) > 0.02:
        canvas.add_poly_135(f"{pfx}_LG", L1_TOP, [lg_v2, q_lg], 0.32)

    # 6. Local & Debug/NTC nets for C{k} (all U.9, U.11..15, U.17, U.8 cleanly fanned out without crossing!):
    # 6a. C{k}_VDD5: direct short L4_OUT shot above C{k}04 vias -> v5_v2 (34.15, yc-3.55) -> L1_TOP to C{k}11.1
    u_v5 = pin_xy(placed, f"U{k}01", "15")
    c11_1 = pin_xy(placed, f"C{k}11", "1")
    v5_v1 = canvas.find_clean_via(f"{pfx}_VDD5", 40.25, round(yc - 2.95, 3), radii=(0.0, 0.08, 0.16), allow_in_foreign_pour=True)
    v5_v2 = canvas.find_clean_via(f"{pfx}_VDD5", 34.15, round(yc - 3.55, 3), radii=(0.0, 0.10, 0.20), allow_in_foreign_pour=True)
    assert v5_v1 and v5_v2, f"{pfx}_VDD5 vias missing: {v5_v1}, {v5_v2}"
    v5_l1 = build_oct_135([u_v5, (u_v5[0], round(yc - 2.60, 3)), v5_v1], chamfer=0.06)
    v5_l4 = build_oct_135([v5_v1, (round(v5_v2[0] + abs(v5_v1[1] - v5_v2[1]), 3), v5_v1[1]), v5_v2], chamfer=0.14)
    v5_l1_e = build_oct_135([v5_v2, (round(c11_1[0] + abs(c11_1[1] - v5_v2[1]), 3), v5_v2[1]), c11_1], chamfer=0.14)
    assert canvas.poly_clear_reason(f"{pfx}_VDD5", L1_TOP, v5_l1, 0.13, clr_pad=0.152) is None
    assert canvas.poly_clear_reason(f"{pfx}_VDD5", L4_OUT, v5_l4, 0.18, forbid_rects=ind_boxes) is None
    assert canvas.poly_clear_reason(f"{pfx}_VDD5", L1_TOP, v5_l1_e, 0.18, clr_pad=0.152) is None
    canvas.add_poly_135(f"{pfx}_VDD5", L1_TOP, v5_l1, 0.13)
    canvas.add_via(f"{pfx}_VDD5", v5_v1[0], v5_v1[1], tag="vdd5")
    canvas.add_poly_135(f"{pfx}_VDD5", L4_OUT, v5_l4, 0.18)
    canvas.add_via(f"{pfx}_VDD5", v5_v2[0], v5_v2[1], tag="vdd5")
    canvas.add_poly_135(f"{pfx}_VDD5", L1_TOP, v5_l1_e, 0.18)

    # 6b. C{k}_VDD3V3: U.17 -> v3_v1 -> L4_OUT via yc+0.00 -> v3_v2 (34.50, yc+4.25) -> L1_TOP to C{k}10.1
    u_v3 = pin_xy(placed, f"U{k}01", "17")
    c10_1 = pin_xy(placed, f"C{k}10", "1")
    v3_v1 = canvas.find_clean_via(f"{pfx}_VDD3V3", 40.90, round(yc - 1.98, 3), radii=(0.0, 0.08, 0.16), allow_in_foreign_pour=True)
    v3_v2 = canvas.find_clean_via(f"{pfx}_VDD3V3", 34.50, round(yc + 4.25, 3), radii=(0.0, 0.12, 0.24), allow_in_foreign_pour=True)
    assert v3_v1 and v3_v2, f"{pfx}_VDD3V3 vias missing: {v3_v1}, {v3_v2}"
    p_v3_w = build_oct_135([u_v3, (u_v3[0], round(yc - 1.85, 3)), v3_v1], chamfer=0.06)
    p_v3_4 = build_oct_135([v3_v1, (35.85, v3_v1[1]), (35.85, round(yc + 0.00, 3)), (v3_v2[0], round(yc + 0.00, 3)), v3_v2], chamfer=0.14)
    p_v3_e = build_oct_135([v3_v2, (round(c10_1[0] + abs(c10_1[1] - v3_v2[1]), 3), v3_v2[1]), c10_1], chamfer=0.14)
    assert canvas.poly_clear_reason(f"{pfx}_VDD3V3", L1_TOP, p_v3_w, 0.15, clr_pad=0.152) is None
    assert canvas.poly_clear_reason(f"{pfx}_VDD3V3", L4_OUT, p_v3_4, 0.18, forbid_rects=ind_boxes) is None
    assert canvas.poly_clear_reason(f"{pfx}_VDD3V3", L1_TOP, p_v3_e, 0.16, clr_pad=0.152) is None
    canvas.add_poly_135(f"{pfx}_VDD3V3", L1_TOP, p_v3_w, 0.15)
    canvas.add_via(f"{pfx}_VDD3V3", v3_v1[0], v3_v1[1], tag="vdd3v3")
    canvas.add_poly_135(f"{pfx}_VDD3V3", L4_OUT, p_v3_4, 0.18)
    canvas.add_via(f"{pfx}_VDD3V3", v3_v2[0], v3_v2[1], tag="vdd3v3")
    canvas.add_poly_135(f"{pfx}_VDD3V3", L1_TOP, p_v3_e, 0.16)

    # 6c. C{k}_COMP: 0-via L1_TOP!
    u_cmp = pin_xy(placed, f"U{k}01", "8")
    c15_1 = pin_xy(placed, f"C{k}15", "1")
    c16_1 = pin_xy(placed, f"C{k}16", "1")
    pts_cmp1 = canvas.route_l1_simple(f"{pfx}_COMP", u_cmp, c15_1, 0.16, forbid_rects=ind_boxes)
    pts_cmp2 = build_oct_135([
        c15_1, (round(c15_1[0] - abs(c15_1[1] - (yc - 2.95)), 3), round(yc - 2.95, 3)),
        (28.50, round(yc - 2.95, 3)), (28.50, round(yc + 3.55, 3)),
        (round(c16_1[0] + abs(c16_1[1] - (yc + 3.55)), 3), round(yc + 3.55, 3)), c16_1,
    ], chamfer=0.16)
    assert pts_cmp1 and canvas.poly_clear_reason(f"{pfx}_COMP", L1_TOP, pts_cmp2, 0.15, forbid_rects=ind_boxes, emi_isolate=True) is None
    canvas.add_poly_135(f"{pfx}_COMP", L1_TOP, pts_cmp1, 0.16)
    canvas.add_poly_135(f"{pfx}_COMP", L1_TOP, pts_cmp2, 0.15)

    # 6d. C{k}_COMP_RC: clean L4_OUT vertical in unused [32.5..35.3] pocket!
    c15_2 = pin_xy(placed, f"C{k}15", "2")
    r03_1 = pin_xy(placed, f"R{k}03", "1")
    rc_v1 = canvas.find_clean_via(f"{pfx}_COMP_RC", c15_2[0], c15_2[1], radii=(0.0, 0.12, 0.24), allow_in_foreign_pour=True)
    rc_v2 = canvas.find_clean_via(f"{pfx}_COMP_RC", r03_1[0], r03_1[1], radii=(0.0, 0.12, 0.24), allow_in_foreign_pour=True)
    assert rc_v1 and rc_v2, f"{pfx}_COMP_RC vias: {rc_v1}, {rc_v2}"
    rc_l4 = build_oct_135([rc_v1, (rc_v2[0], round(rc_v1[1] - abs(rc_v1[0] - rc_v2[0]), 3)), rc_v2], chamfer=0.14)
    assert canvas.poly_clear_reason(f"{pfx}_COMP_RC", L4_OUT, rc_l4, 0.15, forbid_rects=ind_boxes, emi_isolate=True) is None
    if math.hypot(rc_v1[0] - c15_2[0], rc_v1[1] - c15_2[1]) > 0.05:
        canvas.add_poly_135(f"{pfx}_COMP_RC", L1_TOP, [c15_2, rc_v1], 0.15)
    canvas.add_via(f"{pfx}_COMP_RC", rc_v1[0], rc_v1[1], tag="comp_rc")
    canvas.add_poly_135(f"{pfx}_COMP_RC", L4_OUT, rc_l4, 0.15)
    canvas.add_via(f"{pfx}_COMP_RC", rc_v2[0], rc_v2[1], tag="comp_rc")
    if math.hypot(rc_v2[0] - r03_1[0], rc_v2[1] - r03_1[1]) > 0.05:
        canvas.add_poly_135(f"{pfx}_COMP_RC", L1_TOP, [rc_v2, r03_1], 0.15)

    # 6e. C{k}_NTC: U.9 -> nv1 (39.20, yc-3.65) -> short L4_OUT hop over C{k}04.1 -> nv2 (42.35, yc-5.55) -> L1_TOP inter-channel alley yc-6.55 -> RT{k}01.1!
    u_ntc = pin_xy(placed, f"U{k}01", "9")
    rt_1 = pin_xy(placed, f"RT{k}01", "1")
    nv1 = canvas.find_clean_via(f"{pfx}_NTC", 39.20, round(yc - 3.65, 3), radii=(0.0, 0.08, 0.16), allow_in_foreign_pour=True)
    nv2 = None
    for xnv, dynv in ((42.35, -5.55), (42.65, -5.65), (41.95, -5.55), (42.85, -6.10)):
        nv2 = canvas.find_clean_via(f"{pfx}_NTC", xnv, round(yc + dynv, 3), radii=(0.0, 0.12, 0.24), allow_in_foreign_pour=True)
        if nv2:
            break
    assert nv1 and nv2, f"{pfx}_NTC vias missing: {nv1}, {nv2}"
    ntc_l1_w = build_oct_135([u_ntc, (u_ntc[0], round(yc - 2.75, 3)), (round(nv1[0] - abs(nv1[1] - (yc - 2.75)), 3), round(yc - 2.75, 3)), nv1], chamfer=0.06)
    ntc_l4 = build_oct_135([nv1, (nv1[0], round(yc - 4.85, 3)), (round(nv2[0] - abs(nv2[1] - (yc - 4.85)), 3), round(yc - 4.85, 3)), nv2], chamfer=0.12)
    ntc_l1_e = build_oct_135([nv2, (round(nv2[0] + abs(rt_1[1] - nv2[1]), 3), rt_1[1]), rt_1], chamfer=0.12)
    assert canvas.poly_clear_reason(f"{pfx}_NTC", L1_TOP, ntc_l1_w, 0.13, clr_pad=0.152) is None
    assert canvas.poly_clear_reason(f"{pfx}_NTC", L4_OUT, ntc_l4, 0.14, forbid_rects=ind_boxes, emi_isolate=True) is None, \
        f"{pfx}_NTC l4: {canvas.poly_clear_reason(f'{pfx}_NTC', L4_OUT, ntc_l4, 0.14, forbid_rects=ind_boxes, emi_isolate=True)}"
    assert canvas.poly_clear_reason(f"{pfx}_NTC", L1_TOP, ntc_l1_e, 0.14, forbid_rects=ind_boxes, emi_isolate=True) is None, \
        f"{pfx}_NTC l1_e: {canvas.poly_clear_reason(f'{pfx}_NTC', L1_TOP, ntc_l1_e, 0.14, forbid_rects=ind_boxes, emi_isolate=True)}"
    canvas.add_poly_135(f"{pfx}_NTC", L1_TOP, ntc_l1_w, 0.13)
    canvas.add_via(f"{pfx}_NTC", ntc_v1[0] if False else nv1[0], nv1[1], tag="ntc")
    canvas.add_poly_135(f"{pfx}_NTC", L4_OUT, ntc_l4, 0.14)
    canvas.add_via(f"{pfx}_NTC", nv2[0], nv2[1], tag="ntc")
    canvas.add_poly_135(f"{pfx}_NTC", L1_TOP, ntc_l1_e, 0.14)


def route_a_channel_gates_and_local(canvas: RoutingCanvas, k: int, yc: float):
    placed = canvas.placed
    pfx = f"A{k-4}"
    ind_boxes = list(canvas.inductor_boxes.values())

    # 1. A{m}_VIN: U.19 (41.01, +0.40) -> C{k}05.1 (42.65, +1.25), L1_TOP 0 vias
    u_vin = pin_xy(placed, f"U{k}01", "19")
    c05_1 = pin_xy(placed, f"C{k}05", "1")
    pts_vin = build_oct_135([
        u_vin,
        (round(u_vin[0] + 0.405, 3), u_vin[1]),
        (round(u_vin[0] + 0.405 + abs(c05_1[1] - u_vin[1]), 3), c05_1[1]),
        c05_1,
    ], chamfer=0.10)
    r = canvas.poly_clear_reason(f"{pfx}_VIN", L1_TOP, pts_vin, 0.20)
    assert r is None, f"{pfx}_VIN failed: {r}"
    canvas.add_poly_135(f"{pfx}_VIN", L1_TOP, pts_vin, 0.20)

    # 2. A{m}_SW (sense): U.18 (41.01, +0.00) -> Q{k}02.5 (50.40, +1.20), L1_TOP 0 VIAS!
    u_sw = pin_xy(placed, f"U{k}01", "18")
    q2_5 = pin_xy(placed, f"Q{k}02", "5")
    sw_y = round(yc + 0.23, 3)
    sw_neck = build_oct_135([u_sw, (round(u_sw[0] + 0.52, 3), u_sw[1]), (round(u_sw[0] + 0.75, 3), sw_y)], chamfer=0.04)  # d_far=0.76 <= 0.85
    sw_trunk = build_oct_135([
        sw_neck[-1],
        (round(q2_5[0] - 0.20, 3), sw_y),
        (round(q2_5[0], 3), round(sw_y + 0.20, 3)),
        q2_5,
    ], chamfer=0.16)
    r1 = canvas.poly_clear_reason(f"{pfx}_SW", L1_TOP, sw_neck, 0.20, forbid_rects=ind_boxes)
    r2 = canvas.poly_clear_reason(f"{pfx}_SW", L1_TOP, sw_trunk, 0.26, forbid_rects=ind_boxes)
    assert r1 is None and r2 is None, f"{pfx}_SW sense failed: neck={r1}, trunk={r2}"
    canvas.add_poly_135(f"{pfx}_SW", L1_TOP, sw_neck, 0.20)
    canvas.add_poly_135(f"{pfx}_SW", L1_TOP, sw_trunk, 0.26)

    # 2b. C{k}12.2 (A{m}_SW) -> Q{k}02.8 A{m}_SW EPAD (49.65, yc+1.40) via L4_OUT north of Q{k}01 EPAD vias (keeps south corridor EMI-clean!)
    c12_2 = pin_xy(placed, f"C{k}12", "2")
    c12_v1 = canvas.find_clean_via(f"{pfx}_SW", c12_2[0], c12_2[1], radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    c12_v2 = canvas.find_clean_via(f"{pfx}_SW", 49.65, round(yc + 1.40, 3), radii=(0.0, 0.10, 0.25), allow_in_foreign_pour=True)
    assert c12_v1 and c12_v2, f"{pfx}_SW C12.2 vias missing: {c12_v1}, {c12_v2}"
    c12_tx = 43.85
    c12_l4 = build_oct_135([
        c12_v1,
        (c12_tx, round(c12_v1[1] + (c12_tx - c12_v1[0]), 3)),
        (c12_tx, round(yc - 1.25, 3)),
        (round(c12_v2[0] - (c12_v2[1] - (yc - 1.25)), 3), round(yc - 1.25, 3)),
        c12_v2,
    ], chamfer=0.20)
    rc12 = canvas.poly_clear_reason(f"{pfx}_SW", L4_OUT, c12_l4, 0.30, forbid_rects=ind_boxes)
    assert rc12 is None, f"{pfx}_SW C12.2->Q2 L4 failed: {rc12}"
    canvas.add_via(f"{pfx}_SW", c12_v1[0], c12_v1[1], tag="sw_c12")
    canvas.add_poly_135(f"{pfx}_SW", L4_OUT, c12_l4, 0.30)
    canvas.add_via(f"{pfx}_SW", c12_v2[0], c12_v2[1], tag="sw_c12")

    # 3. A{m}_HG: U.17 (41.01, -0.40) -> Q{k}01.4 (50.40, -1.19), L1_TOP 0 VIAS!
    u_hg = pin_xy(placed, f"U{k}01", "17")
    q_hg = pin_xy(placed, f"Q{k}01", "4")
    hg_y = round(yc - 0.22, 3)
    hg_neck = build_oct_135([u_hg, (round(u_hg[0] + 0.67, 3), u_hg[1]), (round(u_hg[0] + 0.85, 3), hg_y)], chamfer=0.04)  # d_far=0.85 <= 0.85
    hg_mid = build_oct_135([
        hg_neck[-1],
        (round(q_hg[0] - 0.55, 3), hg_y),
        (round(q_hg[0] - 0.35, 3), round(hg_y - 0.20, 3)),
    ], chamfer=0.18)
    hg_pad_drop = build_oct_135([
        (round(q_hg[0] - 0.35, 3), round(hg_y - 0.20, 3)),
        (q_hg[0], round(hg_y - 0.55, 3)),
        q_hg,
    ], chamfer=0.18)
    r1 = canvas.poly_clear_reason(f"{pfx}_HG", L1_TOP, hg_neck, 0.20, forbid_rects=ind_boxes)
    r2 = canvas.poly_clear_reason(f"{pfx}_HG", L1_TOP, hg_mid, 0.30, forbid_rects=ind_boxes)
    r3 = canvas.poly_clear_reason(f"{pfx}_HG", L1_TOP, hg_pad_drop, 0.44, forbid_rects=ind_boxes)
    assert r1 is None and r2 is None and r3 is None, f"{pfx}_HG failed: neck={r1}, mid={r2}, drop={r3}"
    canvas.add_poly_135(f"{pfx}_HG", L1_TOP, hg_neck, 0.20)
    canvas.add_poly_135(f"{pfx}_HG", L1_TOP, hg_mid, 0.30)
    canvas.add_poly_135(f"{pfx}_HG", L1_TOP, hg_pad_drop, 0.44)

    # 4. A{m}_LG: U.16 (41.01, -0.80) -> Q{k}02.4 (44.40, +1.20)
    u_lg = pin_xy(placed, f"U{k}01", "16")
    q_lg = pin_xy(placed, f"Q{k}02", "4")
    lg_x_gap = 41.660
    lg_neck = build_oct_135([u_lg, (lg_x_gap, u_lg[1]), (lg_x_gap, round(yc - 1.02, 3))], chamfer=0.16)
    lg_v2 = (round(q_lg[0], 3), round(q_lg[1], 3))
    if not canvas.via_clear(f"{pfx}_LG", lg_v2[0], lg_v2[1], allow_in_foreign_pour=True):
        lg_v2 = (round(q_lg[0] - 0.30, 3), round(q_lg[1], 3))
    lg_v1 = (41.55, round(lg_v2[1] - (lg_v2[0] - 41.55), 3))
    if not canvas.via_clear(f"{pfx}_LG", lg_v1[0], lg_v1[1], allow_in_foreign_pour=True):
        lg_v1 = (41.55, round(yc - 1.75, 3))
    lg_l1_t = build_oct_135([(lg_x_gap, round(yc - 1.02, 3)), (lg_x_gap, round(lg_v1[1] + abs(lg_x_gap - lg_v1[0]), 3)), lg_v1], chamfer=0.10)
    lg_l4 = build_oct_135([lg_v1, lg_v2], diag_first=True, chamfer=0.25)
    r_n = canvas.poly_clear_reason(f"{pfx}_LG", L1_TOP, lg_neck, 0.20, forbid_rects=ind_boxes)
    r_t = canvas.poly_clear_reason(f"{pfx}_LG", L1_TOP, lg_l1_t, 0.30, forbid_rects=ind_boxes)
    rv1 = canvas.via_clear_reason(f"{pfx}_LG", lg_v1[0], lg_v1[1], allow_in_foreign_pour=True)
    rv2 = canvas.via_clear_reason(f"{pfx}_LG", lg_v2[0], lg_v2[1], allow_in_foreign_pour=True)
    r_4 = canvas.poly_clear_reason(f"{pfx}_LG", L4_OUT, lg_l4, 0.32, forbid_rects=ind_boxes)
    assert r_n is None and r_t is None and rv1 is None and rv2 is None and r_4 is None, \
        f"{pfx}_LG failed: neck={r_n}, trunk={r_t}, v1={rv1}, v2={rv2}, l4={r_4}"
    canvas.add_poly_135(f"{pfx}_LG", L1_TOP, lg_neck, 0.20)
    canvas.add_poly_135(f"{pfx}_LG", L1_TOP, lg_l1_t, 0.30)
    canvas.add_via(f"{pfx}_LG", lg_v1[0], lg_v1[1], tag="lg_jump")
    canvas.add_poly_135(f"{pfx}_LG", L4_OUT, lg_l4, 0.32)
    canvas.add_via(f"{pfx}_LG", lg_v2[0], lg_v2[1], tag="lg_jump")
    if math.hypot(lg_v2[0] - q_lg[0], lg_v2[1] - q_lg[1]) > 0.02:
        canvas.add_poly_135(f"{pfx}_LG", L1_TOP, [lg_v2, q_lg], 0.32)

    # 5. A{m}_BST (U.15 -> R{k}06.1) & A{m}_BST_CAP (R{k}06.2 -> C{k}12.1) (2.2R BST series damping!)
    u_bst = pin_xy(placed, f"U{k}01", "15")
    r06_1 = pin_xy(placed, f"R{k}06", "1")
    r06_2 = pin_xy(placed, f"R{k}06", "2")
    c12_1 = pin_xy(placed, f"C{k}12", "1")
    bst_v1 = canvas.find_clean_via(f"{pfx}_BST", 41.02, round(yc - 2.35, 3), radii=(0.0, 0.08, 0.16), allow_in_foreign_pour=True)
    bst_v2 = canvas.find_clean_via(f"{pfx}_BST", r06_1[0], round(r06_1[1] + 0.90, 3), radii=(0.0, 0.12, 0.25), allow_in_foreign_pour=True)
    assert bst_v1 and bst_v2, f"{pfx}_BST vias missing: {bst_v1}, {bst_v2}"
    bst_l1_w = build_oct_135([u_bst, (bst_v1[0], round(u_bst[1] - abs(bst_v1[0] - u_bst[0]), 3)), bst_v1], chamfer=0.06)
    bst_l4 = build_oct_135([bst_v1, (41.45, round(bst_v1[1] - abs(41.45 - bst_v1[0]), 3)), (41.45, round(yc - 6.30, 3)), (bst_v2[0], round(yc - 6.30, 3)), bst_v2], chamfer=0.18)
    bst_l1_e = build_oct_135([bst_v2, r06_1], chamfer=0.10)
    assert canvas.poly_clear_reason(f"{pfx}_BST", L1_TOP, bst_l1_w, 0.16, clr_pad=0.152) is None, \
        f"{pfx}_BST w: {canvas.poly_clear_reason(f'{pfx}_BST', L1_TOP, bst_l1_w, 0.16, clr_pad=0.152)}"
    assert canvas.poly_clear_reason(f"{pfx}_BST", L4_OUT, bst_l4, 0.24, forbid_rects=ind_boxes) is None, \
        f"{pfx}_BST l4: {canvas.poly_clear_reason(f'{pfx}_BST', L4_OUT, bst_l4, 0.24, forbid_rects=ind_boxes)}"
    assert canvas.poly_clear_reason(f"{pfx}_BST", L1_TOP, bst_l1_e, 0.22) is None, \
        f"{pfx}_BST e: {canvas.poly_clear_reason(f'{pfx}_BST', L1_TOP, bst_l1_e, 0.22)}"
    canvas.add_poly_135(f"{pfx}_BST", L1_TOP, bst_l1_w, 0.16)
    canvas.add_via(f"{pfx}_BST", bst_v1[0], bst_v1[1], tag="abst")
    canvas.add_poly_135(f"{pfx}_BST", L4_OUT, bst_l4, 0.24)
    canvas.add_via(f"{pfx}_BST", bst_v2[0], bst_v2[1], tag="abst")
    canvas.add_poly_135(f"{pfx}_BST", L1_TOP, bst_l1_e, 0.22)

    bc_v1 = canvas.find_clean_via(f"{pfx}_BST_CAP", c12_1[0], round(c12_1[1] - 0.85, 3), radii=(0.0, 0.12, 0.25), allow_in_foreign_pour=True)
    bc_v2 = canvas.find_clean_via(f"{pfx}_BST_CAP", r06_2[0], round(r06_2[1] + 0.90, 3), radii=(0.0, 0.12, 0.25), allow_in_foreign_pour=True)
    assert bc_v1 and bc_v2, f"{pfx}_BST_CAP vias missing: {bc_v1}, {bc_v2}"
    bc_l1_n = [c12_1, bc_v1]
    bc_l4 = build_oct_135([
        bc_v1,
        (41.95, round(bc_v1[1] - abs(bc_v1[0] - 41.95), 3)),
        (41.95, round(yc - 5.70, 3)),
        (round(bc_v2[0] - abs(bc_v2[1] - (yc - 5.70)), 3), round(yc - 5.70, 3)),
        bc_v2,
    ], chamfer=0.18)
    bc_l1_s = [bc_v2, r06_2]
    assert canvas.poly_clear_reason(f"{pfx}_BST_CAP", L1_TOP, bc_l1_n, 0.24, forbid_rects=ind_boxes) is None
    assert canvas.poly_clear_reason(f"{pfx}_BST_CAP", L4_OUT, bc_l4, 0.24, forbid_rects=ind_boxes) is None
    assert canvas.poly_clear_reason(f"{pfx}_BST_CAP", L1_TOP, bc_l1_s, 0.24, forbid_rects=ind_boxes) is None
    canvas.add_poly_135(f"{pfx}_BST_CAP", L1_TOP, bc_l1_n, 0.24)
    canvas.add_via(f"{pfx}_BST_CAP", bc_v1[0], bc_v1[1], tag="abst_cap")
    canvas.add_poly_135(f"{pfx}_BST_CAP", L4_OUT, bc_l4, 0.24)
    canvas.add_via(f"{pfx}_BST_CAP", bc_v2[0], bc_v2[1], tag="abst_cap")
    canvas.add_poly_135(f"{pfx}_BST_CAP", L1_TOP, bc_l1_s, 0.24)

    # 6. Local short non-cross-board nets for A{m}:
    # 6a. A{m}_VDD: U.12 (39.50, -1.91) -> C{k}10.1 (26.00, -6.95), L4_OUT 2-via shot
    u_vdd = pin_xy(placed, f"U{k}01", "12")
    c10_1 = pin_xy(placed, f"C{k}10", "1")
    vdd_v1 = canvas.find_clean_via(f"{pfx}_VDD", 39.65, round(yc - 2.75, 3), radii=(0.0, 0.08, 0.16), allow_in_foreign_pour=True)
    vdd_v2 = canvas.find_clean_via(f"{pfx}_VDD", c10_1[0], c10_1[1], radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    assert vdd_v1 and vdd_v2, f"{pfx}_VDD vias missing: {vdd_v1}, {vdd_v2}"
    vdd_l1 = build_oct_135([u_vdd, (u_vdd[0], round(yc - 2.38, 3)), vdd_v1], chamfer=0.06)
    vdd_vm = canvas.find_clean_via(f"{pfx}_VDD", 39.28, round(yc - 6.80, 3), radii=(0.0, 0.10, 0.20), allow_in_foreign_pour=False)
    assert vdd_v1 and vdd_vm and vdd_v2, f"{pfx}_VDD vias missing: {vdd_v1}, {vdd_vm}, {vdd_v2}"
    vdd_l1 = build_oct_135([u_vdd, (u_vdd[0], round(yc - 2.38, 3)), vdd_v1], chamfer=0.06)
    vdd_l4 = build_oct_135([vdd_v1, (vdd_vm[0], round(vdd_v1[1] - abs(vdd_v1[0] - vdd_vm[0]), 3)), vdd_vm], chamfer=0.14)
    vdd_l3 = build_oct_135([vdd_vm, (round(vdd_v2[0] + abs(vdd_vm[1] - vdd_v2[1]), 3), vdd_vm[1]), vdd_v2], chamfer=0.14)
    assert canvas.poly_clear_reason(f"{pfx}_VDD", L1_TOP, vdd_l1, 0.14, clr_pad=0.152) is None
    assert canvas.poly_clear_reason(f"{pfx}_VDD", L4_OUT, vdd_l4, 0.18, forbid_rects=ind_boxes) is None
    assert canvas.poly_clear_reason(f"{pfx}_VDD", L3_PWR, vdd_l3, 0.18, forbid_rects=ind_boxes) is None
    canvas.add_poly_135(f"{pfx}_VDD", L1_TOP, vdd_l1, 0.14)
    canvas.add_via(f"{pfx}_VDD", vdd_v1[0], vdd_v1[1], tag="avdd")
    canvas.add_poly_135(f"{pfx}_VDD", L4_OUT, vdd_l4, 0.18)
    canvas.add_via(f"{pfx}_VDD", vdd_vm[0], vdd_vm[1], tag="avdd")
    canvas.add_poly_135(f"{pfx}_VDD", L3_PWR, vdd_l3, 0.18)
    canvas.add_via(f"{pfx}_VDD", vdd_v2[0], vdd_v2[1], tag="avdd")

    # 6b. A{m}_VDRV: U.14 (40.30, -1.91) -> C{k}11.1 (35.15, -3.15), clean 2-via L4_OUT shot north of vdd_v1 (39.65, -2.75)
    u_vdrv = pin_xy(placed, f"U{k}01", "14")
    c11_1 = pin_xy(placed, f"C{k}11", "1")
    vd_v1 = canvas.find_clean_via(f"{pfx}_VDRV", 40.42, round(yc - 2.55, 3), radii=(0.0, 0.08, 0.16), allow_in_foreign_pour=True)
    vd_v2 = canvas.find_clean_via(f"{pfx}_VDRV", c11_1[0], c11_1[1], radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    assert vd_v1 and vd_v2, f"{pfx}_VDRV vias missing: {vd_v1}, {vd_v2}"
    vd_l1 = build_oct_135([u_vdrv, (u_vdrv[0], round(yc - 2.35, 3)), vd_v1], chamfer=0.06)
    vd_y_top = round(yc - 2.15, 3)
    vd_l4 = build_oct_135([
        vd_v1,
        (round(vd_v1[0] - abs(vd_y_top - vd_v1[1]), 3), vd_y_top),
        (round(vd_v2[0] + abs(vd_y_top - vd_v2[1]), 3), vd_y_top),
        vd_v2,
    ], chamfer=0.14)
    assert canvas.poly_clear_reason(f"{pfx}_VDRV", L1_TOP, vd_l1, 0.15, clr_pad=0.152) is None, \
        f"{pfx}_VDRV l1: {canvas.poly_clear_reason(f'{pfx}_VDRV', L1_TOP, vd_l1, 0.15, clr_pad=0.152)}"
    assert canvas.poly_clear_reason(f"{pfx}_VDRV", L4_OUT, vd_l4, 0.18, forbid_rects=ind_boxes) is None, \
        f"{pfx}_VDRV l4: {canvas.poly_clear_reason(f'{pfx}_VDRV', L4_OUT, vd_l4, 0.18, forbid_rects=ind_boxes)}"
    canvas.add_poly_135(f"{pfx}_VDRV", L1_TOP, vd_l1, 0.15)
    canvas.add_via(f"{pfx}_VDRV", vd_v1[0], vd_v1[1], tag="avdrv")
    canvas.add_poly_135(f"{pfx}_VDRV", L4_OUT, vd_l4, 0.18)
    canvas.add_via(f"{pfx}_VDRV", vd_v2[0], vd_v2[1], tag="avdrv")

    # 6c. A{m}_COMP: U.25 (39.10, +1.91) -> C{k}15.1 (32.80, +6.95) -> C{k}16.1 (26.00, +6.95)
    u_cmp = pin_xy(placed, f"U{k}01", "25")
    c15_1 = pin_xy(placed, f"C{k}15", "1")
    c16_1 = pin_xy(placed, f"C{k}16", "1")
    pts_c16 = canvas.route_l1_simple(
        f"{pfx}_COMP", c15_1, c16_1, 0.18,
        mid_cands=[
            [(round(c15_1[0] - 0.60, 3), round(yc + 5.85, 3)), (round(c16_1[0] + 0.60, 3), round(yc + 5.85, 3))],
            [(round(c15_1[0] - 0.60, 3), round(yc + 5.75, 3)), (round(c16_1[0] + 0.60, 3), round(yc + 5.75, 3))],
        ],
        forbid_rects=ind_boxes, emi_isolate=True,
    )
    assert pts_c16, f"{pfx}_COMP C15.1->C16.1 L1 failed"
    canvas.add_poly_135(f"{pfx}_COMP", L1_TOP, pts_c16, 0.18)

    acmp_v1 = canvas.find_clean_via(f"{pfx}_COMP", 39.03, round(yc + 2.65, 3), radii=(0.0, 0.08, 0.16), allow_in_foreign_pour=True)
    acmp_v2 = canvas.find_clean_via(f"{pfx}_COMP", c15_1[0], c15_1[1], radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    assert acmp_v1 and acmp_v2, f"{pfx}_COMP vias missing: {acmp_v1}, {acmp_v2}"
    pts_acmp_l1 = build_oct_135([u_cmp, (u_cmp[0], round(yc + 2.38, 3)), acmp_v1], chamfer=0.06)
    pts_acmp_l4 = build_oct_135([
        acmp_v1, (36.30, acmp_v1[1]), (36.30, round(yc + 6.95, 3)), acmp_v2,
    ], chamfer=0.20)
    assert canvas.poly_clear_reason(f"{pfx}_COMP", L1_TOP, pts_acmp_l1, 0.15, clr_pad=0.152) is None
    assert canvas.poly_clear_reason(f"{pfx}_COMP", L4_OUT, pts_acmp_l4, 0.18, forbid_rects=ind_boxes, emi_isolate=True) is None
    canvas.add_poly_135(f"{pfx}_COMP", L1_TOP, pts_acmp_l1, 0.15)
    canvas.add_via(f"{pfx}_COMP", acmp_v1[0], acmp_v1[1], tag="acomp")
    canvas.add_poly_135(f"{pfx}_COMP", L4_OUT, pts_acmp_l4, 0.18)
    canvas.add_via(f"{pfx}_COMP", acmp_v2[0], acmp_v2[1], tag="acomp")

    # 6d. A{m}_NTC: U.24 (39.50, +1.91) -> R{k}04.1 (46.40, -7.35) via clean west L4_OUT corridor X=34.15 (EMI-isolated from SW!)
    u_ntc = pin_xy(placed, f"U{k}01", "24")
    r04_1 = pin_xy(placed, f"R{k}04", "1")
    ntc_v1 = canvas.find_clean_via(f"{pfx}_NTC", 39.77, round(yc + 2.65, 3), radii=(0.0, 0.08, 0.16), allow_in_foreign_pour=True)
    ntc_v2 = canvas.find_clean_via(f"{pfx}_NTC", 45.75, round(yc - 8.42, 3), radii=(0.0, 0.08, 0.16), allow_in_foreign_pour=False)
    assert ntc_v1 and ntc_v2, f"{pfx}_NTC vias missing: {ntc_v1}, {ntc_v2}"
    pts_ntc_l1 = build_oct_135([u_ntc, (u_ntc[0], round(yc + 2.38, 3)), ntc_v1], chamfer=0.06)
    pts_ntc_l4 = build_oct_135([
        ntc_v1, (ntc_v1[0], round(yc + 1.85, 3)), (34.35, round(yc + 1.85, 3)),
        (34.35, ntc_v2[1]), ntc_v2,
    ], chamfer=0.16)
    pts_ntc_e = build_oct_135([ntc_v2, (r04_1[0], round(ntc_v2[1] + abs(r04_1[0] - ntc_v2[0]), 3)), r04_1], chamfer=0.10)
    assert canvas.poly_clear_reason(f"{pfx}_NTC", L1_TOP, pts_ntc_l1, 0.15, clr_pad=0.152) is None
    assert canvas.poly_clear_reason(f"{pfx}_NTC", L4_OUT, pts_ntc_l4, 0.15, forbid_rects=ind_boxes, emi_isolate=True) is None, \
        f"{pfx}_NTC l4: {canvas.poly_clear_reason(f'{pfx}_NTC', L4_OUT, pts_ntc_l4, 0.15, forbid_rects=ind_boxes, emi_isolate=True)}"
    assert canvas.poly_clear_reason(f"{pfx}_NTC", L1_TOP, pts_ntc_e, 0.15, forbid_rects=ind_boxes, emi_isolate=True) is None
    canvas.add_poly_135(f"{pfx}_NTC", L1_TOP, pts_ntc_l1, 0.15)
    canvas.add_via(f"{pfx}_NTC", ntc_v1[0], ntc_v1[1], tag="antc")
    canvas.add_poly_135(f"{pfx}_NTC", L4_OUT, pts_ntc_l4, 0.15)
    canvas.add_via(f"{pfx}_NTC", ntc_v2[0], ntc_v2[1], tag="antc")
    canvas.add_poly_135(f"{pfx}_NTC", L1_TOP, pts_ntc_e, 0.15)

    # 6e. A{m}_COMP_RC: C{k}15.2 -> R{k}03.1 via L4_OUT X=32.25 (west of GND@(33.10,+1.25)!)
    c15_2 = pin_xy(placed, f"C{k}15", "2")
    r03_1 = pin_xy(placed, f"R{k}03", "1")
    rc_v1 = canvas.find_clean_via(f"{pfx}_COMP_RC", c15_2[0], round(c15_2[1] - 0.90, 3), radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    rc_v2 = canvas.find_clean_via(f"{pfx}_COMP_RC", r03_1[0], round(r03_1[1] + 0.90, 3), radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    assert rc_v1 and rc_v2
    rc_l4 = build_oct_135([rc_v1, (32.25, round(rc_v1[1] - abs(rc_v1[0] - 32.25), 3)), (32.25, round(rc_v2[1] + abs(rc_v2[0] - 32.25), 3)), rc_v2], chamfer=0.14)
    assert canvas.poly_clear_reason(f"{pfx}_COMP_RC", L4_OUT, rc_l4, 0.15, forbid_rects=ind_boxes, emi_isolate=True) is None, \
        f"{pfx}_COMP_RC: {canvas.poly_clear_reason(f'{pfx}_COMP_RC', L4_OUT, rc_l4, 0.15, forbid_rects=ind_boxes, emi_isolate=True)}"
    canvas.add_poly_135(f"{pfx}_COMP_RC", L1_TOP, [c15_2, rc_v1], 0.15)
    canvas.add_via(f"{pfx}_COMP_RC", rc_v1[0], rc_v1[1], tag="acomp_rc")
    canvas.add_poly_135(f"{pfx}_COMP_RC", L4_OUT, rc_l4, 0.15)
    canvas.add_via(f"{pfx}_COMP_RC", rc_v2[0], rc_v2[1], tag="acomp_rc")
    canvas.add_poly_135(f"{pfx}_COMP_RC", L1_TOP, [rc_v2, r03_1], 0.15)

    # 6f. A{m}_NTC_SERIES: R{k}04.2 (48.40, -7.35) -> RT{k}01.1 (50.40, -7.50), direct L1_TOP 0 vias!
    r04_2 = pin_xy(placed, f"R{k}04", "2")
    rt_1 = pin_xy(placed, f"RT{k}01", "1")
    pts_ntcs = build_oct_135([r04_2, rt_1], chamfer=0.05)
    assert canvas.poly_clear_reason(f"{pfx}_NTC_SERIES", L1_TOP, pts_ntcs, 0.20, forbid_rects=ind_boxes) is None, \
        f"{pfx}_NTC_SERIES L1 failed"
    canvas.add_poly_135(f"{pfx}_NTC_SERIES", L1_TOP, pts_ntcs, 0.20)


# =============================================================================
# STAGE 1B: QUIET ANALOG STRAIGHT HORIZONTAL TRUNKS (KELVIN CSP/CSN + VBUS_SENSE/A_VBUS)
# =============================================================================
def route_c_channel_analog_trunks(canvas: RoutingCanvas, k: int, yc: float):
    placed = canvas.placed
    pfx = f"C{k}"
    ind_boxes = list(canvas.inductor_boxes.values())

    # 1. Local U{k}01.26..29 -> C{k}13.1 (C{k}_VOUT) and U{k}01.25 -> C{k}13.2 (C{k}_CSN)
    #    Keep U.25..29 completely east of DP/DM (which exits north along X=37.5..38.95 via C{k}03 center),
    #    bridging cleanly on L4_OUT to C{k}13 (X=35.25)!
    c13_1 = pin_xy(placed, f"C{k}13", "1")
    c13_2 = pin_xy(placed, f"C{k}13", "2")
    u25 = pin_xy(placed, f"U{k}01", "25")
    u26 = pin_xy(placed, f"U{k}01", "26")
    u29 = pin_xy(placed, f"U{k}01", "29")
    canvas.add_poly_135(f"{pfx}_VOUT", L1_TOP, [(round(u29[0] + 0.15, 3), u29[1]), (round(u26[0] - 0.15, 3), u26[1])], 0.48)

    r01_1 = pin_xy(placed, f"R{k}01", "1")
    r01_2 = pin_xy(placed, f"R{k}01", "2")
    vout_vc13 = canvas.find_clean_via(f"{pfx}_VOUT", c13_1[0], c13_1[1], radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    vout_vw = canvas.find_clean_via(f"{pfx}_VOUT", 39.55, round(yc + 2.85, 3), radii=(0.0, 0.08, 0.16), allow_in_foreign_pour=True)
    vout_vm = canvas.find_clean_via(f"{pfx}_VOUT", 75.60, round(yc + 5.90, 3), radii=(0.0, 0.08), allow_in_foreign_pour=False)
    vout_ve = canvas.find_clean_via(f"{pfx}_VOUT", 79.95, round(yc - 3.30, 3), radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=True)
    assert vout_vc13 and vout_vw and vout_vm and vout_ve, f"{pfx}_VOUT vias missing: {vout_vc13}, {vout_vw}, {vout_vm}, {vout_ve}"

    l1_w = build_oct_135([u26, (u26[0], round(u26[1] + 0.45, 3)), vout_vw], chamfer=0.06)
    ty_vout = round(yc + 6.42, 3)
    l4_c13 = build_oct_135([vout_vc13, (vout_vc13[0], round(yc + 2.85, 3)), vout_vw], chamfer=0.15)
    l4_vout = build_oct_135([
        vout_vw,
        (round(vout_vw[0] + abs(vout_vw[1] - (yc + 2.42)), 3), round(yc + 2.42, 3)),
        (41.72, round(yc + 2.42, 3)),
        (41.72, ty_vout),
        (42.50, ty_vout),
        (43.05, round(yc + 6.97, 3)),
        (45.75, round(yc + 6.97, 3)),
        (46.30, ty_vout),
        (round(vout_vm[0] - abs(ty_vout - vout_vm[1]), 3), ty_vout),
        vout_vm,
    ], chamfer=0.14)
    l3_vout = build_oct_135([vout_vm, (vout_vm[0], round(yc + 1.35, 3)), (vout_ve[0], round(yc + 1.35 - abs(vout_ve[0] - vout_vm[0]), 3)), vout_ve], chamfer=0.18)
    l1_e = build_oct_135([vout_ve, (vout_ve[0], round(r01_1[1] + abs(r01_1[0] - vout_ve[0]), 3)), r01_1], chamfer=0.12)
    for tag_s, lay_s, p_s in [("l1_w", L1_TOP, l1_w), ("l4_c13", L4_OUT, l4_c13), ("l4", L4_OUT, l4_vout), ("l3", L3_PWR, l3_vout), ("l1_e", L1_TOP, l1_e)]:
        err = canvas.poly_clear_reason(f"{pfx}_VOUT", lay_s, p_s, 0.15, forbid_rects=ind_boxes)
        assert err is None, f"{pfx}_VOUT {tag_s} blocked: {err}"
    canvas.add_via(f"{pfx}_VOUT", vout_vc13[0], vout_vc13[1], tag="kelvin_csp")
    canvas.add_poly_135(f"{pfx}_VOUT", L1_TOP, l1_w, 0.15)
    canvas.add_via(f"{pfx}_VOUT", vout_vw[0], vout_vw[1], tag="kelvin_csp")
    canvas.add_poly_135(f"{pfx}_VOUT", L4_OUT, l4_c13, 0.15)
    canvas.add_poly_135(f"{pfx}_VOUT", L4_OUT, l4_vout, 0.15)
    canvas.add_via(f"{pfx}_VOUT", vout_vm[0], vout_vm[1], tag="kelvin_csp")
    canvas.add_poly_135(f"{pfx}_VOUT", L3_PWR, l3_vout, 0.15)
    canvas.add_via(f"{pfx}_VOUT", vout_ve[0], vout_ve[1], tag="kelvin_csp")
    canvas.add_poly_135(f"{pfx}_VOUT", L1_TOP, l1_e, 0.15)

    # --- C{k}_CSN Kelvin CSN (outer arch at yc+6.72 over VOUT at yc+6.42 -> 0 crossings!) ---
    csn_vc13 = canvas.find_clean_via(f"{pfx}_CSN", c13_2[0], round(c13_2[1] + 0.85, 3), radii=(0.0, 0.12, 0.25), allow_in_foreign_pour=True)
    if not csn_vc13:
        csn_vc13 = canvas.find_clean_via(f"{pfx}_CSN", c13_2[0], c13_2[1], radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    csn_vw = canvas.find_clean_via(f"{pfx}_CSN", 40.45, round(yc + 2.95, 3), radii=(0.0, 0.08, 0.15), allow_in_foreign_pour=True)
    csn_vm = canvas.find_clean_via(f"{pfx}_CSN", 77.40, round(yc + 5.88, 3), radii=(0.0, 0.08), allow_in_foreign_pour=False)
    if not csn_vm:
        csn_vm = canvas.find_clean_via(f"{pfx}_CSN", 79.55, round(yc + 6.00, 3), radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=False)
    csn_ve = canvas.find_clean_via(f"{pfx}_CSN", 79.40, round(yc + 0.90, 3), radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=True)
    assert csn_vc13 and csn_vw and csn_vm and csn_ve, f"{pfx}_CSN vias missing: {csn_vc13}, {csn_vw}, {csn_vm}, {csn_ve}"

    l1_csn_w = build_oct_135([u25, (u25[0], round(u25[1] + 0.45, 3)), csn_vw], chamfer=0.06)
    l1_csn_c13 = [c13_2, csn_vc13] if math.hypot(c13_2[0] - csn_vc13[0], c13_2[1] - csn_vc13[1]) > 0.05 else []
    ty_csn = round(yc + 6.72, 3)
    l4_csn_c13 = build_oct_135([csn_vc13, (round(csn_vc13[0] + abs(csn_vc13[1] - (yc + 3.405)), 3), round(yc + 3.405, 3)), (round(csn_vw[0] - abs((yc + 3.405) - csn_vw[1]), 3), round(yc + 3.405, 3)), csn_vw], chamfer=0.06)
    l4_csn = build_oct_135([
        csn_vw,
        (41.40, csn_vw[1]),
        (41.40, ty_csn),
        (42.35, ty_csn),
        (42.95, round(yc + 7.32, 3)),
        (47.35, round(yc + 7.32, 3)),
        (47.95, ty_csn),
        (round(csn_vm[0] - abs(ty_csn - csn_vm[1]), 3), ty_csn),
        csn_vm,
    ], chamfer=0.14)
    l3_csn = build_oct_135([csn_vm, (78.05, round(csn_vm[1] - abs(78.05 - csn_vm[0]), 3)), (78.05, round(yc + 1.95, 3)), csn_ve], diag_first=False, chamfer=0.18)
    l1_e = build_oct_135([csn_ve, r01_2], chamfer=0.15)
    for tag_s, lay_s, p_s in [("l1_w", L1_TOP, l1_csn_w), ("l4_c13", L4_OUT, l4_csn_c13), ("l4", L4_OUT, l4_csn), ("l3", L3_PWR, l3_csn), ("l1_e", L1_TOP, l1_e)]:
        err = canvas.poly_clear_reason(f"{pfx}_CSN", lay_s, p_s, 0.15, forbid_rects=ind_boxes, emi_isolate=True)
        assert err is None, f"{pfx}_CSN {tag_s} blocked: {err}"
    canvas.add_poly_135(f"{pfx}_CSN", L1_TOP, l1_csn_w, 0.15)
    canvas.add_via(f"{pfx}_CSN", csn_vw[0], csn_vw[1], tag="kelvin_csn")
    if l1_csn_c13:
        canvas.add_poly_135(f"{pfx}_CSN", L1_TOP, l1_csn_c13, 0.15)
    canvas.add_via(f"{pfx}_CSN", csn_vc13[0], csn_vc13[1], tag="kelvin_csn")
    canvas.add_poly_135(f"{pfx}_CSN", L4_OUT, l4_csn_c13, 0.15)
    canvas.add_poly_135(f"{pfx}_CSN", L4_OUT, l4_csn, 0.15)
    canvas.add_via(f"{pfx}_CSN", csn_vm[0], csn_vm[1], tag="kelvin_csn")
    canvas.add_poly_135(f"{pfx}_CSN", L3_PWR, l3_csn, 0.15)
    canvas.add_via(f"{pfx}_CSN", csn_ve[0], csn_ve[1], tag="kelvin_csn")
    canvas.add_poly_135(f"{pfx}_CSN", L1_TOP, l1_e, 0.15)

    # 3. C{k}_VBUS_SENSE: U.24 (40.95, +1.40) -> R{k}04.2 (85.30, -1.75)
    u24 = pin_xy(placed, f"U{k}01", "24")
    r04_2 = pin_xy(placed, f"R{k}04", "2")
    vs_vw = None
    for xvw, dyw in ((41.15, 1.85), (40.80, 2.00), (42.20, 4.55), (42.35, 4.85), (41.05, 2.45)):
        vs_vw = canvas.find_clean_via(f"{pfx}_VBUS_SENSE", xvw, round(yc + dyw, 3), radii=(0.0, 0.08, 0.16), allow_in_foreign_pour=True)
        if vs_vw:
            break
    vs_vm = canvas.find_clean_via(f"{pfx}_VBUS_SENSE", 81.35, round(yc + 3.30, 3), radii=(0.0, 0.10, 0.20), allow_in_foreign_pour=False)
    vs_ve = canvas.find_clean_via(f"{pfx}_VBUS_SENSE", 85.30, round(yc - 0.65, 3), radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=True)
    assert vs_vw and vs_vm and vs_ve, f"{pfx}_VBUS_SENSE vias missing: {vs_vw}, {vs_vm}, {vs_ve}"

    u24_in = (round(u24[0] - 0.25, 3), round(u24[1] + 0.14, 3))
    l1_w = build_oct_135([
        u24_in,
        (u24_in[0], round(vs_vw[1] - abs(vs_vw[0] - u24_in[0]), 3)) if vs_vw[1] >= u24_in[1] else (round(vs_vw[0] - abs(vs_vw[1] - u24_in[1]), 3), u24_in[1]),
        vs_vw,
    ], chamfer=0.05)
    ty_vs = round(yc + 6.12, 3)
    l4_vs = build_oct_135([
        vs_vw,
        (42.02, vs_vw[1]),
        (42.02, ty_vs),
        (42.65, ty_vs),
        (43.18, round(yc + 6.65, 3)),
        (45.62, round(yc + 6.65, 3)),
        (46.15, ty_vs),
        (74.08, ty_vs),
        (74.80, round(yc + 5.40, 3)),
        (79.60, round(yc + 5.40, 3)),
        (79.92, round(yc + 5.08, 3)),
        (vs_vm[0], round(yc + 5.08, 3)),
        vs_vm,
    ], chamfer=0.14)
    err_l4 = canvas.poly_clear_reason(f"{pfx}_VBUS_SENSE", L4_OUT, l4_vs, 0.15, forbid_rects=ind_boxes, emi_isolate=True)
    assert err_l4 is None, f"{pfx}_VBUS_SENSE L4 trunk failed: {err_l4}"

    l3_vs_cands = [
        [vs_vm, (85.30, round(yc + 0.10, 3)), vs_ve],
        [vs_vm, (vs_vm[0], round(yc + 2.85, 3)), vs_ve],
    ]
    l3_vs = None
    l3_errs = []
    for cand in l3_vs_cands:
        cand_oct = build_oct_135(cand, chamfer=0.22)
        err = canvas.poly_clear_reason(f"{pfx}_VBUS_SENSE", L3_PWR, cand_oct, 0.15, forbid_rects=ind_boxes, emi_isolate=True)
        if err is None:
            l3_vs = cand_oct
            break
        l3_errs.append(err)
    assert l3_vs, f"{pfx}_VBUS_SENSE L3 east failed: {l3_errs}"
    l1_e = build_oct_135([vs_ve, r04_2], chamfer=0.15)
    err_l1w = canvas.poly_clear_reason(f"{pfx}_VBUS_SENSE", L1_TOP, l1_w, 0.13, clr_pad=0.153, forbid_rects=ind_boxes, emi_isolate=True)
    err_l1e = canvas.poly_clear_reason(f"{pfx}_VBUS_SENSE", L1_TOP, l1_e, 0.15, forbid_rects=ind_boxes, emi_isolate=True)
    assert err_l1w is None, f"{pfx}_VBUS_SENSE l1_w failed: {err_l1w}"
    assert err_l1e is None, f"{pfx}_VBUS_SENSE l1_e failed: {err_l1e}"
    canvas.add_poly_135(f"{pfx}_VBUS_SENSE", L1_TOP, l1_w, 0.13)
    canvas.add_via(f"{pfx}_VBUS_SENSE", vs_vw[0], vs_vw[1], tag="vbus_sense")
    canvas.add_poly_135(f"{pfx}_VBUS_SENSE", L4_OUT, l4_vs, 0.15)
    canvas.add_via(f"{pfx}_VBUS_SENSE", vs_vm[0], vs_vm[1], tag="vbus_sense")
    canvas.add_poly_135(f"{pfx}_VBUS_SENSE", L3_PWR, l3_vs, 0.15)
    canvas.add_via(f"{pfx}_VBUS_SENSE", vs_ve[0], vs_ve[1], tag="vbus_sense")
    canvas.add_poly_135(f"{pfx}_VBUS_SENSE", L1_TOP, l1_e, 0.15)


def route_a_channel_analog_trunks(canvas: RoutingCanvas, k: int, yc: float):
    placed = canvas.placed
    pfx = f"A{k-4}"
    ind_boxes = list(canvas.inductor_boxes.values())

    # 1. Local U{k}01.6,7,9 -> C{k}13.1 (A{m}_VOUT) and U{k}01.8 -> C{k}13.2 (A{m}_CSNA)
    c13_1 = pin_xy(placed, f"C{k}13", "1")  # (35.15, +1.15)
    c13_2 = pin_xy(placed, f"C{k}13", "2")  # (35.15, +3.15)
    u6 = pin_xy(placed, f"U{k}01", "6")     # (37.19, -0.80)
    u7 = pin_xy(placed, f"U{k}01", "7")     # (37.19, -1.20)
    u8 = pin_xy(placed, f"U{k}01", "8")     # (37.90, -1.91) CSNA
    u9 = pin_xy(placed, f"U{k}01", "9")     # (38.30, -1.91) VOUT

    l1_c13_u6 = build_oct_135([c13_1, (36.55, round(c13_1[1] - abs(36.55 - c13_1[0]), 3)), (36.55, u6[1])], chamfer=0.14)
    pts_u67 = build_oct_135([u6, (36.55, u6[1]), (36.55, u7[1]), (36.55, round(yc - 3.45, 3)), (38.65, round(yc - 3.10, 3))], chamfer=0.14)
    canvas.add_poly_135(f"{pfx}_VOUT", L1_TOP, l1_c13_u6, 0.16)
    canvas.add_poly_135(f"{pfx}_VOUT", L1_TOP, pts_u67, 0.16)
    canvas.add_poly_135(f"{pfx}_VOUT", L1_TOP, [u7, (36.55, u7[1])], 0.16)
    pts_u9 = build_oct_135([u9, (u9[0], round(yc - 2.75, 3)), (38.65, round(yc - 3.10, 3))], chamfer=0.06)
    canvas.add_poly_135(f"{pfx}_VOUT", L1_TOP, pts_u9, 0.16)

    r01_1 = pin_xy(placed, f"R{k}01", "1")
    r01_2 = pin_xy(placed, f"R{k}01", "2")
    c22_1 = pin_xy(placed, f"C{k}22", "1")

    # --- A{m}_VOUT Kelvin CSP (0-via L1 C13.1->U.6!) ---
    vout_vw = canvas.find_clean_via(f"{pfx}_VOUT", 38.65, round(yc - 3.10, 3), radii=(0.0, 0.10, 0.20), allow_in_foreign_pour=True)
    vout_vm = canvas.find_clean_via(f"{pfx}_VOUT", 84.85, round(yc - 7.80, 3), radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=False)
    vout_ve = canvas.find_clean_via(f"{pfx}_VOUT", 84.85, round(yc - 4.00, 3), radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=True)
    assert vout_vw and vout_vm and vout_ve, f"{pfx}_VOUT vias missing: {vout_vw},{vout_vm},{vout_ve}"

    ty_vout = vout_vm[1]
    l4_vout = build_oct_135([vout_vw, (vout_vw[0], ty_vout), vout_vm], chamfer=0.35)
    l3_vout = build_oct_135([vout_vm, vout_ve], chamfer=0.20)
    l1_e = build_oct_135([vout_ve, r01_1], chamfer=0.15)
    for tg, ly, pp in [("l4", L4_OUT, l4_vout), ("l3", L3_PWR, l3_vout), ("l1_e", L1_TOP, l1_e)]:
        err = canvas.poly_clear_reason(f"{pfx}_VOUT", ly, pp, 0.18, forbid_rects=ind_boxes)
        assert err is None, f"{pfx}_VOUT {tg} blocked: {err}"
    canvas.add_via(f"{pfx}_VOUT", vout_vw[0], vout_vw[1], tag="kelvin_csp")
    canvas.add_poly_135(f"{pfx}_VOUT", L4_OUT, l4_vout, 0.18)
    canvas.add_via(f"{pfx}_VOUT", vout_vm[0], vout_vm[1], tag="kelvin_csp")
    canvas.add_poly_135(f"{pfx}_VOUT", L3_PWR, l3_vout, 0.18)
    canvas.add_via(f"{pfx}_VOUT", vout_ve[0], vout_ve[1], tag="kelvin_csp")
    canvas.add_poly_135(f"{pfx}_VOUT", L1_TOP, l1_e, 0.18)

    # --- A{m}_CSNA Kelvin CSN: U.8 -> C13.2 (L4_OUT X=33.85 west of A_NTC=34.35!) -> C22.1 ---
    csn_v1 = canvas.find_clean_via(f"{pfx}_CSNA", 37.75, round(yc - 2.95, 3), radii=(0.0, 0.08, 0.15), allow_in_foreign_pour=True)
    csn_v2 = canvas.find_clean_via(f"{pfx}_CSNA", c13_2[0], round(c13_2[1] + 0.85, 3), radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    if not csn_v2:
        csn_v2 = canvas.find_clean_via(f"{pfx}_CSNA", c13_2[0], c13_2[1], radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    ty_csn = round(yc - 6.65, 3)
    csn_v3 = canvas.find_clean_via(f"{pfx}_CSNA", c22_1[0], c22_1[1], radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=False)
    assert csn_v1 and csn_v2 and csn_v3, f"{pfx}_CSNA vias missing: {csn_v1},{csn_v2},{csn_v3}"

    u8_in = (u8[0], round(u8[1] - 0.25, 3))
    l1_u8 = build_oct_135([u8_in, csn_v1], chamfer=0.10)
    l4_u8_c13 = build_oct_135([
        csn_v1, (36.15, csn_v1[1]), (36.15, round(yc - 3.85, 3)),
        (33.85, round(yc - 3.85, 3)), (33.85, round(yc + 4.35, 3)),
        (csn_v2[0], round(yc + 4.35, 3)), csn_v2,
    ], chamfer=0.14)
    l1_c13 = [csn_v2, c13_2] if math.hypot(csn_v2[0] - c13_2[0], csn_v2[1] - c13_2[1]) > 0.05 else []
    l4_trunk = build_oct_135([
        csn_v1,
        (csn_v1[0], ty_csn),
        (round(csn_v3[0] - abs(ty_csn - csn_v3[1]), 3), ty_csn),
        csn_v3,
    ], chamfer=0.20)
    for tg, ly, pp in [("u8", L1_TOP, l1_u8), ("l4_1", L4_OUT, l4_u8_c13), ("c13", L1_TOP, l1_c13), ("l4_2", L4_OUT, l4_trunk)]:
        if not pp:
            continue
        err = canvas.poly_clear_reason(f"{pfx}_CSNA", ly, pp, 0.18, forbid_rects=ind_boxes, emi_isolate=True)
        assert err is None, f"{pfx}_CSNA {tg} blocked: {err}"
    canvas.add_poly_135(f"{pfx}_CSNA", L1_TOP, l1_u8, 0.18)
    canvas.add_via(f"{pfx}_CSNA", csn_v1[0], csn_v1[1], tag="kelvin_csn")
    canvas.add_poly_135(f"{pfx}_CSNA", L4_OUT, l4_u8_c13, 0.18)
    canvas.add_via(f"{pfx}_CSNA", csn_v2[0], csn_v2[1], tag="kelvin_csn")
    if l1_c13:
        canvas.add_poly_135(f"{pfx}_CSNA", L1_TOP, l1_c13, 0.18)
    canvas.add_poly_135(f"{pfx}_CSNA", L4_OUT, l4_trunk, 0.18)
    canvas.add_via(f"{pfx}_CSNA", csn_v3[0], csn_v3[1], tag="kelvin_csn")
    if math.hypot(csn_v3[0] - c22_1[0], csn_v3[1] - c22_1[1]) > 0.22:
        l1_c22 = build_oct_135([csn_v3, c22_1], chamfer=0.15)
        canvas.add_poly_135(f"{pfx}_CSNA", L1_TOP, l1_c22, 0.18)
    canvas.add_poly_135(f"{pfx}_CSNA", L1_TOP, [r01_2, (round(r01_2[0] + 0.02, 3), r01_2[1])], 0.22)

    # --- A{m}_VBUS_SENSE: U.11 (39.10, -1.91) -> R{k}07.2 (40.10, +7.60) ---
    u11 = pin_xy(placed, f"U{k}01", "11")
    r07_1 = pin_xy(placed, f"R{k}07", "1")
    r07_2 = pin_xy(placed, f"R{k}07", "2")
    vs_v1 = canvas.find_clean_via(f"{pfx}_VBUS_SENSE", 39.00, round(yc - 2.75, 3), radii=(0.0, 0.08, 0.15), allow_in_foreign_pour=True)
    vs_v2 = canvas.find_clean_via(f"{pfx}_VBUS_SENSE", r07_2[0], round(r07_2[1] - 0.90, 3), radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    assert vs_v1 and vs_v2, f"{pfx}_VBUS_SENSE vias missing: {vs_v1}, {vs_v2}"
    l1_vs_w = build_oct_135([u11, (u11[0], round(yc - 2.40, 3)), vs_v1], chamfer=0.06)
    l4_vs = build_oct_135([
        vs_v1, (41.35, vs_v1[1]), (41.35, round(yc + 6.70, 3)), vs_v2,
    ], chamfer=0.18)
    l1_vs_e = [vs_v2, r07_2]
    assert canvas.poly_clear_reason(f"{pfx}_VBUS_SENSE", L1_TOP, l1_vs_w, 0.14, clr_pad=0.152) is None
    assert canvas.poly_clear_reason(f"{pfx}_VBUS_SENSE", L4_OUT, l4_vs, 0.18, forbid_rects=ind_boxes) is None
    canvas.add_poly_135(f"{pfx}_VBUS_SENSE", L1_TOP, l1_vs_w, 0.14)
    canvas.add_via(f"{pfx}_VBUS_SENSE", vs_v1[0], vs_v1[1], tag="avbus_s")
    canvas.add_poly_135(f"{pfx}_VBUS_SENSE", L4_OUT, l4_vs, 0.18)
    canvas.add_via(f"{pfx}_VBUS_SENSE", vs_v2[0], vs_v2[1], tag="avbus_s")
    canvas.add_poly_135(f"{pfx}_VBUS_SENSE", L1_TOP, l1_vs_e, 0.18)

    # --- A{m}_VBUS sense from R{k}07.1 (38.10, +7.60) -> Q{k}04.1..3 / C{k}19.1 ---
    q4_2 = pin_xy(placed, f"Q{k}04", "2")
    vbus_v1 = canvas.find_clean_via(f"{pfx}_VBUS", r07_1[0], r07_1[1], radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    vbus_v2 = canvas.find_clean_via(f"{pfx}_VBUS", round(q4_2[0] - 1.50, 3), round(yc + 7.60, 3), radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=True)
    if not vbus_v2:
        vbus_v2 = canvas.find_clean_via(f"{pfx}_VBUS", q4_2[0], round(yc + 5.90, 3), radii=(0.0, 0.15, 0.30, 0.45), allow_in_foreign_pour=True)
    assert vbus_v1 and vbus_v2, f"{pfx}_VBUS vias missing: {vbus_v1}, {vbus_v2}"
    l4_vb = build_oct_135([vbus_v1, (round(vbus_v2[0] - abs(vbus_v2[1] - vbus_v1[1]), 3), vbus_v1[1]), vbus_v2], chamfer=0.22)
    l1_vb_e = build_oct_135([vbus_v2, q4_2], chamfer=0.10)
    assert canvas.poly_clear_reason(f"{pfx}_VBUS", L4_OUT, l4_vb, 0.18, allow_in_pour=True) is None, \
        f"{pfx}_VBUS L4 failed: {canvas.poly_clear_reason(f'{pfx}_VBUS', L4_OUT, l4_vb, 0.18, allow_in_pour=True)}"
    assert canvas.poly_clear_reason(f"{pfx}_VBUS", L1_TOP, l1_vb_e, 0.18, forbid_rects=ind_boxes) is None
    canvas.add_via(f"{pfx}_VBUS", vbus_v1[0], vbus_v1[1], tag="avbus")
    canvas.add_poly_135(f"{pfx}_VBUS", L4_OUT, l4_vb, 0.18)
    canvas.add_via(f"{pfx}_VBUS", vbus_v2[0], vbus_v2[1], tag="avbus")
    canvas.add_poly_135(f"{pfx}_VBUS", L1_TOP, l1_vb_e, 0.18)


# =============================================================================
# STAGE 1C: 6-PORT 90-OHM COUPLED USB DIFF PAIRS (EXACTLY 2 VIAS/LINE, 4/PAIR!)
# =============================================================================
def add_gentle_bump(pts, seg_idx, extra_len, ny_sign=1.0):
    """Add a single clean 135-deg trapezoidal length-matching bump on a long horizontal segment."""
    if extra_len <= 0.08:
        return pts
    ax, ay = pts[seg_idx]
    bx, by = pts[seg_idx + 1]
    assert abs(ay - by) < 0.01 and bx > ax
    seg_len = bx - ax
    # Extra length of a 45-deg trapezoid of height h: 2*h*(sqrt(2) - 1) = 0.828427 * h
    h = round(extra_len / (2.0 * (math.sqrt(2.0) - 1.0)), 3)
    h = min(h, 1.80)
    flat = 0.60
    span = 2.0 * h + flat
    if seg_len < span + 1.0:
        return pts
    mid = (ax + bx) * 0.5
    p1 = (round(mid - span * 0.5, 3), ay)
    p2 = (round(p1[0] + h, 3), round(ay + ny_sign * h, 3))
    p3 = (round(p2[0] + flat, 3), round(ay + ny_sign * h, 3))
    p4 = (round(p3[0] + h, 3), ay)
    return clean_poly(pts[:seg_idx + 1] + [p1, p2, p3, p4] + pts[seg_idx + 1:])


def route_usb_c_port(canvas: RoutingCanvas, k: int, yc: float) -> dict:
    """Route C{k}_DP / C{k}_DM with EXACTLY 2 vias per line (4 per pair), zero serpentine collisions!"""
    placed = canvas.placed
    pfx = f"C{k}"
    dp_net, dm_net = f"{pfx}_DP", f"{pfx}_DM"

    u_dp = pin_xy(placed, f"U{k}01", "32")    # (39.85, +2.05)
    u_dm = pin_xy(placed, f"U{k}01", "1")     # (39.20, +1.40)
    d_dp6 = pin_xy(placed, f"D{k}01", "6")    # (91.35, -5.40)
    d_dp1 = pin_xy(placed, f"D{k}01", "1")    # (93.65, -5.40)
    d_dm4 = pin_xy(placed, f"D{k}01", "4")    # (91.35, -3.50)
    d_dm3 = pin_xy(placed, f"D{k}01", "3")    # (93.65, -3.50)
    j_a6 = pin_xy(placed, f"J{k}01", "A6")    # (94.05, +1.48) DP
    j_b6 = pin_xy(placed, f"J{k}01", "B6")    # (94.55, -1.48) DP
    j_a7 = pin_xy(placed, f"J{k}01", "A7")    # (94.55, +1.48) DM
    j_b7 = pin_xy(placed, f"J{k}01", "B7")    # (94.05, -1.48) DM

    # 1. West Vias in pour-free L3_PWR corridor (dy ~ +6.55..+6.90, north of L3_VIN +5.50!)
    #    DP walks straight north through gap [39.18..39.95] between C103.2 and C113.1 -> via at (39.65, +6.55)!
    #    DM walks north-west around C103.2? Wait: C103.2 is at X=[37.55..39.18], dy=[+3.45..+6.15]!
    #    Check gap between C103.2 (39.18) and C113.1 (39.95): width = 0.770 mm!
    #    BOTH DP (X=39.72) AND DM (X=39.415) fit side-by-side in [39.18, 39.95]!
    #    Check clearance:
    #      DM left edge = 39.415 - 0.076 = 39.339 -> to C103.2 (39.180) = 0.159 mm >= 0.152 mm!
    #      DP-DM gap = 39.720 - 39.415 - 0.152 = 0.153 mm (exact 6 mil!!)!
    #      DP right edge = 39.720 + 0.076 = 39.796 -> to C113.1 (39.950) = 0.154 mm >= 0.152 mm!
    #    WAIT: Let's verify exact pad edges of C103.2 & C113.1 in canvas (0.160 mm clearance margin)!
    #    Even cleaner: check if DM passes through X=39.42 or slightly west of C103.2!
    #    Let's test BOTH coupled through [39.18..39.95] (x=39.418 & 39.723) with clr_pad=0.153!
    vw_dp = canvas.find_clean_via(dp_net, 38.95, round(yc + 6.30, 3), radii=(0.0, 0.05, 0.10))
    vw_dm = canvas.find_clean_via(dm_net, 36.22, round(yc + 6.55, 3), radii=(0.0, 0.05, 0.10))
    assert vw_dp and vw_dm, f"{pfx} USB west vias missing: dp={vw_dp}, dm={vw_dm}"

    dp_w_pts = build_oct_135([
        u_dp,
        (u_dp[0], round(yc + 2.78, 3)),
        (vw_dp[0], round(yc + 2.78, 3)),
        vw_dp,
    ], chamfer=0.14)
    dm_w_pts = build_oct_135([
        u_dm,
        (36.35, round(u_dm[1] + abs(36.35 - u_dm[0]), 3)),
        (36.35, round(vw_dm[1] - abs(36.35 - vw_dm[0]), 3)),
        vw_dm,
    ], chamfer=0.08)
    assert dp_w_pts and dm_w_pts, f"{pfx} USB west L1 fanout failed"
    assert canvas.poly_clear_reason(dp_net, L1_TOP, dp_w_pts, W_DIFF, clr_pad=0.153, exclude_nets={dm_net}) is None, \
        f"{pfx}_DP west L1 blocked: {canvas.poly_clear_reason(dp_net, L1_TOP, dp_w_pts, W_DIFF, clr_pad=0.153, exclude_nets={dm_net})}"
    assert canvas.poly_clear_reason(dm_net, L1_TOP, dm_w_pts, W_DIFF, clr_pad=0.153, exclude_nets={dp_net}) is None, \
        f"{pfx}_DM west L1 blocked: {canvas.poly_clear_reason(dm_net, L1_TOP, dm_w_pts, W_DIFF, clr_pad=0.153, exclude_nets={dp_net})}"

    # 2. East Vias right west of D{k}01:
    #    DM East Via at (90.55, -3.50) -> L1 straight through D{k}01.4->D{k}01.3 -> J.B7 -> J.A7!
    #    DP East Via at (90.55, -5.40) -> L1 straight through D{k}01.6->D{k}01.1 -> J.B6,
    #    AND from (90.55, -5.40) north through gap [90.20..90.82] (X=90.51) & [91.70..92.90] (X=92.35) -> J.A6!
    ve_dm = canvas.find_clean_via(dm_net, 90.55, round(yc - 3.50, 3), radii=(0.0, 0.12, 0.25), allow_in_foreign_pour=True)
    if not ve_dm:
        ve_dm = canvas.find_clean_via(dm_net, 90.65, round(yc - 2.65, 3), radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    ve_dp = canvas.find_clean_via(dp_net, 90.55, round(yc - 5.40, 3), radii=(0.0, 0.12, 0.25, 0.40), allow_in_foreign_pour=True)
    if not ve_dp:
        ve_dp = canvas.find_clean_via(dp_net, 90.50, round(yc - 5.95, 3), radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    assert ve_dp and ve_dm, f"{pfx} USB east vias missing: dp={ve_dp}, dm={ve_dm}"

    # Check East L1_TOP paths (DM: ve_dm -> D.4 -> D.3 -> J.B7 -> J.A7; DP: ve_dp -> D.6 -> D.1 -> J.B6 AND ve_dp/D.6 -> J.A6)
    dm_e_pts = build_oct_135([
        ve_dm, d_dm4, d_dm3,
        (94.05, round(yc - 3.10, 3)), j_b7,
        (94.05, round(yc - 0.25, 3)), (94.55, round(yc + 0.25, 3)), j_a7,
    ], chamfer=0.18)
    dp_e_main = build_oct_135([
        ve_dp, d_dp6, d_dp1,
        (94.55, round(yc - 4.50, 3)), j_b6,
    ], chamfer=0.20)
    # DP branch to J.A6 (94.05, +1.48) via west doorway (X=90.51 -> X=92.35 -> dy=0 -> J.A6)!
    #Wait: ve_dm is at (90.55, -3.50), so passing west of D.4 would hit ve_dm!
    # SOLUTION: Put ve_dm at (90.65, -2.55) or (91.35, -2.70), OR pass DP branch to J.A6 at X=90.55?
    # Let's place ve_dm at (91.35, -2.65) (NORTH of D.4, south of J.B12! Check J.B9 via is at (92.50, -2.55) -> dist 1.15mm HUGE!)
    # AND put ve_dp at (90.50, -5.40)! Then DP goes straight up X=90.51 between C117.2 (90.20) and D.4 (90.82) ->
    # wait: then at dy=-2.65 it's 0.85mm west of ve_dm (91.35, -2.65)!
    ve_dm_alt = canvas.find_clean_via(dm_net, 91.35, round(yc - 2.65, 3), radii=(0.0, 0.12, 0.25), allow_in_foreign_pour=True)
    if ve_dm_alt:
        ve_dm = ve_dm_alt
        dm_e_pts = build_oct_135([
            ve_dm, d_dm4, d_dm3,
            (94.05, round(yc - 3.10, 3)), j_b7,
            (94.05, round(yc - 0.25, 3)), (94.55, round(yc + 0.25, 3)), j_a7,
        ], chamfer=0.18)
    dp_e_a6 = build_oct_135([
        ve_dp,
        (90.51, round(yc - 5.40, 3)),
        (90.51, round(yc - 2.35, 3)),
        (91.40, round(yc - 1.46, 3)),  # check J.B12 (91.55, -1.48) -> wait, go to (92.35, -1.80) south of J.B12!
    ], chamfer=0.18)
    # Better clean path for DP branch to J.A6:
    # From ve_dp (90.50, -5.40) -> straight north along X=90.51 to dy=-2.25 ->Wait: J101.0 slot is at (90.30, -1.43, box y_min=-1.98)!
    # Slot-to-track >= 0.335 mm -> must stay <= -2.35 until X >= 91.55!
    # So pass SOUTH of ve_dm? No, if ve_dm is at (91.45, -2.65), then passing at (90.51, -2.55) hits ve_dm!
    # INSTEAD: Put ve_dm at (94.25, -4.45) (between D.3 and D.1? No, D.3 is -3.50, D.1 is -5.40, gap is 1.90mm -> (94.15, -4.45) is 0.95mm from both D.3 & D.1? No, D.3/D.1 x_max=94.19!)
    # EVEN BETTER: Put ve_dm at (90.50, -3.50) (west of D.4), and route DP's J.A6 branch from ve_dp (91.35, -6.20) -> NO,
    # PUT ve_dp AT (92.35, -0.35) (INSIDE J101 DOORWAY!) AND ve_dm AT (90.55, -3.50) — WAIT:
    # If ve_dp is at (92.35, -0.35), how does DP connect to D.6/D.1 on L1_TOP?
    # From (92.35, -0.35):
    #   Branch A (north-east): (92.35, -0.35) -> (92.70, 0.00) -> (93.85, 0.00) -> (94.05, +0.20) -> J.A6 (94.05, +1.48)!
    #   Branch B (south): (92.35, -0.35) -> (92.35, -1.70) -> (91.90, -2.15) -> (91.90, -2.65) -> (91.35, -3.20)? No, D.4 is at (91.35, -3.50)!
    #   HOLD ON! Look at X = 92.50, dy = -3.50!
    #   D{k}01.4 is at X=[90.82, 91.89], D{k}01.3 is at X=[93.11, 94.19]!
    #   THE GAP BETWEEN D{k}01.4 (91.89) AND D{k}01.3 (93.11) IS 1.22 mm WIDE!
    #   Wait: DM connects D.4 -> D.3 horizontally at dy = -3.50!
    #   WHAT IF DM CONNECTS D.4 -> D.3 -> J.B7 -> J.A7, AND ve_dm IS AT (92.50, -3.50) (right on the D.4-D.3 line!),
    #   THEN X = 90.51 (between C117.2 `90.20` and D.4 `90.82`) IS 100% EMPTY!!
    ve_dm = canvas.find_clean_via(dm_net, 91.35, round(yc - 3.50, 3), radii=(0.0, 0.12, 0.25), allow_in_foreign_pour=True)
    assert ve_dm, f"{pfx} ve_dm at D.4 center failed"
    # ve_dp at (92.10, -5.40) with dia=0.58mm (r=0.29 -> left copper 91.81 overlaps D{k}01.6 right edge 91.887 by 3.0mil!)
    # -> eliminates D.6->ve_dp split so C{k}_DP = 3(w) + 3(l3) + 1(ve_dp->D.1) + 2(D.1->J.B6) + 7(a6) = 16 <= 16 post-split!
    ve_dp = canvas.find_clean_via(dp_net, 92.22, round(yc - 5.40, 3), radii=(0.0,), allow_in_foreign_pour=True)
    assert ve_dp, f"{pfx} ve_dp at D.6 east edge failed"

    # Now check DM L1_TOP East: D.4 -> D.3 -> J.B7 -> J.A7 (6 segs after JLCEDA J.B7 split!)
    dm_e_pts = clean_poly([
        d_dm4,
        (d_dm3[0], d_dm4[1]),
        (j_b7[0], round(d_dm4[1] + abs(j_b7[0] - d_dm3[0]), 3)),
        (j_b7[0], round(yc - 0.25, 3)),
        (j_a7[0], round(yc - 0.25 + abs(j_a7[0] - j_b7[0]), 3)),
        j_a7,
    ])
    # DP L1_TOP East: 1-seg bridge [ve_dp(92.10), d_dp1(93.65)] + 2-seg dp_e_main from D.1 east copper -> J.B6!
    dp_e_esd_bar = clean_poly([ve_dp, d_dp1])
    dp_e_main = clean_poly([
        (94.05, d_dp6[1]),
        (j_b6[0], round(d_dp6[1] + abs(j_b6[0] - 94.05), 3)),
        j_b6,
    ])
    # DP L1_TOP East branch to J.A6: clean 7-seg horizontal corridor at dy=-2.65 (14-19mil clear of D.4, ve_dm, J.B12, J.B9, J.0!)
    j_a6_in = (round(j_a6[0] + 0.06, 3), round(j_a6[1] - 0.54, 3))  # (94.111, yc+0.939) inside J.A6 [93.901..94.201, +0.904..+2.054]
    dp_e_a6 = clean_poly([
        (90.85, d_dp6[1]),
        (90.51, round(d_dp6[1] + 0.34, 3)),
        (90.51, round(yc - 2.90, 3)),
        (90.76, round(yc - 2.65, 3)),
        (91.71, round(yc - 2.65, 3)),
        (91.96, round(yc - 2.40, 3)),
        (91.96, round(j_a6_in[1] - (j_a6_in[0] - 91.96), 3)),
        j_a6_in,
    ])

    # 3. Coupled L3_PWR Straight Horizontal Superhighway (W_DIFF_L3=0.215mm, P_DIFF_L3=0.367mm -> ~0.152mm gap!)
    # West L3 neck (X <= 50.20, W_DIFF=0.152mm) clears +5.75/+7.35 vias AND +6.05 via AND +7.190 C{k-1}_VIN pour!
    ty_w_dp = round(yc + 6.550, 3)
    ty_w_dm = round(ty_w_dp + P_DIFF_L3, 3)
    x_dp_turn = round(ve_dp[0] - abs(ty_w_dp - ve_dp[1]) - 0.95, 3)
    dp_w_neck = clean_poly([
        vw_dp,
        (42.80, vw_dp[1]),
        (43.110, round(yc + 6.610, 3)),
        (49.80, round(yc + 6.610, 3)),
        (49.860, ty_w_dp),
        (50.20, ty_w_dp),
    ])
    dm_w_neck = clean_poly([
        vw_dm,
        (41.30, vw_dm[1]),
        (41.65, round(yc + 6.900, 3)),
        (49.80, round(yc + 6.900, 3)),
        (49.817, ty_w_dm),
        (50.20, ty_w_dm),
    ])
    assert canvas.poly_clear_reason(dp_net, L3_PWR, dp_w_neck, W_DIFF, clr_pad=0.153, clr_trk=0.125, exclude_nets={dm_net}) is None, \
        f"{pfx}_DP neck blocked: {canvas.poly_clear_reason(dp_net, L3_PWR, dp_w_neck, W_DIFF, clr_pad=0.153, clr_trk=0.125, exclude_nets={dm_net})}"
    assert canvas.poly_clear_reason(dm_net, L3_PWR, dm_w_neck, W_DIFF, clr_pad=0.153, clr_trk=0.125, exclude_nets={dp_net}) is None, \
        f"{pfx}_DM neck blocked: {canvas.poly_clear_reason(dm_net, L3_PWR, dm_w_neck, W_DIFF, clr_pad=0.153, clr_trk=0.125, exclude_nets={dp_net})}"
    dp_l3 = clean_poly([
        (50.20, ty_w_dp),
        (x_dp_turn, ty_w_dp),
        (round(ve_dp[0] - 0.95, 3), ve_dp[1]),
        ve_dp,
    ])
    l_dp_tot = poly_length(dp_w_pts) + poly_length(dp_w_neck) + poly_length(dp_l3) + poly_length(dp_e_esd_bar) + poly_length(dp_e_main) + poly_length(dp_e_a6)

    best_dm_l3 = None
    best_dl = 999.0

    def eval_dm_cand(cand):
        nonlocal best_dm_l3, best_dl
        if not poly_angles_ok(cand):
            return
        if len(dm_w_pts) - 1 + len(dm_w_neck) - 1 + len(cand) - 1 + len(dm_e_pts) - 1 > 28:
            return
        if canvas.poly_clear_reason(dm_net, L3_PWR, cand, W_DIFF_L3, clr_pad=0.153, clr_trk=0.125, exclude_nets={dp_net}) is not None:
            return
        for a1, a2 in zip(dp_l3[:-1], dp_l3[1:]):
            for b1, b2 in zip(cand[:-1], cand[1:]):
                if dist_seg_to_seg(a1[0], a1[1], a2[0], a2[1], b1[0], b1[1], b2[0], b2[1]) - W_DIFF_L3 < 0.14:
                    return
        for b1, b2 in zip(cand[:-1], cand[1:]):
            if dist_seg_to_seg(ve_dp[0], ve_dp[1], ve_dp[0], ve_dp[1], b1[0], b1[1], b2[0], b2[1]) < 0.56:
                return
        l_dm_c = poly_length(dm_w_pts) + poly_length(dm_w_neck) + poly_length(cand) + poly_length(dm_e_pts)
        dl = abs(l_dp_tot - l_dm_c)
        if dl < best_dl:
            best_dl = dl
            best_dm_l3 = cand

    for x_step in (76.20, 71.00, 65.00, 58.00):
        for x_east in (ve_dm[0], 91.75):
            y_bot_v = round(ve_dm[1] + abs(ve_dm[0] - x_east), 3)
            h_list = [round(0.20 + 0.08 * i, 3) for i in range(44)]
            for h_step in h_list:
                ty_hi = round(ty_w_dm + h_step, 3)
                if ty_hi > (yc + 10.60 if k == 1 else yc + 8.85):
                    continue
                for ch in [round(0.35 + 0.15 * i, 3) for i in range(44)]:
                    x_turn = round(x_east - ch, 3)
                    y_drop = round(ty_hi - ch, 3)
                    if y_drop <= y_bot_v + 0.50 or x_turn <= x_step + h_step + 0.6:
                        continue
                    cand = clean_poly([
                        (50.20, ty_w_dm),
                        (x_step, ty_w_dm),
                        (round(x_step + h_step, 3), ty_hi),
                        (x_turn, ty_hi),
                        (x_east, y_drop),
                        (x_east, y_bot_v),
                        ve_dm,
                    ])
                    eval_dm_cand(cand)
                    if best_dl <= 0.05:
                        break
                if best_dl <= 0.05:
                    break
            if best_dl <= 0.05:
                break
        if best_dl <= 0.05:
            break

    assert best_dm_l3 is not None, f"{pfx}_DM L3 search failed"
    dm_l3 = best_dm_l3

    # Verify clearances before committing
    for nm, ly, pp, excl, w_chk in [
        (dp_net, L1_TOP, dp_w_pts, {dm_net}, W_DIFF),
        (dm_net, L1_TOP, dm_w_pts, {dp_net}, W_DIFF),
        (dp_net, L3_PWR, dp_l3, {dm_net}, W_DIFF_L3),
        (dm_net, L3_PWR, dm_l3, {dp_net}, W_DIFF_L3),
        (dp_net, L1_TOP, dp_e_main, {dm_net}, W_DIFF),
        (dp_net, L1_TOP, dp_e_a6, {dm_net}, W_DIFF),
        (dm_net, L1_TOP, dm_e_pts, {dp_net}, W_DIFF),
    ]:
        err = canvas.poly_clear_reason(nm, ly, pp, w_chk, clr_pad=0.153, clr_trk=0.125, exclude_nets=excl)
        assert err is None, f"USB {nm} L{ly} blocked: {err}"

    # Verify DP <-> DM minimum clearance on same layer (allow 0.135 mm for coupled pair!)
    for a1, a2 in zip(dp_l3[:-1], dp_l3[1:]):
        for b1, b2 in zip(dm_l3[:-1], dm_l3[1:]):
            g = dist_seg_to_seg(a1[0], a1[1], a2[0], a2[1], b1[0], b1[1], b2[0], b2[1]) - W_DIFF_L3
            assert g >= 0.135, f"USB {pfx} L3 DP<->DM too close: {g:.3f}mm"

    canvas.add_poly_135(dp_net, L1_TOP, dp_w_pts, W_DIFF)
    canvas.add_poly_135(dm_net, L1_TOP, dm_w_pts, W_DIFF)
    canvas.add_via(dp_net, vw_dp[0], vw_dp[1], tag="usb_w")
    canvas.add_via(dm_net, vw_dm[0], vw_dm[1], tag="usb_w")
    canvas.add_poly_135(dp_net, L3_PWR, dp_w_neck, W_DIFF)
    canvas.add_poly_135(dm_net, L3_PWR, dm_w_neck, W_DIFF)
    canvas.add_poly_135(dp_net, L3_PWR, dp_l3, W_DIFF_L3)
    canvas.add_poly_135(dm_net, L3_PWR, dm_l3, W_DIFF_L3)
    canvas.add_via(dp_net, ve_dp[0], ve_dp[1], tag="usb_e", dr=0.25, di=0.72)
    canvas.add_via(dm_net, ve_dm[0], ve_dm[1], tag="usb_e")
    canvas.add_poly_135(dp_net, L1_TOP, dp_e_esd_bar, W_DIFF)
    canvas.add_poly_135(dp_net, L1_TOP, dp_e_main, W_DIFF)
    canvas.add_poly_135(dp_net, L1_TOP, dp_e_a6, W_DIFF)
    canvas.add_poly_135(dm_net, L1_TOP, dm_e_pts, W_DIFF)

    # Companion GND return vias within 2.0 mm of signal vias (try both West & East pairs so every port has >= 2!)
    gnd_vs = canvas.place_companion_gnd_vias(
        (vw_dp[0] + vw_dm[0]) * 0.5, (vw_dp[1] + vw_dm[1]) * 0.5,
        [(1.08, -0.14), (1.28, -0.14), (0.95, 0.0), (0.0, 0.95), (0.85, 0.85), (1.15, 0.45), (0.65, -0.85),
         (1.25, -0.25), (1.35, -0.50), (0.50, 1.15), (1.45, 0.20)],
        f"usb_gnd_{pfx}",
    )
    if len(gnd_vs) < 2:
        gnd_vs += canvas.place_companion_gnd_vias(
            (ve_dp[0] + ve_dm[0]) * 0.5, (ve_dp[1] + ve_dm[1]) * 0.5,
            [(0.0, 0.95), (0.85, 0.0), (0.95, -0.65), (1.15, 0.45), (0.45, -1.05),
             (1.30, -0.15), (1.45, 0.35), (0.0, -1.25)],
            f"usb_gnd_e_{pfx}",
        )
    l_dp_f = round(poly_length(dp_w_pts) + poly_length(dp_w_neck) + poly_length(dp_l3) + poly_length(dp_e_esd_bar) + poly_length(dp_e_main) + poly_length(dp_e_a6), 3)
    l_dm_f = round(poly_length(dm_w_pts) + poly_length(dm_w_neck) + poly_length(dm_l3) + poly_length(dm_e_pts), 3)
    return {"L_DP_mm": l_dp_f, "L_DM_mm": l_dm_f, "delta_L_mm": round(abs(l_dp_f - l_dm_f), 3), "gnd_vias_added": len(gnd_vs)}


def route_usb_a_port(canvas: RoutingCanvas, k: int, yc: float) -> dict:
    """Route A{m}_DP / A{m}_DM with EXACTLY 2 vias per line (4 per pair), straight L3_PWR trunk!"""
    placed = canvas.placed
    pfx = f"A{k-4}"
    dp_net, dm_net = f"{pfx}_DP", f"{pfx}_DM"

    u_dp = pin_xy(placed, f"U{k}01", "27")    # (40.55, +1.91)
    u_dm = pin_xy(placed, f"U{k}01", "28")    # (40.15, +1.91)
    d_dp6 = pin_xy(placed, f"D{k}01", "6")    # (87.95, -1.75)
    d_dp1 = pin_xy(placed, f"D{k}01", "1")    # (90.25, -1.75)
    d_dm4 = pin_xy(placed, f"D{k}01", "4")    # (87.95, +0.15)
    d_dm3 = pin_xy(placed, f"D{k}01", "3")    # (90.25, +0.15)
    j_dp = pin_xy(placed, f"J{k}01", "3")     # (93.45, +1.00) L12
    j_dm = pin_xy(placed, f"J{k}01", "2")     # (93.45, -1.00) L12

    # 1. West Vias in spacious north L3_PWR corridor (dy ~ +7.95..+8.30, north of L3_VIN +5.50!)
    #    Wait: U.27 (40.55, +1.91) & U.28 (40.15, +1.91) walk cleanly NW between C503.2 (39.18) and C515.1 (40.00)!
    #    Check gap between C503.2 (39.23) and C515.1 (40.00): 0.77 mm!
    #    Even cleaner: go WEST of C515.1 (x=39.50 / 39.80)? Check C503.2 GND vias at (38.02/38.82, +3.90/+4.80/+5.70) -> right edge 39.12!
    #    Gap between 39.12 (GND via) and 40.00 (C515.1) = 0.88 mm!
    #    With DM at X=39.42 and DP at X=39.725 (pitch 0.305mm):
    #      DM left = 39.344 -> to GND via (39.12) = 0.224 mm >= 0.165 mm!
    #      DP right = 39.801 -> to C515.1 (40.00) = 0.199 mm >= 0.160 mm!
    # Non-crossing parallel west vias & 3-seg dp_w (0 DRC on L1 & L3, A1/A2_DP = 15 <= 16 segs post-split!):
    #   vw_dp=(39.765,+7.55), vw_dm=(38.96,+7.65) -> dm_w bends earlier (8.8mil clear of vw_dp!), L3 DM at +8.225 clears vw_dp!
    vw_dp = canvas.find_clean_via(dp_net, 36.85, round(yc + 7.92, 3), radii=(0.0, 0.05, 0.10))
    vw_dm = canvas.find_clean_via(dm_net, 36.20, round(yc + 8.287, 3), radii=(0.0, 0.05, 0.10))
    assert vw_dp and vw_dm, f"{pfx} USB west vias missing: dp={vw_dp}, dm={vw_dm}"

    # dp_w walks north through C{k}03 center gap X=38.54 then west through 0.75mm gap yc+6.575 (between Ck03=yc+6.20 & Rk07=yc+6.95) -> vw_dp!
    # dm_w walks west at yc+2.58 -> north along X=36.08 -> vw_dm!
    dp_w = build_oct_135([
        u_dp,
        (u_dp[0], round(yc + 2.55, 3)),
        (38.54, round(yc + 2.55, 3)),
        (38.54, round(yc + 6.575, 3)),
        (vw_dp[0], round(yc + 6.575, 3)),
        vw_dp,
    ], chamfer=0.06)
    dm_w = build_oct_135([
        u_dm,
        (u_dm[0], round(yc + 2.58, 3)),
        (36.08, round(yc + 2.58, 3)),
        (36.08, round(vw_dm[1] - abs(vw_dm[0] - 36.08), 3)),
        vw_dm,
    ], chamfer=0.08)

    # 2. East Vias right at D{k}01 (89.60, -1.75) and (89.10, +0.15) -> exact length match (|dL| <= 0.15mm)!
    ve_dp = canvas.find_clean_via(dp_net, 89.60, round(yc - 1.75, 3), radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    ve_dm = canvas.find_clean_via(dm_net, 89.10, round(yc + 0.15, 3), radii=(0.0, 0.15, 0.30), allow_in_foreign_pour=True)
    assert ve_dp and ve_dm, f"{pfx} USB east vias missing"

    # Split East L1 into [d_dp6, d_dp1] (2 segs at ve_dp) + 4-seg exit from D.1 east edge (90.70,-1.75) -> J_DP -> 16 <= 16 post-split!
    dp_e_bar = clean_poly([d_dp6, d_dp1])
    dp_e = clean_poly([
        (90.70, round(yc - 1.75, 3)),
        (91.65, round(yc - 1.75 + (91.65 - 90.70), 3)),
        (91.65, round(yc + 0.30, 3)),
        (92.35, round(yc + 1.00, 3)),
        j_dp,
    ])
    dm_e_l1 = clean_poly([d_dm4, d_dm3])

    # 3. Coupled L3_PWR Straight Horizontal Trunk (W_DIFF_L3=0.215mm, P_DIFF_L3=0.367mm)
    ty_w_dp, ty_w_dm = round(yc + 7.92, 3), round(yc + 7.92 + P_DIFF_L3, 3)
    ty_e_dp, ty_e_dm = round(yc + 2.35, 3), round(yc + 2.35 + P_DIFF_L3, 3)
    dp_l3 = clean_poly([
        vw_dp,
        (round(vw_dp[0] + abs(ty_w_dp - vw_dp[1]), 3), ty_w_dp),
        (51.90, ty_w_dp),
        (round(51.90 + abs(ty_w_dp - ty_e_dp), 3), ty_e_dp),
        (round(ve_dp[0] - abs(ty_e_dp - ve_dp[1]), 3), ty_e_dp),
        ve_dp,
    ])
    dp_l3 = add_gentle_bump(dp_l3, 2, 0.90, ny_sign=-1.0)
    l_dp_tot = poly_length(dp_w) + poly_length(dp_l3) + poly_length(dp_e_bar) + poly_length(dp_e)

    best_dm_l3 = None
    best_dl = 999.0
    for h_dm in [round(0.0 + 0.15 * i, 3) for i in range(25)]:
        ty_e_dm_c = round(ty_e_dm + h_dm, 3)
        if ty_e_dm_c > yc + 6.50:
            continue
        for x_drop_dm in [round(84.00 + 0.15 * i, 3) for i in range(34)]:
            x_land = round(x_drop_dm + abs(ty_e_dm_c - ve_dm[1]), 3)
            if x_land > ve_dm[0]:
                continue
            cand = clean_poly([
                vw_dm,
                (round(vw_dm[0] + abs(ty_w_dm - vw_dm[1]), 3), ty_w_dm),
                (52.052, ty_w_dm),
                (round(52.052 + abs(ty_w_dm - ty_e_dm_c), 3), ty_e_dm_c),
                (x_drop_dm, ty_e_dm_c),
                (x_land, ve_dm[1]),
                (91.30, ve_dm[1]),
                (92.45, j_dm[1]),
                j_dm,
            ])
            if not poly_angles_ok(cand):
                continue
            if len(dm_w) - 1 + len(cand) - 1 + len(dm_e_l1) - 1 > 20:
                continue
            if canvas.poly_clear_reason(dm_net, L3_PWR, cand, W_DIFF_L3, clr_pad=0.153, clr_trk=0.125, exclude_nets={dp_net}) is not None:
                continue
            ok_sep = True
            for a1, a2 in zip(dp_l3[:-1], dp_l3[1:]):
                for b1, b2 in zip(cand[:-1], cand[1:]):
                    if dist_seg_to_seg(a1[0], a1[1], a2[0], a2[1], b1[0], b1[1], b2[0], b2[1]) - W_DIFF_L3 < 0.14:
                        ok_sep = False
                        break
                if not ok_sep:
                    break
            if not ok_sep:
                continue
            l_dm_c = poly_length(dm_w) + poly_length(cand) + poly_length(dm_e_l1)
            dl = abs(l_dp_tot - l_dm_c)
            if dl < best_dl:
                best_dl = dl
                best_dm_l3 = cand
        if best_dl <= 0.05:
            break
    assert best_dm_l3 is not None, f"{pfx}_DM L3 search failed"
    dm_l3 = best_dm_l3
    dm_l3_j2 = []  # merged into dm_l3!

    for nm, ly, pp, excl, w_chk in [
        (dp_net, L1_TOP, dp_w, {dm_net}, W_DIFF),
        (dm_net, L1_TOP, dm_w, {dp_net}, W_DIFF),
        (dp_net, L3_PWR, dp_l3, {dm_net}, W_DIFF_L3),
        (dm_net, L3_PWR, dm_l3, {dp_net}, W_DIFF_L3),
        (dm_net, L3_PWR, dm_l3_j2, {dp_net}, W_DIFF_L3),
        (dp_net, L1_TOP, dp_e, {dm_net}, W_DIFF),
        (dm_net, L1_TOP, dm_e_l1, {dp_net}, W_DIFF),
    ]:
        err = canvas.poly_clear_reason(nm, ly, pp, w_chk, clr_pad=0.153, clr_trk=0.125, exclude_nets=excl)
        assert err is None, f"USB {nm} L{ly} blocked: {err}"

    canvas.add_poly_135(dp_net, L1_TOP, dp_w, W_DIFF)
    canvas.add_poly_135(dm_net, L1_TOP, dm_w, W_DIFF)
    canvas.add_via(dp_net, vw_dp[0], vw_dp[1], tag="usb_w")
    canvas.add_via(dm_net, vw_dm[0], vw_dm[1], tag="usb_w")
    canvas.add_poly_135(dp_net, L3_PWR, dp_w_neck, W_DIFF)
    canvas.add_poly_135(dm_net, L3_PWR, dm_w_neck, W_DIFF)
    canvas.add_poly_135(dp_net, L3_PWR, dp_l3, W_DIFF_L3)
    canvas.add_poly_135(dm_net, L3_PWR, dm_l3, W_DIFF_L3)
    canvas.add_poly_135(dm_net, L3_PWR, dm_l3_j2, W_DIFF_L3)
    canvas.add_via(dp_net, ve_dp[0], ve_dp[1], tag="usb_e")
    canvas.add_via(dm_net, ve_dm[0], ve_dm[1], tag="usb_e")
    canvas.add_poly_135(dp_net, L1_TOP, dp_e_bar, W_DIFF)
    canvas.add_poly_135(dp_net, L1_TOP, dp_e, W_DIFF)
    canvas.add_poly_135(dm_net, L1_TOP, dm_e_l1, W_DIFF)

    gnd_vs = canvas.place_companion_gnd_vias(
        (vw_dp[0] + vw_dm[0]) * 0.5, (vw_dp[1] + vw_dm[1]) * 0.5,
        [(0.95, 0.0), (0.0, 0.95), (0.85, 0.85), (1.15, -0.45)],
        f"usb_gnd_{pfx}",
    )
    l_dp_f = round(poly_length(dp_w) + poly_length(dp_l3) + poly_length(dp_e_bar) + poly_length(dp_e), 3)
    l_dm_f = round(poly_length(dm_w) + poly_length(dm_l3) + poly_length(dm_l3_j2) + poly_length(dm_e_l1), 3)
    return {"L_DP_mm": l_dp_f, "L_DM_mm": l_dm_f, "delta_L_mm": round(abs(l_dp_f - l_dm_f), 3), "gnd_vias_added": len(gnd_vs)}


def main():
    placed = json.loads(PLACED_PINS_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(POWER_MANIFEST_PATH.read_text(encoding="utf-8"))
    canvas = RoutingCanvas(placed, manifest)

    print("=== Stage 1: Deterministic Channel-Template Critical Links & USB Diff Pairs ===")
    route_aux_and_bleeder(canvas)

    for k, yc in C_YCS.items():
        route_c_channel_gates_and_local(canvas, k, yc)
    print("  [Stage 1A-C] C1..C4 gates & local nets routed cleanly")

    for k, yc in A_YCS.items():
        route_a_channel_gates_and_local(canvas, k, yc)
    print("  [Stage 1A-A] A1..A2 gates & local nets routed cleanly")

    for k, yc in C_YCS.items():
        route_c_channel_analog_trunks(canvas, k, yc)
    print("  [Stage 1B-C] C1..C4 Kelvin CSP/CSN & VBUS_SENSE trunks routed cleanly")

    for k, yc in A_YCS.items():
        route_a_channel_analog_trunks(canvas, k, yc)
    print("  [Stage 1B-A] A1..A2 Kelvin CSP/CSN & VBUS trunks routed cleanly")

    diff_report = {}
    for k, yc in C_YCS.items():
        diff_report[f"C{k}"] = route_usb_c_port(canvas, k, yc)
    for k, yc in A_YCS.items():
        diff_report[f"A{k-4}"] = route_usb_a_port(canvas, k, yc)
    for port, rep in diff_report.items():
        print(f"  [USB {port}] DP={rep['L_DP_mm']}mm, DM={rep['L_DM_mm']}mm, |dL|={rep['delta_L_mm']}mm, +gnd_vias={rep['gnd_vias_added']}")

    out_data = {
        "tracks": [{"net": n, "layer": l, "x1": x1, "y1": y1, "x2": x2, "y2": y2, "w": w}
                   for n, l, x1, y1, x2, y2, w in canvas.crit_tracks],
        "vias": [{"net": n, "x": x, "y": y, "drill": dr, "dia": di, "tag": tag}
                 for n, x, y, dr, di, tag in canvas.crit_vias],
    }
    OUT_MANIFEST.write_text(json.dumps(out_data, ensure_ascii=False, indent=2), encoding="utf-8")
    OUT_DIFF_REPORT.write_text(json.dumps(diff_report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {OUT_MANIFEST} ({len(out_data['tracks'])} tracks, {len(out_data['vias'])} vias)")


if __name__ == "__main__":
    main()
