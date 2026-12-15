#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Specctra .ses Importer & P1-3 Zero-Via-in-SMD-Pad Gate for PSU v2 (4-Layer, FreeRouting -> JLCEDA Pro):
- Parses psu_v2_1_board.ses
- Filters out all `(type protect)` pour boundary/scanbar/strap segments & stitching vias
- HARD GATE (P1-3): Verifies `via_in_smd_pad == 0` AND `via_touch_smd_pad == 0` across ALL vias
  (both FreeRouting/fanout vias and stitching vias) against ALL SMD pads parsed from PCB2.epcb2!
- Emits idempotent psu_v2_1/scripts/apply_psu_signals.js with dynamic pcbUuid.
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

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_1")
EPCB = ROOT / "project" / "高压功率板_850W_v2_1" / "pcb" / "PCB2.epcb2"
META_JSON = ROOT / "project" / "project_meta.json"
SES_PATH = ROOT / "project" / "psu_v2_1_board.ses"
PROT_PATH = ROOT / "project" / "psu_v2_1_dsn_protected.json"
PWR_PATH = ROOT / "project" / "psu_v2_1_power_pours_manifest.json"
OUT_MANIFEST = ROOT / "project" / "psu_v2_1_signal_routing_manifest.json"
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

    # 4-Layer Safe A* Mop-Up Router for the final 6 short ratlines (FAN_NTC_NODE, AC_L_FUSED, V_PFC_400V)
    def mopup_remaining_ratlines(vias_list: list[dict], tracks_list: list[dict], pwr_data: dict, epcb_path: Path) -> None:
        spec = copy.deepcopy(audit.DEFAULT_SAFETY_SPEC)
        spec["domain_patterns"]["PRI_HV_BUS"] = [p for p in spec["domain_patterns"]["PRI_HV_BUS"] if p != r"^HV_"]
        spec["domain_patterns"]["PRI_AC_L"].append(r"^AC_AUX_")
        spec["domain_patterns"]["PRI_GND"].extend([r"^VDD_VIPER$", r"^AUX_PRI_RECT$", r"^AUX_PRI_AC$", r"^LLC_ISEN_SENSE$", r"^HS1_OTP_", r"^LNK_"])
        slots_cfg = json.loads((ROOT / "project" / "psu_v2_1_slots_and_busbars.json").read_text(encoding="utf-8"))
        parsed_ep = audit.parse_epcb2_safety(epcb_path)
        comps = parsed_ep["components"]
        all_pads_m = [(des, p) for des, c in comps.items() for p in c["pads"]] + [("LOOSE", lp) for lp in parsed_ep.get("loose_pads", []) if lp.get("plated")]
        smd_pads_m = [(des, p) for des, p in all_pads_m if des != "LOOSE" and not p["is_tht"]]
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
            ("FAN_NTC_NODE", 0.17, [2, 15, 1], [("U701", "6"), ("D702", "2"), ("C701", "1"), ("RT701", "2")], []),
            ("V_PFC_400V",   0.22, [2, 16, 1], [("C315", "1"), ("C211", "1"), ("C202", "1")], [16]),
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
                    if o_des == "LOOSE":
                        if not op["geom"].intersects(roi.buffer(9.0)):
                            continue
                        obs.append(op["geom"].buffer(0.45 + mw * 0.5))
                        continue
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
            for o_des, op in all_pads_m:
                if o_des == "LOOSE" and op["geom"].intersects(roi.buffer(9.0)):
                    v_obs.append(op["geom"].buffer(vr_m + 0.45))
                elif op["net"] != mnet and op["geom"].intersects(roi.buffer(9.0)):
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
                def _oct_stub_m(a_pt: tuple[float, float], b_pt: tuple[float, float]) -> list[tuple[float, float]]:
                    ax0, ay0 = round(a_pt[0], 3), round(a_pt[1], 3)
                    bx0, by0 = round(b_pt[0], 3), round(b_pt[1], 3)
                    dx_s, dy_s = round(bx0 - ax0, 3), round(by0 - ay0, 3)
                    if abs(dx_s) <= 1e-4 or abs(dy_s) <= 1e-4 or abs(abs(dx_s) - abs(dy_s)) <= 1e-3:
                        return [(ax0, ay0), (bx0, by0)]
                    sx_s = 1 if dx_s > 0 else -1
                    sy_s = 1 if dy_s > 0 else -1
                    d45 = round(min(abs(dx_s), abs(dy_s)), 3)
                    return [(ax0, ay0), (round(ax0 + sx_s * d45, 3), round(ay0 + sy_s * d45, 3)), (bx0, by0)]

                added_segs = 0
                added_vias = 0
                run_pts: list[tuple[float, float]] = []
                run_lay: int | None = None

                def _flush_run(r_lay: int | None, pts_r: list[tuple[float, float]]) -> int:
                    if r_lay is None or len(pts_r) < 2:
                        return 0
                    # Snap endpoints octilinearly & merge strictly collinear runs
                    oct_pts = [pts_r[0]]
                    for nxt_p in pts_r[1:]:
                        oct_pts.extend(_oct_stub_m(oct_pts[-1], nxt_p)[1:])
                    merged = [oct_pts[0]]
                    for p_c in oct_pts[1:]:
                        if math.hypot(p_c[0] - merged[-1][0], p_c[1] - merged[-1][1]) < 1e-4:
                            continue
                        if len(merged) >= 2:
                            dx1, dy1 = merged[-1][0] - merged[-2][0], merged[-1][1] - merged[-2][1]
                            dx2, dy2 = p_c[0] - merged[-1][0], p_c[1] - merged[-1][1]
                            s1 = (0 if abs(dx1) <= 1e-4 else (1 if dx1 > 0 else -1), 0 if abs(dy1) <= 1e-4 else (1 if dy1 > 0 else -1))
                            s2 = (0 if abs(dx2) <= 1e-4 else (1 if dx2 > 0 else -1), 0 if abs(dy2) <= 1e-4 else (1 if dy2 > 0 else -1))
                            if s1 == s2 and abs(dx1 * dy2 - dy1 * dx2) <= 1e-4:
                                merged[-1] = p_c
                                continue
                        merged.append(p_c)
                    cnt_s = 0
                    for pa, pb in zip(merged[:-1], merged[1:]):
                        if math.hypot(pb[0] - pa[0], pb[1] - pa[1]) >= 0.01:
                            tracks_list.append({"net": mnet, "layer": r_lay, "x1": pa[0], "y1": pa[1], "x2": pb[0], "y2": pb[1], "w": mw})
                            cnt_s += 1
                    return cnt_s

                for idx_c in range(len(chain)):
                    cl, cx, cy = chain[idx_c]
                    px = round(src_t["x"], 3) if idx_c == 0 else (round(anchor_t["x"], 3) if (idx_c == len(chain) - 1 and cx == ax_i and cy == ay_i) else round(gx0 + cx * gstep, 3))
                    py = round(src_t["y"], 3) if idx_c == 0 else (round(anchor_t["y"], 3) if (idx_c == len(chain) - 1 and cx == ax_i and cy == ay_i) else round(gy0 + cy * gstep, 3))
                    if idx_c > 0 and chain[idx_c - 1][0] != cl:
                        added_segs += _flush_run(run_lay, run_pts)
                        vias_list.append({"net": mnet, "x": px, "y": py, "drill": 0.30, "dia": 0.60})
                        added_vias += 1
                        run_lay = cl
                        run_pts = [(px, py)]
                    else:
                        if run_lay is None:
                            run_lay = cl
                        run_pts.append((px, py))
                added_segs += _flush_run(run_lay, run_pts)
                print(f"  [MOPUP OK] Routed {mnet} from {src_t['des']}.{src_t['num']} -> target ({added_segs} segs, {added_vias} vias)")

    mopup_remaining_ratlines(new_vias, new_tracks, pwr, EPCB)

    # P1-3 Safe Via Nudger: relocate any FreeRouting via that barely grazes (< 0.035 mm) an SMD pad edge
    # while checking zero collision against all pads, other vias, and foreign-net tracks!
    def nudge_grazing_vias(vias_list: list[dict], tracks_list: list[dict], pwr_vias_list: list[dict], epcb_path: Path) -> int:
        parsed_ep = audit.parse_epcb2_safety(epcb_path)
        all_pads_n = [(des, p) for des, c in parsed_ep["components"].items() for p in c["pads"]] + [("LOOSE", lp) for lp in parsed_ep.get("loose_pads", []) if lp.get("plated")]
        smd_pads_n = [(des, p) for des, p in all_pads_n if des != "LOOSE" and not p["is_tht"]]
        moved = 0
        DIRS_8 = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
        for v in vias_list:
            vx, vy, vr, vnet = float(v["x"]), float(v["y"]), float(v["dia"]) * 0.5, str(v["net"])
            vpt = Point(vx, vy)
            min_smd_gap = min((float(vpt.distance(p["geom"])) - vr for _, p in smd_pads_n), default=99.0)
            if min_smd_gap >= 0.035:
                continue
            # Find nearest SMD pad to push away from (restricted strictly to 8 octilinear 0°/45°/90° directions!)
            near_des, near_p = min(smd_pads_n, key=lambda dp: float(vpt.distance(dp[1]["geom"])))
            px0, py0 = float(near_p["x_mm"]), float(near_p["y_mm"])
            base_ang = math.atan2(vy - py0, vx - px0)
            dirs_sorted = sorted(
                DIRS_8,
                key=lambda dxy: abs(((math.atan2(dxy[1], dxy[0]) - base_ang + math.pi) % (2.0 * math.pi)) - math.pi),
            )
            best_xy = None
            for clr_trk_req in (0.155, 0.142):
                for dist_step in [0.03, 0.05, 0.08, 0.12, 0.16, 0.22, 0.30, 0.40, 0.55, 0.70, 0.90, 1.15, 1.45, 1.80]:
                    d45 = round(dist_step / math.sqrt(2.0), 3)
                    for dx_u, dy_u in dirs_sorted:
                        if dx_u != 0 and dy_u != 0:
                            nx, ny = round(vx + dx_u * d45, 3), round(vy + dy_u * d45, 3)
                        else:
                            nx, ny = round(vx + dx_u * dist_step, 3), round(vy + dy_u * dist_step, 3)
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
                        # Must clear all foreign tracks by >= clr_trk_req mm
                        hit_ft = False
                        for tr in tracks_list:
                            if tr["net"] != vnet:
                                seg = LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])])
                                if float(npt.distance(seg)) < vr + tr["w"] * 0.5 + clr_trk_req:
                                    hit_ft = True
                                    break
                        if hit_ft:
                            continue
                        best_xy = (nx, ny)
                        break
                    if best_xy is not None:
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

    # (Legacy psu_v2 hardcoded coordinate patches #1..#9 removed for psu_v2.1 dynamic placement)
    # Targeted v2.1 HV clearance nudge around D301.1 (59.21, 46.75) for VCC_PRI_15V >= 2.00mm:
    # 1) Nudge VCC_PRI_15V via (61.024, 49.692) -> (61.024, 49.852) and adjust connected L1/L2 octilinear tracks
    # 2) Nudge L2 VCC_PRI_15V horizontal run y=43.809 -> y=43.735 (clears D301.1 >= 2.01mm and C305.2 >= 0.21mm)
    def adjust_vcc_near_d301(vias_list: list[dict], tracks_list: list[dict]) -> None:
        old_vx, old_vy = 61.024, 49.692
        new_vx, new_vy = 61.560, 49.520
        for v in vias_list:
            if v["net"] == "VCC_PRI_15V" and math.hypot(v["x"] - old_vx, v["y"] - old_vy) < 0.03:
                v["x"], v["y"] = new_vx, new_vy
        extra_segs = []
        keep_tracks = []
        for tr in tracks_list:
            if tr["net"] != "VCC_PRI_15V":
                keep_tracks.append(tr)
                continue
            lay = tr["layer"]
            x1, y1, x2, y2, w = tr["x1"], tr["y1"], tr["x2"], tr["y2"], tr["w"]
            # L1 track ending at (61.024, 49.692) from (60.876, 49.544) -> strict 45+0 to (61.560, 49.520)
            if lay == 1 and (
                (abs(x1 - old_vx) < 0.03 and abs(y1 - old_vy) < 0.03 and abs(x2 - 60.876) < 0.03)
                or (abs(x2 - old_vx) < 0.03 and abs(y2 - old_vy) < 0.03 and abs(x1 - 60.876) < 0.03)
            ):
                x_mid = round(60.876 + (49.544 - new_vy), 3)  # 60.900
                extra_segs.append({"net": "VCC_PRI_15V", "layer": 1, "x1": 60.876, "y1": 49.544, "x2": x_mid, "y2": new_vy, "w": w})
                extra_segs.append({"net": "VCC_PRI_15V", "layer": 1, "x1": x_mid, "y1": new_vy, "x2": new_vx, "y2": new_vy, "w": w})
                continue
            # L2 track connecting (59.595, 50.75) -> (60.653, 49.692) -> (61.024, 49.692) -> strict 45+0 to (61.560, 49.520)
            if lay == 2 and (
                (abs(y1 - old_vy) < 0.03 and 60.4 <= x1 <= 61.1 and abs(y2 - old_vy) < 0.03 and 60.4 <= x2 <= 61.1)
                or (abs(x1 - 59.595) < 0.03 and abs(y1 - 50.75) < 0.03 and abs(y2 - old_vy) < 0.03)
                or (abs(x2 - 59.595) < 0.03 and abs(y2 - 50.75) < 0.03 and abs(y1 - old_vy) < 0.03)
            ):
                if not any(s["layer"] == 2 and abs(s["y1"] - new_vy) < 0.01 and abs(s["x2"] - new_vx) < 0.01 for s in extra_segs):
                    x_top = 60.040
                    x_bot = round(x_top + (50.75 - new_vy), 3)  # 61.270
                    extra_segs.append({"net": "VCC_PRI_15V", "layer": 2, "x1": 59.595, "y1": 50.75, "x2": x_top, "y2": 50.75, "w": w})
                    extra_segs.append({"net": "VCC_PRI_15V", "layer": 2, "x1": x_top, "y1": 50.75, "x2": x_bot, "y2": new_vy, "w": w})
                    extra_segs.append({"net": "VCC_PRI_15V", "layer": 2, "x1": x_bot, "y1": new_vy, "x2": new_vx, "y2": new_vy, "w": w})
                continue
            # L2 track y=43.809 run (C305.1 59.25,42.75 -> D301.2 63.786,46.75)
            new_y_bot = 43.735
            if lay == 2 and abs(y1 - y2) < 0.02 and abs(y1 - 43.809) < 0.03 and 59.2 <= min(x1, x2) and max(x1, x2) <= 62.2:
                x_left = round(59.25 + (new_y_bot - 43.626), 3)  # 59.359
                x_right = round(63.786 - (45.575 - new_y_bot), 3)  # 61.946
                keep_tracks.append({"net": "VCC_PRI_15V", "layer": 2, "x1": x_left, "y1": new_y_bot, "x2": x_right, "y2": new_y_bot, "w": w})
                continue
            if lay == 2 and abs(x1 - 59.25) < 0.02 and abs(x2 - 59.25) < 0.02 and min(y1, y2) <= 42.8 and 43.6 <= max(y1, y2) <= 43.8:
                keep_tracks.append({"net": "VCC_PRI_15V", "layer": 2, "x1": 59.25, "y1": 42.75, "x2": 59.25, "y2": 43.626, "w": w})
                continue
            if lay == 2 and ((abs(x1 - 59.25) < 0.02 and abs(y1 - 43.70) < 0.03) or (abs(x2 - 59.25) < 0.02 and abs(y2 - 43.70) < 0.03)):
                keep_tracks.append({"net": "VCC_PRI_15V", "layer": 2, "x1": 59.25, "y1": 43.626, "x2": 59.359, "y2": new_y_bot, "w": w})
                continue
            if lay == 2 and ((abs(x1 - 63.786) < 0.03 and abs(y1 - 45.575) < 0.03 and abs(y2 - 43.809) < 0.03) or (abs(x2 - 63.786) < 0.03 and abs(y2 - 45.575) < 0.03 and abs(y1 - 43.809) < 0.03)):
                x_right = round(63.786 - (45.575 - new_y_bot), 3)
                keep_tracks.append({"net": "VCC_PRI_15V", "layer": 2, "x1": x_right, "y1": new_y_bot, "x2": 63.786, "y2": 45.575, "w": w})
                continue
            keep_tracks.append(tr)
        tracks_list[:] = keep_tracks + extra_segs

    def prune_sliver_tracks(tracks_list: list[dict], min_len: float = 0.01) -> int:
        before = len(tracks_list)
        seen = set()
        cleaned = []
        for tr in tracks_list:
            x1, y1, x2, y2 = round(float(tr["x1"]), 3), round(float(tr["y1"]), 3), round(float(tr["x2"]), 3), round(float(tr["y2"]), 3)
            if math.hypot(x2 - x1, y2 - y1) < min_len:
                continue
            k = (tr["net"], int(tr["layer"]), min((x1, y1), (x2, y2)), max((x1, y1), (x2, y2)))
            if k in seen:
                continue
            seen.add(k)
            cleaned.append({**tr, "x1": x1, "y1": y1, "x2": x2, "y2": y2})
        tracks_list[:] = cleaned
        return before - len(cleaned)

    def merge_collinear_tracks(tracks_list: list[dict], vias_list: list[dict], epcb_path: Path) -> int:
        """Merge strictly collinear adjacent same-(net, layer, width) segments at degree-2 junctions
        that are not on a pad or via center, preserving exact copper geometry and 0/45/90 angles."""
        before = len(tracks_list)
        data_ep = audit.parse_epcb2_safety(epcb_path)
        pinned_by_layer: dict[int, list[tuple[float, float]]] = {1: [], 2: [], 15: [], 16: []}
        for c in data_ep["components"].values():
            for p in c["pads"]:
                for lay in p["layers"]:
                    if lay in pinned_by_layer:
                        pinned_by_layer[lay].append((float(p["x_mm"]), float(p["y_mm"])))
        for v in vias_list:
            vx, vy = float(v["x"]), float(v["y"])
            for lay in pinned_by_layer:
                pinned_by_layer[lay].append((vx, vy))

        def is_pinned(lay: int, pt: tuple[float, float]) -> bool:
            px, py = pt
            for qx, qy in pinned_by_layer.get(lay, ()):
                if abs(px - qx) <= 0.03 and abs(py - qy) <= 0.03:
                    return True
            return False

        def seg_dir_bucket(p1: tuple[float, float], p2: tuple[float, float]) -> int | None:
            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            if abs(dx) < 1e-4 and abs(dy) < 1e-4:
                return None
            if abs(dy) <= 0.002:
                return 0  # horizontal
            if abs(dx) <= 0.002:
                return 1  # vertical
            if abs(abs(dx) - abs(dy)) <= 0.004:
                return 2 if (dx * dy) > 0 else 3  # +45 or -45
            return None

        groups: dict[tuple[str, int, float], list[dict]] = collections.defaultdict(list)
        for tr in tracks_list:
            groups[(tr["net"], int(tr["layer"]), round(float(tr["w"]), 3))].append(tr)

        merged_all: list[dict] = []
        for (net, lay, w), segs in groups.items():
            # Represent edges as [p1, p2, alive]
            edges = [[(round(float(s["x1"]), 3), round(float(s["y1"]), 3)),
                      (round(float(s["x2"]), 3), round(float(s["y2"]), 3)), True] for s in segs]
            changed = True
            while changed:
                changed = False
                adj: dict[tuple[float, float], list[int]] = collections.defaultdict(list)
                for idx, e in enumerate(edges):
                    if e[2]:
                        adj[e[0]].append(idx)
                        adj[e[1]].append(idx)
                for pt, inc in list(adj.items()):
                    if len(inc) != 2 or is_pinned(lay, pt):
                        continue
                    i1, i2 = inc
                    if not (edges[i1][2] and edges[i2][2]):
                        continue
                    e1, e2 = edges[i1], edges[i2]
                    other1 = e1[1] if e1[0] == pt else e1[0]
                    other2 = e2[1] if e2[0] == pt else e2[0]
                    if other1 == other2:
                        continue
                    b1 = seg_dir_bucket(other1, pt)
                    b2 = seg_dir_bucket(pt, other2)
                    b12 = seg_dir_bucket(other1, other2)
                    if b1 is not None and b1 == b2 and b1 == b12:
                        # Ensure pt is strictly between other1 and other2 (no foldback)
                        vx1, vy1 = pt[0] - other1[0], pt[1] - other1[1]
                        vx2, vy2 = other2[0] - pt[0], other2[1] - pt[1]
                        if vx1 * vx2 + vy1 * vy2 > 0:
                            edges[i1][0], edges[i1][1] = other1, other2
                            edges[i2][2] = False
                            changed = True
                            break
            for p1, p2, alive in edges:
                if alive and math.hypot(p2[0] - p1[0], p2[1] - p1[1]) >= 0.01:
                    merged_all.append({"net": net, "layer": lay, "x1": p1[0], "y1": p1[1], "x2": p2[0], "y2": p2[1], "w": w})

        tracks_list[:] = merged_all
        return before - len(merged_all)

    def collapse_octilinear_staircases(tracks_list: list[dict], vias_list: list[dict], epcb_path: Path, max_dev_mm: float = 0.75) -> int:
        """Safely simplify multi-step 0/45/90 staircases into 2-segment strict 0/45/90 doglegs
        ONLY when the replacement clears all foreign pads, vias, tracks, pours, and slots/holes."""
        before = len(tracks_list)
        data_ep = audit.parse_epcb2_safety(epcb_path)
        spec_sc = json.loads(json.dumps(audit.DEFAULT_SAFETY_SPEC))
        spec_sc["domain_patterns"]["PRI_HV_BUS"] = [p for p in spec_sc["domain_patterns"]["PRI_HV_BUS"] if p != r"^HV_"]
        spec_sc["domain_patterns"]["PRI_AC_L"].append(r"^AC_AUX_")
        spec_sc["domain_patterns"]["PRI_GND"].extend([r"^VDD_VIPER$", r"^AUX_PRI_RECT$", r"^AUX_PRI_AC$", r"^HS1_OTP_", r"^LNK_"])

        def dom_of(n: str) -> str:
            return audit.classify_safety_domain(n, spec_sc) if n else ""

        def req_clr(da: str, db: str, lay: int) -> float:
            if (da == "SEC") != (db == "SEC"):
                return 8.40
            if "PE" in (da, db):
                return 2.75
            pair = {da, db}
            if pair in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}):
                return 2.20 if lay in (1, 2) else 2.35
            if pair in ({"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}):
                return 0.70 if lay in (1, 2) else 2.35
            return 0.24

        # Spatial items per layer
        pads_by_lay: dict[int, list[tuple[str, str, object, tuple[float, float, float, float]]]] = {1: [], 2: [], 15: [], 16: []}
        pinned_by_lay: dict[int, list[tuple[float, float]]] = {1: [], 2: [], 15: [], 16: []}
        for c in data_ep["components"].values():
            for p in c["pads"]:
                pnet = p["net"] or ""
                pdom = dom_of(pnet)
                b = p["geom"].bounds
                for lay in p["layers"]:
                    if lay in pads_by_lay:
                        pads_by_lay[lay].append((pnet, pdom, p["geom"], b))
                        pinned_by_lay[lay].append((float(p["x_mm"]), float(p["y_mm"])))

        vias_info = []
        for v in vias_list:
            vx, vy, vr = float(v["x"]), float(v["y"]), float(v.get("dia", 0.6)) * 0.5
            vnet = v["net"] or ""
            vdom = dom_of(vnet)
            vg = Point(vx, vy).buffer(vr)
            vias_info.append((vnet, vdom, vg, vg.bounds))
            for lay in pinned_by_lay:
                pinned_by_lay[lay].append((vx, vy))

        pours_by_lay: dict[int, list[tuple[str, str, object, tuple[float, float, float, float]]]] = {1: [], 2: [], 15: [], 16: []}
        for pp in data_ep["poured_polys"]:
            lay = pp["layer"]
            if lay in pours_by_lay:
                pnet = pp["net"] or ""
                pours_by_lay[lay].append((pnet, dom_of(pnet), pp["geom"], pp["geom"].bounds))

        mech_geoms = [s["geom"] for s in data_ep.get("slots", [])] + [
            Point(h["x_mm"], h["y_mm"]).buffer(h["hole_w_mm"] * 0.5) for h in data_ep.get("loose_pads", [])
        ]
        mech_info = [(g, g.bounds) for g in mech_geoms]

        # Track geometry index per layer (updated in place as chains simplify)
        trks_by_lay: dict[int, list[tuple[int, str, str, object, float, tuple[float, float, float, float]]]] = {1: [], 2: [], 15: [], 16: []}
        for idx, t in enumerate(tracks_list):
            lay = int(t["layer"])
            if lay in trks_by_lay:
                g = LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])])
                trks_by_lay[lay].append((idx, t["net"], dom_of(t["net"]), g, float(t["w"]) * 0.5, g.bounds))

        # Precompute all endpoints & degrees across ALL widths per (net, layer) so we NEVER break T-junctions or width transitions!
        all_deg_nl: dict[tuple[str, int, tuple[float, float]], int] = collections.defaultdict(int)
        all_pts_nl: dict[tuple[str, int], set[tuple[float, float]]] = collections.defaultdict(set)
        for tr in tracks_list:
            nl = (tr["net"], int(tr["layer"]))
            p1 = (round(float(tr["x1"]), 3), round(float(tr["y1"]), 3))
            p2 = (round(float(tr["x2"]), 3), round(float(tr["y2"]), 3))
            all_deg_nl[(nl[0], nl[1], p1)] += 1
            all_deg_nl[(nl[0], nl[1], p2)] += 1
            all_pts_nl[nl].add(p1)
            all_pts_nl[nl].add(p2)

        def is_pinned(net: str, lay: int, pt: tuple[float, float]) -> bool:
            if all_deg_nl.get((net, lay, pt), 0) != 2:
                return True
            px, py = pt
            for qx, qy in pinned_by_lay.get(lay, ()):
                if abs(px - qx) <= 0.12 and abs(py - qy) <= 0.12:
                    return True
            pt_g = Point(px, py)
            for pnet, _, pg, pb in pads_by_lay[lay]:
                if pnet == net and pb[0] - 0.15 <= px <= pb[2] + 0.15 and pb[1] - 0.15 <= py <= pb[3] + 0.15:
                    if pt_g.distance(pg) <= 0.15:
                        return True
            return False

        def dogleg_candidates(a: tuple[float, float], b: tuple[float, float]) -> list[list[tuple[float, float]]]:
            dx, dy = round(b[0] - a[0], 3), round(b[1] - a[1], 3)
            adx, ady = abs(dx), abs(dy)
            if adx < 0.003 or ady < 0.003 or abs(adx - ady) < 0.003:
                return [[a, b]]
            d = min(adx, ady)
            sx = 1.0 if dx > 0 else -1.0
            sy = 1.0 if dy > 0 else -1.0
            m1 = (round(a[0] + sx * d, 3), round(a[1] + sy * d, 3))
            m2 = (round(b[0] - sx * d, 3), round(b[1] - sy * d, 3))
            return [[a, m1, b], [a, m2, b]]

        def cand_clear(net: str, ndom: str, lay: int, w: float, pts: list[tuple[float, float]], orig_line: LineString) -> bool:
            cand_line = LineString(pts)
            # Stay tight to original corridor (never cut into power pour throats)
            for p in pts[1:-1]:
                if orig_line.distance(Point(p)) > max_dev_mm:
                    return False
            hr = w * 0.5
            cb = cand_line.bounds
            # Check board edge
            if cb[0] < 0.8 or cb[1] < 0.8 or cb[2] > 149.2 or cb[3] > 99.2:
                return False
            # Check mechanical slots/holes
            for mg, mb in mech_info:
                if mb[2] + hr + 0.5 < cb[0] or mb[0] - hr - 0.5 > cb[2] or mb[3] + hr + 0.5 < cb[1] or mb[1] - hr - 0.5 > cb[3]:
                    continue
                if cand_line.distance(mg) < hr + 0.45:
                    return False
            # Check foreign pads
            for pnet, pdom, pg, pb in pads_by_lay[lay]:
                if pnet == net:
                    continue
                c = req_clr(ndom, pdom, lay) if pnet else 0.30
                m = hr + c
                if pb[2] + m < cb[0] or pb[0] - m > cb[2] or pb[3] + m < cb[1] or pb[1] - m > cb[3]:
                    continue
                if cand_line.distance(pg) < m:
                    return False
            # Check foreign vias
            for vnet, vdom, vg, vb in vias_info:
                if vnet == net:
                    continue
                c = req_clr(ndom, vdom, lay) if vnet else 0.30
                m = hr + c
                if vb[2] + m < cb[0] or vb[0] - m > cb[2] or vb[3] + m < cb[1] or vb[1] - m > cb[3]:
                    continue
                if cand_line.distance(vg) < m:
                    return False
            # Check foreign pours (never intrude into any foreign pour)
            for pnet, pdom, pg, pb in pours_by_lay[lay]:
                if pnet == net:
                    continue
                c = req_clr(ndom, pdom, lay) if pnet else 0.30
                m = hr + c
                if pb[2] + m < cb[0] or pb[0] - m > cb[2] or pb[3] + m < cb[1] or pb[1] - m > cb[3]:
                    continue
                if cand_line.distance(pg) < m:
                    return False
            # Check foreign tracks on same layer
            for _, tnet, tdom, tg, thr, tb in trks_by_lay[lay]:
                if tnet == net:
                    continue
                c = req_clr(ndom, tdom, lay) if tnet else 0.30
                m = hr + thr + c
                if tb[2] + m < cb[0] or tb[0] - m > cb[2] or tb[3] + m < cb[1] or tb[1] - m > cb[3]:
                    continue
                if cand_line.distance(tg) < m:
                    return False
            return True

        # Group into maximal degree-2 chains per (net, layer, w)
        groups: dict[tuple[str, int, float], list[dict]] = collections.defaultdict(list)
        for tr in tracks_list:
            groups[(tr["net"], int(tr["layer"]), round(float(tr["w"]), 3))].append(tr)

        out_tracks: list[dict] = []
        for (net, lay, w), segs in groups.items():
            ndom = dom_of(net)
            adj: dict[tuple[float, float], list[int]] = collections.defaultdict(list)
            pts_edges: list[tuple[tuple[float, float], tuple[float, float]]] = []
            for i, s in enumerate(segs):
                p1 = (round(float(s["x1"]), 3), round(float(s["y1"]), 3))
                p2 = (round(float(s["x2"]), 3), round(float(s["y2"]), 3))
                pts_edges.append((p1, p2))
                adj[p1].append(i)
                adj[p2].append(i)

            used = [False] * len(segs)

            def is_terminal(pt: tuple[float, float]) -> bool:
                return len(adj[pt]) != 2 or is_pinned(net, lay, pt)

            chains: list[list[tuple[float, float]]] = []
            for pt in list(adj.keys()):
                if not is_terminal(pt):
                    continue
                for ei in adj[pt]:
                    if used[ei]:
                        continue
                    chain = [pt]
                    cur_e = ei
                    cur_p = pt
                    while True:
                        used[cur_e] = True
                        a, b = pts_edges[cur_e]
                        nxt = b if a == cur_p else a
                        chain.append(nxt)
                        if is_terminal(nxt):
                            break
                        inc = [k for k in adj[nxt] if not used[k]]
                        if not inc:
                            break
                        cur_e = inc[0]
                        cur_p = nxt
                    chains.append(chain)
            # Any remaining closed loops
            for ei in range(len(segs)):
                if not used[ei]:
                    used[ei] = True
                    a, b = pts_edges[ei]
                    chains.append([a, b])

            for chain in chains:
                if len(chain) < 4:
                    for p1, p2 in zip(chain[:-1], chain[1:]):
                        out_tracks.append({"net": net, "layer": lay, "x1": p1[0], "y1": p1[1], "x2": p2[0], "y2": p2[1], "w": w})
                    continue
                # Greedily collapse maximal sub-chains (j - i >= 3) into 1 or 2 octilinear segments
                simp = [chain[0]]
                i = 0
                n_ch = len(chain)
                while i < n_ch - 1:
                    best_j = i + 1
                    best_pts = [chain[i], chain[i + 1]]
                    # Try furthest j down to i+3
                    max_j = min(n_ch - 1, i + 12)
                    for j in range(max_j, i + 2, -1):
                        sub = chain[i : j + 1]
                        orig_line = LineString(sub)
                        sub_set = set(sub)
                        # Never collapse across an interior T-junction where another same-net track terminates on orig_line!
                        ob = orig_line.bounds
                        has_tjunc = False
                        for opt in all_pts_nl.get((net, lay), ()):
                            if opt in sub_set:
                                continue
                            if ob[0] - 0.25 <= opt[0] <= ob[2] + 0.25 and ob[1] - 0.25 <= opt[1] <= ob[3] + 0.25:
                                if orig_line.distance(Point(opt)) <= 0.25:
                                    has_tjunc = True
                                    break
                        if has_tjunc:
                            continue
                        found = None
                        for cand in dogleg_candidates(chain[i], chain[j]):
                            if len(cand) - 1 < (j - i) and cand_clear(net, ndom, lay, w, cand, orig_line):
                                found = cand
                                break
                        if found is not None:
                            best_j = j
                            best_pts = found
                            break
                    simp.extend(best_pts[1:])
                    i = best_j
                for p1, p2 in zip(simp[:-1], simp[1:]):
                    if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) >= 0.01:
                        out_tracks.append({"net": net, "layer": lay, "x1": p1[0], "y1": p1[1], "x2": p2[0], "y2": p2[1], "w": w})
                        g_new = LineString([p1, p2])
                        trks_by_lay[lay].append((-1, net, ndom, g_new, w * 0.5, g_new.bounds))

        tracks_list[:] = out_tracks
        return before - len(out_tracks)

    # 10) Append verified ratline bridges (if generated by gen_close_psu_ratlines.py)
    bridges_path = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_1\scripts\psu_v2_1_ratline_bridges.json")
    if bridges_path.exists():
        bdata = json.loads(bridges_path.read_text(encoding="utf-8"))
        bt = bdata.get("tracks", [])
        bv = bdata.get("vias", [])
        new_tracks.extend(bt)
        new_vias.extend(bv)
        print(f"  [RATLINE BRIDGES] Appended +{len(bt)} tracks, +{len(bv)} vias from {bridges_path.name}")

    adjust_vcc_near_d301(new_vias, new_tracks)
    nudged_cnt = nudge_grazing_vias(new_vias, new_tracks, list(pwr.get("vias", [])), EPCB)
    if nudged_cnt:
        print(f"[P1-3 SAFE NUDGE] Relocated {nudged_cnt} grazing via(s) cleanly clear of all SMD pads.")
    pruned_cnt = prune_sliver_tracks(new_tracks, min_len=0.01)
    if pruned_cnt:
        print(f"[SLIVER PRUNE] Removed {pruned_cnt} degenerate/duplicate track segment(s) (<0.01mm).")
    merged_cnt = merge_collinear_tracks(new_tracks, list(pwr.get("vias", [])) + list(new_vias), EPCB)
    if merged_cnt:
        print(f"[COLLINEAR MERGE] Merged {merged_cnt} collinear track segment(s) -> {len(new_tracks)} tracks.")
    stair_cnt = collapse_octilinear_staircases(new_tracks, list(pwr.get("vias", [])) + list(new_vias), EPCB)
    if stair_cnt:
        merged_cnt2 = merge_collinear_tracks(new_tracks, list(pwr.get("vias", [])) + list(new_vias), EPCB)
        print(f"[OCTILINEAR STAIRCASE SIMPLIFY] Collapsed {stair_cnt + merged_cnt2} staircase segment(s) -> {len(new_tracks)} tracks.")

    # P1-3 HARD GATE: Zero via-in-SMD-pad AND zero via-touch-SMD-pad!
    all_vias_check = list(pwr.get("vias", [])) + list(new_vias)
    via_in_cnt, via_touch_cnt, min_edge_gap, hits = verify_zero_via_in_smd_pad(all_vias_check, EPCB)
    print(f"[P1-3 VIA-IN-PAD GATE] total_vias={len(all_vias_check)}, via_in_smd_pad={via_in_cnt}, via_touch_smd_pad={via_touch_cnt}, min_via_to_smd_edge_mm={min_edge_gap}")
    if via_in_cnt > 0 or via_touch_cnt > 0:
        print("[P1-3 GATE FAIL] Sample violations:", json.dumps(hits[:15], ensure_ascii=False))
        return 2

    # Strict 0°/45°/90° angle audit across all signal tracks
    non_oct_tracks = []
    for tr in new_tracks:
        dx_a = abs(float(tr["x2"]) - float(tr["x1"]))
        dy_a = abs(float(tr["y2"]) - float(tr["y1"]))
        if max(dx_a, dy_a) < 0.02:
            continue
        ang_deg = math.degrees(math.atan2(dy_a, dx_a))
        dev_deg = min(abs(ang_deg - 0.0), abs(ang_deg - 45.0), abs(ang_deg - 90.0))
        if dev_deg > 1.0:
            non_oct_tracks.append({"net": tr["net"], "layer": tr["layer"], "ang_deg": round(ang_deg, 2), "pts": [(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])]})
    print(f"[OCTILINEAR 0/45/90 GATE] total_tracks={len(new_tracks)}, non_octilinear_tracks={len(non_oct_tracks)}")
    if non_oct_tracks:
        print("  Sample non-octilinear tracks:", non_oct_tracks[:10])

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
// Sweep any residual sub-0.02mm (<0.8 mil) dust-speck lines on copper layers
const allAfterLines = await eda.pcb_PrimitiveLine.getAll();
const tinyIds = allAfterLines.filter((l) => {{
  const lay = l.getState_Layer ? l.getState_Layer() : 0;
  if (![1, 2, 15, 16].includes(lay)) return false;
  return Math.hypot(l.getState_EndX() - l.getState_StartX(), l.getState_EndY() - l.getState_StartY()) < 0.8;
}}).map((l) => l.getState_PrimitiveId());
if (tinyIds.length) await eda.pcb_PrimitiveLine.delete(tinyIds);
await sleep(300);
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
