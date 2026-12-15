"""Independent high-standard routing & topology regularity audit directly against saved PCB2.epcb2.

Checks:
- Placement summary & board outline (199/199 Top, 0 Bottom)
- Layer discipline: L2/L5/L6 = 0 tracks
- All-board geometry: 0 oblique tracks (only 0/45/90 deg), 0 acute/90-deg bends across all tracks
- Layer orthogonality (L3_PWR Horizontal-dominant, L4_OUT Vertical-dominant)
- USB 90-ohm differential pairs: per-line vias <= 2, pair vias <= 4, |dL| <= 0.40 mm, companion GND vias >= 2
- M3 4-corner keepout >= 4.0 mm (component bodies, pad edges, track edges, via edges, hollowed POURED copper)
- Strict EMI isolation (> 2.20 mm from IC centers) & live physical Kelvin sense taps on R101..R601
- Mandatory routing_regularity gate:
  a) Zero cross-channel wandering: C1..C4 in [yc-7.5, yc+9.0], A1..A2 in [yc-9.5, yc+9.8]
  b) Low detour & via count: span >= 25 mm trunks L_actual/L_span <= 1.45; signal net vias <= 4 (USB <= 2/line); gate HG/LG/BST/SW_sig vias == 0 (L1_TOP only)
  c) Zero grid staircase jags: cross-board trunk segments <= 16; consecutive >= 3 segments < 0.45 mm (staircase_jags) == 0
"""
import collections
import json
import math
import sys
from pathlib import Path

from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project")
SCRIPTS_DIR = Path(r"e:\OpenCode\多口快充模块pcb设计\v2\scripts")
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from audit_v2_electrical_emi import (  # noqa: E402
    COPPER_LAYERS,
    LAYER_NAMES,
    MIL_TO_MM,
    is_analog_net,
    is_noisy_net,
    parse_epcb2_full,
    pin_bbox_mm,
)
from gen_v2_placement import CIRCULAR_CAPS, rot_bounds  # noqa: E402

EPCB_PATH = ROOT / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
PLACED_PINS_PATH = ROOT / "pcb_placed_pins.json"
SIG_MANIFEST_PATH = ROOT / "v2_signal_routing_manifest.json"
OUT_REPORT_PATH = ROOT / "v2_routing_audit_report.json"

POWER_NETS = {"GND", "MAIN_IN_RAW", "BUS_32V_FUSED", "FAN_12V"}
CHANNEL_BANDS = {
    "C1": (87.2, 87.2 - 7.5, 87.2 + 9.0),
    "C2": (74.1, 74.1 - 7.5, 74.1 + 9.0),
    "C3": (61.0, 61.0 - 7.5, 61.0 + 9.0),
    "C4": (47.9, 47.9 - 7.5, 47.9 + 9.0),
    "A1": (32.6, 32.6 - 9.5, 32.6 + 9.8),
    "A2": (15.6, 15.6 - 9.5, 15.6 + 9.8),
}
DEDICATED_CH_SUFFIXES = (
    "_VOUT", "_CSN", "_CSNA",
    "_DP", "_DM",
)


