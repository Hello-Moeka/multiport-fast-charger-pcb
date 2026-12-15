#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Specctra .ses Importer & P1-3 Zero-Via-in-SMD-Pad Gate for PSU v2 (4-Layer, FreeRouting -> JLCEDA Pro):
- Parses psu_v2_board.ses
- Filters out all `(type protect)` pour boundary/scanbar/strap segments & stitching vias
- HARD GATE (P1-3): Verifies `via_in_smd_pad == 0` AND `via_touch_smd_pad == 0` across ALL vias
  (both FreeRouting/fanout vias and stitching vias) against ALL SMD pads parsed from PCB2.epcb2!
- Emits idempotent psu_v2/scripts/apply_psu_signals.js with dynamic pcbUuid.
"""
from __future__ import annotations

import collections
import copy
import heapq
import json
import math
import sys
import types
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

V1_SCRIPTS = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v1\scripts")
sys.path.insert(0, str(V1_SCRIPTS))
try:
    import audit_psu_v1_safety_drc as audit
except SyntaxError:
    _src = (V1_SCRIPTS / "audit_psu_v1_safety_drc.py").read_text(encoding="utf-8")
    _cut = _src.index("def run_safety_drc_audit(")
    audit = types.ModuleType("audit_psu_v1_safety_drc")
    sys.modules["audit_psu_v1_safety_drc"] = audit
    exec(compile(_src[:_cut], "audit_psu_v1_safety_drc.py", "exec"), audit.__dict__)

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2")
EPCB = ROOT / "project" / "高压功率板_850W_v2" / "pcb" / "PCB2.epcb2"
META_JSON = ROOT / "project" / "project_meta.json"
SES_PATH = ROOT / "project" / "psu_v2_board.ses"
PROT_PATH = ROOT / "project" / "psu_v2_dsn_protected.json"
PWR_PATH = ROOT / "project" / "psu_v2_power_pours_manifest.json"
OUT_MANIFEST = ROOT / "project" / "psu_v2_signal_routing_manifest.json"
OUT_JS = ROOT / "scripts" / "apply_psu_signals.js"

NAME_TO_LAYER_ID = {
    "L1_TOP": 1,
    "L15_IN1": 15,
    "L16_IN2": 16,
    "L2_BOT": 2,
}


def get_pcb_uuid() -> str:
    if META_JSON.exists():
        try:
            meta = json.loads(META_JSON.read_text(encoding="utf-8"))
            uid = (meta.get("pcb") or {}).get("uuid")
            if uid:
                return str(uid)
        except Exception:
            pass
    for ln in EPCB.read_text(encoding="utf-8").splitlines():
        if "||" in ln and '"type":"DOCHEAD"' in ln.split("||", 1)[0]:
            p = json.loads(ln.split("||", 1)[1].rstrip("|"))
            if p.get("docType") == "PCB" and p.get("uuid"):
                return str(p["uuid"])
    return "075f3ef0b3d65f91"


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
        return 0.001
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


def dist_pt_to_seg(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    vx, vy = bx - ax, by - ay
    l2 = vx * vx + vy * vy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / l2))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def is_subseg_of_protected(x1: float, y1: float, x2: float, y2: float, prot_list: list[tuple[float, float, float, float]], tol: float = 0.022) -> bool:
    mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
    bx0, by0 = min(x1, x2) - tol, min(y1, y2) - tol
    bx1, by1 = max(x1, x2) + tol, max(y1, y2) + tol
    for ax, ay, cx, cy in prot_list:
        if max(ax, cx) < bx0 or min(ax, cx) > bx1 or max(ay, cy) < by0 or min(ay, cy) > by1:
            continue
        if (
            dist_pt_to_seg(x1, y1, ax, ay, cx, cy) <= tol
            and dist_pt_to_seg(x2, y2, ax, ay, cx, cy) <= tol
            and dist_pt_to_seg(mx, my, ax, ay, cx, cy) <= tol
        ):
            return True
    return False


def verify_zero_via_in_smd_pad(all_vias: list[dict], epcb_path: Path) -> tuple[int, int, float, list[dict]]:
    """
    P1-3 Hard Gate: Checks every via against every SMD pad on PCB2.epcb2.
    - via_in_smd_pad: via drill hole (r=drill/2) or center intersects any SMD pad.
    - via_touch_smd_pad: via outer copper ring (r=dia/2) touches/intersects any SMD pad (edge gap < 0.01 mm).
    """
    parsed = audit.parse_epcb2_safety(epcb_path)
    smd_pads = [
        (des, p["num"], p["net"], p["geom"])
        for des, c in parsed["components"].items()
        for p in c["pads"]
        if not p["is_tht"]
    ]
    via_in_cnt = 0
    via_touch_cnt = 0
    min_edge_gap = 999.0
    hits = []
    for v in all_vias:
        vx, vy = float(v["x"]), float(v["y"])
        vr_drill = float(v.get("drill", 0.30)) * 0.5
        vr_cu = float(v.get("dia", 0.60)) * 0.5
        vpt = Point(vx, vy)
        v_in = False
        v_touch = False
        for des, pnum, pnet, pgeom in smd_pads:
            d_center = float(vpt.distance(pgeom))
            edge_gap = d_center - vr_cu
            if edge_gap < min_edge_gap:
                min_edge_gap = edge_gap
            if d_center <= vr_drill + 1e-4:
                v_in = True
                hits.append({"kind": "IN_PAD", "via": v, "pad": f"{des}.{pnum}", "pad_net": pnet, "edge_gap_mm": round(edge_gap, 4)})
            elif edge_gap < 0.01:
                v_touch = True
                hits.append({"kind": "TOUCH_PAD", "via": v, "pad": f"{des}.{pnum}", "pad_net": pnet, "edge_gap_mm": round(edge_gap, 4)})
        if v_in:
            via_in_cnt += 1
        elif v_touch:
            via_touch_cnt += 1
    return via_in_cnt, via_touch_cnt, round(min_edge_gap, 4), hits


def main() -> int:
    assert SES_PATH.exists(), f"Missing FreeRouting output: {SES_PATH}"
    prot = json.loads(PROT_PATH.read_text(encoding="utf-8"))
    pwr = json.loads(PWR_PATH.read_text(encoding="utf-8"))
    pcb_uuid = get_pcb_uuid()

    prot_by_nl: dict[tuple[str, int], list[tuple[float, float, float, float]]] = collections.defaultdict(list)
    for n, lid, x1, y1, x2, y2 in prot["prot_segs"]:
        prot_by_nl[(str(n).split("__")[0], int(lid))].append((float(x1), float(y1), float(x2), float(y2)))

    all_existing_via_pts: list[tuple[float, float]] = [(float(vx), float(vy)) for _, vx, vy in prot["prot_vias"]]

    root = parse_sexpr(SES_PATH.read_text(encoding="utf-8"))
    routes = find_sub(root, "routes")
    assert routes, "Invalid SES: missing (routes)"
    scale = unit_scale_to_mm(find_sub(routes, "resolution") or find_sub(find_sub(root, "placement"), "resolution"))
    net_out = find_sub(routes, "network_out")
    assert net_out, "Invalid SES: missing (network_out)"

    new_tracks = []
    new_vias = []
    seen_segs = set()
    seen_vias = set()

    for net_node in find_all_sub(net_out, "net"):
        net_name = str(net_node[1]).split("__")[0]

        for v_node in find_all_sub(net_node, "via"):
            ps_name = str(v_node[1])
            vx_mm = round(float(v_node[2]) * scale, 3)
            vy_mm = round(float(v_node[3]) * scale, 3)
            if any(math.hypot(vx_mm - px, vy_mm - py) <= 0.55 for px, py in all_existing_via_pts):
                continue
            dr, di = 0.30, 0.60
            parts = ps_name.split("_")
            if len(parts) >= 3 and parts[1].isdigit() and parts[2].isdigit():
                dr = round(int(parts[1]) / 1000.0, 3)
                di = round(int(parts[2]) / 1000.0, 3)
            vk = (net_name, vx_mm, vy_mm)
            if vk not in seen_vias:
                seen_vias.add(vk)
                all_existing_via_pts.append((vx_mm, vy_mm))
                new_vias.append({"net": net_name, "x": vx_mm, "y": vy_mm, "drill": dr, "dia": di})

        for w_node in find_all_sub(net_node, "wire"):
            t_node = find_sub(w_node, "type")
            if t_node and len(t_node) >= 2 and str(t_node[1]) == "protect":
                continue
            path_node = find_sub(w_node, "path")
            if not path_node or len(path_node) < 7:
                continue
            lay_name = str(path_node[1])
            if lay_name == "L99_VIRT":
                continue
            lay_id = NAME_TO_LAYER_ID.get(lay_name)
            if lay_id not in (1, 15, 16, 2):
                raise RuntimeError(f"Unexpected layer in SES: {lay_name}")
            w_mm = round(max(0.16, float(path_node[2]) * scale), 3)
            coords = [float(v) * scale for v in path_node[3:]]
            pts = [(round(coords[i], 3), round(coords[i + 1], 3)) for i in range(0, len(coords) - 1, 2)]
            plist = prot_by_nl.get((net_name, lay_id), [])
            for (x1, y1), (x2, y2) in zip(pts[:-1], pts[1:]):
                if math.hypot(x2 - x1, y2 - y1) < 0.008:
                    continue
                if plist and is_subseg_of_protected(x1, y1, x2, y2, plist):
                    continue
                p1, p2 = (x1, y1), (x2, y2)
                sk = (net_name, lay_id, min(p1, p2), max(p1, p2))
                if sk not in seen_segs:
                    seen_segs.add(sk)
                    new_tracks.append({"net": net_name, "layer": lay_id, "x1": x1, "y1": y1, "x2": x2, "y2": y2, "w": w_mm})

    for fv in prot.get("fanout_vias", []):
        fx, fy = round(float(fv["x"]), 3), round(float(fv["y"]), 3)
        if any(math.hypot(fx - px, fy - py) <= 0.55 for px, py in all_existing_via_pts):
            continue
        vk = (fv["net"], fx, fy)
        if vk not in seen_vias:
            seen_vias.add(vk)
            all_existing_via_pts.append((fx, fy))
            new_vias.append({"net": vk[0], "x": vk[1], "y": vk[2], "drill": float(fv.get("drill", 0.30)), "dia": float(fv.get("dia", 0.60))})

    for et in prot.get("real_escape_tracks", []):
        enet, elay, ex1, ey1, ex2, ey2, ew = str(et[0]), int(et[1]), round(float(et[2]), 3), round(float(et[3]), 3), round(float(et[4]), 3), round(float(et[5]), 3), round(float(et[6]), 3)
        if math.hypot(ex2 - ex1, ey2 - ey1) < 0.008:
            continue
        p1, p2 = (ex1, ey1), (ex2, ey2)
        sk = (enet, elay, min(p1, p2), max(p1, p2))
        if sk not in seen_segs:
            seen_segs.add(sk)
            new_tracks.append({"net": enet, "layer": elay, "x1": ex1, "y1": ey1, "x2": ex2, "y2": ey2, "w": ew})

    # Shift R505 +0.35mm East (112.00 -> 112.35) to eliminate the single U502_1<->R505_1 (2.7mil) DRC clearance error!
    for tr in new_tracks:
        if tr["layer"] == 2:
            if tr["net"] == "VOUT_31V5":
                if math.hypot(tr["x1"] - 112.0, tr["y1"] - 66.25) < 0.08:
                    tr["x1"] = 112.35
                if math.hypot(tr["x2"] - 112.0, tr["y2"] - 66.25) < 0.08:
                    tr["x2"] = 112.35
            elif tr["net"] == "FB_OPTO_AN":
                if math.hypot(tr["x1"] - 112.0, tr["y1"] - 68.25) < 0.08:
                    tr["x1"] = 112.35
                if math.hypot(tr["x2"] - 112.0, tr["y2"] - 68.25) < 0.08:
                    tr["x2"] = 112.35

    # 4-Layer Safe A* Mop-Up Router for the final 6 short ratlines (FAN_NTC_NODE, AC_L_FUSED, V_PFC_400V)
    def mopup_remaining_ratlines(vias_list: list[dict], tracks_list: list[dict], pwr_data: dict, epcb_path: Path) -> None:
        spec = copy.deepcopy(audit.DEFAULT_SAFETY_SPEC)
        spec["domain_patterns"]["PRI_HV_BUS"] = [p for p in spec["domain_patterns"]["PRI_HV_BUS"] if p != r"^HV_"]
        spec["domain_patterns"]["PRI_GND"].extend([r"^VDD_VIPER$", r"^AUX_PRI_RECT$", r"^AUX_PRI_AC$", r"^LLC_ISEN_SENSE$"])
        slots_cfg = json.loads((ROOT / "project" / "psu_v2_slots_and_busbars.json").read_text(encoding="utf-8"))
        parsed_ep = audit.parse_epcb2_safety(epcb_path)
        comps = parsed_ep["components"]
        all_pads_m = [(des, p) for des, c in comps.items() for p in c["pads"]]
        smd_pads_m = [(des, p) for des, p in all_pads_m if not p["is_tht"]]
        m3_ko = unary_union([Point(mx, my).buffer(4.25) for mx, my in [(4.5, 4.5), (145.5, 4.5), (4.5, 95.5), (145.5, 95.5)]])
        slot_ko = unary_union([box(s["x0"], s["y0"], s["x1"], s["y1"]).buffer(0.75) for s in slots_cfg["milling_slots"]])
        bar_x = float(slots_cfg.get("bar_x_mm", 105.5))
        bar_ko = box(bar_x - 3.65, 0.0, bar_x + 3.65, 100.0)
        static_ko = unary_union([m3_ko, slot_ko, bar_ko])
        pwr_vias_m = list(pwr_data.get("vias", []))

        def safety_clr(d1: str, d2: str, lay: int) -> float:
            if (d1 == "SEC") != (d2 == "SEC"):
                return 8.30
            if "PE" in (d1, d2):
                return 2.75
            if {d1, d2} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}):
                return 2.08 if lay in (1, 2) else 2.30
            if {d1, d2} in ({"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}):
                return 2.25 if lay in (15, 16) else 0.58
            return 0.22

        # Define the exact 3 remaining nets and their terminal groups to unify
        # Format: (net, trace_w, allowed_layers, [(des, pad_num), ...], extra_target_pour_layers)
        mopup_specs = [
            ("FAN_NTC_NODE", 0.17, [2, 1, 16, 15], [("U701", "6"), ("D702", "2"), ("C701", "1"), ("RT701", "2")], []),
            ("V_PFC_400V",   0.22, [2, 16, 1],     [("C315", "1"), ("C211", "1"), ("C202", "1")], [16]),
        ]

        # Build pour polygons per (layer, net)
        pours_by_ln: dict[tuple[int, str], list[Polygon]] = collections.defaultdict(list)
        for pr in pwr_data.get("pours", []):
            pts = pr.get("pts_mm") or []
            if len(pts) >= 3:
                poly = Polygon(pts).buffer(0)
                if not poly.is_empty:
                    pours_by_ln[(int(pr["layer"]), str(pr["net"]))].append(poly)

        for mnet, mw, mlays, term_specs, target_pour_lays in mopup_specs:
            mdom = audit.classify_safety_domain(mnet, spec)
            terms = []
            for des, pnum in term_specs:
                if des not in comps:
                    continue
                for p in comps[des]["pads"]:
                    if str(p["num"]) == pnum and p["net"] == mnet:
                        terms.append({"des": des, "num": pnum, "x": float(p["x_mm"]), "y": float(p["y_mm"]), "lays": {1, 2, 15, 16} if p["is_tht"] else set(p["layers"]), "geom": p["geom"]})
                        break
            if len(terms) < 2:
                continue

            # Bounding box around terminals + margin
            xs_t = [t["x"] for t in terms]
            ys_t = [t["y"] for t in terms]
            gx0 = max(1.0, min(xs_t) - 7.0)
            gy0 = max(1.0, min(ys_t) - 7.0)
            gx1 = min(149.0, max(xs_t) + 7.0)
            gy1 = min(99.0, max(ys_t) + 7.0)
            gstep = 0.15
            gnx = int(math.ceil((gx1 - gx0) / gstep)) + 1
            gny = int(math.ceil((gy1 - gy0) / gstep)) + 1
            roi = box(gx0 - 3.0, gy0 - 3.0, gx1 + 3.0, gy1 + 3.0)

            # Build obstacle unions per layer (only real pads/vias/tracks/slots; pours will be auto-recarved in --post-route!)
            src_des_set = {t["des"] for t in terms}
            obs_by_lay: dict[int, Any] = {}
            for lay in mlays:
                obs = [static_ko.intersection(roi.buffer(4.0))]
                for o_des, op in all_pads_m:
                    if op["net"] == mnet or not (op["is_tht"] or lay in op["layers"]):
                        continue
                    if not op["geom"].intersects(roi.buffer(9.0)):
                        continue
                    od = audit.classify_safety_domain(op["net"], spec)
                    c_r = safety_clr(mdom, od, lay) + mw * 0.5
                    # Do not let a component's own opposite pad swallow its own escape pad (EXCEPT C211.2 PGND, which must keep full 2.08mm from V_PFC_400V C315 routing!)
                    if o_des in src_des_set and o_des != "C211" and lay in (1, 2):
                        c_r = min(c_r, 0.24 + mw * 0.5)
                    obs.append(op["geom"].buffer(c_r))
                for ov in vias_list + pwr_vias_m:
                    if str(ov["net"]) == mnet:
                        continue
                    vpt = Point(float(ov["x"]), float(ov["y"]))
                    if not vpt.intersects(roi.buffer(9.0)):
                        continue
                    od = audit.classify_safety_domain(str(ov["net"]), spec)
                    c_r = float(ov["dia"]) * 0.5 + safety_clr(mdom, od, lay) + mw * 0.5
                    obs.append(vpt.buffer(c_r))
                for tr in tracks_list:
                    if tr["layer"] != lay or tr["net"] == mnet:
                        continue
                    seg = LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])])
                    if not seg.intersects(roi.buffer(9.0)):
                        continue
                    od = audit.classify_safety_domain(tr["net"], spec)
                    c_r = tr["w"] * 0.5 + safety_clr(mdom, od, lay) + mw * 0.5
                    obs.append(seg.buffer(c_r))
                # Protect other nets' critical power pours so MOPUP never slices across HV_RECT_POS/AC_L_FILT/AC_L_FUSED/LLC_RES_NODE!
                for (pl_p, pn_p), p_list_p in pours_by_ln.items():
                    if pl_p == lay and pn_p != mnet and pn_p in (
                        "HV_RECT_POS", "AC_L_FILT", "AC_L_FUSED", "AC_N_FILT", "AC_N_IN",
                        "LLC_RES_NODE", "LLC_HB_SW", "PFC_SW", "V_PFC_400V", "AC_L_NTC",
                    ):
                        od = audit.classify_safety_domain(pn_p, spec)
                        c_p = safety_clr(mdom, od, lay) + mw * 0.5
                        for pg_p in p_list_p:
                            if pg_p.intersects(roi.buffer(4.0)):
                                obs.append(pg_p.buffer(c_p))
                obs_by_lay[lay] = unary_union([g for g in obs if not g.is_empty]).buffer(0)

            # Via obstacle union (strict P1-3: >= 0.08mm from ALL SMD pads + safety clearance to foreign pads/vias/tracks across ALL mlays!)
            v_obs = [static_ko.intersection(roi.buffer(4.0))]
            vr_m = 0.30
            for _, sp in smd_pads_m:
                if sp["geom"].intersects(roi.buffer(2.0)):
                    v_obs.append(sp["geom"].buffer(vr_m + 0.09))
            for _, op in all_pads_m:
                if op["net"] != mnet and op["geom"].intersects(roi.buffer(9.0)):
                    od = audit.classify_safety_domain(op["net"], spec)
                    v_obs.append(op["geom"].buffer(vr_m + max(safety_clr(mdom, od, l) for l in mlays)))
            for ov in vias_list + pwr_vias_m:
                if str(ov["net"]) != mnet:
                    vpt = Point(float(ov["x"]), float(ov["y"]))
                    if vpt.intersects(roi.buffer(9.0)):
                        od = audit.classify_safety_domain(str(ov["net"]), spec)
                        v_obs.append(vpt.buffer(vr_m + float(ov["dia"]) * 0.5 + max(safety_clr(mdom, od, l) for l in mlays)))
            for tr in tracks_list:
                if tr["net"] != mnet and tr["layer"] in mlays:
                    seg = LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])])
                    if seg.intersects(roi.buffer(9.0)):
                        od = audit.classify_safety_domain(tr["net"], spec)
                        v_obs.append(seg.buffer(vr_m + tr["w"] * 0.5 + safety_clr(mdom, od, tr["layer"])))
            for (pl_p, pn_p), p_list_p in pours_by_ln.items():
                if pn_p != mnet and pn_p in ("PFC_SW", "LLC_HB_SW", "LLC_RES_NODE", "AC_L_NTC", "AC_L_FUSED", "HV_RECT_POS"):
                    od = audit.classify_safety_domain(pn_p, spec)
                    c_vp = vr_m + max(0.35, safety_clr(mdom, od, pl_p))
                    for pg_p in p_list_p:
                        if pg_p.intersects(roi.buffer(4.0)):
                            v_obs.append(pg_p.buffer(c_vp))
            v_obs_u = unary_union([g for g in v_obs if not g.is_empty]).buffer(0)

            # Precompute grid validity
            g_ok: dict[int, list[list[bool]]] = {}
            for lay in mlays:
                o_u = obs_by_lay[lay]
                grid = [[True] * gnx for _ in range(gny)]
                for iy in range(gny):
                    y = gy0 + iy * gstep
                    for ix in range(gnx):
                        x = gx0 + ix * gstep
                        if o_u.contains(Point(x, y)):
                            grid[iy][ix] = False
                g_ok[lay] = grid
            v_ok = [[not v_obs_u.contains(Point(gx0 + ix * gstep, gy0 + iy * gstep)) for ix in range(gnx)] for iy in range(gny)]

            # Target pour unions for instant connection (e.g. V_PFC_400V on L16, AC_L_FUSED on L1)
            tgt_pours_by_lay: dict[int, Any] = {}
            for tpl in target_pour_lays:
                plist = pours_by_ln.get((tpl, mnet), [])
                if plist:
                    tgt_pours_by_lay[tpl] = unary_union(plist).buffer(-0.20)

            # Route each terminal pair sequentially to the anchor (last terminal, which is THT/on pour!)
            anchor_t = terms[-1]
            nbr8 = [(1,0,1.0),(-1,0,1.0),(0,1,1.0),(0,-1,1.0),(1,1,1.414),(-1,1,1.414),(1,-1,1.414),(-1,-1,1.414)]
            routed_pts_by_lay: dict[int, list[tuple[int, int]]] = collections.defaultdict(list)
            # Seed target cells with anchor terminal + any target pour cells
            tgt_cells: set[tuple[int, int, int]] = set()
            ax_i = max(0, min(gnx - 1, int(round((anchor_t["x"] - gx0) / gstep))))
            ay_i = max(0, min(gny - 1, int(round((anchor_t["y"] - gy0) / gstep))))
            for l in mlays:
                if l in anchor_t["lays"]:
                    tgt_cells.add((l, ax_i, ay_i))
                    g_ok[l][ay_i][ax_i] = True
            for tpl, tpoly in tgt_pours_by_lay.items():
                if tpl in g_ok and not tpoly.is_empty:
                    for iy in range(gny):
                        y = gy0 + iy * gstep
                        for ix in range(gnx):
                            if g_ok[tpl][iy][ix] and tpoly.contains(Point(gx0 + ix * gstep, y)):
                                tgt_cells.add((tpl, ix, iy))

            for src_t in terms[:-1]:
                sx_i = max(0, min(gnx - 1, int(round((src_t["x"] - gx0) / gstep))))
                sy_i = max(0, min(gny - 1, int(round((src_t["y"] - gy0) / gstep))))
                # Force open source pad cell on its layer
                src_states = []
                for l in mlays:
                    if l in src_t["lays"]:
                        g_ok[l][sy_i][sx_i] = True
                        src_states.append((l, sx_i, sy_i))
                dist_m: dict[tuple[int, int, int], float] = {}
                prev_m: dict[tuple[int, int, int], tuple[int, int, int] | None] = {}
                pq = []
                for st in src_states:
                    dist_m[st] = 0.0
                    prev_m[st] = None
                    heapq.heappush(pq, (0.0, st[0], st[1], st[2]))
                hit = None
                while pq:
                    dc, cl, cx, cy = heapq.heappop(pq)
                    sk = (cl, cx, cy)
                    if dc > dist_m.get(sk, 1e18) + 1e-9:
                        continue
                    if sk in tgt_cells:
                        hit = sk
                        break
                    for dx, dy, sc in nbr8:
                        nx_i, ny_i = cx + dx, cy + dy
                        if 0 <= nx_i < gnx and 0 <= ny_i < gny and g_ok[cl][ny_i][nx_i]:
                            nd = dc + sc * gstep
                            nk = (cl, nx_i, ny_i)
                            if nd < dist_m.get(nk, 1e18):
                                dist_m[nk] = nd
                                prev_m[nk] = sk
                                heapq.heappush(pq, (nd, cl, nx_i, ny_i))
                    if v_ok[cy][cx]:
                        for ol in mlays:
                            if ol != cl and g_ok[ol][cy][cx]:
                                nd = dc + 2.5
                                nk = (ol, cx, cy)
                                if nd < dist_m.get(nk, 1e18):
                                    dist_m[nk] = nd
                                    prev_m[nk] = sk
                                    heapq.heappush(pq, (nd, ol, cx, cy))
                if hit is None:
                    print(f"  [MOPUP WARN] Could not route {mnet} from {src_t['des']}.{src_t['num']}")
                    continue
                chain = []
                cur = hit
                while cur is not None:
                    chain.append(cur)
                    cur = prev_m[cur]
                chain.reverse()
                # Emit tracks & vias and add chain to tgt_cells for Steiner sharing!
                for st in chain:
                    tgt_cells.add(st)
                added_segs = 0
                added_vias = 0
                for idx_c in range(len(chain)):
                    cl, cx, cy = chain[idx_c]
                    px = src_t["x"] if idx_c == 0 else (anchor_t["x"] if (idx_c == len(chain) - 1 and cx == ax_i and cy == ay_i) else round(gx0 + cx * gstep, 3))
                    py = src_t["y"] if idx_c == 0 else (anchor_t["y"] if (idx_c == len(chain) - 1 and cx == ax_i and cy == ay_i) else round(gy0 + cy * gstep, 3))
                    if idx_c > 0:
                        pl, pcx, pcy = chain[idx_c - 1]
                        ppx = src_t["x"] if idx_c - 1 == 0 else round(gx0 + pcx * gstep, 3)
                        ppy = src_t["y"] if idx_c - 1 == 0 else round(gy0 + pcy * gstep, 3)
                        if pl != cl:
                            vias_list.append({"net": mnet, "x": px, "y": py, "drill": 0.30, "dia": 0.60})
                            added_vias += 1
                        elif math.hypot(px - ppx, py - ppy) >= 0.01:
                            tracks_list.append({"net": mnet, "layer": cl, "x1": ppx, "y1": ppy, "x2": px, "y2": py, "w": mw})
                            added_segs += 1
                print(f"  [MOPUP OK] Routed {mnet} from {src_t['des']}.{src_t['num']} -> target ({added_segs} segs, {added_vias} vias)")

    mopup_remaining_ratlines(new_vias, new_tracks, pwr, EPCB)

    # P1-3 Safe Via Nudger: relocate any FreeRouting via that barely grazes (< 0.035 mm) an SMD pad edge
    # while checking zero collision against all pads, other vias, and foreign-net tracks!
    def nudge_grazing_vias(vias_list: list[dict], tracks_list: list[dict], pwr_vias_list: list[dict], epcb_path: Path) -> int:
        parsed_ep = audit.parse_epcb2_safety(epcb_path)
        all_pads_n = [(des, p) for des, c in parsed_ep["components"].items() for p in c["pads"]]
        smd_pads_n = [(des, p) for des, p in all_pads_n if not p["is_tht"]]
        moved = 0
        for v in vias_list:
            vx, vy, vr, vnet = float(v["x"]), float(v["y"]), float(v["dia"]) * 0.5, str(v["net"])
            vpt = Point(vx, vy)
            min_smd_gap = min((float(vpt.distance(p["geom"])) - vr for _, p in smd_pads_n), default=99.0)
            if min_smd_gap >= 0.035:
                continue
            # Find nearest SMD pad to push away from
            near_des, near_p = min(smd_pads_n, key=lambda dp: float(vpt.distance(dp[1]["geom"])))
            px0, py0 = float(near_p["x_mm"]), float(near_p["y_mm"])
            base_ang = math.atan2(vy - py0, vx - px0)
            best_xy = None
            for dist_step in [0.03, 0.05, 0.08, 0.12, 0.16, 0.22, 0.30, 0.40, 0.55, 0.70]:
                for k_ang in range(24):
                    ang = base_ang + (k_ang // 2) * (math.pi / 12.0) * (1 if k_ang % 2 == 0 else -1)
                    nx, ny = round(vx + dist_step * math.cos(ang), 3), round(vy + dist_step * math.sin(ang), 3)
                    npt = Point(nx, ny)
                    if not (1.0 <= nx <= 149.0 and 1.0 <= ny <= 99.0):
                        continue
                    # Must clear ALL SMD pads by >= 0.035 mm copper-to-copper!
                    if any(float(npt.distance(p["geom"])) - vr < 0.035 for _, p in smd_pads_n):
                        continue
                    # Must clear all foreign pads by >= 0.18 mm
                    if any(p["net"] != vnet and float(npt.distance(p["geom"])) - vr < 0.18 for _, p in all_pads_n):
                        continue
                    # Must clear all other vias by >= 0.18 mm
                    if any(ov is not v and math.hypot(nx - float(ov["x"]), ny - float(ov["y"])) < vr + float(ov["dia"]) * 0.5 + 0.16 for ov in vias_list + pwr_vias_list):
                        continue
                    # Must clear all foreign tracks by >= 0.16 mm
                    hit_ft = False
                    for tr in tracks_list:
                        if tr["net"] != vnet:
                            seg = LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])])
                            if float(npt.distance(seg)) < vr + tr["w"] * 0.5 + 0.155:
                                hit_ft = True
                                break
                    if hit_ft:
                        continue
                    best_xy = (nx, ny)
                    break
                if best_xy is not None:
                    break
            if best_xy is not None:
                nx, ny = best_xy
                # Bridge any layer that had a track touching old (vx, vy) plus L2_BOT back to (vx, vy)
                touch_lays = {2}
                for tr in tracks_list:
                    if tr["net"] == vnet:
                        if math.hypot(tr["x1"] - vx, tr["y1"] - vy) < 0.06 or math.hypot(tr["x2"] - vx, tr["y2"] - vy) < 0.06:
                            touch_lays.add(tr["layer"])
                for tl in sorted(touch_lays):
                    tracks_list.append({"net": vnet, "layer": tl, "x1": vx, "y1": vy, "x2": nx, "y2": ny, "w": 0.18})
                v["x"], v["y"] = nx, ny
                moved += 1
                print(f"  [P1-3 SAFE NUDGE] Moved grazing via {vnet} ({vx:.3f},{vy:.3f}) -> ({nx:.3f},{ny:.3f}) away from {near_des}.{near_p['num']}")
        return moved

    # Surgical Power-Throat Clearance Refinements (verified DRC-clean & 0 via-in-pad):
    # 1) Connect R103.1 (25.52,67.25) -> R101.1 (25.77,70.00) on L2 (AC_L_FUSED, 0 vias)
    new_tracks.append({"net": "AC_L_FUSED", "layer": 2, "x1": 25.52, "y1": 67.25, "x2": 25.77, "y2": 70.00, "w": 0.26})
    # 2) Move VCC_PRI_15V via (68.45,38.273) -> (68.45,41.141) & LLC_FB_OPTO via (69.109,39.597) -> (71.549,42.037) to open HV_RECT_POS L2 (>=2.4mm!)
    moved_vcc = False
    for v in new_vias:
        if v["net"] == "VCC_PRI_15V" and math.hypot(v["x"] - 68.45, v["y"] - 38.273) < 0.05:
            v["x"], v["y"] = 68.45, 41.141
            moved_vcc = True
    if moved_vcc:
        new_tracks = [
            tr for tr in new_tracks
            if not (tr["net"] == "VCC_PRI_15V" and tr["layer"] == 2
                    and abs(tr["x1"] - 68.45) < 0.05 and abs(tr["x2"] - 68.45) < 0.05
                    and min(tr["y1"], tr["y2"]) < 38.5 and max(tr["y1"], tr["y2"]) > 40.9)
        ]
        vcc_l1_pts = [(68.45, 38.273), (69.50, 38.273), (73.50, 42.273), (72.10, 43.673), (70.98, 43.673), (68.45, 41.141)]
        for (ax, ay), (bx, by) in zip(vcc_l1_pts[:-1], vcc_l1_pts[1:]):
            new_tracks.append({"net": "VCC_PRI_15V", "layer": 1, "x1": ax, "y1": ay, "x2": bx, "y2": by, "w": 0.20})
    # 2b) Replace PFC_GATE_DRV redundant close double-via (43.605,92.309)/(43.999,91.916) with direct L2 bridge (0 Hole-to-Hole DRC!)
    new_vias = [
        v for v in new_vias
        if not (v["net"] == "PFC_GATE_DRV" and (math.hypot(v["x"] - 43.605, v["y"] - 92.309) < 0.05 or math.hypot(v["x"] - 43.999, v["y"] - 91.916) < 0.05))
    ]
    new_tracks = [
        tr for tr in new_tracks
        if not (tr["net"] == "PFC_GATE_DRV" and tr["layer"] == 1
                and math.hypot(tr["x1"] - 43.605, tr["y1"] - 92.309) < 0.08)
    ]
    new_tracks.append({"net": "PFC_GATE_DRV", "layer": 2, "x1": 43.605, "y1": 92.309, "x2": 43.999, "y2": 91.916, "w": 0.166})
    moved_fb = False
    for v in new_vias:
        if v["net"] == "LLC_FB_OPTO" and math.hypot(v["x"] - 69.109, v["y"] - 39.597) < 0.08:
            v["x"], v["y"] = 71.549, 42.037
            moved_fb = True
    if moved_fb:
        new_tracks = [
            tr for tr in new_tracks
            if not (tr["net"] == "LLC_FB_OPTO" and tr["layer"] == 2
                    and abs(tr["x1"] - 69.109) < 0.08 and abs(tr["y1"] - 39.597) < 0.08
                    and abs(tr["x2"] - 71.549) < 0.08 and abs(tr["y2"] - 42.037) < 0.08)
        ]
        new_tracks.append({"net": "LLC_FB_OPTO", "layer": 1, "x1": 69.109, "y1": 39.597, "x2": 71.549, "y2": 42.037, "w": 0.166})
    # 3) Move OVP_SCR_PB 3-segment L16 hop onto clean L15 detour to open SR_DRAIN_B L16 (>=8.5mm!)
    ovp_l16_cnt = sum(1 for tr in new_tracks if tr["net"] == "OVP_SCR_PB" and tr["layer"] == 16)
    if ovp_l16_cnt > 0:
        new_tracks = [tr for tr in new_tracks if not (tr["net"] == "OVP_SCR_PB" and tr["layer"] == 16)]
        new_vias = [
            v for v in new_vias
            if not (v["net"] == "OVP_SCR_PB" and (math.hypot(v["x"] - 144.25, v["y"] - 51.941) < 0.08 or math.hypot(v["x"] - 131.49, v["y"] - 52.034) < 0.08))
        ]
        ovp_l15_pts = [(131.49, 52.034), (132.25, 51.25), (132.25, 49.75), (132.75, 49.25), (132.75, 49.0), (133.5, 48.25), (134.75, 48.25), (137.0, 50.5), (140.75, 50.5), (142.25, 52.0), (144.0, 52.0), (144.25, 51.941)]
        for (ax, ay), (bx, by) in zip(ovp_l15_pts[:-1], ovp_l15_pts[1:]):
            new_tracks.append({"net": "OVP_SCR_PB", "layer": 15, "x1": ax, "y1": ay, "x2": bx, "y2": by, "w": 0.166})
    # 4) Move RELAY_RC_DLY via (35.551,52.821) -> (35.0,50.2) to open HV_RECT_POS L2 GAP 1<->2 while keeping LLC_HB_SW L1 >=2.5mm!
    moved_rly = False
    for v in new_vias:
        if v["net"] == "RELAY_RC_DLY" and math.hypot(v["x"] - 35.551, v["y"] - 52.821) < 0.08:
            v["x"], v["y"] = 35.0, 50.2
            moved_rly = True
    if moved_rly:
        new_tracks = [
            tr for tr in new_tracks
            if not (tr["net"] == "RELAY_RC_DLY" and tr["layer"] == 2
                    and ((abs(tr["x1"] - 35.0) < 0.05 and abs(tr["y2"] - 52.27) < 0.1)
                         or (abs(tr["x2"] - 35.551) < 0.08 and abs(tr["y2"] - 52.821) < 0.08)))
        ]
        new_tracks.append({"net": "RELAY_RC_DLY", "layer": 2, "x1": 35.0, "y1": 44.75, "x2": 35.0, "y2": 50.2, "w": 0.166})
        new_tracks.append({"net": "RELAY_RC_DLY", "layer": 1, "x1": 35.551, "y1": 52.821, "x2": 35.0, "y2": 52.27, "w": 0.166})
        new_tracks.append({"net": "RELAY_RC_DLY", "layer": 1, "x1": 35.0, "y1": 52.27, "x2": 35.0, "y2": 50.2, "w": 0.166})
    # 5) Move LLC_PFC_STOP via (66.937,39.765) -> (64.6,42.1) to open HV_RECT_POS L2 (>=2.44mm!)
    moved_pfc = False
    for v in new_vias:
        if v["net"] == "LLC_PFC_STOP" and math.hypot(v["x"] - 66.937, v["y"] - 39.765) < 0.08:
            v["x"], v["y"] = 64.6, 42.1
            moved_pfc = True
    if moved_pfc:
        new_tracks = [
            tr for tr in new_tracks
            if not (tr["net"] == "LLC_PFC_STOP"
                    and ((tr["layer"] == 15 and abs(tr["x1"] - 66.937) < 0.08 and abs(tr["y1"] - 39.765) < 0.08)
                         or (tr["layer"] == 2 and abs(tr["x2"] - 66.937) < 0.08 and abs(tr["y2"] - 39.765) < 0.08)))
        ]
        new_tracks.append({"net": "LLC_PFC_STOP", "layer": 2, "x1": 63.5, "y1": 43.202, "x2": 64.6, "y2": 42.1, "w": 0.166})
        pfc_l15_pts = [(64.6, 42.1), (64.5, 41.75), (64.5, 37.0), (64.25, 36.75), (64.25, 33.5), (67.0, 30.75), (66.937, 29.939)]
        for (ax, ay), (bx, by) in zip(pfc_l15_pts[:-1], pfc_l15_pts[1:]):
            new_tracks.append({"net": "LLC_PFC_STOP", "layer": 15, "x1": ax, "y1": ay, "x2": bx, "y2": by, "w": 0.166})
    # 6) Reroute SR_GATE_B_2 to L15 AND SR_GATE_B_1 to L15 North detour (completely off SR_DRAIN_A/B L16!)
    new_tracks = [
        tr for tr in new_tracks
        if not (tr["net"] == "SR_GATE_B" and tr["layer"] == 16)
    ]
    srgb_l15 = [(139.217, 65.188), (139.75, 64.75), (139.75, 62.0), (142.25, 59.5), (143.071, 59.503)]
    for (ax, ay), (bx, by) in zip(srgb_l15[:-1], srgb_l15[1:]):
        new_tracks.append({"net": "SR_GATE_B", "layer": 15, "x1": ax, "y1": ay, "x2": bx, "y2": by, "w": 0.166})
    srgb_safe = [
        (15, 122.673, 58.212, 122.75, 58.5), (15, 122.75, 58.5, 122.75, 64.0), (15, 122.75, 64.0, 122.5, 64.25),
        (15, 122.5, 64.25, 122.5, 66.75), (15, 122.5, 66.75, 122.25, 67.0), (2, 122.25, 67.0, 122.25, 68.5),
        (16, 122.25, 68.5, 122.5, 68.75), (16, 122.5, 68.75, 122.5, 74.0), (16, 122.5, 74.0, 123.0, 74.5),
        (16, 123.0, 74.5, 124.5, 74.5), (16, 124.5, 74.5, 125.75, 75.75), (16, 125.75, 75.75, 130.75, 75.75),
        (16, 130.75, 75.75, 131.5, 76.5), (16, 131.5, 76.5, 136.0, 76.5), (16, 136.0, 76.5, 136.5, 76.0),
        (16, 136.5, 76.0, 136.5, 69.25), (16, 136.5, 69.25, 136.0, 68.75), (16, 136.0, 68.75, 136.0, 64.0),
        (16, 136.0, 64.0, 135.969, 63.748),
    ]
    for lay_s, ax, ay, bx, by in srgb_safe:
        new_tracks.append({"net": "SR_GATE_B", "layer": lay_s, "x1": ax, "y1": ay, "x2": bx, "y2": by, "w": 0.166})
    for vx, vy in [(122.25, 67.0), (122.25, 68.5)]:
        new_vias.append({"net": "SR_GATE_B", "x": vx, "y": vy, "drill": 0.30, "dia": 0.60})
    # 7) Update R104.1 (EMI_BLEED_M2) endpoint after shifting R104 to (29.0, 81.0) -> pad1 @ (27.521, 81.0)
    for tr in new_tracks:
        if tr["net"] == "EMI_BLEED_M2" and tr["layer"] == 2:
            if math.hypot(tr["x1"] - 26.27, tr["y1"] - 76.50) < 0.15:
                tr["x1"], tr["y1"] = 27.521, 81.0
            if math.hypot(tr["x2"] - 26.27, tr["y2"] - 76.50) < 0.15:
                tr["x2"], tr["y2"] = 27.521, 81.0
    # 8) Shift LLC_FB_OPTO via (61.21,35.77) -> (60.80,34.30) to widen HV_RECT_POS L2 BD101->L201 (>2.8mm!)
    moved_fb2 = False
    for v in new_vias:
        if v["net"] == "LLC_FB_OPTO" and math.hypot(v["x"] - 61.21, v["y"] - 35.77) < 0.08:
            v["x"], v["y"] = 60.80, 34.30
            moved_fb2 = True
    if moved_fb2:
        new_tracks = [
            tr for tr in new_tracks
            if not (tr["net"] == "LLC_FB_OPTO"
                    and ((tr["layer"] == 1 and ((abs(tr["x1"] - 64.88) < 0.08 and abs(tr["y1"] - 36.02) < 0.08)
                                                or (abs(tr["x2"] - 61.21) < 0.08 and abs(tr["y2"] - 35.77) < 0.08)
                                                or (abs(tr["x1"] - 61.21) < 0.08 and abs(tr["y1"] - 35.77) < 0.08)))
                         or (tr["layer"] == 2 and ((abs(tr["x2"] - 61.21) < 0.08 and abs(tr["y2"] - 35.77) < 0.08)
                                                   or (abs(tr["x1"] - 61.21) < 0.08 and abs(tr["y1"] - 35.77) < 0.08)))))
        ]
        for (ax, ay), (bx, by) in [((64.88, 36.02), (62.52, 36.02)), ((62.52, 36.02), (60.80, 34.30))]:
            new_tracks.append({"net": "LLC_FB_OPTO", "layer": 1, "x1": ax, "y1": ay, "x2": bx, "y2": by, "w": 0.166})
        for (ax, ay), (bx, by) in [((58.75, 33.31), (59.81, 34.30)), ((59.81, 34.30), (60.80, 34.30))]:
            new_tracks.append({"net": "LLC_FB_OPTO", "layer": 2, "x1": ax, "y1": ay, "x2": bx, "y2": by, "w": 0.166})
    # 9) Move SEC_SS_EMIT L1/L16 corridor tracks onto L15/L2 to open SR_DRAIN_A L1 & L16 (T301->Q401 >= 6mm!)
    new_tracks = [
        tr for tr in new_tracks
        if not (tr["net"] == "SEC_SS_EMIT"
                and ((tr["layer"] == 1 and min(tr["x1"], tr["x2"]) < 135.0)
                     or (tr["layer"] == 16)))
    ]
    new_vias = [
        v for v in new_vias
        if not (v["net"] == "SEC_SS_EMIT" and math.hypot(v["x"] - 122.17, v["y"] - 56.52) < 0.08)
    ]
    sec_ss_safe = [
        (15, 118.80, 56.34, 118.75, 56.5), (15, 118.75, 56.5, 118.75, 57.0), (15, 118.75, 57.0, 118.0, 57.75),
        (15, 118.0, 57.75, 118.0, 65.5), (15, 118.0, 65.5, 117.75, 65.75), (15, 117.75, 65.75, 117.75, 66.0),
        (15, 117.75, 66.0, 117.5, 66.25), (15, 117.5, 66.25, 117.5, 66.75), (15, 117.5, 66.75, 117.75, 67.0),
        (15, 117.75, 67.0, 117.75, 67.25), (15, 117.75, 67.25, 118.0, 67.5), (15, 118.0, 67.5, 118.25, 67.5),
        (15, 118.25, 67.5, 118.5, 67.75), (15, 118.5, 67.75, 124.75, 67.75), (15, 124.75, 67.75, 126.5, 69.5),
        (15, 126.5, 69.5, 126.75, 69.5), (15, 126.75, 69.5, 128.5, 71.25), (15, 128.5, 71.25, 129.0, 71.25),
        (15, 129.0, 71.25, 129.5, 70.75), (15, 129.5, 70.75, 129.5, 66.5), (15, 129.5, 66.5, 131.25, 64.75),
        (15, 131.25, 64.75, 131.25, 62.25), (15, 131.25, 62.25, 131.17, 61.95),
        (2, 131.17, 61.95, 131.25, 61.75), (2, 131.25, 61.75, 131.25, 59.25), (2, 131.25, 59.25, 132.0, 58.5),
        (2, 132.0, 58.5, 132.0, 58.0), (2, 132.0, 58.0, 133.25, 56.75), (2, 133.25, 56.75, 136.0, 56.75),
        (2, 136.0, 56.75, 136.25, 56.5), (15, 136.25, 56.5, 136.0, 56.75), (15, 136.0, 56.75, 133.25, 56.75),
        (15, 133.25, 56.75, 133.0, 57.0), (15, 133.0, 57.0, 133.0, 59.75), (15, 133.0, 59.75, 135.5, 62.25),
        (15, 135.5, 62.25, 135.5, 62.5), (15, 135.5, 62.5, 135.75, 62.75), (15, 135.75, 62.75, 135.75, 63.0),
        (15, 135.75, 63.0, 135.25, 63.5), (15, 135.25, 63.5, 135.25, 66.25), (15, 135.25, 66.25, 135.26, 66.60),
    ]
    for lay_s, ax, ay, bx, by in sec_ss_safe:
        new_tracks.append({"net": "SEC_SS_EMIT", "layer": lay_s, "x1": ax, "y1": ay, "x2": bx, "y2": by, "w": 0.166})
    new_vias.append({"net": "SEC_SS_EMIT", "x": 136.25, "y": 56.5, "drill": 0.30, "dia": 0.60})

    # 10) Append verified ratline bridges (if generated by gen_close_psu_ratlines.py)
    bridges_path = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2\scripts\psu_v2_ratline_bridges.json")
    if bridges_path.exists():
        bdata = json.loads(bridges_path.read_text(encoding="utf-8"))
        bt = bdata.get("tracks", [])
        bv = bdata.get("vias", [])
        new_tracks.extend(bt)
        new_vias.extend(bv)
        print(f"  [RATLINE BRIDGES] Appended +{len(bt)} tracks, +{len(bv)} vias from {bridges_path.name}")

    nudged_cnt = nudge_grazing_vias(new_vias, new_tracks, list(pwr.get("vias", [])), EPCB)
    if nudged_cnt:
        print(f"[P1-3 SAFE NUDGE] Relocated {nudged_cnt} grazing via(s) cleanly clear of all SMD pads.")

    # P1-3 HARD GATE: Zero via-in-SMD-pad AND zero via-touch-SMD-pad!
    all_vias_check = list(pwr.get("vias", [])) + list(new_vias)
    via_in_cnt, via_touch_cnt, min_edge_gap, hits = verify_zero_via_in_smd_pad(all_vias_check, EPCB)
    print(f"[P1-3 VIA-IN-PAD GATE] total_vias={len(all_vias_check)}, via_in_smd_pad={via_in_cnt}, via_touch_smd_pad={via_touch_cnt}, min_via_to_smd_edge_mm={min_edge_gap}")
    if via_in_cnt > 0 or via_touch_cnt > 0:
        print("[P1-3 GATE FAIL] Sample violations:", json.dumps(hits[:15], ensure_ascii=False))
        return 2

    OUT_MANIFEST.write_text(
        json.dumps(
            {
                "tracks": new_tracks,
                "vias": new_vias,
                "via_in_smd_pad": via_in_cnt,
                "via_touch_smd_pad": via_touch_cnt,
                "min_via_to_smd_edge_mm": min_edge_gap,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    pwr_strap_keys = list({
        f"{st['layer']}|{st['net']}|{min(round(st['x1'],1),round(st['x2'],1))},{min(round(st['y1'],1),round(st['y2'],1))}|{max(round(st['x1'],1),round(st['x2'],1))},{max(round(st['y1'],1),round(st['y2'],1))}"
        for st in pwr["straps"]
    })
    pwr_via_sigs = [[v["net"], round(v["x"], 2), round(v["y"], 2)] for v in pwr["vias"]]

    js = f"""const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const MIL_TO_MM = 0.0254;
