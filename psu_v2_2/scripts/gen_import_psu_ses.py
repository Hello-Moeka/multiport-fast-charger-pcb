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

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_2")
EPCB = ROOT / "project" / "高压功率板_850W_v2_2" / "pcb" / "PCB2.epcb2"
META_JSON = ROOT / "project" / "project_meta.json"
SES_PATH = ROOT / "project" / "psu_v2_2_board.ses"
PROT_PATH = ROOT / "project" / "psu_v2_2_dsn_protected.json"
PWR_PATH = ROOT / "project" / "psu_v2_2_power_pours_manifest.json"
OUT_MANIFEST = ROOT / "project" / "psu_v2_2_signal_routing_manifest.json"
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


def verify_zero_via_in_smd_pad(
    all_vias: list[dict],
    epcb_path: Path,
    min_ring_smd_mm: float = 0.20,
    min_hole_smd_mm: float = 0.35,
    min_ring_tht_mm: float = 0.20,
    min_hole_tht_mm: float = 0.35,
) -> tuple[int, int, int, int, float, float, list[dict]]:
    """
    P1-3 + Solder-Mask Via-Plugging (过孔塞油) Hard Gate:
    Checks every via against EVERY SMD pad, EVERY THT pad, and L5/L6 busbar openings.
    - via_in_smd_pad: via drill hole or center intersects any SMD pad.
    - via_touch_smd_pad: via outer copper ring touches/intersects any SMD pad (edge gap < 0.01 mm).
    - plug_smd_viol: via copper ring < 0.20 mm OR via drill hole edge < 0.35 mm to ANY SMD pad
      (prevents solder-mask plugging oil bleed / 冒油上盘 / 无法上锡 on JLCPCB 4L plugged vias).
    - plug_tht_viol: via copper ring < 0.20 mm OR via drill hole edge < 0.35 mm to ANY THT pad,
      or via drill hole edge < 0.50 mm to L5/L6 busbar solder-mask windows.
    """
    parsed = audit.parse_epcb2_safety(epcb_path)
    smd_pads = [
        (des, p["num"], p["net"], p["geom"])
        for des, c in parsed["components"].items()
        for p in c["pads"]
        if not p["is_tht"]
    ]
    tht_pads = [
        (des, p["num"], p["net"], p["geom"])
        for des, c in parsed["components"].items()
        for p in c["pads"]
        if p["is_tht"]
    ]
    busbar_geoms = []
    slots_path = ROOT / "project" / "psu_v2_2_slots_and_busbars.json"
    if slots_path.exists():
        scfg = json.loads(slots_path.read_text(encoding="utf-8"))
        for bz in scfg.get("busbar_zones", []):
            busbar_geoms.append((bz.get("id", "BUSBAR"), box(bz["x0"], bz["y0"], bz["x1"], bz["y1"])))

    via_in_cnt = 0
    via_touch_cnt = 0
    plug_smd_cnt = 0
    plug_tht_cnt = 0
    min_ring_gap = 999.0
    min_hole_gap = 999.0
    hits = []
    for v in all_vias:
        vx, vy = float(v["x"]), float(v["y"])
        vr_drill = float(v.get("drill", 0.30)) * 0.5
        vr_cu = float(v.get("dia", 0.60)) * 0.5
        vpt = Point(vx, vy)
        v_in = False
        v_touch = False
        v_plug_smd = False
        v_plug_tht = False
        for des, pnum, pnet, pgeom in smd_pads:
            d_center = float(vpt.distance(pgeom))
            ring_gap = d_center - vr_cu
            hole_gap = d_center - vr_drill
            if ring_gap < min_ring_gap:
                min_ring_gap = ring_gap
            if hole_gap < min_hole_gap:
                min_hole_gap = hole_gap
            if d_center <= vr_drill + 1e-4:
                v_in = True
                hits.append({"kind": "IN_PAD", "via": v, "pad": f"{des}.{pnum}", "pad_net": pnet, "ring_gap_mm": round(ring_gap, 4), "hole_gap_mm": round(hole_gap, 4)})
            elif ring_gap < 0.01:
                v_touch = True
                hits.append({"kind": "TOUCH_PAD", "via": v, "pad": f"{des}.{pnum}", "pad_net": pnet, "ring_gap_mm": round(ring_gap, 4), "hole_gap_mm": round(hole_gap, 4)})
            elif ring_gap < min_ring_smd_mm - 1e-4 or hole_gap < min_hole_smd_mm - 1e-4:
                v_plug_smd = True
                hits.append({"kind": "PLUG_SMD_CLOSE", "via": v, "pad": f"{des}.{pnum}", "pad_net": pnet, "same_net": (str(v.get("net")) == str(pnet)), "ring_gap_mm": round(ring_gap, 4), "hole_gap_mm": round(hole_gap, 4)})
        for des, pnum, pnet, pgeom in tht_pads:
            d_center = float(vpt.distance(pgeom))
            ring_gap = d_center - vr_cu
            hole_gap = d_center - vr_drill
            if ring_gap < min_ring_tht_mm - 1e-4 or hole_gap < min_hole_tht_mm - 1e-4:
                v_plug_tht = True
                hits.append({"kind": "PLUG_THT_CLOSE", "via": v, "pad": f"{des}.{pnum}", "pad_net": pnet, "ring_gap_mm": round(ring_gap, 4), "hole_gap_mm": round(hole_gap, 4)})
        for bid, bgeom in busbar_geoms:
            hole_gap = float(vpt.distance(bgeom)) - vr_drill
            if hole_gap < 0.50 - 1e-4:
                v_plug_tht = True
                hits.append({"kind": "PLUG_BUSBAR_CLOSE", "via": v, "pad": bid, "pad_net": "", "hole_gap_mm": round(hole_gap, 4)})
        if v_in:
            via_in_cnt += 1
        elif v_touch:
            via_touch_cnt += 1
        elif v_plug_smd:
            plug_smd_cnt += 1
        if v_plug_tht:
            plug_tht_cnt += 1
    return via_in_cnt, via_touch_cnt, plug_smd_cnt, plug_tht_cnt, round(min_ring_gap, 4), round(min_hole_gap, 4), hits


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
        spec["domain_patterns"]["PRI_HV_BUS"] = [p for p in spec["domain_patterns"]["PRI_HV_BUS"] if p != r"^HV_"] + [r"^HV_RECT_POS", r"^LNK_"]
        spec["domain_patterns"]["PRI_AC_L"].append(r"^AC_AUX_")
        spec["domain_patterns"]["PRI_GND"].extend([r"^HV_RECT_RET", r"^VDD_VIPER$", r"^AUX_PRI_RECT$", r"^AUX_PRI_AC$", r"^LLC_ISEN_SENSE$", r"^HS1_OTP_"])
        slots_cfg = json.loads((ROOT / "project" / "psu_v2_2_slots_and_busbars.json").read_text(encoding="utf-8"))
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

            # Via obstacle union (strict 过孔塞油: >= 0.24mm ring / >= 0.39mm drill from ALL SMD pads)
            v_obs = [static_ko.intersection(roi.buffer(4.0))]
            vr_m = 0.30
            for _, sp in smd_pads_m:
                if sp["geom"].intersects(roi.buffer(2.0)):
                    v_obs.append(sp["geom"].buffer(vr_m + 0.24))
            for o_des, op in all_pads_m:
                if o_des == "LOOSE" and op["geom"].intersects(roi.buffer(9.0)):
                    v_obs.append(op["geom"].buffer(vr_m + 0.45))
                elif op["net"] != mnet and op["geom"].intersects(roi.buffer(9.0)):
                    od = audit.classify_safety_domain(op["net"], spec)
                    v_obs.append(op["geom"].buffer(vr_m + max(safety_clr(mdom, od, l) for l in (1, 2, 15, 16))))
            for ov in vias_list + pwr_vias_m:
                if str(ov["net"]) != mnet:
                    vpt = Point(float(ov["x"]), float(ov["y"]))
                    if vpt.intersects(roi.buffer(9.0)):
                        od = audit.classify_safety_domain(str(ov["net"]), spec)
                        v_obs.append(vpt.buffer(vr_m + float(ov["dia"]) * 0.5 + max(safety_clr(mdom, od, l) for l in (1, 2, 15, 16))))
            for tr in tracks_list:
                if tr["net"] != mnet:  # a via pierces ALL 4 layers -> every foreign track counts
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

    def _is_vcc_iso_bridge(t: dict) -> bool:
        """The two static VCC_PRI_15V L15 bridge segments squeezing the V_PFC_400V mop-up via window (re-routed by A* instead)."""
        return (t["net"] == "VCC_PRI_15V" and int(t["layer"]) == 15
                and min(float(t["x1"]), float(t["x2"])) >= 63.9 and max(float(t["x1"]), float(t["x2"])) <= 75.8
                and 51.15 <= min(float(t["y1"]), float(t["y2"])) and max(float(t["y1"]), float(t["y2"])) <= 52.85)

    # The static ratline bridges are appended later in the flow; MOP-UP vias must nevertheless respect them (HV via vs PGND/VCC L15 bridge tracks).
    _br_path = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_2\scripts\psu_v2_2_ratline_bridges.json")
    _br_t, _br_v = [], []
    if _br_path.exists():
        _brd = json.loads(_br_path.read_text(encoding="utf-8"))
        _br_t, _br_v = [x for x in _brd.get("tracks", []) if not _is_vcc_iso_bridge(x)], list(_brd.get("vias", []))
    new_tracks.extend(_br_t)
    new_vias.extend(_br_v)
    mopup_remaining_ratlines(new_vias, new_tracks, pwr, EPCB)
    _br_ids = {id(x) for x in _br_t} | {id(x) for x in _br_v}
    new_tracks[:] = [x for x in new_tracks if id(x) not in _br_ids]
    new_vias[:] = [x for x in new_vias if id(x) not in _br_ids]

    # P1-3 + Solder-Mask Via-Plugging (过孔塞油) Safe Via Relocator:
    # Relocates ANY via with ring-to-pad < 0.20mm OR drill-to-pad < 0.35mm (against ANY SMD or THT pad)
    # using domain-aware HV safety checks and strictly 0°/45°/90° octilinear dog-bone bridges (or track sliding).
    # Prefers >= 0.25mm ring (>= 0.40mm drill) on same-net SMD fanout vias, with hard floor >= 0.203mm / >= 0.353mm.
    def nudge_grazing_vias(vias_list: list[dict], tracks_list: list[dict], pwr_vias_list: list[dict], epcb_path: Path) -> int:
        parsed_ep = audit.parse_epcb2_safety(epcb_path)
        spec_n = copy.deepcopy(audit.DEFAULT_SAFETY_SPEC)
        spec_n["domain_patterns"]["PRI_HV_BUS"] = [p for p in spec_n["domain_patterns"]["PRI_HV_BUS"] if p != r"^HV_"] + [r"^HV_RECT_POS", r"^LNK_"]
        spec_n["domain_patterns"]["PRI_AC_L"].append(r"^AC_AUX_")
        spec_n["domain_patterns"]["PRI_GND"].extend([r"^HV_RECT_RET", r"^VDD_VIPER$", r"^AUX_PRI_RECT$", r"^AUX_PRI_AC$", r"^LLC_ISEN_SENSE$", r"^HS1_OTP_"])
        slots_path_n = ROOT / "project" / "psu_v2_2_slots_and_busbars.json"
        slots_cfg_n = json.loads(slots_path_n.read_text(encoding="utf-8")) if slots_path_n.exists() else {}
        m3_ko_n = unary_union([Point(mx, my).buffer(4.10) for mx, my in slots_cfg_n.get("m3_centers_mm", [[4.5, 4.5], [145.5, 4.5], [4.5, 95.5], [145.5, 95.5]])])
        slot_ko_n = unary_union([box(s["x0"], s["y0"], s["x1"], s["y1"]).buffer(0.65) for s in slots_cfg_n.get("milling_slots", [])]) if slots_cfg_n.get("milling_slots") else Point().buffer(0)
        busbar_ko_n = unary_union([box(b["x0"], b["y0"], b["x1"], b["y1"]).buffer(0.65) for b in slots_cfg_n.get("busbar_zones", [])]) if slots_cfg_n.get("busbar_zones") else Point().buffer(0)
        mech_ko_n = unary_union([g for g in (m3_ko_n, slot_ko_n, busbar_ko_n) if not g.is_empty])

        def _dom_n(net_name: str) -> str:
            return audit.classify_safety_domain(net_name, spec_n) if net_name else ""

        def _req_clr_n(d1: str, d2: str, lay: int, base: float = 0.165) -> float:
            if not d1 or not d2:
                return max(base, 0.25)
            if (d1 == "SEC") != (d2 == "SEC"):
                return 8.10
            if "PE" in (d1, d2):
                return 2.65
            if {d1, d2} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}):
                return 2.02 if lay in (1, 2) else 2.20
            if {d1, d2} in ({"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}):
                return 2.10 if lay in (15, 16) else 0.55
            return base

        all_pads_n = []
        for des, c in parsed_ep["components"].items():
            for p in c["pads"]:
                all_pads_n.append({
                    "des": des, "num": p["num"], "net": p["net"], "dom": _dom_n(p["net"]),
                    "layers": {1, 2, 15, 16} if p["is_tht"] else set(p["layers"]),
                    "is_tht": p["is_tht"], "x": float(p["x_mm"]), "y": float(p["y_mm"]), "geom": p["geom"],
                })
        for lp in parsed_ep.get("loose_pads", []):
            if lp.get("plated"):
                all_pads_n.append({
                    "des": "LOOSE", "num": "0", "net": "", "dom": "",
                    "layers": {1, 2, 15, 16}, "is_tht": True,
                    "x": float(lp["x_mm"]), "y": float(lp["y_mm"]), "geom": lp["geom"],
                })
        smd_pads_n = [p for p in all_pads_n if p["des"] != "LOOSE" and not p["is_tht"]]
        tht_pads_n = [p for p in all_pads_n if p["is_tht"]]

        # Close-pin collars where HV and PGND pins of the SAME package are naturally < 2.2mm apart
        close_collar_parts = []
        for des, c in parsed_ep["components"].items():
            for i, p1 in enumerate(c["pads"]):
                for p2 in c["pads"][i + 1:]:
                    if p1["net"] and p2["net"] and p1["net"] != p2["net"]:
                        d1, d2 = _dom_n(p1["net"]), _dom_n(p2["net"])
                        if {d1, d2} == {"PRI_HV_BUS", "PRI_GND"} and float(p1["geom"].distance(p2["geom"])) < 2.2:
                            close_collar_parts.append(p1["geom"].buffer(1.4))
                            close_collar_parts.append(p2["geom"].buffer(1.4))
        close_collar_n = unary_union(close_collar_parts) if close_collar_parts else Point().buffer(0)

        def _oct_candidates(a: tuple[float, float], b: tuple[float, float]) -> list[list[tuple[float, float]]]:
            ax, ay = round(a[0], 3), round(a[1], 3)
            bx, by = round(b[0], 3), round(b[1], 3)
            dx, dy = round(bx - ax, 3), round(by - ay, 3)
            adx, ady = abs(dx), abs(dy)
            if max(adx, ady) < 0.004:
                return []
            if adx < 0.002 or ady < 0.002 or abs(adx - ady) <= 0.003:
                return [[(ax, ay), (bx, by)]]
            d45 = round(min(adx, ady), 3)
            sx = 1.0 if dx > 0 else -1.0
            sy = 1.0 if dy > 0 else -1.0
            # Bend 1: 45-deg first, then ortho
            m1 = (round(ax + sx * d45, 3), round(ay + sy * d45, 3))
            # Bend 2: ortho first, then 45-deg
            m2 = (round(bx - sx * d45, 3), round(by - sy * d45, 3))
            return [[(ax, ay), m1, (bx, by)], [(ax, ay), m2, (bx, by)]]

        # Pre-index tracks with geometry & domain for fast spatial filtering
        tr_records = []
        for idx_t, tr in enumerate(tracks_list):
            tr_records.append({
                "idx": idx_t, "tr": tr, "net": str(tr["net"]), "dom": _dom_n(str(tr["net"])),
                "layer": int(tr["layer"]), "w": float(tr["w"]),
                "geom": LineString([(float(tr["x1"]), float(tr["y1"])), (float(tr["x2"]), float(tr["y2"]))]),
            })

        moved = 0
        failed_vias = []
        DIRS_8 = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]

        for v in vias_list:
            vx, vy = float(v["x"]), float(v["y"])
            vr = float(v.get("dia", 0.60)) * 0.5
            hr_drill = float(v.get("drill", 0.30)) * 0.5
            vnet = str(v["net"])
            vdom = _dom_n(vnet)
            vpt = Point(vx, vy)

            min_smd_ring = min((float(vpt.distance(p["geom"])) - vr for p in smd_pads_n), default=99.0)
            min_smd_hole = min((float(vpt.distance(p["geom"])) - hr_drill for p in smd_pads_n), default=99.0)
            min_tht_ring = min((float(vpt.distance(p["geom"])) - vr for p in tht_pads_n), default=99.0)
            min_tht_hole = min((float(vpt.distance(p["geom"])) - hr_drill for p in tht_pads_n), default=99.0)

            if min_smd_ring >= 0.202 and min_smd_hole >= 0.352 and min_tht_ring >= 0.202 and min_tht_hole >= 0.352:
                continue

            # Determine exact layers that actually connect to this via
            touch_lays: set[int] = set()
            incident_tracks = []
            for rec in tr_records:
                if rec["net"] == vnet:
                    tr = rec["tr"]
                    if math.hypot(float(tr["x1"]) - vx, float(tr["y1"]) - vy) < 0.06 or math.hypot(float(tr["x2"]) - vx, float(tr["y2"]) - vy) < 0.06:
                        touch_lays.add(rec["layer"])
                        incident_tracks.append(rec)
            for p in all_pads_n:
                if p["net"] == vnet and float(vpt.distance(p["geom"])) < vr + 0.08:
                    touch_lays.update(p["layers"])
            if not touch_lays:
                touch_lays.add(2)

            near_pad = min(smd_pads_n + tht_pads_n, key=lambda p: float(vpt.distance(p["geom"])) - vr)
            is_same_net_fanout = (near_pad["net"] == vnet and not near_pad["is_tht"])

            # Local spatial filter for speed
            roi_n = Point(vx, vy).buffer(11.5)
            local_pads = [p for p in all_pads_n if p["geom"].intersects(roi_n)]
            local_smd = [p for p in smd_pads_n if p["geom"].intersects(roi_n)]
            local_tht = [p for p in tht_pads_n if p["geom"].intersects(roi_n)]
            local_tracks = [rec for rec in tr_records if rec["net"] != vnet and rec["geom"].intersects(roi_n)]
            local_vias = [ov for ov in (vias_list + pwr_vias_list) if ov is not v and math.hypot(float(ov["x"]) - vx, float(ov["y"]) - vy) < 11.5]
            in_close_collar = (not close_collar_n.is_empty) and (close_collar_n.contains(vpt) or float(close_collar_n.distance(vpt)) < 0.15)

            # Build candidate coordinates:
            # 1) Slide along each incident track (cleanest zero-jog move!)
            cand_pts: list[tuple[float, float, float]] = []  # (dist, nx, ny)
            seen_xy: set[tuple[int, int]] = set()

            def _add_cand(cx: float, cy: float) -> None:
                cx_r, cy_r = round(cx, 3), round(cy, 3)
                if not (1.0 <= cx_r <= 149.0 and 1.0 <= cy_r <= 99.0):
                    return
                key = (int(round(cx_r * 100)), int(round(cy_r * 100)))
                if key in seen_xy:
                    return
                seen_xy.add(key)
                cand_pts.append((math.hypot(cx_r - vx, cy_r - vy), cx_r, cy_r))

            for rec in incident_tracks:
                tr = rec["tr"]
                if math.hypot(float(tr["x1"]) - vx, float(tr["y1"]) - vy) < 0.06:
                    ox, oy = float(tr["x2"]), float(tr["y2"])
                else:
                    ox, oy = float(tr["x1"]), float(tr["y1"])
                seg_l = math.hypot(ox - vx, oy - vy)
                if seg_l >= 0.08:
                    ux, uy = (ox - vx) / seg_l, (oy - vy) / seg_l
                    for sd in [0.05, 0.10, 0.16, 0.22, 0.28, 0.35, 0.45, 0.60, 0.80, 1.05, 1.35, 1.70, 2.10]:
                        if sd <= seg_l + 0.60:
                            _add_cand(vx + ux * sd, vy + uy * sd)

            # 2) 8 octilinear directions at fine radii
            for dist_step in [0.04, 0.08, 0.12, 0.16, 0.20, 0.25, 0.30, 0.38, 0.48, 0.60, 0.75, 0.95, 1.20, 1.50, 1.85, 2.25, 2.70]:
                d45 = dist_step / math.sqrt(2.0)
                for dx_u, dy_u in DIRS_8:
                    if dx_u != 0 and dy_u != 0:
                        _add_cand(vx + dx_u * d45, vy + dy_u * d45)
                    else:
                        _add_cand(vx + dx_u * dist_step, vy + dy_u * dist_step)

            # 3) Dense 2D grid around (vx, vy) for 2-segment octilinear dog-bones in tight SOIC/SOT pockets
            for ix in range(-18, 19):
                for iy in range(-18, 19):
                    if ix == 0 and iy == 0:
                        continue
                    dx_g, dy_g = ix * 0.14, iy * 0.14
                    if dx_g * dx_g + dy_g * dy_g <= 2.65 * 2.65:
                        _add_cand(vx + dx_g, vy + dy_g)

            cand_pts.sort(key=lambda item: item[0])

            def _check_candidate(nx: float, ny: float, req_ring_smd: float, req_ring_tht: float, base_clr: float) -> dict[int, list[tuple[float, float]]] | None:
                npt = Point(nx, ny)
                if not mech_ko_n.is_empty and float(npt.distance(mech_ko_n)) < vr:
                    return None
                # Strict solder-mask plugging clearance to ALL SMD & THT pads
                for sp in local_smd:
                    dc = float(npt.distance(sp["geom"]))
                    if dc - vr < req_ring_smd or dc - hr_drill < req_ring_smd + 0.15:
                        return None
                for tp in local_tht:
                    dc = float(npt.distance(tp["geom"]))
                    if dc - vr < req_ring_tht or dc - hr_drill < req_ring_tht + 0.15:
                        return None
                # Domain-aware foreign pad clearance across ALL pad layers
                for p in local_pads:
                    if p["net"] != vnet:
                        c_pad = max(_req_clr_n(vdom, p["dom"], lay, max(base_clr, 0.18)) for lay in p["layers"])
                        if in_close_collar and c_pad > 0.5 and close_collar_n.intersects(p["geom"]):
                            c_pad = max(base_clr, 0.22)
                        if float(npt.distance(p["geom"])) - vr < c_pad:
                            return None
                # Other vias (same-net >= 0.78mm c2c; foreign domain-aware)
                for ov in local_vias:
                    ov_r = float(ov.get("dia", 0.60)) * 0.5
                    dc_v = math.hypot(nx - float(ov["x"]), ny - float(ov["y"]))
                    if str(ov["net"]) == vnet:
                        if dc_v < 0.78:
                            return None
                    else:
                        od = _dom_n(str(ov["net"]))
                        c_v = max(_req_clr_n(vdom, od, lay, base_clr) for lay in (1, 2, 15, 16))
                        if dc_v < vr + ov_r + c_v:
                            return None
                # Foreign tracks across all layers
                for rec in local_tracks:
                    c_tr = _req_clr_n(vdom, rec["dom"], rec["layer"], base_clr)
                    if in_close_collar and c_tr > 0.5 and rec["layer"] in (1, 2) and close_collar_n.intersects(rec["geom"]):
                        c_tr = base_clr
                    if float(npt.distance(rec["geom"])) < vr + rec["w"] * 0.5 + c_tr:
                        return None

                # Verify clean 0°/45°/90° dog-bone bridge on EVERY touched layer
                bw_half = 0.085
                chosen_paths: dict[int, list[tuple[float, float]]] = {}
                cands_oct = _oct_candidates((vx, vy), (nx, ny))
                if not cands_oct:
                    return None
                for lay in sorted(touch_lays):
                    lay_ok = None
                    for pts_path in cands_oct:
                        ls = LineString(pts_path)
                        ok_l = True
                        if not mech_ko_n.is_empty and float(ls.distance(mech_ko_n)) < bw_half:
                            ok_l = False
                        if ok_l:
                            for p in local_pads:
                                if p["net"] != vnet and (lay in p["layers"]):
                                    c_p = _req_clr_n(vdom, p["dom"], lay, base_clr)
                                    if in_close_collar and c_p > 0.5 and lay in (1, 2) and close_collar_n.intersects(p["geom"]):
                                        c_p = base_clr
                                    if float(ls.distance(p["geom"])) < bw_half + c_p:
                                        ok_l = False
                                        break
                        if ok_l:
                            for ov in local_vias:
                                if str(ov["net"]) != vnet:
                                    c_v = _req_clr_n(vdom, _dom_n(str(ov["net"])), lay, base_clr)
                                    if float(ls.distance(Point(float(ov["x"]), float(ov["y"])))) < float(ov.get("dia", 0.60)) * 0.5 + bw_half + c_v:
                                        ok_l = False
                                        break
                        if ok_l:
                            for rec in local_tracks:
                                if rec["layer"] == lay:
                                    c_t = _req_clr_n(vdom, rec["dom"], lay, base_clr)
                                    if in_close_collar and c_t > 0.5 and lay in (1, 2) and close_collar_n.intersects(rec["geom"]):
                                        c_t = base_clr
                                    if float(ls.distance(rec["geom"])) < rec["w"] * 0.5 + bw_half + c_t:
                                        ok_l = False
                                        break
                        if ok_l:
                            lay_ok = pts_path
                            break
                    if lay_ok is None:
                        return None
                    chosen_paths[lay] = lay_ok
                return chosen_paths

            # Tiered search: prefer >=0.25mm ring (>=0.40mm drill) for same-net fanout, strict floor >=0.203mm (>=0.353mm drill)
            tiers = (
                [(0.25, 0.22, 0.175), (0.215, 0.205, 0.168), (0.203, 0.203, 0.158), (0.202, 0.202, 0.148)]
                if is_same_net_fanout
                else [(0.215, 0.215, 0.175), (0.205, 0.205, 0.165), (0.202, 0.202, 0.150)]
            )
            best_res = None
            for req_smd, req_tht, bclr in tiers:
                for _, nx, ny in cand_pts:
                    paths_map = _check_candidate(nx, ny, req_smd, req_tht, bclr)
                    if paths_map is not None:
                        best_res = (nx, ny, paths_map)
                        break
                if best_res is not None:
                    break

            if best_res is not None:
                nx, ny, paths_map = best_res
                for tl, pts_path in paths_map.items():
                    for pa, pb in zip(pts_path[:-1], pts_path[1:]):
                        if math.hypot(pb[0] - pa[0], pb[1] - pa[1]) >= 0.005:
                            new_tr = {"net": vnet, "layer": tl, "x1": pa[0], "y1": pa[1], "x2": pb[0], "y2": pb[1], "w": 0.17}
                            tracks_list.append(new_tr)
                            tr_records.append({
                                "idx": len(tracks_list) - 1, "tr": new_tr, "net": vnet, "dom": vdom,
                                "layer": tl, "w": 0.17, "geom": LineString([pa, pb]),
                            })
                v["x"], v["y"] = nx, ny
                moved += 1
                new_ring = min((float(Point(nx, ny).distance(p["geom"])) - vr for p in local_smd + local_tht), default=99.0)
                print(f"  [VIA-PLUG SAFE] Moved {vnet:18s} ({vx:.3f},{vy:.3f}) -> ({nx:.3f},{ny:.3f}) away from {near_pad['des']}.{near_pad['num']} (ring={new_ring:.3f}mm, hole={new_ring+vr-hr_drill:.3f}mm)")
            else:
                failed_vias.append((vnet, vx, vy, f"{near_pad['des']}.{near_pad['num']}", round(min(min_smd_ring, min_tht_ring), 3)))
        if failed_vias:
            print(f"  [VIA-PLUG WARN] {len(failed_vias)} via(s) could not auto-relocate cleanly: {failed_vias}")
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
        spec_sc["domain_patterns"]["PRI_HV_BUS"] = [p for p in spec_sc["domain_patterns"]["PRI_HV_BUS"] if p != r"^HV_"] + [r"^HV_RECT_POS", r"^LNK_"]
        spec_sc["domain_patterns"]["PRI_AC_L"].append(r"^AC_AUX_")
        spec_sc["domain_patterns"]["PRI_GND"].extend([r"^HV_RECT_RET", r"^VDD_VIPER$", r"^AUX_PRI_RECT$", r"^AUX_PRI_AC$", r"^HS1_OTP_"])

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
    bridges_path = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_2\scripts\psu_v2_2_ratline_bridges.json")
    if bridges_path.exists():
        bdata = json.loads(bridges_path.read_text(encoding="utf-8"))
        bt = [x for x in bdata.get("tracks", []) if not _is_vcc_iso_bridge(x)]
        bv = bdata.get("vias", [])
        new_tracks.extend(bt)
        new_vias.extend(bv)
        print(f"  [RATLINE BRIDGES] Appended +{len(bt)} tracks, +{len(bv)} vias from {bridges_path.name}")

    def dedup_same_net_vias(vias_list: list[dict], tracks_list: list[dict], fixed_vias: list[dict], min_center_mm: float = 0.78) -> int:
        """Eliminate same-net overlapping/grazing via pairs (<0.78mm center-to-center)
        and re-snap incident track endpoints to the surviving via with strict 0/45/90 segments."""
        kept: list[dict] = []
        remap: list[tuple[str, float, float, float, float]] = []
        all_anchors = [{"net": v["net"], "x": float(v["x"]), "y": float(v["y"])} for v in fixed_vias]
        for v in vias_list:
            vn, vx, vy = v["net"], float(v["x"]), float(v["y"])
            target = None
            for a in all_anchors:
                if a["net"] == vn and math.hypot(vx - a["x"], vy - a["y"]) < min_center_mm:
                    target = a
                    break
            if target is not None:
                remap.append((vn, vx, vy, target["x"], target["y"]))
            else:
                kept.append(v)
                all_anchors.append({"net": vn, "x": vx, "y": vy})
        if not remap:
            return 0
        vias_list[:] = kept
        extra_tracks: list[dict] = []
        for vn, ox, oy, nx, ny in remap:
            touched_layers: set[int] = set()
            for tr in tracks_list:
                if tr["net"] != vn:
                    continue
                if math.hypot(float(tr["x1"]) - ox, float(tr["y1"]) - oy) <= 0.06:
                    touched_layers.add(int(tr["layer"]))
                if math.hypot(float(tr["x2"]) - ox, float(tr["y2"]) - oy) <= 0.06:
                    touched_layers.add(int(tr["layer"]))
            dx, dy = round(nx - ox, 3), round(ny - oy, 3)
            adx, ady = abs(dx), abs(dy)
            if adx < 1e-4 and ady < 1e-4:
                continue
            if adx < 1e-4 or ady < 1e-4 or abs(adx - ady) <= 0.002:
                pts = [(round(ox, 3), round(oy, 3)), (round(nx, 3), round(ny, 3))]
            else:
                d45 = round(min(adx, ady), 3)
                mx = round(ox + (d45 if dx > 0 else -d45), 3)
                my = round(oy + (d45 if dy > 0 else -d45), 3)
                pts = [(round(ox, 3), round(oy, 3)), (mx, my), (round(nx, 3), round(ny, 3))]
            for lay in sorted(touched_layers):
                for p1, p2 in zip(pts[:-1], pts[1:]):
                    if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) >= 0.01:
                        extra_tracks.append({"net": vn, "layer": lay, "x1": p1[0], "y1": p1[1], "x2": p2[0], "y2": p2[1], "w": 0.17})
        tracks_list.extend(extra_tracks)
        return len(remap)

    # v2.2 Surgical Throat Release:
    # 1) Move PFC_VSENSE (59.58,63.58)->(59.25,60.50) & PFC_VS_M2 (59.41,62.74)->(57.00,61.00) south out of LLC_RES_NODE L1 corridor!
    # 2) Move PGND L1 jump vias (14.03,56.60)->(20.25,51.25) & (11.97,54.12)->(9.75,51.00) out of AC_N_IN L2 corridor!
    def _oct_segs_simple(net_s: str, lay_s: int, p0: tuple[float, float], p1: tuple[float, float], w_s: float = 0.17) -> list[dict]:
        x0_s, y0_s = round(p0[0], 3), round(p0[1], 3)
        x1_s, y1_s = round(p1[0], 3), round(p1[1], 3)
        dx_s, dy_s = round(x1_s - x0_s, 3), round(y1_s - y0_s, 3)
        adx_s, ady_s = abs(dx_s), abs(dy_s)
        if max(adx_s, ady_s) < 0.01:
            return []
        if adx_s < 1e-3 or ady_s < 1e-3 or abs(adx_s - ady_s) <= 0.003:
            pts_s = [(x0_s, y0_s), (x1_s, y1_s)]
        else:
            d45 = round(min(adx_s, ady_s), 3)
            mx_s = round(x0_s + (d45 if dx_s > 0 else -d45), 3)
            my_s = round(y0_s + (d45 if dy_s > 0 else -d45), 3)
            pts_s = [(x0_s, y0_s), (mx_s, my_s), (x1_s, y1_s)]
        return [{"net": net_s, "layer": lay_s, "x1": a[0], "y1": a[1], "x2": b[0], "y2": b[1], "w": w_s}
                for a, b in zip(pts_s[:-1], pts_s[1:]) if math.hypot(b[0] - a[0], b[1] - a[1]) >= 0.01]

    # Note: PFC_VSENSE & PFC_VS_M2 throat release out of LLC_RES_NODE L1 is now executed
    # inside relocate_stubborn_plug_vias() via collision-free & via-plug-safe multi-layer A*
    # (preventing L2/L15 collisions with EMI_BLEED_M2, R104.1, and each other).

    # Remove PGND L1/L2 bridge crossing AC_N_IN L2 at (14.03,56.60)<->(11.97,54.12) and drop clean L15 PGND vias at (20.25,51.25) & (9.75,51.00)
    pgnd_v_removed = 0
    kept_v_pgnd = []
    for v in new_vias:
        if v["net"] == "PGND" and (
            math.hypot(float(v["x"]) - 14.03, float(v["y"]) - 56.60) < 0.30 or
            math.hypot(float(v["x"]) - 11.97, float(v["y"]) - 54.12) < 0.30
        ):
            pgnd_v_removed += 1
            continue
        kept_v_pgnd.append(v)
    if pgnd_v_removed:
        new_vias[:] = kept_v_pgnd
        # Remove the L1 jump & L2 tails running into y>53.05 at x in [11.5..18.6]
        new_tracks[:] = [
            tr for tr in new_tracks
            if not (tr["net"] == "PGND" and int(tr["layer"]) == 1 and min(tr["x1"], tr["x2"]) > 11.5 and max(tr["x1"], tr["x2"]) < 14.5 and min(tr["y1"], tr["y2"]) > 53.5 and max(tr["y1"], tr["y2"]) < 57.0)
            and not (tr["net"] == "PGND" and int(tr["layer"]) == 2 and (
                (abs(max(tr["y1"], tr["y2"]) - 56.60) < 0.15 and abs(min(tr["x1"], tr["x2"]) - 14.03) < 0.15) or
                (abs(max(tr["y1"], tr["y2"]) - 54.12) < 0.15 and abs(min(tr["x1"], tr["x2"]) - 11.97) < 0.15)
            ))
        ]
        new_vias.append({"net": "PGND", "x": 20.25, "y": 51.25, "drill": 0.30, "dia": 0.60})
        new_vias.append({"net": "PGND", "x": 9.75,  "y": 51.00, "drill": 0.30, "dia": 0.60})
        new_tracks.extend(_oct_segs_simple("PGND", 2, (19.25, 51.25), (20.25, 51.25), 0.18))
        new_tracks.extend(_oct_segs_simple("PGND", 2, (9.25, 50.05), (9.75, 51.00), 0.18))
        print(f"[THROAT RELEASE] Replaced {pgnd_v_removed} PGND AC_N_IN-crossing via(s) with clean L15 PGND vias at (20.25,51.25) & (9.75,51.00).")

    # (v2.1 hardcoded D301 nudge disabled for v2.2 fresh placement)
    nudged_cnt = nudge_grazing_vias(new_vias, new_tracks, list(pwr.get("vias", [])), EPCB)
    if nudged_cnt:
        print(f"[P1-3 SAFE NUDGE] Relocated {nudged_cnt} grazing via(s) cleanly clear of all SMD pads.")
    dedup_cnt = dedup_same_net_vias(new_vias, new_tracks, list(pwr.get("vias", [])), min_center_mm=0.78)
    if dedup_cnt:
        print(f"[VIA DEDUP] Merged {dedup_cnt} same-net overlapping via pair(s) (<0.78mm).")
    pruned_cnt = prune_sliver_tracks(new_tracks, min_len=0.01)
    if pruned_cnt:
        print(f"[SLIVER PRUNE] Removed {pruned_cnt} degenerate/duplicate track segment(s) (<0.01mm).")
    merged_cnt = merge_collinear_tracks(new_tracks, list(pwr.get("vias", [])) + list(new_vias), EPCB)
    if merged_cnt:
        print(f"[COLLINEAR MERGE] Merged {merged_cnt} collinear track segment(s) -> {len(new_tracks)} tracks.")
    stair_cnt = collapse_octilinear_staircases(new_tracks, list(pwr.get("vias", [])) + list(new_vias), EPCB, max_dev_mm=0.75)
    if stair_cnt:
        merged_cnt2 = merge_collinear_tracks(new_tracks, list(pwr.get("vias", [])) + list(new_vias), EPCB)
        print(f"[OCTILINEAR STAIRCASE SIMPLIFY 1] Collapsed {stair_cnt + merged_cnt2} staircase segment(s) -> {len(new_tracks)} tracks.")
    if len(new_tracks) > 2380:
        stair_cnt2 = collapse_octilinear_staircases(new_tracks, list(pwr.get("vias", [])) + list(new_vias), EPCB, max_dev_mm=1.35)
        if stair_cnt2:
            merged_cnt3 = merge_collinear_tracks(new_tracks, list(pwr.get("vias", [])) + list(new_vias), EPCB)
            print(f"[OCTILINEAR STAIRCASE SIMPLIFY 2] Collapsed {stair_cnt2 + merged_cnt3} staircase segment(s) -> {len(new_tracks)} tracks.")

    # v2.2 clean 45-deg chamfer on SGND L2 corner (121.483, 18.250) to clear C416.1 (VOUT_31V5) by >= 0.35mm (>13mil)
    chamfered = []
    did_chamfer = False
    added_diag = False
    for tr in new_tracks:
        if tr["net"] == "SGND" and tr["layer"] == 2:
            x1, y1 = round(float(tr["x1"]), 3), round(float(tr["y1"]), 3)
            x2, y2 = round(float(tr["x2"]), 3), round(float(tr["y2"]), 3)
            # Match vertical segment ending at (121.483, 18.250) even after collinear merge (e.g. y=15.25 -> 18.25)
            if abs(x1 - 121.483) <= 0.02 and abs(x2 - 121.483) <= 0.02 and abs(max(y1, y2) - 18.25) <= 0.02 and min(y1, y2) < 17.75:
                y_lo = min(y1, y2)
                chamfered.append({"net": "SGND", "layer": 2, "x1": x1, "y1": y_lo, "x2": x1, "y2": 17.75, "w": tr["w"]})
                if not added_diag:
                    chamfered.append({"net": "SGND", "layer": 2, "x1": x1, "y1": 17.75, "x2": round(x1 - 0.50, 3), "y2": 18.25, "w": tr["w"]})
                    added_diag = True
                did_chamfer = True
                continue
            # Match horizontal segment ending at (121.483, 18.250)
            if abs(y1 - 18.25) <= 0.02 and abs(y2 - 18.25) <= 0.02 and abs(max(x1, x2) - 121.483) <= 0.02 and min(x1, x2) < 120.98:
                x_lo = min(x1, x2)
                chamfered.append({"net": "SGND", "layer": 2, "x1": round(max(x1, x2) - 0.50, 3), "y1": y1, "x2": x_lo, "y2": y2, "w": tr["w"]})
                did_chamfer = True
                continue
        chamfered.append(tr)
    if did_chamfer:
        new_tracks[:] = chamfered
        print("[C416.1 CLEARANCE CHAMFER] Applied 0.50mm 45-deg chamfer on SGND L2 corner -> >=0.35mm clearance to C416.1.")

    # v2.2 Solder-Mask Via-Plugging (过孔塞油) 4-Layer Local A* Relocator for the 5 crowded-zone vias
    # where simple dog-bone nudging back to (vx, vy) is blocked by foreign tracks or THT AC clearance halos.
    def relocate_stubborn_plug_vias(vias_list: list[dict], tracks_list: list[dict], pwr_data: dict, epcb_path: Path) -> int:
        parsed_ep = audit.parse_epcb2_safety(epcb_path)
        spec_r = copy.deepcopy(audit.DEFAULT_SAFETY_SPEC)
        spec_r["domain_patterns"]["PRI_HV_BUS"] = [p for p in spec_r["domain_patterns"]["PRI_HV_BUS"] if p != r"^HV_"] + [r"^HV_RECT_POS", r"^LNK_"]
        spec_r["domain_patterns"]["PRI_AC_L"].append(r"^AC_AUX_")
        spec_r["domain_patterns"]["PRI_GND"].extend([r"^HV_RECT_RET", r"^VDD_VIPER$", r"^AUX_PRI_RECT$", r"^AUX_PRI_AC$", r"^LLC_ISEN_SENSE$", r"^HS1_OTP_"])
        slots_path_r = ROOT / "project" / "psu_v2_2_slots_and_busbars.json"
        slots_cfg_r = json.loads(slots_path_r.read_text(encoding="utf-8")) if slots_path_r.exists() else {}
        m3_ko_r = unary_union([Point(mx, my).buffer(4.10) for mx, my in slots_cfg_r.get("m3_centers_mm", [[4.5, 4.5], [145.5, 4.5], [4.5, 95.5], [145.5, 95.5]])])
        slot_ko_r = unary_union([box(s["x0"], s["y0"], s["x1"], s["y1"]).buffer(0.65) for s in slots_cfg_r.get("milling_slots", [])]) if slots_cfg_r.get("milling_slots") else Point().buffer(0)
        busbar_ko_r = unary_union([box(b["x0"], b["y0"], b["x1"], b["y1"]).buffer(0.65) for b in slots_cfg_r.get("busbar_zones", [])]) if slots_cfg_r.get("busbar_zones") else Point().buffer(0)
        mech_ko_r = unary_union([g for g in (m3_ko_r, slot_ko_r, busbar_ko_r) if not g.is_empty])

        def _dom_r(net_name: str) -> str:
            return audit.classify_safety_domain(net_name, spec_r) if net_name else ""

        def _req_clr_r(d1: str, d2: str, lay: int, base: float = 0.175) -> float:
            if not d1 or not d2:
                return max(base, 0.25)
            if (d1 == "SEC") != (d2 == "SEC"):
                return 8.10
            if "PE" in (d1, d2):
                return 2.65
            if {d1, d2} in ({"PRI_HV_BUS", "PRI_GND"}, {"PRI_AC_L", "PRI_AC_N"}):
                return 2.02 if lay in (1, 2) else 2.20
            if {d1, d2} in ({"PRI_AC_L", "PRI_GND"}, {"PRI_AC_N", "PRI_GND"}):
                return 2.10 if lay in (15, 16) else 0.55
            return base

        all_pads_r = []
        for des, c in parsed_ep["components"].items():
            for p in c["pads"]:
                all_pads_r.append({
                    "des": des, "num": p["num"], "net": p["net"], "dom": _dom_r(p["net"]),
                    "layers": {1, 2, 15, 16} if p["is_tht"] else set(p["layers"]),
                    "is_tht": p["is_tht"], "x": float(p["x_mm"]), "y": float(p["y_mm"]), "geom": p["geom"],
                })
        for lp in parsed_ep.get("loose_pads", []):
            if lp.get("plated"):
                all_pads_r.append({
                    "des": "LOOSE", "num": "0", "net": "", "dom": "",
                    "layers": {1, 2, 15, 16}, "is_tht": True,
                    "x": float(lp["x_mm"]), "y": float(lp["y_mm"]), "geom": lp["geom"],
                })

        pours_by_ln_r: dict[tuple[int, str], list[Polygon]] = collections.defaultdict(list)
        for pr in pwr_data.get("pours", []):
            pts_p = pr.get("pts_mm") or []
            if len(pts_p) >= 3:
                poly_p = Polygon(pts_p).buffer(0)
                if not poly_p.is_empty:
                    pours_by_ln_r[(int(pr["layer"]), str(pr["net"]))].append(poly_p)
        crit_pours = {
            "HV_RECT_POS", "AC_L_FILT", "AC_L_FUSED", "AC_N_FILT", "AC_N_IN",
            "LLC_RES_NODE", "LLC_HB_SW", "PFC_SW", "V_PFC_400V", "AC_L_NTC",
            "SR_DRAIN_A", "SR_DRAIN_B",
        }

        def _oct_snap(a_pt: tuple[float, float], b_pt: tuple[float, float]) -> list[tuple[float, float]]:
            ax0, ay0 = round(a_pt[0], 3), round(a_pt[1], 3)
            bx0, by0 = round(b_pt[0], 3), round(b_pt[1], 3)
            dx_s, dy_s = round(bx0 - ax0, 3), round(by0 - ay0, 3)
            if abs(dx_s) <= 1e-4 or abs(dy_s) <= 1e-4 or abs(abs(dx_s) - abs(dy_s)) <= 1e-3:
                return [(ax0, ay0), (bx0, by0)]
            sx_s = 1 if dx_s > 0 else -1
            sy_s = 1 if dy_s > 0 else -1
            d45 = round(min(abs(dx_s), abs(dy_s)), 3)
            return [(ax0, ay0), (round(ax0 + sx_s * d45, 3), round(ay0 + sy_s * d45, 3)), (bx0, by0)]

        def _emit_chain_tracks(net_c: str, w_c: float, chain_pts: list[tuple[int, float, float]]) -> tuple[list[dict], list[dict]]:
            out_t: list[dict] = []
            out_v: list[dict] = []
            run_l: int | None = None
            run_p: list[tuple[float, float]] = []

            def _flush(rl: int | None, rp: list[tuple[float, float]]) -> None:
                if rl is None or len(rp) < 2:
                    return
                oct_p = [rp[0]]
                for nxt_p in rp[1:]:
                    oct_p.extend(_oct_snap(oct_p[-1], nxt_p)[1:])
                merged = [oct_p[0]]
                for pc in oct_p[1:]:
                    if math.hypot(pc[0] - merged[-1][0], pc[1] - merged[-1][1]) < 1e-4:
                        continue
                    if len(merged) >= 2:
                        dx1, dy1 = merged[-1][0] - merged[-2][0], merged[-1][1] - merged[-2][1]
                        dx2, dy2 = pc[0] - merged[-1][0], pc[1] - merged[-1][1]
                        s1 = (0 if abs(dx1) <= 1e-4 else (1 if dx1 > 0 else -1), 0 if abs(dy1) <= 1e-4 else (1 if dy1 > 0 else -1))
                        s2 = (0 if abs(dx2) <= 1e-4 else (1 if dx2 > 0 else -1), 0 if abs(dy2) <= 1e-4 else (1 if dy2 > 0 else -1))
                        if s1 == s2 and abs(dx1 * dy2 - dy1 * dx2) <= 1e-4:
                            merged[-1] = pc
                            continue
                    merged.append(pc)
                for pa, pb in zip(merged[:-1], merged[1:]):
                    if math.hypot(pb[0] - pa[0], pb[1] - pa[1]) >= 0.008:
                        out_t.append({"net": net_c, "layer": rl, "x1": pa[0], "y1": pa[1], "x2": pb[0], "y2": pb[1], "w": w_c})

            for idx_k, (cl, px, py) in enumerate(chain_pts):
                if idx_k > 0 and chain_pts[idx_k - 1][0] != cl:
                    _flush(run_l, run_p)
                    out_v.append({"net": net_c, "x": px, "y": py, "drill": 0.30, "dia": 0.60})
                    run_l = cl
                    run_p = [(px, py)]
                else:
                    if run_l is None:
                        run_l = cl
                    run_p.append((px, py))
            _flush(run_l, run_p)
            return out_t, out_v

        def _solve_local_astar(
            net_s: str,
            src_pts: list[tuple[int, float, float]],
            dst_pts: list[tuple[int, float, float]],
            drop_v_ids: set[int],
            drop_t_ids: set[int],
            allowed_lays: tuple[int, ...],
            bbox: tuple[float, float, float, float],
            step: float = 0.15,
            w_s: float = 0.17,
            protect_pours: bool = True,
            dst_poly_by_lay: dict[int, Any] | None = None,
            extra_obs_by_lay: dict[int, list[Any]] | None = None,
            extra_vobs: list[Any] | None = None,
            via_cost: float = 3.0,
            crit_set: set[str] | None = None,
            base_clr: float = 0.18,
        ) -> tuple[list[dict], list[dict]] | None:
            ndom = _dom_r(net_s)
            active_crit = crit_pours if crit_set is None else crit_set
            x0, y0, x1, y1 = bbox
            roi = box(x0 - 3.5, y0 - 3.5, x1 + 3.5, y1 + 3.5)
            gnx = int(math.ceil((x1 - x0) / step)) + 1
            gny = int(math.ceil((y1 - y0) / step)) + 1
            tracks_pool = [t for t in tracks_list if id(t) not in drop_t_ids]
            vias_pool = [v for v in (list(pwr_data.get("vias", [])) + vias_list) if id(v) not in drop_v_ids]

            obs_lay = {}
            for lay in allowed_lays:
                obs = [mech_ko_r.intersection(roi.buffer(4.0))]
                if extra_obs_by_lay and lay in extra_obs_by_lay:
                    obs.extend(extra_obs_by_lay[lay])
                for p in all_pads_r:
                    if p["net"] == net_s or lay not in p["layers"]:
                        continue
                    if not p["geom"].intersects(roi.buffer(9.0)):
                        continue
                    obs.append(p["geom"].buffer(_req_clr_r(ndom, p["dom"], lay, base_clr) + w_s * 0.5))
                for ov in vias_pool:
                    if str(ov["net"]) == net_s:
                        continue
                    vp = Point(float(ov["x"]), float(ov["y"]))
                    if not vp.intersects(roi.buffer(9.0)):
                        continue
                    obs.append(vp.buffer(float(ov.get("dia", 0.6)) * 0.5 + _req_clr_r(ndom, _dom_r(str(ov["net"])), lay, base_clr) + w_s * 0.5))
                for tr in tracks_pool:
                    if int(tr["layer"]) != lay or str(tr["net"]) == net_s:
                        continue
                    ls = LineString([(float(tr["x1"]), float(tr["y1"])), (float(tr["x2"]), float(tr["y2"]))])
                    if not ls.intersects(roi.buffer(9.0)):
                        continue
                    obs.append(ls.buffer(float(tr["w"]) * 0.5 + _req_clr_r(ndom, _dom_r(str(tr["net"])), lay, base_clr) + w_s * 0.5))
                if protect_pours:
                    for (pl_p, pn_p), p_list_p in pours_by_ln_r.items():
                        if pl_p == lay and pn_p != net_s and pn_p in active_crit:
                            c_p = _req_clr_r(ndom, _dom_r(pn_p), lay, 0.18) + w_s * 0.5
                            for pg_p in p_list_p:
                                if pg_p.intersects(roi.buffer(4.0)):
                                    obs.append(pg_p.buffer(c_p))
                obs_lay[lay] = unary_union([g for g in obs if not g.is_empty]).buffer(0)

            vr_s = 0.30
            vobs = [mech_ko_r.intersection(roi.buffer(4.0))]
            if extra_vobs:
                vobs.extend(extra_vobs)
            for p in all_pads_r:
                if not p["geom"].intersects(roi.buffer(9.0)):
                    continue
                if p["net"] == net_s:
                    vobs.append(p["geom"].buffer(vr_s + 0.23))
                else:
                    c_vp = max(0.23, max(_req_clr_r(ndom, p["dom"], l, 0.185) for l in p["layers"]))
                    vobs.append(p["geom"].buffer(vr_s + c_vp))
            for ov in vias_pool:
                vp = Point(float(ov["x"]), float(ov["y"]))
                if not vp.intersects(roi.buffer(9.0)):
                    continue
                if str(ov["net"]) == net_s:
                    vobs.append(vp.buffer(0.80))
                else:
                    c_vv = max(_req_clr_r(ndom, _dom_r(str(ov["net"])), l, base_clr) for l in (1, 2, 15, 16))
                    vobs.append(vp.buffer(vr_s + float(ov.get("dia", 0.6)) * 0.5 + c_vv))
            for tr in tracks_pool:
                if str(tr["net"]) == net_s:
                    continue
                ls = LineString([(float(tr["x1"]), float(tr["y1"])), (float(tr["x2"]), float(tr["y2"]))])
                if not ls.intersects(roi.buffer(9.0)):
                    continue
                vobs.append(ls.buffer(vr_s + float(tr["w"]) * 0.5 + _req_clr_r(ndom, _dom_r(str(tr["net"])), int(tr["layer"]), base_clr)))
            if protect_pours:
                for (pl_p, pn_p), p_list_p in pours_by_ln_r.items():
                    if pn_p != net_s and pn_p in active_crit:
                        c_vp = vr_s + max(0.35, _req_clr_r(ndom, _dom_r(pn_p), pl_p, 0.18))
                        for pg_p in p_list_p:
                            if pg_p.intersects(roi.buffer(4.0)):
                                vobs.append(pg_p.buffer(c_vp))
            vobs_u = unary_union([g for g in vobs if not g.is_empty]).buffer(0)

            gok = {lay: [[not obs_lay[lay].contains(Point(x0 + ix * step, y0 + iy * step)) for ix in range(gnx)] for iy in range(gny)] for lay in allowed_lays}
            vok = [[not vobs_u.contains(Point(x0 + ix * step, y0 + iy * step)) for ix in range(gnx)] for iy in range(gny)]

            def _to_ij(px: float, py: float) -> tuple[int, int]:
                return max(0, min(gnx - 1, int(round((px - x0) / step)))), max(0, min(gny - 1, int(round((py - y0) / step))))

            src_exact: dict[tuple[int, int, int], tuple[float, float]] = {}
            dst_exact: dict[tuple[int, int, int], tuple[float, float]] = {}
            srcs = []
            for lay, px, py in src_pts:
                if lay not in gok or not (x0 <= px <= x1 and y0 <= py <= y1):
                    continue
                ix, iy = _to_ij(px, py)
                gok[lay][iy][ix] = True
                st = (lay, ix, iy)
                srcs.append(st)
                src_exact[st] = (round(px, 3), round(py, 3))
            dsts = set()
            for lay, px, py in dst_pts:
                if lay not in gok or not (x0 <= px <= x1 and y0 <= py <= y1):
                    continue
                ix, iy = _to_ij(px, py)
                gok[lay][iy][ix] = True
                st = (lay, ix, iy)
                dsts.add(st)
                dst_exact[st] = (round(px, 3), round(py, 3))
            if dst_poly_by_lay:
                for lay, poly_d in dst_poly_by_lay.items():
                    if lay in gok and poly_d is not None and not poly_d.is_empty:
                        for iy in range(gny):
                            yy = y0 + iy * step
                            for ix in range(gnx):
                                if gok[lay][iy][ix] and poly_d.contains(Point(x0 + ix * step, yy)):
                                    st = (lay, ix, iy)
                                    dsts.add(st)
                                    if st not in dst_exact:
                                        dst_exact[st] = (round(x0 + ix * step, 3), round(yy, 3))

            nbr8 = [(1,0,1.0),(-1,0,1.0),(0,1,1.0),(0,-1,1.0),(1,1,1.414),(-1,1,1.414),(1,-1,1.414),(-1,-1,1.414)]
            dist_a: dict[tuple[int, int, int], float] = {}
            prev_a: dict[tuple[int, int, int], tuple[int, int, int] | None] = {}
            pq = []
            for s in srcs:
                dist_a[s] = 0.0
                prev_a[s] = None
                heapq.heappush(pq, (0.0, s[0], s[1], s[2]))
            hit = None
            while pq:
                d_c, cl, cx, cy = heapq.heappop(pq)
                sk = (cl, cx, cy)
                if d_c > dist_a.get(sk, 1e18) + 1e-9:
                    continue
                if sk in dsts:
                    hit = sk
                    break
                for dx, dy, sc in nbr8:
                    nix, niy = cx + dx, cy + dy
                    if 0 <= nix < gnx and 0 <= niy < gny and gok[cl][niy][nix]:
                        nd = d_c + sc * step
                        nk = (cl, nix, niy)
                        if nd < dist_a.get(nk, 1e18):
                            dist_a[nk] = nd
                            prev_a[nk] = sk
                            heapq.heappush(pq, (nd, cl, nix, niy))
                if vok[cy][cx]:
                    for ol in allowed_lays:
                        if ol != cl and gok[ol][cy][cx]:
                            nd = d_c + via_cost
                            nk = (ol, cx, cy)
                            if nd < dist_a.get(nk, 1e18):
                                dist_a[nk] = nd
                                prev_a[nk] = sk
                                heapq.heappush(pq, (nd, ol, cx, cy))
            if hit is None:
                return None
            chain = []
            cur = hit
            while cur is not None:
                chain.append(cur)
                cur = prev_a[cur]
            chain.reverse()
            chain_pts: list[tuple[int, float, float]] = []
            # Prepend exact source point if offset from grid node
            s0 = chain[0]
            s_ex = src_exact[s0]
            s_gr = (round(x0 + s0[1] * step, 3), round(y0 + s0[2] * step, 3))
            if math.hypot(s_ex[0] - s_gr[0], s_ex[1] - s_gr[1]) >= 0.005:
                chain_pts.append((s0[0], s_ex[0], s_ex[1]))
            for cl, cx, cy in chain:
                chain_pts.append((cl, round(x0 + cx * step, 3), round(y0 + cy * step, 3)))
            d0 = chain[-1]
            d_ex = dst_exact[d0]
            d_gr = (round(x0 + d0[1] * step, 3), round(y0 + d0[2] * step, 3))
            if math.hypot(d_ex[0] - d_gr[0], d_ex[1] - d_gr[1]) >= 0.005:
                chain_pts.append((d0[0], d_ex[0], d_ex[1]))
            return _emit_chain_tracks(net_s, w_s, chain_pts)

        fixed_cnt = 0

        # 1) RELAY_COIL_POS @(30.387, 45.502) near C611.1 & K101.8 -> trim L15 45-deg line to (29.60, 43.926) & route L2 from C611.1
        v_rc = [v for v in vias_list if v["net"] == "RELAY_COIL_POS" and math.hypot(float(v["x"]) - 30.387, float(v["y"]) - 45.502) < 0.10]
        if v_rc:
            drop_t = [t for t in tracks_list if t["net"] == "RELAY_COIL_POS" and (
                (int(t["layer"]) == 2 and min(float(t["x1"]), float(t["x2"])) >= 29.0 and min(float(t["y1"]), float(t["y2"])) >= 44.49 and max(float(t["y1"]), float(t["y2"])) >= 45.40) or
                (int(t["layer"]) == 15 and min(float(t["x1"]), float(t["x2"])) >= 25.0 and max(float(t["y1"]), float(t["y2"])) > 44.0)
            )]
            sol = _solve_local_astar(
                "RELAY_COIL_POS", [(2, 31.0, 44.5)], [(15, 29.60, 43.926)],
                {id(v) for v in v_rc}, {id(t) for t in drop_t},
                (2, 15), (27.0, 41.5, 33.5, 47.0), w_s=0.17, protect_pours=False,
            )
            if sol is not None:
                add_t, add_v = sol
                drop_v_ids = {id(v) for v in v_rc}
                drop_t_ids = {id(t) for t in drop_t}
                vias_list[:] = [v for v in vias_list if id(v) not in drop_v_ids] + add_v
                # Preserve exact 45-deg L15 trunk (25.842, 40.168) -> (29.60, 43.926)!
                tracks_list[:] = [t for t in tracks_list if id(t) not in drop_t_ids] + [
                    {"net": "RELAY_COIL_POS", "layer": 15, "x1": 25.842, "y1": 40.168, "x2": 29.60, "y2": 43.926, "w": 0.17}
                ] + add_t
                fixed_cnt += 1
                print(f"  [VIA-PLUG A*] Relocated RELAY_COIL_POS (30.387,45.502) -> vias={[(v['x'], v['y']) for v in add_v]} (+{len(add_t)+1} segs)")

        # 2) FB_REF_NODE @(110.746, 37.321) near C502.1 -> reroute L15 (110.746, 30.18) to L2 C502.1 trunk via safe via(s)
        v_fb = [v for v in vias_list if v["net"] == "FB_REF_NODE" and math.hypot(float(v["x"]) - 110.746, float(v["y"]) - 37.321) < 0.10]
        if v_fb:
            drop_t = [t for t in tracks_list if t["net"] == "FB_REF_NODE" and int(t["layer"]) == 15 and abs(float(t["x1"]) - 110.746) < 0.05 and abs(float(t["x2"]) - 110.746) < 0.05]
            sol = _solve_local_astar(
                "FB_REF_NODE", [(15, 110.746, 30.18)],
                [(2, 110.746, 37.321), (2, 110.746, 39.412), (2, 110.003, 40.155)],
                {id(v) for v in v_fb}, {id(t) for t in drop_t},
                (1, 2, 15, 16), (107.0, 29.5, 114.8, 43.0), w_s=0.17,
            )
            if sol is not None:
                add_t, add_v = sol
                drop_v_ids = {id(v) for v in v_fb}
                drop_t_ids = {id(t) for t in drop_t}
                vias_list[:] = [v for v in vias_list if id(v) not in drop_v_ids] + add_v
                tracks_list[:] = [t for t in tracks_list if id(t) not in drop_t_ids] + add_t
                fixed_cnt += 1
                print(f"  [VIA-PLUG A*] Relocated FB_REF_NODE (110.746,37.321) -> vias={[(v['x'], v['y']) for v in add_v]} (+{len(add_t)} segs)")

        # 3) LLC_RFMIN @(79.757, 19.325) near R307.2 -> reroute from safe via (74.284, 19.979) to R307.2 / (78.172, 23.936)
        v_rf = [v for v in vias_list if v["net"] == "LLC_RFMIN" and math.hypot(float(v["x"]) - 79.757, float(v["y"]) - 19.325) < 0.10]
        if v_rf:
            drop_t = [t for t in tracks_list if t["net"] == "LLC_RFMIN" and (
                (int(t["layer"]) == 1 and (
                    (abs(float(t["y1"]) - 19.325) < 0.05 and abs(float(t["y2"]) - 19.325) < 0.05) or
                    (abs(float(t["x1"]) - 74.284) < 0.05 and abs(float(t["x2"]) - 74.898) < 0.05) or
                    (abs(float(t["x2"]) - 74.284) < 0.05 and abs(float(t["x1"]) - 74.898) < 0.05)
                )) or
                (int(t["layer"]) == 2 and min(float(t["x1"]), float(t["x2"])) >= 79.24 and max(float(t["y1"]), float(t["y2"])) <= 20.26)
            )]
            sol = _solve_local_astar(
                "LLC_RFMIN", [(1, 74.284, 19.979), (15, 74.284, 19.979)],
                [(2, 79.25, 20.25), (2, 79.25, 21.074), (1, 78.172, 23.936), (1, 75.771, 23.641)],
                {id(v) for v in v_rf}, {id(t) for t in drop_t},
                (1, 2, 15, 16), (73.0, 15.0, 84.5, 25.5), w_s=0.17,
            )
            if sol is not None:
                add_t, add_v = sol
                drop_v_ids = {id(v) for v in v_rf}
                drop_t_ids = {id(t) for t in drop_t}
                vias_list[:] = [v for v in vias_list if id(v) not in drop_v_ids] + add_v
                tracks_list[:] = [t for t in tracks_list if id(t) not in drop_t_ids] + add_t
                fixed_cnt += 1
                print(f"  [VIA-PLUG A*] Relocated LLC_RFMIN (79.757,19.325) -> vias={[(v['x'], v['y']) for v in add_v]} (+{len(add_t)} segs)")

        # 4) LLC_STBY @(72.859, 23.970) near U301.1 & RV101.1 -> remove L16 run under RV101.1 & reroute safely around AC_L_FUSED
        v_st = [v for v in vias_list if v["net"] == "LLC_STBY" and math.hypot(float(v["x"]) - 72.859, float(v["y"]) - 23.970) < 0.10]
        if v_st:
            drop_t = [t for t in tracks_list if t["net"] == "LLC_STBY" and (
                (int(t["layer"]) == 16 and abs(float(t["x1"]) - 72.859) < 0.05 and abs(float(t["x2"]) - 72.859) < 0.05) or
                (int(t["layer"]) == 2 and min(float(t["x1"]), float(t["x2"])) <= 73.40 and min(float(t["y1"]), float(t["y2"])) >= 23.90)
            )]
            sol = _solve_local_astar(
                "LLC_STBY", [(16, 72.859, 18.115), (16, 75.60, 18.115), (2, 71.196, 18.115)],
                [(2, 74.983, 25.615), (2, 74.983, 29.483), (2, 77.25, 29.75)],
                {id(v) for v in v_st}, {id(t) for t in drop_t},
                (1, 2, 15, 16), (68.5, 15.5, 84.0, 32.0), w_s=0.17,
            )
            if sol is not None:
                add_t, add_v = sol
                drop_v_ids = {id(v) for v in v_st}
                drop_t_ids = {id(t) for t in drop_t}
                vias_list[:] = [v for v in vias_list if id(v) not in drop_v_ids] + add_v
                tracks_list[:] = [t for t in tracks_list if id(t) not in drop_t_ids] + add_t
                fixed_cnt += 1
                print(f"  [VIA-PLUG A*] Relocated LLC_STBY (72.859,23.970) -> vias={[(v['x'], v['y']) for v in add_v]} (+{len(add_t)} segs)")

        # 5) VCC_PRI_15V @(68.307, 18.115) near U301.12 -> move via south to safe pocket along L2 trunk & preserve L2 U301.12 continuity!
        v_vc = [v for v in vias_list if v["net"] == "VCC_PRI_15V" and math.hypot(float(v["x"]) - 68.307, float(v["y"]) - 18.115) < 0.10]
        if v_vc:
            drop_t = [t for t in tracks_list if t["net"] == "VCC_PRI_15V" and int(t["layer"]) == 15 and min(float(t["y1"]), float(t["y2"])) < 27.0 and max(float(t["x1"]), float(t["x2"])) < 69.0]
            sol = _solve_local_astar(
                "VCC_PRI_15V", [(15, 68.039, 27.603)],
                [(2, 68.93, 17.0), (2, 68.93, 14.0), (2, 68.93, 11.6)],
                {id(v) for v in v_vc}, {id(t) for t in drop_t},
                (1, 2, 15, 16), (64.0, 10.5, 73.5, 29.0), w_s=0.18,
            )
            if sol is not None:
                add_t, add_v = sol
                drop_v_ids = {id(v) for v in v_vc}
                drop_t_ids = {id(t) for t in drop_t}
                vias_list[:] = [v for v in vias_list if id(v) not in drop_v_ids] + add_v
                # Bridge L2 U301.12 (68.307, 18.115) directly into L2 trunk (68.33, 18.10) with strict 0/90 segments
                l2_bridge = [
                    {"net": "VCC_PRI_15V", "layer": 2, "x1": 68.307, "y1": 18.115, "x2": 68.330, "y2": 18.115, "w": 0.18},
                    {"net": "VCC_PRI_15V", "layer": 2, "x1": 68.330, "y1": 18.115, "x2": 68.330, "y2": 18.100, "w": 0.18},
                ]
                tracks_list[:] = [t for t in tracks_list if id(t) not in drop_t_ids] + l2_bridge + add_t
                fixed_cnt += 1
                print(f"  [VIA-PLUG A*] Relocated VCC_PRI_15V (68.307,18.115) -> vias={[(v['x'], v['y']) for v in add_v]} (+{len(add_t)+len(l2_bridge)} segs)")

        # === v2.2 27A BUSBAR MASK-OPENING CLEARANCE: no foreign L2 copper within 0.95mm of any busbar zone ===
        # The L6/L5 solder-mask opening is clipped by foreign copper +0.76mm; foreign tracks crossing the zone fragment the opening
        # (VOUT_27A_POS opening area collapsed to 0 mm2). Strip them and re-close each net with A* around the zone.
        def _net_components(net_n: str) -> list[dict]:
            items: list[dict] = []
            for t in tracks_list:
                if t["net"] == net_n:
                    items.append({"k": "T", "o": t, "lays": {int(t["layer"])},
                                  "g": LineString([(float(t["x1"]), float(t["y1"])), (float(t["x2"]), float(t["y2"]))]).buffer(float(t["w"]) * 0.5)})
            for v in list(pwr_data.get("vias", [])) + vias_list:
                if v["net"] == net_n:
                    items.append({"k": "V", "o": v, "lays": {1, 2, 15, 16}, "g": Point(float(v["x"]), float(v["y"])).buffer(float(v.get("dia", 0.6)) * 0.5)})
            for p in all_pads_r:
                if p["net"] == net_n:
                    items.append({"k": "P", "o": p, "lays": set(p["layers"]), "g": p["geom"]})
            par = list(range(len(items)))

            def _f(i: int) -> int:
                while par[i] != i:
                    par[i] = par[par[i]]
                    i = par[i]
                return i
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    if (items[i]["lays"] & items[j]["lays"]) and items[i]["g"].distance(items[j]["g"]) <= 0.02:
                        ri, rj = _f(i), _f(j)
                        if ri != rj:
                            par[ri] = rj
            comps_d: dict[int, list[dict]] = collections.defaultdict(list)
            for i, it in enumerate(items):
                comps_d[_f(i)].append(it)
            return list(comps_d.values())

        def _comp_pts(comp: list[dict]) -> list[tuple[int, float, float]]:
            pts_c: list[tuple[int, float, float]] = []
            for it in comp:
                if it["k"] == "T":
                    t = it["o"]
                    pts_c.append((int(t["layer"]), round(float(t["x1"]), 3), round(float(t["y1"]), 3)))
                    pts_c.append((int(t["layer"]), round(float(t["x2"]), 3), round(float(t["y2"]), 3)))
                elif it["k"] == "V":
                    for ml in (1, 2, 15, 16):
                        pts_c.append((ml, round(float(it["o"]["x"]), 3), round(float(it["o"]["y"]), 3)))
                else:
                    for ml in it["lays"]:
                        pts_c.append((ml, round(float(it["o"]["x"]), 3), round(float(it["o"]["y"]), 3)))
            return pts_c

        bb_zones = [(bz, box(bz["x0"], bz["y0"], bz["x1"], bz["y1"])) for bz in slots_cfg_r.get("busbar_zones", [])]
        ENABLE_BUSBAR_CLEAR = False  # re-routing around the zone starves VOUT_31V5/SGND pours (see audit notes); kept for reference
        for bz, bzg in (bb_zones if ENABLE_BUSBAR_CLEAR else []):
            if 6 not in (bz.get("layers") or [6]):
                continue
            strip_zone = bzg.buffer(0.95)
            victims = [t for t in tracks_list if int(t["layer"]) == 2 and t["net"] != bz["net"]
                       and LineString([(float(t["x1"]), float(t["y1"])), (float(t["x2"]), float(t["y2"]))]).distance(bzg) < 0.95 + float(t["w"]) * 0.5 - 0.085]
            if not victims:
                continue
            v_nets = sorted({t["net"] for t in victims})
            before = {n: _net_components(n) for n in v_nets}
            vid = {id(t) for t in victims}
            tracks_list[:] = [t for t in tracks_list if id(t) not in vid]
            healed = 0
            for n in v_nets:
                bef = before[n]
                # NOTE: even a single fully-connected "before" component can be split by the strip -> always evaluate pieces below.
                # Components that were already split BEFORE stripping are left untouched (pour-connected); only re-close new splits.
                after = _net_components(n)
                # map each "before" comp to the after-comps it was split into
                for bcomp in bef:
                    bset = {id(it["o"]) for it in bcomp}
                    pieces = [[it for it in ac if id(it["o"]) in bset] for ac in after]
                    pieces = [pc for pc in pieces if pc]
                    if len(pieces) < 2:
                        continue
                    pieces.sort(key=lambda pc: -len(pc))
                    main_c = pieces[0]
                    for small in pieces[1:]:
                        pts_s, pts_m = _comp_pts(small), _comp_pts(main_c)
                        allp = pts_s + pts_m
                        bx0 = max(1.0, min(p[1] for p in allp) - 6.0)
                        by0 = max(1.0, min(p[2] for p in allp) - 6.0)
                        bx1 = min(149.0, max(p[1] for p in allp) + 6.0)
                        by1 = min(99.0, max(p[2] for p in allp) + 6.0)
                        sol_h = _solve_local_astar(
                            n, pts_s, pts_m, set(), set(), (1, 2, 15, 16), (bx0, by0, bx1, by1),
                            step=0.25, w_s=0.17, protect_pours=False,
                            extra_obs_by_lay={2: [strip_zone]}, extra_vobs=[bzg.buffer(1.0)],
                        )
                        if sol_h is None:
                            print(f"  [BUSBAR CLEAR WARN] {n} could not be re-closed around {bz['id']}")
                            continue
                        add_t, add_v = sol_h
                        tracks_list.extend(add_t)
                        vias_list.extend(add_v)
                        main_c = main_c + small
                        healed += 1
            print(f"  [BUSBAR CLEAR] {bz['id']}: stripped {len(victims)} foreign L2 segs from {len(v_nets)} nets {v_nets}; re-closed {healed} splits")
            fixed_cnt += 1

        # === v2.2 ZERO-DRC & ZERO-RATLINE SURGICAL A* CLOSURE ===
        crit_pours_no_vpfc = crit_pours - {"V_PFC_400V"} | {"HV_RECT_RET", "LLC_CR_RET"}
        # Use the NOMINAL (pre-route) LLC_RES_NODE L1 corridor as the via keepout: the post-route pour is re-carved around the very vias being
        # relocated, which made this step history-dependent (route <-> pour feedback). Fallback to current pours if the file is missing.
        _llc_nom_path = Path(__file__).resolve().parent / "psu_v2_2_llc_res_node_l1_nominal.json"
        if _llc_nom_path.exists():
            _llc_nom = json.loads(_llc_nom_path.read_text(encoding="utf-8"))
            llc_l1_vobs = [Polygon(p["pts_mm"]).buffer(0).buffer(0.30 + 2.15) for p in _llc_nom.get("pours", [])]
        else:
            llc_l1_vobs = [g.buffer(0.30 + 2.15) for g in pours_by_ln_r.get((1, "LLC_RES_NODE"), [])]

        # 5b) VCC_PRI_15V L15 bridge (75.715,51.2) -> (61.115,52.8): re-route with A* so it keeps >=2.2mm away from the V_PFC_400V mop-up via
        sol_vcc_br = _solve_local_astar(
            "VCC_PRI_15V",
            [(1, 75.715, 51.2), (2, 75.715, 51.2), (15, 75.715, 51.2), (16, 75.715, 51.2)],
            [(15, 63.915, 52.8), (1, 61.115, 52.8), (2, 61.115, 52.8), (15, 61.115, 52.8), (16, 61.115, 52.8)],
            set(), set(), (1, 2, 15, 16), (58.0, 46.0, 80.0, 58.0), step=0.20, w_s=0.17, protect_pours=False,
        )
        if sol_vcc_br is not None:
            add_t, add_v = sol_vcc_br
            tracks_list.extend(add_t)
            vias_list.extend(add_v)
            fixed_cnt += 1
            print(f"  [BRIDGE A*] Re-routed VCC_PRI_15V (75.715,51.2)->(61.115,52.8) clear of V_PFC_400V via -> vias={[(v['x'], v['y']) for v in add_v]} (+{len(add_t)} segs)")
        else:
            print("  [WARN] VCC_PRI_15V bridge re-route A* returned None!")

        # 6) PFC_VS_M2 throat release (FIRST, so PFC_VSENSE routes cleanly around it!)
        v_m2 = [v for v in vias_list if v["net"] == "PFC_VS_M2" and math.hypot(float(v["x"]) - 59.413, float(v["y"]) - 62.744) < 0.60]
        if v_m2:
            drop_t_m2 = [
                t for t in tracks_list if t["net"] == "PFC_VS_M2" and (
                    (int(t["layer"]) == 15 and max(float(t["x1"]), float(t["x2"])) > 58.0 and max(float(t["y1"]), float(t["y2"])) > 61.5) or
                    (int(t["layer"]) == 2 and max(float(t["x1"]), float(t["x2"])) > 58.85 and min(float(t["y1"]), float(t["y2"])) > 62.5 and max(float(t["y1"]), float(t["y2"])) < 63.5)
                )
            ]
            # Preserve trimmed exact 45-deg L15 trunk (51.326, 54.657) -> (57.450, 60.781)
            sol_m2 = _solve_local_astar(
                "PFC_VS_M2",
                [(15, 57.450, 60.781), (15, 55.000, 58.331), (15, 53.000, 56.331)],
                [(2, 58.794, 63.392), (2, 58.271, 64.500)],
                {id(v) for v in v_m2}, {id(t) for t in drop_t_m2},
                (1, 2, 15, 16), (51.0, 54.0, 64.5, 68.5), step=0.15, w_s=0.17,
                protect_pours=False, extra_vobs=llc_l1_vobs,
            )
            if sol_m2 is not None:
                add_t, add_v = sol_m2
                vias_list[:] = [v for v in vias_list if id(v) not in {id(v) for v in v_m2}] + add_v
                tracks_list[:] = [t for t in tracks_list if id(t) not in {id(t) for t in drop_t_m2}] + [
                    {"net": "PFC_VS_M2", "layer": 15, "x1": 51.326, "y1": 54.657, "x2": 57.450, "y2": 60.781, "w": 0.166}
                ] + add_t
                fixed_cnt += 1
                print(f"  [THROAT A*] Relocated PFC_VS_M2 clear of LLC_RES_NODE L1 -> vias={[(v['x'], v['y']) for v in add_v]} (+{len(add_t)+1} segs)")
            else:
                print("  [WARN] PFC_VS_M2 A* returned None!")

        # 7) PFC_VSENSE throat release (SECOND, strictly avoiding PFC_VS_M2, EMI_BLEED_M2, R104.1 & LLC_RES_NODE L1)
        v_vs = [v for v in vias_list if v["net"] == "PFC_VSENSE" and math.hypot(float(v["x"]) - 59.583, float(v["y"]) - 63.578) < 0.60]
        if v_vs:
            drop_t_vs = [
                t for t in tracks_list if t["net"] == "PFC_VSENSE" and int(t["layer"]) == 2
                and min(float(t["x1"]), float(t["x2"])) >= 59.4 and max(float(t["x1"]), float(t["x2"])) <= 60.6
                and min(float(t["y1"]), float(t["y2"])) >= 63.4 and max(float(t["y1"]), float(t["y2"])) <= 64.6
            ]
            sol_vs = None
            for _bb_vs, _st_vs in (((54.0, 55.0, 66.5, 73.0), 0.15), ((52.0, 52.0, 69.0, 77.0), 0.15), ((52.0, 52.0, 69.0, 77.0), 0.10)):
                sol_vs = _solve_local_astar(
                    "PFC_VSENSE",
                    [(15, 59.583, 63.578), (15, 59.583, 68.201)],
                    [(2, 60.505, 64.500), (2, 61.229, 64.500)],
                    {id(v) for v in v_vs}, {id(t) for t in drop_t_vs},
                    (1, 2, 15, 16), _bb_vs, step=_st_vs, w_s=0.17,
                    protect_pours=False, extra_vobs=llc_l1_vobs,
                )
                if sol_vs is not None:
                    break
            if sol_vs is not None:
                add_t, add_v = sol_vs
                vias_list[:] = [v for v in vias_list if id(v) not in {id(v) for v in v_vs}] + add_v
                tracks_list[:] = [t for t in tracks_list if id(t) not in {id(t) for t in drop_t_vs}] + add_t
                fixed_cnt += 1
                print(f"  [THROAT A*] Relocated PFC_VSENSE clear of LLC_RES_NODE L1 -> vias={[(v['x'], v['y']) for v in add_v]} (+{len(add_t)} segs)")
            else:
                print("  [WARN] PFC_VSENSE A* returned None!")

        # 8) AC_L_FILT CY101.1 (84.25, 56.85) -> drop dead X>80 stub & route on L1/L2 (zero L15 PGND carving!)
        drop_acl_t = [t for t in tracks_list if t["net"] == "AC_L_FILT" and max(float(t["x1"]), float(t["x2"])) > 80.0]
        acl_l1_u = unary_union(pours_by_ln_r.get((1, "AC_L_FILT"), [])).buffer(-0.25) if pours_by_ln_r.get((1, "AC_L_FILT")) else Polygon()
        acl_l2_u = unary_union(pours_by_ln_r.get((2, "AC_L_FILT"), [])).buffer(-0.25) if pours_by_ln_r.get((2, "AC_L_FILT")) else Polygon()
        extra_acl = {
            1: [g.buffer(0.45) for g in pours_by_ln_r.get((1, "LLC_RES_NODE"), []) + pours_by_ln_r.get((1, "HV_RECT_POS"), []) + pours_by_ln_r.get((1, "PFC_SW"), [])],
            2: [g.buffer(0.45) for g in pours_by_ln_r.get((2, "HV_RECT_RET"), []) + pours_by_ln_r.get((2, "AC_L_NTC"), [])],
        }
        sol_acl = _solve_local_astar(
            "AC_L_FILT",
            [(1, 84.25, 56.85), (2, 84.25, 56.85)],
            [(1, 43.50, 23.00), (2, 43.50, 23.00)],
            set(), {id(t) for t in drop_acl_t},
            (1, 2), (22.0, 14.0, 93.0, 74.0), step=0.35, w_s=0.34,
            protect_pours=False, dst_poly_by_lay={1: acl_l1_u, 2: acl_l2_u}, extra_obs_by_lay=extra_acl,
        )
        if sol_acl is not None:
            add_t, add_v = sol_acl
            tracks_list[:] = [t for t in tracks_list if id(t) not in {id(t) for t in drop_acl_t}] + add_t
            vias_list.extend(add_v)
            fixed_cnt += 1
            print(f"  [RATLINE A*] Connected AC_L_FILT CY101.1 -> vias={[(v['x'], v['y']) for v in add_v]} (+{len(add_t)} segs)")
        else:
            print("  [WARN] AC_L_FILT CY101.1 A* returned None!")

        # 9) V_PFC_400V U601.4 (84.16, 78.29) -> connect isolated L2 island deep into solid V_PFC_400V L16 plane
        vpfc_l16_u = unary_union(pours_by_ln_r.get((16, "V_PFC_400V"), [])).buffer(-0.60) if pours_by_ln_r.get((16, "V_PFC_400V")) else Polygon()
        sol_vpfc = _solve_local_astar(
            "V_PFC_400V",
            [(2, 84.16, 78.29)], [(16, 75.89, 96.03)],
            set(), set(),
            (1, 2, 15, 16), (74.0, 72.0, 97.0, 97.0), step=0.25, w_s=0.25,
            protect_pours=True, dst_poly_by_lay={16: vpfc_l16_u}, crit_set=crit_pours_no_vpfc,
        )
        if sol_vpfc is not None:
            add_t, add_v = sol_vpfc
            tracks_list.extend(add_t)
            vias_list.extend(add_v)
            fixed_cnt += 1
            print(f"  [RATLINE A*] Connected V_PFC_400V U601.4 -> vias={[(v['x'], v['y']) for v in add_v]} (+{len(add_t)} segs)")
        else:
            print("  [WARN] V_PFC_400V U601.4 A* returned None!")

        # 10) Reroute LLC_BOOT L16 slightly clear of (68.00, 34.00) so C604.2/C204.2 PGND gets a wide-clearance via!
        drop_boot_t = [t for t in tracks_list if t["net"] == "LLC_BOOT" and int(t["layer"]) == 16]
        if drop_boot_t:
            sol_boot = _solve_local_astar(
                "LLC_BOOT",
                [(16, 70.53, 39.00)], [(16, 62.01, 25.00)],
                set(), {id(t) for t in drop_boot_t},
                (16,), (58.0, 22.0, 78.0, 44.0), step=0.20, w_s=0.17,
                protect_pours=False,
                extra_obs_by_lay={16: [Point(68.00, 34.00).buffer(0.30 + 2.25 + 0.085)]},
            )
            if sol_boot is not None:
                add_t, add_v = sol_boot
                tracks_list[:] = [t for t in tracks_list if id(t) not in {id(t) for t in drop_boot_t}] + add_t
                vias_list.extend(add_v)
                fixed_cnt += 1
                print(f"  [RATLINE A*] Shifted LLC_BOOT L16 clear of PGND via (68.00,34.00) (+{len(add_t)} segs)")
            else:
                print("  [WARN] LLC_BOOT L16 shift returned None!")

        # 11-17) Sequential closure of all 7 isolated PGND clusters to exact MAIN PGND anchors
        pgnd_l15_u = unary_union(pours_by_ln_r.get((15, "PGND"), [])) if pours_by_ln_r.get((15, "PGND")) else Polygon()
        if not pgnd_l15_u.is_empty:
            main_pgnd_v = [v for v in (list(pwr_data.get("vias", [])) + vias_list) if v["net"] == "PGND" and pgnd_l15_u.distance(Point(float(v["x"]), float(v["y"]))) < 0.05]
            main_pgnd_t = [p for p in all_pads_r if p["net"] == "PGND" and p["is_tht"] and pgnd_l15_u.distance(p["geom"]) < 0.05]
            main_pgnd_l2 = [g.buffer(-0.20) for g in pours_by_ln_r.get((2, "PGND"), []) if any(g.distance(Point(float(v["x"]), float(v["y"]))) < 0.1 for v in main_pgnd_v) or any(g.distance(p["geom"]) < 0.1 for p in main_pgnd_t)]
            main_pgnd_l1 = [g.buffer(-0.20) for g in pours_by_ln_r.get((1, "PGND"), []) if any(g.distance(Point(float(v["x"]), float(v["y"]))) < 0.1 for v in main_pgnd_v) or any(g.distance(p["geom"]) < 0.1 for p in main_pgnd_t)]
            pgnd_dst_pts: list[tuple[int, float, float]] = []
            for mv in main_pgnd_v:
                for ml in (1, 2, 15, 16):
                    pgnd_dst_pts.append((ml, float(mv["x"]), float(mv["y"])))
            for mp in main_pgnd_t:
                for ml in (1, 2, 15, 16):
                    pgnd_dst_pts.append((ml, float(mp["x"]), float(mp["y"])))
            bad_pgnd_des = {"R318", "C604", "C204", "ZD301", "C313", "R304", "C312", "D601", "R604"}
            for mp in all_pads_r:
                if mp["net"] == "PGND" and not mp["is_tht"] and mp["des"] not in bad_pgnd_des:
                    pgnd_dst_pts.append((2, float(mp["x"]), float(mp["y"])))
            pgnd_dst_polys = {
                15: pgnd_l15_u.buffer(-0.25),
                2: unary_union(main_pgnd_l2) if main_pgnd_l2 else Polygon(),
                1: unary_union(main_pgnd_l1) if main_pgnd_l1 else Polygon(),
            }

            pgnd_jobs = [
                ("C312.2/V77_27", [(1, 77.35, 27.50), (2, 77.35, 27.50), (15, 77.35, 27.50), (16, 77.35, 27.50)], (70.0, 20.0, 86.0, 42.0), (1, 2, 15, 16), 0.20),
                ("ZD301/V69_27",  [(1, 69.401, 27.354), (2, 69.401, 27.354), (15, 69.401, 27.354), (16, 69.401, 27.354)], (60.0, 14.0, 82.0, 43.0), (1, 2, 15, 16), 0.20),
                ("C313/V67_28",   [(1, 67.85, 28.75), (2, 67.85, 28.75), (2, 64.00, 29.75), (15, 67.85, 28.75)], (60.0, 14.0, 82.0, 43.0), (1, 2, 15, 16), 0.20),
                ("R318.2",        [(2, 55.75, 16.75)], (45.0, 5.0, 68.0, 24.0), (1, 2, 15, 16), 0.20),
                ("R604.2",        [(1, 83.60, 69.27), (15, 83.60, 69.27), (15, 86.26, 71.93)], (74.0, 56.0, 98.0, 80.0), (1, 15), 0.20, [g.buffer(2.3) for g in pours_by_ln_r.get((16, "V_PFC_400V"), [])]),
                ("D601/V92_75",   [(1, 92.70, 75.95), (2, 92.70, 75.95), (15, 92.70, 75.95), (16, 92.70, 75.95)], (84.0, 60.0, 102.0, 82.0), (1, 2, 15, 16), 0.20),
            ]
            for jtup in pgnd_jobs:
                jlbl, jsrc, jbb, jlays, jstep = jtup[:5]
                jxv = jtup[5] if len(jtup) > 5 else None
                jsol = _solve_local_astar(
                    "PGND", jsrc, pgnd_dst_pts, set(), set(),
                    jlays, jbb, step=jstep, w_s=0.17,
                    protect_pours=True, dst_poly_by_lay=pgnd_dst_polys, crit_set=crit_pours_no_vpfc,
                    extra_vobs=jxv,
                )
                if jsol is not None:
                    add_t, add_v = jsol
                    tracks_list.extend(add_t)
                    vias_list.extend(add_v)
                    fixed_cnt += 1
                    for sp_i in jsrc:
                        pgnd_dst_pts.append(sp_i)
                    for nv in add_v:
                        for ml in (1, 2, 15, 16):
                            pgnd_dst_pts.append((ml, float(nv["x"]), float(nv["y"])))
                    print(f"  [PGND A*] Connected {jlbl:14s} -> vias={[(v['x'], v['y']) for v in add_v]} (+{len(add_t)} segs)")
                else:
                    print(f"  [WARN] PGND {jlbl} A* returned None!")

            # C604.2 / C204.2 via new clean via (68.00, 34.00) -> L2 stub (68.00,34.00)-(68.25,34.00) + L1 route to V(67.85,28.75)
            vias_list.append({"net": "PGND", "x": 68.00, "y": 34.00, "drill": 0.30, "dia": 0.60})
            tracks_list.append({"net": "PGND", "layer": 2, "x1": 68.00, "y1": 34.00, "x2": 68.25, "y2": 34.00, "w": 0.17})
            sol_c604 = _solve_local_astar(
                "PGND", [(1, 68.00, 34.00)], pgnd_dst_pts, set(), set(),
                (1,), (62.0, 22.0, 78.0, 38.0), step=0.15, w_s=0.17,
                protect_pours=True, dst_poly_by_lay={1: pgnd_dst_polys[1]}, crit_set=crit_pours_no_vpfc,
            )
            if sol_c604 is not None:
                add_t, add_v = sol_c604
                tracks_list.extend(add_t)
                vias_list.extend(add_v)
                fixed_cnt += 1
                print(f"  [PGND A*] Connected C604/C204      -> via=(68.00,34.00) + L1 (+{len(add_t)+1} segs)")
            else:
                print("  [WARN] PGND C604/C204 L1 A* returned None!")

        return fixed_cnt

    astar_moved = relocate_stubborn_plug_vias(new_vias, new_tracks, pwr, EPCB)
    if astar_moved:
        prune_sliver_tracks(new_tracks, min_len=0.01)
        merge_collinear_tracks(new_tracks, list(pwr.get("vias", [])) + list(new_vias), EPCB)
        print(f"[VIA-PLUG A* SUMMARY] Cleanly relocated {astar_moved}/5 crowded-zone vias -> {len(new_tracks)} tracks, {len(new_vias)} sig vias.")

    # v2.2 HV isolation fix: the MOPUP V_PFC_400V via at (66.393,49.25) pierces L15 only 1.88mm from PGND L15 track y=47.37
    # (needs >= 2.2mm edge-to-edge on inner layers). Shift it north to y=50.15 *after* all A* closures (keeps their routing environment untouched).
    for v_iso in new_vias:
        if v_iso["net"] == "V_PFC_400V" and abs(float(v_iso["x"]) - 66.393) < 0.05 and abs(float(v_iso["y"]) - 49.25) < 0.05:
            v_iso["y"] = 50.15
            for t_iso in new_tracks:
                if t_iso["net"] != "V_PFC_400V":
                    continue
                for kx, ky in (("x1", "y1"), ("x2", "y2")):
                    if abs(float(t_iso[kx]) - 66.393) < 0.05 and abs(float(t_iso[ky]) - 49.25) < 0.05:
                        t_iso[ky] = 50.15
            print("[HV ISOLATION FIX] Shifted V_PFC_400V mop-up via (66.393,49.25) -> (66.393,50.15): >=2.7mm from PGND L15 track y=47.37")
            break

    # P1-3 + SOLDER-MASK VIA-PLUGGING HARD GATE:
    # Zero via-in-SMD-pad, zero via-touch-SMD-pad, AND >= 0.20mm ring / >= 0.35mm drill from ALL SMD & THT pads!
    all_vias_check = list(pwr.get("vias", [])) + list(new_vias)
    via_in_cnt, via_touch_cnt, plug_smd_cnt, plug_tht_cnt, min_ring_gap, min_hole_gap, hits = verify_zero_via_in_smd_pad(all_vias_check, EPCB)
    print(f"[P1-3 VIA-PLUG GATE] total_vias={len(all_vias_check)}, in_pad={via_in_cnt}, touch_pad={via_touch_cnt}, plug_smd_viol={plug_smd_cnt}, plug_tht_viol={plug_tht_cnt}, min_smd_ring_mm={min_ring_gap}, min_smd_hole_mm={min_hole_gap}")
    if via_in_cnt > 0 or via_touch_cnt > 0 or plug_smd_cnt > 0 or plug_tht_cnt > 0:
        print("[P1-3 VIA-PLUG GATE FAIL] Violations:", json.dumps(hits[:25], ensure_ascii=False))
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
                "plug_smd_viol": plug_smd_cnt,
                "plug_tht_viol": plug_tht_cnt,
                "min_via_to_smd_ring_mm": min_ring_gap,
                "min_via_to_smd_hole_mm": min_hole_gap,
                "min_via_to_smd_edge_mm": min_ring_gap,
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