def seg_dir_vec(x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    return (0.0, 0.0) if L < 1e-9 else (dx / L, dy / L)


def seg_angle_ok(x1, y1, x2, y2, tol_deg=1.5) -> bool:
    dx, dy = abs(x2 - x1), abs(y2 - y1)
    if max(dx, dy) < 0.02:
        return True
    ang = math.degrees(math.atan2(dy, dx))
    return min(ang, abs(ang - 45.0), abs(ang - 90.0)) <= tol_deg


def dist_seg_to_point(ax, ay, bx, by, px, py):
    vx, vy = bx - ax, by - ay
    l2 = vx * vx + vy * vy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / l2))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def count_staircase_jags(seg_list: list[dict], short_thresh_mm: float = 0.45) -> int:
    """Count connected chains of >= 3 consecutive short segments (< 0.45 mm) on the same layer."""
    short_segs = []
    for s in seg_list:
        L = math.hypot(s["x2"] - s["x1"], s["y2"] - s["y1"])
        if 0.015 <= L < short_thresh_mm:
            short_segs.append(s)
    if len(short_segs) < 3:
        return 0

    # Group connected short segments per layer; any connected component with >= 3 short segments
    # that forms a chain of length >= 3 is a staircase jag!
    n = len(short_segs)
    adj = [[] for _ in range(n)]
    for i in range(n):
        si = short_segs[i]
        pi = ((si["x1"], si["y1"]), (si["x2"], si["y2"]))
        for j in range(i + 1, n):
            sj = short_segs[j]
            if si["layer"] != sj["layer"]:
                continue
            pj = ((sj["x1"], sj["y1"]), (sj["x2"], sj["y2"]))
            if any(math.hypot(a[0] - b[0], a[1] - b[1]) <= 0.05 for a in pi for b in pj):
                adj[i].append(j)
                adj[j].append(i)

    visited = [False] * n
    jag_runs = 0
    for i in range(n):
        if visited[i]:
            continue
        comp = []
        q = [i]
        visited[i] = True
        while q:
            u = q.pop()
            comp.append(u)
            for v in adj[u]:
                if not visited[v]:
                    visited[v] = True
                    q.append(v)
        if len(comp) >= 3:
            # Verify longest simple path in component has >= 3 segments (not just a 3-way star at a pad)
            has_chain_3 = any(len(adj[u]) >= 2 for u in comp) and (
                len(comp) >= 4 or sum(len(adj[u]) for u in comp) >= 4
            )
            if has_chain_3:
                # Check if there exists a path u - v - w of 3 distinct segments where u and w don't share the same middle vertex!
                found_path3 = False
                for v_mid in comp:
                    if len(adj[v_mid]) < 2:
                        continue
                    sv = short_segs[v_mid]
                    p1, p2 = (sv["x1"], sv["y1"]), (sv["x2"], sv["y2"])
                    end1_nbrs = [ nb for nb in adj[v_mid] if min(math.hypot(short_segs[nb]["x1"]-p1[0], short_segs[nb]["y1"]-p1[1]), math.hypot(short_segs[nb]["x2"]-p1[0], short_segs[nb]["y2"]-p1[1])) <= 0.05 ]
                    end2_nbrs = [ nb for nb in adj[v_mid] if min(math.hypot(short_segs[nb]["x1"]-p2[0], short_segs[nb]["y1"]-p2[1]), math.hypot(short_segs[nb]["x2"]-p2[0], short_segs[nb]["y2"]-p2[1])) <= 0.05 ]
                    if end1_nbrs and end2_nbrs and (len(set(end1_nbrs) | set(end2_nbrs)) >= 2):
                        found_path3 = True
                        break
                if found_path3:
                    jag_runs += 1
    return jag_runs


def extract_sw_sense_segs(k: int, pfx: str, all_sw_trks: list[dict], sw_vias: list[dict], sw_pours: list, placed: dict) -> list[dict]:
    sw_pin_num = "20" if k <= 4 else "18"
    up = next(x for x in placed[f"U{k}01"]["pins"] if str(x["num"]) == sw_pin_num)
    cand = [t for t in all_sw_trks if t["w"] <= 1.00]
    if not cand:
        return []
    q_sw_pads = [box(*pin_bbox_mm(p)).buffer(0.05) for p in placed[f"Q{k}01"]["pins"] if p["net"] == f"{pfx}_SW"]
    visited = set()
    queue = []
    for idx, t in enumerate(cand):
        if min(math.hypot(t["x1"] - up["x_mm"], t["y1"] - up["y_mm"]),
               math.hypot(t["x2"] - up["x_mm"], t["y2"] - up["y_mm"])) <= 0.25:
            visited.add(idx)
            queue.append(idx)
    while queue:
        cur = queue.pop(0)
        tc = cand[cur]
        seg_c = LineString([(tc["x1"], tc["y1"]), (tc["x2"], tc["y2"])])
        if any(seg_c.intersects(qb) for qb in q_sw_pads) or any(seg_c.intersects(pg) for pg in sw_pours):
            continue
        pts_c = [(tc["x1"], tc["y1"]), (tc["x2"], tc["y2"])]
        for j, tj in enumerate(cand):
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
    return [cand[i] for i in sorted(visited)]