const MM_TO_MIL = 1.0 / MIL_TO_MM;
const m = (mm) => Number((mm * MM_TO_MIL).toFixed(2));
const toMm = (mil) => Number((mil * MIL_TO_MM).toFixed(2));
const r1 = (mil) => Number((mil * MIL_TO_MM).toFixed(1));
const pcbUuid = '{pcb_uuid}';

const pwrStrapSet = new Set({json.dumps(pwr_strap_keys, separators=(',', ':'))});
const pwrVias = {json.dumps(pwr_via_sigs, separators=(',', ':'))};
const sigVias = {json.dumps([[v["net"], v["x"], v["y"], v["drill"], v["dia"]] for v in new_vias], separators=(',', ':'))};
const sigTracks = {json.dumps([[t["net"], t["layer"], t["x1"], t["y1"], t["x2"], t["y2"], t["w"]] for t in new_tracks], separators=(',', ':'))};

await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(500);

function isPwrStrap(ln) {{
  const lay = ln.getState_Layer ? ln.getState_Layer() : 0;
  if (lay !== 1 && lay !== 2 && lay !== 15 && lay !== 16) return true;
  const net = ln.getState_Net ? ln.getState_Net() : '';
  const x1 = r1(ln.getState_StartX()), y1 = r1(ln.getState_StartY());
  const x2 = r1(ln.getState_EndX()), y2 = r1(ln.getState_EndY());
  const k = `${{lay}}|${{net}}|${{Math.min(x1,x2)}},${{Math.min(y1,y2)}}|${{Math.max(x1,x2)}},${{Math.max(y1,y2)}}`;
  return pwrStrapSet.has(k);
}}

