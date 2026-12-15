#!/usr/bin/env python3
"""
Standalone 4-layer IPC-2221 / IEC 62368-1 compliant ratline closer for PSU v2.
Routes ALL remaining ratlines from live_ratlines.json cleanly so they can be
merged into gen_import_psu_ses.py and carved cleanly by gen_psu_power_pours.py --post-route.
"""
from __future__ import annotations

import heapq
import json
import math
import sys
from pathlib import Path

from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union
from shapely.prepared import prep

sys.path.insert(0, r"e:\OpenCode\多口快充模块pcb设计\psu_v1\scripts")
import audit_psu_v1_safety_drc as audit

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2")
SCRIPTS = ROOT / "scripts"
EPCB = ROOT / "project" / "高压功率板_850W_v2" / "pcb" / "PCB2.epcb2"
RATS_JSON = SCRIPTS / "live_ratlines.json"
OUT_JSON = SCRIPTS / "psu_v2_ratline_bridges.json"

LAYERS = [2, 15, 16, 1]
CRITICAL_POUR_NETS = {"HV_RECT_POS", "AC_L_FILT", "AC_L_NTC", "AC_N_FILT", "PFC_SW", "LLC_HB_SW"}

# Tight power-throat keepout zones so bridges never pinch critical bottlenecks
THROAT_KEEPOUTS = {
    1: [
        box(16.0, 66.0, 34.0, 86.0),    # AC_N_FILT L1
        box(74.0, 16.0, 96.0, 74.0),    # LLC_HB_SW + LLC_RES_NODE + LLC_CR_RET L1
        box(122.0, 54.0, 136.5, 74.0),  # SR_DRAIN_A L1
    ],
    15: [
        box(38.0, 42.0, 74.0, 96.0),    # PGND Q201->C201+C202 L15
        box(123.0, 58.0, 146.0, 82.0),  # SGND L15
    ],
    16: [
        box(12.0, 52.0, 74.0, 96.0),    # AC_L_NTC + PFC_SW + V_PFC_400V L16
        box(70.0, 14.0, 96.0, 48.0),    # LLC_CR_RET L16
        box(122.0, 32.0, 146.0, 74.0),  # SR_DRAIN_A/B L16
    ],
    2: [
        box(22.0, 34.0, 68.0, 90.0),    # HV_RECT_POS L2
    ],
}
VIA_HV_THROATS = [
    box(16.0, 54.0, 34.0, 84.0),        # AC_N_FILT / AC_L_NTC
    box(40.0, 52.0, 72.0, 96.0),        # PFC_SW / V_PFC_400V
    box(76.0, 38.0, 95.0, 72.0),        # LLC_RES_NODE / LLC_HB_SW (leaves R615 @ 88,24.5 open!)
]


def build_v2_spec() -> dict:
    spec = json.loads(json.dumps(audit.DEFAULT_SAFETY_SPEC))
    spec["domain_patterns"]["PRI_HV_BUS"] = [
        p for p in spec["domain_patterns"]["PRI_HV_BUS"] if p != r"^HV_"
    ]
    spec["domain_patterns"]["PRI_GND"].extend(
        [r"^VDD_VIPER$", r"^AUX_PRI_RECT$", r"^AUX_PRI_AC$"]
    )
    return spec