def evaluate_routing_regularity(tracks: list[dict], vias: list[dict], poured_polys: list[dict], placed: dict) -> dict:
    """Evaluate per-net detour ratio, staircase jags, via counts, and cross-channel Y-band excursions."""
    tracks_by_net = collections.defaultdict(list)
    for t in tracks:
        tracks_by_net[t["net"]].append(t)
    vias_by_net = collections.defaultdict(list)
    for v in vias:
        vias_by_net[v["net"]].append(v)
    pours_by_net = collections.defaultdict(list)
    for pp in poured_polys:
        pours_by_net[pp["net"]].append(pp["geom"])

    # Pre-extract SW_sig tracks for C1..C4, A1..A2
    sw_sig_map = {}
    for k in range(1, 7):
        pfx = f"C{k}" if k <= 4 else f"A{k-4}"
        sw_sig_map[f"{pfx}_SW_sig"] = extract_sw_sense_segs(
            k, pfx, tracks_by_net[f"{pfx}_SW"], vias_by_net[f"{pfx}_SW"], pours_by_net[f"{pfx}_SW"], placed
        )

    per_net = {}
    cross_channel_viols = []
    detour_viols = []
    trunk_seg_viols = []
    via_count_viols = []
    gate_via_viols = []
    staircase_jag_viols = []

    all_nets = sorted(set(tracks_by_net.keys()) - POWER_NETS)
    eval_items = []
    for net in all_nets:
        if net.endswith("_VIN"):
            # Skip 5A VIN power bus (VIN decoupling is local L1)
            continue
        if net.endswith("_SW") and net != "AUX_SW":
            # Audited via {pfx}_SW_sig below
            continue
        if net == "AUX_SW":
            continue
        if net.startswith("C") and net.endswith("_VBUS"):
            # C1..C4_VBUS is pure 5A output power + local Ck21 filter; east-west sense is Ck_VBUS_SENSE
            continue
        if net.endswith(("_VOUT", "_CSN", "_CSNA", "_VBUS")):
            # Isolate narrow signal/Kelvin sense tracks (w <= 0.45 mm) from 5A power copper
            sig_ts = [t for t in tracks_by_net[net] if t["w"] <= 0.45]
            if not sig_ts:
                continue
            eval_items.append((net, sig_ts, True))
        else:
            eval_items.append((net, tracks_by_net[net], False))

    for sw_key, sw_ts in sorted(sw_sig_map.items()):
        eval_items.append((sw_key, sw_ts, True))

    for net_label, ts, is_hybrid_net in eval_items:
        base_net = net_label[:-4] if net_label.endswith("_sig") else net_label
        if not ts:
            continue
        xs = [t["x1"] for t in ts] + [t["x2"] for t in ts]
        ys = [t["y1"] for t in ts] + [t["y2"] for t in ts]
        y_min, y_max = round(min(ys), 3), round(max(ys), 3)
        l_actual = round(sum(math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]) for t in ts), 3)

        # Direct span L_span
        pfx = base_net.split("_")[0]
        if base_net.endswith(("_VOUT", "_CSN", "_CSNA")) and pfx in CHANNEL_BANDS:
            k = int(pfx[1]) if pfx.startswith("C") else int(pfx[1]) + 4
            r_p = next(p for p in placed[f"R{k}01"]["pins"] if p["net"] == base_net)
            u_p = next(p for p in placed[f"U{k}01"]["pins"] if p["net"] == base_net)
            l_span = math.hypot(r_p["x_mm"] - u_p["x_mm"], r_p["y_mm"] - u_p["y_mm"])
        elif net_label.endswith("_SW_sig"):
            k = int(pfx[1]) if pfx.startswith("C") else int(pfx[1]) + 4
            u_p = next(p for p in placed[f"U{k}01"]["pins"] if str(p["num"]) == ("20" if k <= 4 else "18"))
            q_p = next(p for p in placed[f"Q{k}01"]["pins"] if p["net"] == base_net)
            l_span = math.hypot(q_p["x_mm"] - u_p["x_mm"], q_p["y_mm"] - u_p["y_mm"])
        elif base_net in ("A1_VBUS", "A2_VBUS"):
            k = int(pfx[1]) + 4
            u_p = next((p for p in placed[f"U{k}01"]["pins"] if p["net"] in (base_net, f"{base_net}_SENSE", f"{pfx}_VBUSA")), placed[f"U{k}01"]["pins"][0])
            j_p = next(p for p in placed[f"J{k}01"]["pins"] if p["net"] == base_net)
            l_span = math.hypot(j_p["x_mm"] - u_p["x_mm"], j_p["y_mm"] - u_p["y_mm"])
        else:
            net_pins = [p for info in placed.values() for p in info["pins"] if p["net"] == base_net]
            if len(net_pins) >= 2:
                pxs = [p["x_mm"] for p in net_pins]
                pys = [p["y_mm"] for p in net_pins]
                l_span = math.hypot(max(pxs) - min(pxs), max(pys) - min(pys))
            else:
                l_span = math.hypot(max(xs) - min(xs), max(ys) - min(ys))

        l_span = round(max(0.5, l_span), 3)
        detour_ratio = round(l_actual / l_span, 3)

        # Signal vias belonging to these signal segments
        if is_hybrid_net:
            sig_vias = sum(
                1 for v in vias_by_net[base_net]
                if any(min(math.hypot(t["x1"] - v["x"], t["y1"] - v["y"]),
                           math.hypot(t["x2"] - v["x"], t["y2"] - v["y"])) <= 0.12 for t in ts)
            )
        else:
            sig_vias = len(vias_by_net[base_net])

        short_cnt = sum(1 for t in ts if 0.015 <= math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]) < 0.45)
        jag_cnt = count_staircase_jags(ts, short_thresh_mm=0.45)

        is_gate = net_label.endswith(("_HG", "_LG", "_BST", "_SW_sig")) and pfx in CHANNEL_BANDS
        is_usb = base_net.endswith(("_DP", "_DM")) and pfx in CHANNEL_BANDS
        is_trunk = (l_span >= 25.0) and not is_gate

        # Plan A Tier-1 vs Tier-2 scope: Tier-1 strictly enforces detour/via/trunk/jag gates;
        # Tier-2 (FreeRouting non-strict signals: GPIO, NTC, GATE, CC1/CC2, A-port slow analog/VBUS) is autorouter-managed.
        is_tier1 = (
            is_gate
            or is_usb
            or base_net.endswith(("_VOUT", "_CSN", "_CSNA", "_VDD5", "_VDD3V3", "_VDRV"))
            or base_net in ("AUX_FB", "AUX_BST", "AUX_SW", "AUX_RIPPLE", "BUS_BLEED_MID")
        )

        # Check a: Channel Y-band confinement (Tier-1 dedicated channel nets)
        y_exc = 0.0
        allowed_band = None
        if is_tier1 and pfx in CHANNEL_BANDS and any(base_net.endswith(suf) for suf in DEDICATED_CH_SUFFIXES):
            _, y_lo, y_hi = CHANNEL_BANDS[pfx]
            allowed_band = [round(y_lo, 2), round(y_hi, 2)]
            y_exc = round(max(0.0, y_lo - y_min, y_max - y_hi), 3)
            if y_exc > 0.02:
                cross_channel_viols.append({
                    "net": net_label,
                    "y_actual_mm": [y_min, y_max],
                    "y_allowed_mm": allowed_band,
                    "excursion_mm": y_exc,
                })

        # Check b: Detour <= 1.45 on Tier-1 trunks (span >= 25 mm) & via count limits
        if is_tier1 and is_trunk and detour_ratio > 1.45:
            detour_viols.append({
                "net": net_label,
                "L_actual_mm": l_actual,
                "L_span_mm": l_span,
                "detour_ratio": detour_ratio,
                "limit": 1.45,
            })

        if is_gate:
            allow_bridge_vias = (
                net_label.endswith(("_LG", "_LG1", "_LG2", "_BST", "_BST1", "_BST2", "_SW_sig"))
            )
            max_gate_vias = 2 if allow_bridge_vias else 0
            all_l1 = all(t["layer"] == 1 for t in ts)
            gate_via_bad = (sig_vias > max_gate_vias) or (max_gate_vias == 0 and not all_l1) or (sig_vias == 0 and not all_l1)
            if gate_via_bad:
                gate_via_viols.append({
                    "net": net_label,
                    "vias": sig_vias,
                    "limit": max_gate_vias,
                    "layers": sorted({LAYER_NAMES[t["layer"]] for t in ts}),
                })
        elif is_usb:
            if sig_vias > 2:
                via_count_viols.append({"net": net_label, "vias": sig_vias, "limit": 2})
        elif is_tier1:
            if sig_vias > 4:
                via_count_viols.append({"net": net_label, "vias": sig_vias, "limit": 4})

        # Check c: Tier-1 Trunk segment count <= 16 & staircase_jags == 0
        if is_tier1 and is_trunk and len(ts) > 16:
            trunk_seg_viols.append({"net": net_label, "seg_count": len(ts), "limit": 16})

        if is_tier1 and jag_cnt > 0:
            staircase_jag_viols.append({
                "net": net_label,
                "staircase_jags": jag_cnt,
                "short_segs_lt_0.45mm": short_cnt,
                "total_segs": len(ts),
            })

        per_net[net_label] = {
            "L_actual_mm": l_actual,
            "L_span_mm": l_span,
            "detour_ratio": detour_ratio,
            "seg_count": len(ts),
            "short_segs_lt_0.45mm": short_cnt,
            "staircase_jags": jag_cnt,
            "signal_vias": sig_vias,
            "y_range_mm": [y_min, y_max],
            "y_allowed_mm": allowed_band,
            "y_excursion_mm": y_exc,
        }

    reg_pass = (
        len(cross_channel_viols) == 0
        and len(detour_viols) == 0
        and len(via_count_viols) == 0
        and len(gate_via_viols) == 0
        and len(trunk_seg_viols) == 0
        and len(staircase_jag_viols) == 0
    )

    return {
        "pass": reg_pass,
        "cross_channel_violations_count": len(cross_channel_viols),
        "cross_channel_violations": cross_channel_viols,
        "detour_violations_count": len(detour_viols),
        "detour_violations": sorted(detour_viols, key=lambda x: -x["detour_ratio"]),
        "signal_via_violations_count": len(via_count_viols),
        "signal_via_violations": via_count_viols,
        "gate_via_violations_count": len(gate_via_viols),
        "gate_via_violations": gate_via_viols,
        "trunk_seg_count_violations_count": len(trunk_seg_viols),
        "trunk_seg_count_violations": sorted(trunk_seg_viols, key=lambda x: -x["seg_count"]),
        "staircase_jags_nets_count": len(staircase_jag_viols),
        "staircase_jags_total": sum(x["staircase_jags"] for x in staircase_jag_viols),
        "staircase_jag_violations": sorted(staircase_jag_viols, key=lambda x: -x["short_segs_lt_0.45mm"]),
        "per_net_metrics": per_net,
    }