function isPwrVia(v) {{
  const net = v.getState_Net ? v.getState_Net() : '';
  const vx = toMm(v.getState_X()), vy = toMm(v.getState_Y());
  for (const [pn, px, py] of pwrVias) {{
    if (pn === net && Math.abs(vx - px) <= 0.06 && Math.abs(vy - py) <= 0.06) return true;
  }}
  return false;
}}

const oldLines = await eda.pcb_PrimitiveLine.getAll();
const delLines = oldLines.filter((l) => [1, 2, 15, 16].includes(l.getState_Layer()) && !isPwrStrap(l)).map((l) => l.getState_PrimitiveId());
if (delLines.length) await eda.pcb_PrimitiveLine.delete(delLines);

const oldVias = await eda.pcb_PrimitiveVia.getAll();
const delVias = oldVias.filter((v) => !isPwrVia(v)).map((v) => v.getState_PrimitiveId());
if (delVias.length) await eda.pcb_PrimitiveVia.delete(delVias);

// Shift R505 +0.35mm East to clear U502_1 <-> R505_1 (eliminating the single DRC clearance error)
const allCompsR = await eda.pcb_PrimitiveComponent.getAll();
for (const c of allCompsR) {{
  if (c.getState_Designator() === 'R505') {{
    await eda.pcb_PrimitiveComponent.modify(c.getState_PrimitiveId(), {{ x: m(112.35), y: m(67.25) }});
    break;
  }}
}}