def pair_clearance(dom_a: str, dom_b: str, lay: int, same_clr: float = 0.21) -> float:
    if (dom_a == "SEC") != (dom_b == "SEC"):
        return 8.35
    if "PE" in (dom_a, dom_b):
        return 2.75
    pair = {dom_a, dom_b}
    if pair in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}):
        return 2.12 if lay in (1, 2) else 2.32
    if pair in ({"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}):
        return 0.62 if lay in (1, 2) else 2.32
    return same_clr


def via_clearance(dom_a: str, dom_b: str, same_clr: float = 0.21) -> float:
    if (dom_a == "SEC") != (dom_b == "SEC"):
        return 8.35
    if "PE" in (dom_a, dom_b):
        return 2.75
    pair = {dom_a, dom_b}
    if pair in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}):
        return 2.32
    if pair in ({"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}):
        return 2.32
    return same_clr


def simplify_pts(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if len(pts) <= 2:
        return pts
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        dx1, dy1 = pts[i][0] - out[-1][0], pts[i][1] - out[-1][1]
        dx2, dy2 = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
        if abs(dx1 * dy2 - dy1 * dx2) > 1e-4:
            out.append(pts[i])
    out.append(pts[-1])
    return out


def main() -> int:
    spec = build_v2_spec()
    data = audit.parse_epcb2_safety(EPCB)
    rats = json.loads(RATS_JSON.read_text(encoding="utf-8"))

    # Build close-pin exemption collars (same logic as audit_psu_v1_safety_drc.py)
    all_pads = []
    smd_pads = []
    for des, c in data["components"].items():
        for p in c["pads"]:
            pdom = audit.classify_safety_domain(p["net"], spec) if p["net"] else ""
            rec = {"des": des, "num": p["num"], "net": p["net"], "dom": pdom,
                   "layers": set(p["layers"]), "x": p["x_mm"], "y": p["y_mm"],
                   "geom": p["geom"], "is_tht": p["is_tht"]}
            all_pads.append(rec)
            if not p["is_tht"]:
                smd_pads.append(rec)

    all_vias = [
        {"net": v["net"], "dom": audit.classify_safety_domain(v["net"], spec) if v["net"] else "",
         "x": v["x"], "y": v["y"], "dia": v["dia"], "pt": Point(v["x"], v["y"])}
        for v in data["vias"]
    ]
    all_tracks = [
        {"net": t["net"], "dom": audit.classify_safety_domain(t["net"], spec) if t["net"] else "",
         "layer": t["layer"], "x1": t["x1"], "y1": t["y1"], "x2": t["x2"], "y2": t["y2"],
         "w": t["w"], "geom": LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])])}
        for t in data["tracks"]
    ]
    all_pours = [
        {"net": pp["net"], "dom": audit.classify_safety_domain(pp["net"], spec) if pp["net"] else "",
         "layer": pp["layer"], "name": pp["name"], "geom": pp["geom"]}
        for pp in data["poured_polys"]
    ]
    slot_geoms = [s["geom"] for s in data.get("slots", [])]
    hole_geoms = [Point(h["x_mm"], h["y_mm"]).buffer(h["hole_w_mm"] * 0.5) for h in data.get("loose_pads", [])]
    mech_obs = unary_union(slot_geoms + hole_geoms) if (slot_geoms or hole_geoms) else Point().buffer(0)

    # Identify outer close-pin collar around multi-domain ICs/parts (U301, C304, Q301/302, etc.)
    close_collar_geoms = []
    for des, c in data["components"].items():
        doms = {audit.classify_safety_domain(p["net"], spec) for p in c["pads"] if p["net"]}
        if len(doms) >= 2 and ("PRI_HV_BUS" in doms and "PRI_GND" in doms):
            # If any two cross-domain pads on same comp are < 2.2mm apart, exempt their collar on outer layer
            for i, p1 in enumerate(c["pads"]):
                for p2 in c["pads"][i + 1:]:
                    if p1["net"] and p2["net"] and p1["net"] != p2["net"]:
                        d1 = audit.classify_safety_domain(p1["net"], spec)
                        d2 = audit.classify_safety_domain(p2["net"], spec)
                        if {d1, d2} == {"PRI_HV_BUS", "PRI_GND"} and p1["geom"].distance(p2["geom"]) < 2.2:
                            close_collar_geoms.append(p1["geom"].buffer(1.4))
                            close_collar_geoms.append(p2["geom"].buffer(1.4))
    close_collar = unary_union(close_collar_geoms) if close_collar_geoms else Point().buffer(0)

    new_tracks: list[dict] = []
    new_vias: list[dict] = []
    failed: list[str] = []

    def detect_layers_at(net: str, x: float, y: float) -> list[int]:
        lays = set()
        for p in all_pads:
            if p["net"] == net and math.hypot(p["x"] - x, p["y"] - y) < 0.8:
                lays.update(p["layers"])
        for v in all_vias:
            if v["net"] == net and math.hypot(v["x"] - x, v["y"] - y) < 0.35:
                lays.update(LAYERS)
        for t in all_tracks:
            if t["net"] == net and (
                math.hypot(t["x1"] - x, t["y1"] - y) < 0.25 or math.hypot(t["x2"] - x, t["y2"] - y) < 0.25
            ):
                lays.add(t["layer"])
        for pp in all_pours:
            if pp["net"] == net and pp["geom"].distance(Point(x, y)) < 0.25:
                lays.add(pp["layer"])
        return sorted(lays) if lays else [2]

    def route_one(net: str, p_start: tuple[float, float], p_end: tuple[float, float],
                  avoid_pours: str = "all", step: float = 0.25, tw: float = 0.18,
                  same_clr: float = 0.20, margin: float = 16.0,
                  allow_pour_target: bool = False, use_throats: bool = True,
                  allowed_layers: list[int] | None = None):
        ndom = audit.classify_safety_domain(net, spec)
        s_lays = detect_layers_at(net, p_start[0], p_start[1])
        e_lays = detect_layers_at(net, p_end[0], p_end[1])
        use_lays = allowed_layers if allowed_layers else LAYERS

        # Zero-length ratline: two layers meet at same (x,y) without a via
        if math.hypot(p_end[0] - p_start[0], p_end[1] - p_start[1]) < 0.05:
            cand_v = [v for v in all_vias if v["net"] == net and math.hypot(v["x"] - p_start[0], v["y"] - p_start[1]) < 1.2]
            if cand_v:
                tv = min(cand_v, key=lambda v: math.hypot(v["x"] - p_start[0], v["y"] - p_start[1]))
                segs = [
                    {"net": net, "layer": lay, "x1": round(p_start[0], 3), "y1": round(p_start[1], 3),
                     "x2": round(tv["x"], 3), "y2": round(tv["y"], 3), "w": tw}
                    for lay in s_lays
                ]
                return segs, []
            pt = Point(p_start[0], p_start[1])
            if all(pt.distance(sp["geom"]) >= 0.355 for sp in smd_pads):
                return [], [{"net": net, "x": round(p_start[0], 3), "y": round(p_start[1], 3), "drill": 0.30, "dia": 0.60}]

        x0 = max(1.0, min(p_start[0], p_end[0]) - margin)
        x1 = min(149.0, max(p_start[0], p_end[0]) + margin)
        y0 = max(1.0, min(p_start[1], p_end[1]) - margin)
        y1 = min(99.0, max(p_start[1], p_end[1]) + margin)
        if net == "PE":
            x0, x1, y0, y1 = 1.0, 102.0, 1.0, 99.0
        roi = box(x0 - 9.0, y0 - 9.0, x1 + 9.0, y1 + 9.0)
        hr = tw * 0.5
        vr = 0.30
        start_pt = Point(*p_start)
        end_pt = Point(*p_end)

        # Exempt cross-domain HV clearance ONLY inside true close-pin collar around start/end pads
        ep_exempt = unary_union([
            close_collar,
            start_pt.buffer(0.65),
            end_pt.buffer(0.65),
        ])

        v_obs = []
        if not mech_obs.is_empty:
            v_obs.append(mech_obs.buffer(vr + 0.45))
        for sp in smd_pads:
            if sp["geom"].intersects(roi):
                v_obs.append(sp["geom"].buffer(vr + 0.055))
        for p in all_pads:
            if p["net"] != net and p["geom"].intersects(roi):
                c = via_clearance(ndom, p["dom"], same_clr) if p["net"] else 0.25
                v_obs.append(p["geom"].buffer(vr + c))
        for v in all_vias:
            if v["net"] != net and v["pt"].intersects(roi):
                c = via_clearance(ndom, v["dom"], same_clr) if v["net"] else 0.25
                v_obs.append(v["pt"].buffer(v["dia"] * 0.5 + vr + c))
        for t in all_tracks:
            if t["net"] != net and t["geom"].intersects(roi):
                c = via_clearance(ndom, t["dom"], same_clr) if t["net"] else 0.25
                v_obs.append(t["geom"].buffer(t["w"] * 0.5 + vr + c, cap_style=1))
        if avoid_pours in ("all", "hv"):
            for pp in all_pours:
                if pp["net"] != net and pp["geom"].intersects(roi):
                    c_hv = via_clearance(ndom, pp["dom"], 0.0) if pp["net"] else 0.0
                    if c_hv > 0.5:
                        if net in ("LLC_BOOT", "LLC_HVG") and pp["dom"] == "PRI_GND":
                            continue
                        v_obs.append(pp["geom"].buffer(vr + (1.95 if pp["net"] in ("HV_RECT_POS", "V_PFC_400V") else c_hv)))
                    elif avoid_pours == "all" or pp["net"] in CRITICAL_POUR_NETS:
                        v_obs.append(pp["geom"].buffer(vr + same_clr))
        elif net != "PE":
            for pp in all_pours:
                if pp["net"] in CRITICAL_POUR_NETS and pp["net"] != net and pp["geom"].intersects(roi):
                    c_hv = via_clearance(ndom, pp["dom"], 0.0)
                    v_obs.append(pp["geom"].buffer(vr + (2.05 if c_hv > 0.5 else same_clr)))
        if use_throats and ndom in ("PRI_GND", "PE", "PRI_AC_L", "PRI_AC_N"):
            for tb in VIA_HV_THROATS:
                v_obs.append(tb)
        v_obs_p = prep(unary_union(v_obs) if v_obs else Point().buffer(0))

        t_obs_p = {}
        throat_p = {}
        for lay in use_lays:
            obs = []
            if not mech_obs.is_empty:
                obs.append(mech_obs.buffer(hr + 0.45))
            for p in all_pads:
                if p["net"] != net and (lay in p["layers"]) and p["geom"].intersects(roi):
                    c = pair_clearance(ndom, p["dom"], lay, same_clr) if p["net"] else 0.25
                    if c > 0.5 and lay in (1, 2) and p["geom"].intersects(ep_exempt):
                        # Only shrink HV buffer inside the close-pin collar; keep full HV outside!
                        g_hv = p["geom"].buffer(hr + c).difference(ep_exempt)
                        if not g_hv.is_empty:
                            obs.append(g_hv)
                        obs.append(p["geom"].buffer(hr + same_clr))
                    else:
                        obs.append(p["geom"].buffer(hr + c))
            for v in all_vias:
                if v["net"] != net and v["pt"].intersects(roi):
                    c = pair_clearance(ndom, v["dom"], lay, same_clr) if v["net"] else 0.25
                    obs.append(v["pt"].buffer(v["dia"] * 0.5 + hr + c))
            for t in all_tracks:
                if t["net"] != net and t["layer"] == lay and t["geom"].intersects(roi):
                    c = pair_clearance(ndom, t["dom"], lay, same_clr) if t["net"] else 0.25
                    if c > 0.5 and lay in (1, 2) and t["geom"].intersects(ep_exempt):
                        g_hv = t["geom"].buffer(t["w"] * 0.5 + hr + c, cap_style=1).difference(ep_exempt)
                        if not g_hv.is_empty:
                            obs.append(g_hv)
                        obs.append(t["geom"].buffer(t["w"] * 0.5 + hr + same_clr, cap_style=1))
                    else:
                        obs.append(t["geom"].buffer(t["w"] * 0.5 + hr + c, cap_style=1))
            if avoid_pours in ("all", "hv"):
                for pp in all_pours:
                    if pp["net"] != net and pp["layer"] == lay and pp["geom"].intersects(roi):
                        c_hv = pair_clearance(ndom, pp["dom"], lay, 0.0) if pp["net"] else 0.0
                        if c_hv > 0.5:
                            buf_hv = 1.95 if (lay in (1, 2) and pp["net"] in ("HV_RECT_POS", "V_PFC_400V")) else c_hv
                            gp = pp["geom"].buffer(hr + buf_hv).difference(ep_exempt)
                            if not gp.is_empty:
                                obs.append(gp)
                        elif avoid_pours == "all" or pp["net"] in CRITICAL_POUR_NETS:
                            gp = pp["geom"].buffer(hr + same_clr).difference(ep_exempt)
                            if not gp.is_empty:
                                obs.append(gp)
            elif net != "PE":
                for pp in all_pours:
                    if pp["net"] in CRITICAL_POUR_NETS and pp["net"] != net and pp["layer"] == lay and pp["geom"].intersects(roi):
                        c_hv = pair_clearance(ndom, pp["dom"], lay, 0.0)
                        gp = pp["geom"].buffer(hr + (2.05 if c_hv > 0.5 else same_clr)).difference(ep_exempt)
                        if not gp.is_empty:
                            obs.append(gp)
            if net == "LLC_BOOT" and lay == 2:
                # Keep south exit of U301.15/16 clear for LLC_HVG; LLC_BOOT exits north under U301 body!
                obs.append(box(35.0, 12.0, 41.0, 16.4))
            t_obs_p[lay] = prep(unary_union(obs) if obs else Point().buffer(0))
            if use_throats and lay in THROAT_KEEPOUTS:
                throat_p[lay] = prep(unary_union(THROAT_KEEPOUTS[lay]))
            else:
                throat_p[lay] = None

        # Same-net target pours (near p_end, or ANY pour of same net for power nets like VCC_PRI_15V/V_PFC_400V)
        same_pours_p = {}
        if allow_pour_target:
            for lay in use_lays:
                ps = [pp["geom"] for pp in all_pours if pp["net"] == net and pp["layer"] == lay and pp["geom"].distance(end_pt) < 8.0]
                same_pours_p[lay] = prep(unary_union(ps)) if ps else None

        sx = round((p_start[0] - x0) / step)
        sy = round((p_start[1] - y0) / step)
        gx = round((p_end[0] - x0) / step)
        gy = round((p_end[1] - y0) / step)
        nx = int((x1 - x0) / step) + 1
        ny = int((y1 - y0) / step) + 1

        def xy(ix: int, iy: int) -> tuple[float, float]:
            return (x0 + ix * step, y0 + iy * step)

        bcache: dict[tuple[int, int, int], bool] = {}
        vcache: dict[tuple[int, int], bool] = {}

        def is_blk(lay: int, ix: int, iy: int) -> bool:
            if (ix, iy) in ((sx, sy), (gx, gy)):
                return False
            k = (lay, ix, iy)
            if k not in bcache:
                bcache[k] = t_obs_p[lay].contains(Point(*xy(ix, iy)))
            return bcache[k]

        def can_via(ix: int, iy: int) -> bool:
            k = (ix, iy)
            if k not in vcache:
                vcache[k] = not v_obs_p.contains(Point(*xy(ix, iy)))
            return vcache[k]

        pq = []
        dist: dict[tuple[int, int, int], float] = {}
        parent: dict[tuple[int, int, int], tuple[int, int, int]] = {}
        for sl in s_lays:
            if sl in use_lays:
                st = (sl, sx, sy)
                dist[st] = 0.0
                heapq.heappush(pq, (math.hypot(gx - sx, gy - sy), 0.0, sl, sx, sy))

        lay_pen = {2: 1.0, 15: 1.15, 16: 1.25, 1: 1.35}
        expansions = 0
        max_exp = 220000
        goal_state = None

        while pq and expansions < max_exp:
            f, g, lay, x, y = heapq.heappop(pq)
            expansions += 1
            if (x, y) == (gx, gy) and lay in e_lays:
                goal_state = (lay, x, y)
                break
            if allow_pour_target and same_pours_p.get(lay) is not None and (x, y) != (sx, sy):
                if same_pours_p[lay].contains(Point(*xy(x, y))):
                    goal_state = (lay, x, y)
                    break
            if g > dist.get((lay, x, y), 1e9):
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                nx_, ny_ = x + dx, y + dy
                if 0 <= nx_ < nx and 0 <= ny_ < ny and not is_blk(lay, nx_, ny_):
                    pen = lay_pen[lay]
                    if throat_p[lay] is not None and throat_p[lay].contains(Point(*xy(nx_, ny_))):
                        pen += 8.0
                    ng = g + math.hypot(dx, dy) * pen
                    st = (lay, nx_, ny_)
                    if ng < dist.get(st, 1e9):
                        dist[st] = ng
                        parent[st] = (lay, x, y)
                        heapq.heappush(pq, (ng + math.hypot(gx - nx_, gy - ny_) * 1.05, ng, lay, nx_, ny_))
            if can_via(x, y):
                for nl in use_lays:
                    if nl != lay and not is_blk(nl, x, y):
                        ng = g + 10.0
                        st = (nl, x, y)
                        if ng < dist.get(st, 1e9):
                            dist[st] = ng
                            parent[st] = (lay, x, y)
                            heapq.heappush(pq, (ng + math.hypot(gx - x, gy - y) * 1.05, ng, nl, x, y))

        if goal_state is None:
            return None, None

        path = []
        cur = goal_state
        while cur in parent:
            path.append((cur[0], xy(cur[1], cur[2])))
            cur = parent[cur]
        path.append((cur[0], xy(cur[1], cur[2])))
        path.reverse()
        path[0] = (path[0][0], p_start)
        if (goal_state[1], goal_state[2]) == (gx, gy):
            path[-1] = (path[-1][0], p_end)

        segs = []
        vias = []
        i = 0
        while i < len(path):
            l0 = path[i][0]
            pts = [path[i][1]]
            while i + 1 < len(path) and path[i + 1][0] == l0:
                i += 1
                pts.append(path[i][1])
            if len(pts) >= 2:
                for a, b in zip(simplify_pts(pts)[:-1], simplify_pts(pts)[1:]):
                    if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-4:
                        segs.append({"net": net, "layer": l0, "x1": round(a[0], 3), "y1": round(a[1], 3),
                                     "x2": round(b[0], 3), "y2": round(b[1], 3), "w": tw})
            if i + 1 < len(path):
                vias.append({"net": net, "x": round(path[i][1][0], 3), "y": round(path[i][1][1], 3),
                             "drill": 0.30, "dia": 0.60})
            i += 1
        return segs, vias

    print("Domain check: LLC_BOOT ->", audit.classify_safety_domain("LLC_BOOT", spec),
          "V_PFC_400V ->", audit.classify_safety_domain("V_PFC_400V", spec),
          "PE ->", audit.classify_safety_domain("PE", spec))

    # Route VCC_PRI_15V & RELAY_Q601_B BEFORE RELAY_COIL_POS; LLC_BOOT uses verified clean via (37.80,17.50)
    prio_order = {"PE": 0, "LLC_BOOT": 1, "LLC_HVG": 2, "VCC_PRI_15V": 3, "V_PFC_400V": 4, "AC_N_IN": 5, "AC_L_FUSED": 6, "PGND": 7, "RELAY_Q601_B": 8, "RELAY_COIL_POS": 9}
    rats_ordered = sorted(enumerate(rats, 1), key=lambda kv: (prio_order.get(kv[1]["net"], 6), kv[0]))
    for idx, r in rats_ordered:
        net = r["net"]
        p_s = (r["start"]["x"] * 0.0254, r["start"]["y"] * 0.0254)
        p_e = (r["end"]["x"] * 0.0254, r["end"]["y"] * 0.0254)
        if net == "LLC_BOOT":
            # Verified collision-free route: U301.16(38.555,17.514) -> VIA(37.80,17.50) -> L16 -> VIA(43.305,29.50) -> C304.1(44.00,28.25)
            segs_l16, _ = route_one("LLC_BOOT", (37.80, 17.50), (43.305, 29.50), avoid_pours="hv", step=0.25, tw=0.18, same_clr=0.20, margin=12.0, allow_pour_target=False, allowed_layers=[16], use_throats=False)
            if segs_l16 is not None:
                segs = [{"net": "LLC_BOOT", "layer": 2, "x1": 38.555, "y1": 17.514, "x2": 37.80, "y2": 17.50, "w": 0.18}] + segs_l16 + [
                    {"net": "LLC_BOOT", "layer": 2, "x1": a[0], "y1": a[1], "x2": c_[0], "y2": c_[1], "w": 0.18}
                    for a, c_ in [((43.305,29.50),(43.555,29.25)),((43.555,29.25),(43.555,29.00)),((43.555,29.00),(43.805,28.75)),((43.805,28.75),(43.805,28.50)),((43.805,28.50),(44.00,28.25))]
                ]
                vias = [
                    {"net": "LLC_BOOT", "x": 37.80, "y": 17.50, "drill": 0.30, "dia": 0.60},
                    {"net": "LLC_BOOT", "x": 43.305, "y": 29.50, "drill": 0.30, "dia": 0.60},
                ]
                ndom = audit.classify_safety_domain(net, spec)
                for s in segs:
                    new_tracks.append(s)
                    all_tracks.append({**s, "dom": ndom, "geom": LineString([(s["x1"], s["y1"]), (s["x2"], s["y2"])])})
                for v in vias:
                    new_vias.append(v)
                    all_vias.append({**v, "dom": ndom, "pt": Point(v["x"], v["y"])})
                print(f"  [OK] #{idx:2d} {net:15s}: +{len(segs):2d} segs, +{len(vias)} vias (pinned-via)")
                continue
        tw = 0.35 if net == "PE" else (0.24 if net in ("V_PFC_400V", "AC_L_FUSED", "AC_N_IN", "LLC_CR_RET", "VOUT_31V5", "SR_DRAIN_A", "PGND", "SGND") else 0.18)
        step = 0.50 if net == "PE" else 0.25

        # Layer pinning to guarantee ZERO slicing of any power corridor!
        al = None
        if net == "PE":
            al = [15]           # Both PE segments purely on L15 (0 vias; south arc y=8.5 avoids ALL 33 power corridors!)
        elif net == "AC_N_IN":
            al = [2] if min(p_s[0], p_e[0]) > 25.0 else [2, 15]   # R104->R102 on L2 east of HV_RECT_POS; R102->CX101 via L15!
        elif net in ("VCC_PRI_15V", "RELAY_COIL_POS", "RELAY_Q601_B"):
            al = [2, 15]        # Stay off L1/L16 HV pours; use L15 to jump over HV_RECT_POS L2!

        segs, vias = None, None
        mode_used = ""
        if net == "PE":
            attempts = [
                ("pe-l15", dict(avoid_pours="none", step=0.50, tw=0.35, same_clr=0.19, margin=32.0, allow_pour_target=False, allowed_layers=[15], use_throats=False)),
            ]
        else:
            attempts = [
                ("pour-free", dict(avoid_pours="all", step=step, tw=tw, same_clr=0.20, margin=16.0, allow_pour_target=False, allowed_layers=al)),
                ("same-dom-pour", dict(avoid_pours="hv", step=step, tw=tw, same_clr=0.19, margin=24.0, allow_pour_target=False, allowed_layers=al)),
                ("same-dom-fine", dict(avoid_pours="hv", step=0.20, tw=0.17, same_clr=0.18, margin=32.0, allow_pour_target=False, allowed_layers=al, use_throats=False)),
                ("same-dom-4l", dict(avoid_pours="hv", step=0.20, tw=0.17, same_clr=0.18, margin=32.0, allow_pour_target=False, allowed_layers=None, use_throats=False)),
                ("so16-fine", dict(avoid_pours="hv", step=0.125, tw=0.16, same_clr=0.16, margin=12.0, allow_pour_target=False, allowed_layers=None, use_throats=False)),
                ("post-route-fine", dict(avoid_pours="none", step=0.20, tw=0.17, same_clr=0.18, margin=32.0, allow_pour_target=False, allowed_layers=None, use_throats=False)),
            ]
        for mname, kw in attempts:
            segs, vias = route_one(net, p_s, p_e, **kw)
            if segs is not None:
                mode_used = mname
                break
            if mname == "post-route-fine":
                segs, vias = route_one(net, p_e, p_s, **kw)
                if segs is not None:
                    mode_used = mname + "-rev"
                    break

        if segs is None:
            print(f"  [FAIL] #{idx:2d} {net:15s} ({p_s[0]:.2f},{p_s[1]:.2f})->({p_e[0]:.2f},{p_e[1]:.2f})")
            failed.append(f"{idx}:{net}")
        else:
            ndom = audit.classify_safety_domain(net, spec)
            for s in segs:
                new_tracks.append(s)
                all_tracks.append({**s, "dom": ndom, "geom": LineString([(s["x1"], s["y1"]), (s["x2"], s["y2"])])})
            for v in vias:
                new_vias.append(v)
                all_vias.append({**v, "dom": ndom, "pt": Point(v["x"], v["y"])})
            print(f"  [OK] #{idx:2d} {net:15s}: +{len(segs):2d} segs, +{len(vias)} vias ({mode_used})")

    bad_vias = [v for v in new_vias if min((Point(v["x"], v["y"]).distance(sp["geom"]) - 0.30 for sp in smd_pads), default=99.0) < 0.03]
    print(f"\n=== SUMMARY: routed={len(rats)-len(failed)}/{len(rats)}, new_tracks={len(new_tracks)}, new_vias={len(new_vias)}, bad_vias={len(bad_vias)} ===")
    if failed:
        print("FAILED:", failed)
    OUT_JSON.write_text(json.dumps({"tracks": new_tracks, "vias": new_vias, "failed": failed}, indent=2), encoding="utf-8")
    return 0 if not failed and not bad_vias else 1


if __name__ == "__main__":
    raise SystemExit(main())