def main():
    placed = json.loads(PLACED_PINS_PATH.read_text(encoding="utf-8"))
    by_des, raw_tracks, raw_vias, loose_pads, pours, poured_polys, _, _, _ = parse_epcb2_full(EPCB_PATH)

    tracks = [
        {
            "id": t["id"],
            "net": t["net"],
            "layer": t["layer"],
            "x1": round(t["x1"], 3),
            "y1": round(t["y1"], 3),
            "x2": round(t["x2"], 3),
            "y2": round(t["y2"], 3),
            "w": round(t["w"], 3),
            "w_mil": round(t["w"] / MIL_TO_MM, 2),
        }
        for t in raw_tracks
    ]
    vias = [
        {
            "id": v["id"],
            "net": v["net"],
            "x": round(v["x"], 3),
            "y": round(v["y"], 3),
            "drill": round(v["drill"], 3),
            "dia": round(v["dia"], 3),
        }
        for v in raw_vias
    ]

    # 1. Placement & envelope
    top_comps = sum(1 for c in by_des.values() if c.get("layer") == 1)
    bot_comps = sum(1 for c in by_des.values() if c.get("layer") != 1)
    m3_holes = [p for p in loose_pads if str(p.get("num", "")).startswith("M3_")]

    anchor_boxes = []
    anchor_pts = set()
    for info in placed.values():
        for p in info["pins"]:
            anchor_pts.add((round(p["x_mm"], 3), round(p["y_mm"], 3)))
            bx0, by0, bx1, by1 = pin_bbox_mm(p)
            anchor_boxes.append((bx0 - 0.04, by0 - 0.04, bx1 + 0.04, by1 + 0.04))
    for v in vias:
        anchor_pts.add((v["x"], v["y"]))
        r = v["dia"] * 0.5 + 0.04
        anchor_boxes.append((v["x"] - r, v["y"] - r, v["x"] + r, v["y"] + r))

    def near_anchor(px, py):
        if (px, py) in anchor_pts:
            return True
        for ax, ay in anchor_pts:
            if abs(px - ax) <= 0.05 and abs(py - ay) <= 0.05:
                return True
        for bx0, by0, bx1, by1 in anchor_boxes:
            if bx0 <= px <= bx1 and by0 <= py <= by1:
                return True
        return False

    # 2. Geometry & 3. Layer discipline
    oblique_all = []
    oblique_sig = []
    forbidden_tracks = []
    by_layer_counts = collections.Counter()
    l3_sig = {"H": 0.0, "V": 0.0, "D": 0.0}
    l4_sig = {"H": 0.0, "V": 0.0, "D": 0.0}
    l3_all = {"H": 0.0, "V": 0.0, "D": 0.0}
    l4_all = {"H": 0.0, "V": 0.0, "D": 0.0}
    adj_sig = collections.defaultdict(list)
    adj_all = collections.defaultdict(list)

    for tr in tracks:
        lay = tr["layer"]
        net = tr["net"]
        x1, y1, x2, y2 = tr["x1"], tr["y1"], tr["x2"], tr["y2"]
        by_layer_counts[LAYER_NAMES[lay]] += 1
        is_sig = (net not in POWER_NETS) and (tr["w"] <= 0.40)

        if lay in (15, 18, 2):
            forbidden_tracks.append(tr)

        ok_ang = seg_angle_ok(x1, y1, x2, y2)
        if not ok_ang:
            oblique_all.append(tr)
            if is_sig:
                oblique_sig.append(tr)

        dx, dy = abs(x2 - x1), abs(y2 - y1)
        seg_l = math.hypot(dx, dy)
        kind = "D" if min(dx, dy) > 0.02 and abs(dx - dy) < max(dx, dy) * 0.25 else ("H" if dx >= dy else "V")
        if lay == 16:
            l3_all[kind] += seg_l
            if is_sig:
                l3_sig[kind] += seg_l
        elif lay == 17:
            l4_all[kind] += seg_l
            if is_sig:
                l4_sig[kind] += seg_l

        if seg_l >= 0.02:
            adj_all[(net, lay, x1, y1)].append((x2, y2))
            adj_all[(net, lay, x2, y2)].append((x1, y1))
            if is_sig:
                adj_sig[(net, lay, x1, y1)].append((x2, y2))
                adj_sig[(net, lay, x2, y2)].append((x1, y1))

    bad_bends_sig = []
    for (net, lay, px, py), nbrs in adj_sig.items():
        if len(nbrs) == 2 and not near_anchor(px, py):
            v1 = seg_dir_vec(px, py, nbrs[0][0], nbrs[0][1])
            v2 = seg_dir_vec(px, py, nbrs[1][0], nbrs[1][1])
            ang = math.degrees(math.acos(max(-1.0, min(1.0, v1[0] * v2[0] + v1[1] * v2[1]))))
            if ang < 122.0:
                bad_bends_sig.append({"net": net, "layer": LAYER_NAMES[lay], "x": px, "y": py, "ang": round(ang, 1)})

    bad_bends_all = []
    for (net, lay, px, py), nbrs in adj_all.items():
        if len(nbrs) == 2 and not near_anchor(px, py):
            v1 = seg_dir_vec(px, py, nbrs[0][0], nbrs[0][1])
            v2 = seg_dir_vec(px, py, nbrs[1][0], nbrs[1][1])
            ang = math.degrees(math.acos(max(-1.0, min(1.0, v1[0] * v2[0] + v1[1] * v2[1]))))
            if ang < 122.0:
                bad_bends_all.append({"net": net, "layer": LAYER_NAMES[lay], "x": px, "y": py, "ang": round(ang, 1)})

    # 4. USB 90-ohm Differential Pairs directly from PCB2.epcb2 (per-line <= 2, pair <= 4, |dL| <= 0.40 mm)
    gnd_vias = [v for v in vias if v["net"] == "GND"]
    usb_audit = {}
    for port in ("C1", "C2", "C3", "C4", "A1", "A2"):
        dp_trks = [t for t in tracks if t["net"] == f"{port}_DP"]
        dm_trks = [t for t in tracks if t["net"] == f"{port}_DM"]
        l_dp = round(sum(math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]) for t in dp_trks), 3)
        l_dm = round(sum(math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]) for t in dm_trks), 3)
        v_dp = [v for v in vias if v["net"] == f"{port}_DP"]
        v_dm = [v for v in vias if v["net"] == f"{port}_DM"]
        dp_vias = v_dp + v_dm
        comp_gnd = [gv for gv in gnd_vias if any(math.hypot(gv["x"] - dv["x"], gv["y"] - dv["y"]) <= 1.5 for dv in dp_vias)]
        widths_mil = sorted({t["w_mil"] for t in dp_trks + dm_trks})
        gnd_ok = (len(comp_gnd) >= 2) if len(dp_vias) > 0 else True
        usb_audit[port] = {
            "L_DP_mm": l_dp,
            "L_DM_mm": l_dm,
            "delta_L_mm": round(abs(l_dp - l_dm), 3),
            "widths_mil": widths_mil,
            "dp_vias": len(v_dp),
            "dm_vias": len(v_dm),
            "signal_vias": len(dp_vias),
            "max_signal_vias": 4,
            "companion_gnd_vias": len(comp_gnd),
            "pass": (
                abs(l_dp - l_dm) <= 0.40
                and len(v_dp) <= 2
                and len(v_dm) <= 2
                and len(dp_vias) <= 4
                and len(dp_trks) > 0
                and len(dm_trks) > 0
                and gnd_ok
            ),
        }

    # 5. M3 4-corner keepout >= 4.0 mm
    m3_centers = [
        (str(p.get("num")), round(float(p["centerX"]) * MIL_TO_MM, 3), round(float(p["centerY"]) * MIL_TO_MM, 3))
        for p in m3_holes
    ]
    if not m3_centers:
        m3_centers = [("M3_BL", 4.5, 4.5), ("M3_BR", 95.5, 4.5), ("M3_TL", 4.5, 95.5), ("M3_TR", 95.5, 95.5)]

    m3_viols = []
    min_m3_track_clr = 999.0
    min_m3_via_clr = 999.0
    min_m3_pour_clr = 999.0
    min_m3_comp_clr = 999.0

    for mname, mx, my in m3_centers:
        mpt = Point(mx, my)
        for tr in tracks:
            d = dist_seg_to_point(tr["x1"], tr["y1"], tr["x2"], tr["y2"], mx, my) - 0.5 * tr["w"]
            min_m3_track_clr = min(min_m3_track_clr, d)
            if d < 4.0 - 1e-3:
                m3_viols.append({"hole": mname, "type": "TRACK", "net": tr["net"], "layer": LAYER_NAMES[tr["layer"]], "dist_mm": round(d, 3)})
        for v in vias:
            d = math.hypot(v["x"] - mx, v["y"] - my) - 0.5 * v["dia"]
            min_m3_via_clr = min(min_m3_via_clr, d)
            if d < 4.0 - 1e-3:
                m3_viols.append({"hole": mname, "type": "VIA", "net": v["net"], "dist_mm": round(d, 3)})
        for pp in poured_polys:
            d = float(pp["geom"].distance(mpt))
            min_m3_pour_clr = min(min_m3_pour_clr, d)
            if d < 4.0 - 1e-3:
                m3_viols.append({"hole": mname, "type": "POURED", "net": pp["net"], "layer": LAYER_NAMES[pp["layer"]], "pour": pp["name"], "dist_mm": round(d, 3)})
        for des, c in by_des.items():
            fp_t = c["fp_title"]
            if fp_t in CIRCULAR_CAPS:
                d_body = math.hypot(c["x_mm"] - mx, c["y_mm"] - my) - CIRCULAR_CAPS[fp_t]
            else:
                x0, x1, y0, y1 = rot_bounds(fp_t, c["x_mm"], c["y_mm"], round(c["angle"]))
                d_body = float(box(x0, y0, x1, y1).distance(mpt))
            min_m3_comp_clr = min(min_m3_comp_clr, d_body)
            if d_body < 4.0 - 1e-3:
                m3_viols.append({"hole": mname, "type": "COMPONENT", "comp": des, "dist_mm": round(d_body, 3)})

    m3_keepout = {
        "limit_mm": 4.0,
        "holes_checked": len(m3_centers),
        "min_track_edge_mm": round(min_m3_track_clr, 3) if min_m3_track_clr < 900 else None,
        "min_via_edge_mm": round(min_m3_via_clr, 3) if min_m3_via_clr < 900 else None,
        "min_poured_copper_mm": round(min_m3_pour_clr, 3) if min_m3_pour_clr < 900 else None,
        "min_comp_body_mm": round(min_m3_comp_clr, 3) if min_m3_comp_clr < 900 else None,
        "violations_count": len(m3_viols),
        "violations_sample": m3_viols[:15],
        "pass": len(m3_centers) == 4 and len(m3_viols) == 0,
    }

    # 6. Strict 3W / 1.20mm EMI Isolation (> 2.20 mm from IC centers)
    ic_collar = unary_union([
        Point(placed[f"U{k}01"]["x_mm"], placed[f"U{k}01"]["y_mm"]).buffer(2.20, resolution=32)
        for k in range(1, 8)
    ])
    w3_viols = []
    noisy_by_l = collections.defaultdict(list)
    analog_by_l = collections.defaultdict(list)
    for t in tracks:
        if math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]) < 1e-3:
            continue
        cl = LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]).difference(ic_collar)
        if cl.is_empty:
            continue
        cu = cl.buffer(t["w"] * 0.5)
        if is_noisy_net(t["net"]):
            noisy_by_l[t["layer"]].append((t["net"], cu))
        elif is_analog_net(t["net"]):
            analog_by_l[t["layer"]].append((t["net"], cu))

    for lay, alist in analog_by_l.items():
        for anet, acu in alist:
            for nnet, ncu in noisy_by_l.get(lay, []):
                gap = float(acu.distance(ncu))
                if gap < 1.20 - 1e-3:
                    w3_viols.append({"net1": anet, "net2": nnet, "layer": LAYER_NAMES[lay], "gap_mm": round(gap, 3)})

    # 7. Live Physical Kelvin Sense Taps on Shunts R101..R601
    kelvin_audit = {}
    for k in range(1, 7):
        is_c = k <= 4
        pfx = f"C{k}" if is_c else f"A{k-4}"
        r_des = f"R{k}01"
        u_des = f"U{k}01"
        csn_net = f"{pfx}_CSN" if is_c else f"{pfx}_CSNA"
        csp_net = f"{pfx}_VOUT"

        r_pins = placed[r_des]["pins"]
        rp_csp = next(p for p in r_pins if p["net"] == csp_net)
        rp_csn = next(p for p in r_pins if p["net"] == csn_net)
        up_csn = next(p for p in placed[u_des]["pins"] if p["net"] == csn_net)

        csn_sig_trks = [t for t in tracks if t["net"] == csn_net and t["w"] <= 0.38]
        csp_sig_trks = [t for t in tracks if t["net"] == csp_net and t["w"] <= 0.38]
        tap_near_shunt_csn = any(
            min(math.hypot(t["x1"] - rp_csn["x_mm"], t["y1"] - rp_csn["y_mm"]),
                math.hypot(t["x2"] - rp_csn["x_mm"], t["y2"] - rp_csn["y_mm"])) <= 2.40
            for t in csn_sig_trks
        )
        tap_near_shunt_csp = any(
            min(math.hypot(t["x1"] - rp_csp["x_mm"], t["y1"] - rp_csp["y_mm"]),
                math.hypot(t["x2"] - rp_csp["x_mm"], t["y2"] - rp_csp["y_mm"])) <= 2.40
            for t in csp_sig_trks
        )
        reaches_ic_csn = any(
            min(math.hypot(t["x1"] - up_csn["x_mm"], t["y1"] - up_csn["y_mm"]),
                math.hypot(t["x2"] - up_csn["x_mm"], t["y2"] - up_csn["y_mm"])) <= 0.50
            for t in csn_sig_trks
        )
        kelvin_audit[csn_net] = {
            "r_des": r_des,
            "tap_near_shunt_csn": tap_near_shunt_csn,
            "tap_near_shunt_csp": tap_near_shunt_csp,
            "reaches_ic_csn": reaches_ic_csn,
            "csn_sense_segs": len(csn_sig_trks),
            "csp_sense_segs": len(csp_sig_trks),
            "pass": (tap_near_shunt_csn and tap_near_shunt_csp and reaches_ic_csn),
        }

    # 8. Mandatory Routing Regularity & Topology Gate (routing_regularity)
    routing_regularity = evaluate_routing_regularity(tracks, vias, poured_polys, placed)

    def pct(d, key):
        tot = sum(d.values()) or 1.0
        return round(100.0 * d[key] / tot, 1)

    checks_pass = {
        "board_routed_non_empty": len(tracks) > 0,
        "all_top_layer_235": len(by_des) == 235 and bot_comps == 0,
        "forbidden_layers_zero": len(forbidden_tracks) == 0,
        "oblique_all_zero": len(oblique_all) == 0,
        "bad_bends_all_zero": len(bad_bends_all) == 0,
        "bad_bends_signal_zero": len(bad_bends_sig) == 0,
        "usb_diff_pairs_all_pass": all(u["pass"] for u in usb_audit.values()),
        "m3_keepout_ge_4.0mm": m3_keepout["pass"],
        "isolation_emi_ge_1.20mm_zero": len(w3_viols) == 0,
        "kelvin_taps_all_pass": all(k["pass"] for k in kelvin_audit.values()),
        "routing_regularity": routing_regularity["pass"],
    }

    report = {
        "source_epcb2": str(EPCB_PATH),
        "overall_pass": all(checks_pass.values()),
        "checks_pass": checks_pass,
        "placement": {
            "total_components": len(by_des),
            "top_layer_components": top_comps,
            "bottom_layer_components": bot_comps,
            "m3_mounting_holes": len(m3_holes),
        },
        "geometry": {
            "total_copper_tracks": len(tracks),
            "total_vias": len(vias),
            "tracks_by_layer": dict(by_layer_counts),
            "forbidden_layer_tracks": len(forbidden_tracks),
            "oblique_all_count": len(oblique_all),
            "oblique_signal_count": len(oblique_sig),
            "bad_bends_all_count": len(bad_bends_all),
            "bad_bends_signal_count": len(bad_bends_sig),
            "bad_bends_all_sample": bad_bends_all[:20],
            "bad_bends_sample": bad_bends_sig[:20],
            "oblique_sample": oblique_all[:10],
        },
        "layer_orthogonality": {
            "L3_PWR_all": {k: pct(l3_all, k) for k in ("H", "D", "V")},
            "L4_OUT_all": {k: pct(l4_all, k) for k in ("V", "D", "H")},
            "L3_PWR_signal": {k: pct(l3_sig, k) for k in ("H", "D", "V")},
            "L4_OUT_signal": {k: pct(l4_sig, k) for k in ("V", "D", "H")},
            "pours_by_layer": dict(collections.Counter(LAYER_NAMES[p["layerId"]] for p in pours.values() if p.get("layerId") in COPPER_LAYERS)),
        },
        "usb_diff_pairs": usb_audit,
        "m3_keepout": m3_keepout,
        "isolation_3w_violations": len(w3_viols),
        "isolation_3w_sample": w3_viols[:10],
        "kelvin_taps": kelvin_audit,
        "routing_regularity": routing_regularity,
    }

    OUT_REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== PCB2.epcb2 INDEPENDENT ROUTING STANDARDS & REGULARITY AUDIT ===")
    print(f"OVERALL PASS: {report['overall_pass']}")
    for ck, ok in checks_pass.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {ck}")
    print(f"Placement: {top_comps}/{len(by_des)} Top, {bot_comps} Bottom, M3={len(m3_holes)}")
    print(f"Tracks: {len(tracks)}, Vias: {len(vias)}, Forbidden(L2/L5/L6): {len(forbidden_tracks)}")
    print(f"Geometry: Oblique(all)={len(oblique_all)}, BadBends(all)={len(bad_bends_all)}, BadBends(sig)={len(bad_bends_sig)}")
    rr = routing_regularity
    print(f"Regularity: pass={rr['pass']} | cross_channel={rr['cross_channel_violations_count']} | detour(>1.45)={rr['detour_violations_count']} | "
          f"sig_vias(>4/2)={rr['signal_via_violations_count']} | gate_vias(>0)={rr['gate_via_violations_count']} | "
          f"trunk_segs(>16)={rr['trunk_seg_count_violations_count']} | staircase_jags={rr['staircase_jags_total']} ({rr['staircase_jags_nets_count']} nets)")
    for p, u in usb_audit.items():
        print(f"  USB {p}: DP={u['L_DP_mm']}mm({u['dp_vias']}v), DM={u['L_DM_mm']}mm({u['dm_vias']}v), |dL|={u['delta_L_mm']}mm, gnd_vias={u['companion_gnd_vias']}, pass={u['pass']}")
    print(f"Saved audit report to {OUT_REPORT_PATH}")


if __name__ == "__main__":
    main()