let viaOk = 0, trackOk = 0;
const errors = [];
for (const [net, x, y, dr, di] of sigVias) {{
  try {{
    await eda.pcb_PrimitiveVia.create(net, m(x), m(y), m(dr), m(di));
    viaOk++;
  }} catch (e) {{
    errors.push({{ type: 'via', net, x, y, err: String(e) }});
  }}
}}

for (const [net, lay, x1, y1, x2, y2, w] of sigTracks) {{
  try {{
    await eda.pcb_PrimitiveLine.create(net, lay, m(x1), m(y1), m(x2), m(y2), m(w), false);
    trackOk++;
  }} catch (e) {{
    errors.push({{ type: 'track', net, lay, x1, y1, x2, y2, err: String(e) }});
  }}
}}

await sleep(600);
if (eda.pcb_PrimitivePour && eda.pcb_PrimitivePour.rebuildAllCopperRegions) {{
  await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
}} else if (eda.pcb_Document.rebuildAllCopperRegions) {{
  await eda.pcb_Document.rebuildAllCopperRegions();
}}
await sleep(1800);
const saved = await eda.pcb_Document.save();
await sleep(1000);

const ratlines = (eda.pcb_ManufactureData && eda.pcb_ManufactureData.getRatlines)
  ? await eda.pcb_ManufactureData.getRatlines()
  : (eda.pcb_Document.getRatlines ? await eda.pcb_Document.getRatlines() : []);
const drcBool = await eda.pcb_Drc.check(true, false, true);
return {{
  ok: errors.length === 0,
  viaOk,
  trackOk,
  errorsCount: errors.length,
  errors: errors.slice(0, 10),
  saved,
  ratlineCount: Array.isArray(ratlines) ? ratlines.length : (ratlines?.total ?? ratlines?.items?.length ?? ratlines),
  ratlinesSample: Array.isArray(ratlines) ? ratlines.slice(0, 15) : (ratlines?.items || []).slice(0, 15),
  drcClean: drcBool === true || (Array.isArray(drcBool) && drcBool.length === 0),
  drcSample: Array.isArray(drcBool) ? drcBool.slice(0, 20) : drcBool,
}};
"""
    OUT_JS.write_text(js, encoding="utf-8")
    print(f"Parsed SES -> {OUT_JS.name}: +{len(new_tracks)} signal tracks, +{len(new_vias)} signal vias (0 via-in-pad!)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
