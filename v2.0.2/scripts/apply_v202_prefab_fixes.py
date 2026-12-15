"""Apply v2.0.2 pre-fabrication audit fixes to PCB2.epcb2:
  1. Mirror/reroute MAIN_IN_RAW & GND around J1401 (XT60PW-M, + at Y=53.60, - at Y=46.40)
  2. Narrow global pad solderMaskExpansion from 2.0 mil to 1.4 mil (F-02: QFN/USB-C bridge >= 0.128 mm)
  3. Relocate high-risk DIFF-NET (<0.35 mm), fine-pitch SAME-NET (<0.35 mm), and THT-shell (<0.35 mm) vias (F-01)
"""
from __future__ import annotations

import json
import math
import shutil
from collections import defaultdict
from pathlib import Path
from shapely.geometry import LineString, Point, Polygon, box

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\v2.0.2")
LIVE_PCB = ROOT / "project" / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
MID_BAK = ROOT / "audit_backups" / "PCB2_after_xt60m_before_script.epcb2"
SUMMARY_OUT = ROOT / "scripts" / "apply_v202_prefab_fixes_summary.json"

MIL_TO_MM = 0.0254
MM_TO_MIL = 1.0 / MIL_TO_MM
COPPER_LAYERS = {1, 2, 15, 16, 17, 18}


def mm2mil(v: float) -> float:
    return round(v * MM_TO_MIL, 2)


def dist_pt_to_obox(vx: float, vy: float, px: float, py: float, w: float, h: float, ang_rad: float) -> float:
    dx, dy = vx - px, vy - py
    ca, sa = math.cos(-ang_rad), math.sin(-ang_rad)
    lx, ly = dx * ca - dy * sa, dx * sa + dy * ca
    ox, oy = abs(lx) - w * 0.5, abs(ly) - h * 0.5
    if ox <= 0.0 and oy <= 0.0:
        return max(ox, oy)
    return math.hypot(max(ox, 0.0), max(oy, 0.0))


def classify_pad(fp: str, num: str, w: float, h: float, hole: float, des: str) -> str:
    if des.startswith("TP"):
        return "TESTPOINT"
    if ("QFN-32" in fp and num == "33") or ("QFN-28" in fp and num == "29") or ("ESOP-8" in fp and num == "9"):
        return "IC_THERMAL_EP"
    if ("VSON-CLIP-8" in fp and w * h > 10.0) or ("TDSON-8" in fp and num == "5"):
        return "MOS_DRAIN_LARGE"
    if any(k in fp for k in ("IND-SMD", "FUSE-SMD", "R2512", "F2410", "SMC_", "C1210", "XT60", "CAP-TH", "USB-A-TH", "CONN-TH")):
        return "POWER_OR_LARGE_PAD"
    if "QFN-32" in fp or "QFN-28" in fp:
        return "HIGH_RISK_QFN"
    if "USB-C" in fp:
        return "HIGH_RISK_USBC" if hole == 0 else "POWER_OR_LARGE_PAD"
    if "ESOP-8" in fp:
        return "HIGH_RISK_ESOP8"
    if "VSON-CLIP-8" in fp or "TDSON-8" in fp:
        return "HIGH_RISK_MOS_PIN"
    if "SOT-23" in fp:
        return "HIGH_RISK_SOT23"
    if "0805" in fp:
        return "SMALL_PAD_0805"
    return "OTHER"


def main() -> None:
    if not MID_BAK.exists():
        shutil.copy2(LIVE_PCB, MID_BAK)
        print(f"Saved clean pre-script snapshot -> {MID_BAK}")

    raw_text = MID_BAK.read_text(encoding="utf-8")
    lines = raw_text.splitlines()

    # Parse embedded footprints & find PCB section start
    docs = []
    cur_fp = None
    pcb_start = None
    for idx, ln in enumerate(lines):
        if not ln or "|" not in ln:
            continue
        parts = ln.split("|")
        try:
            hdr = json.loads(parts[0])
        except Exception:
            continue
        t = hdr.get("type")
        body_str = parts[2] if len(parts) > 2 else ""
        body = None
        if body_str:
            try:
                body = json.loads(body_str)
            except Exception:
                body = None
        if t == "DOCHEAD" and isinstance(body, dict):
            dt = body.get("docType")
            if dt == "FOOTPRINT":
                cur_fp = {"uuid": body.get("uuid", ""), "title": "", "records": {}}
                docs.append(cur_fp)
            elif dt == "PCB":
                pcb_start = idx
                break
            else:
                cur_fp = None
        elif cur_fp is not None:
            if t == "META" and isinstance(body, dict):
                cur_fp["title"] = body.get("title", "")
            oid = hdr.get("id", "")
            if oid:
                if body is None:
                    cur_fp["records"].pop(oid, None)
                else:
                    cur_fp["records"][oid] = (t, body)

    assert pcb_start is not None, "PCB DOCHEAD not found"
    fps = {d["uuid"]: d for d in docs}

    active_map: dict[tuple[str, str], int] = {}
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
            active_map.pop(rid, None)
        else:
            active_map[rid] = i

    next_ticket = max_ticket + 10
    seq_id = 100

    def alloc_ticket() -> int:
        nonlocal next_ticket
        next_ticket += 1
        return next_ticket

    def alloc_id(prefix: str) -> str:
        nonlocal seq_id
        seq_id += 1
        return f"v202p2_{prefix}_{seq_id:04d}"

    def parse_body(idx: int) -> tuple[dict, dict]:
        a, b = lines[idx].split("||", 1)
        return json.loads(a), json.loads(b.rstrip("|"))

    def set_rec(idx: int, hdr: dict, body: dict) -> None:
        hdr["ticket"] = alloc_ticket()
        lines[idx] = f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"

    def tomb_rec(idx: int) -> None:
        a = lines[idx].split("||", 1)[0]
        lines[idx] = f"{a}|||"

    extra_lines: list[str] = []

    def make_line_rec(net: str, layer_id: int, x1: float, y1: float, x2: float, y2: float, w_mm: float) -> str:
        hdr = {"type": "LINE", "ticket": alloc_ticket(), "id": alloc_id("ln")}
        body = {
            "partitionId": "",
            "groupId": 0,
            "netName": net,
            "layerId": layer_id,
            "startX": mm2mil(x1),
            "startY": mm2mil(y1),
            "endX": mm2mil(x2),
            "endY": mm2mil(y2),
            "width": mm2mil(w_mm),
            "locked": False,
            "zIndex": -1,
        }
        return f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"

    # =========================================================================
    # 1. A1: Mirror/Reroute MAIN_IN_RAW & GND around J1401 (XT60PW-M)
    # =========================================================================
    # 1a. Update MAIN_IN_RAW pours on L1, L3, L4, L6
    pour_new_pts = {
        "b823b5e61eddb0fe": [(0.75, 49.15), (0.75, 65.45), (7.70, 65.45), (7.70, 55.45), (17.15, 55.45), (17.15, 49.15), (0.75, 49.15)],
        "760aaeaba556966a": [(0.75, 49.15), (0.75, 65.45), (7.70, 65.45), (7.70, 55.45), (17.15, 55.45), (17.15, 49.15), (0.75, 49.15)],
        "25d952dbc7458091": [(0.75, 49.15), (0.75, 65.45), (7.70, 65.45), (7.70, 55.45), (17.15, 55.45), (17.15, 49.15), (0.75, 49.15)],
        "53893ac44e3a510f": [(0.75, 49.15), (0.75, 65.45), (7.70, 65.45), (7.70, 55.45), (11.00, 55.45), (11.00, 49.15), (0.75, 49.15)],
    }
    pours_updated = 0
    for pid, pts_mm in pour_new_pts.items():
        key = ("POUR", pid)
        if key in active_map:
            hdr, body = parse_body(active_map[key])
            flat = [mm2mil(pts_mm[0][0]), mm2mil(pts_mm[0][1]), "L"]
            for x, y in pts_mm[1:]:
                flat.extend([mm2mil(x), mm2mil(y)])
            body["path"] = [flat]
            set_rec(active_map[key], hdr, body)
            pours_updated += 1

    # 1b. Update MAIN_IN_RAW vias that were in Y < 50.0 (mirror Y -> 100 - Y)
    mirrored_main_vias = 0
    mirrored_gnd_vias = 0
    for (t, rid), idx in list(active_map.items()):
        if t != "VIA":
            continue
        hdr, vb = parse_body(idx)
        net = vb.get("netName", "")
        vx = (vb.get("centerX") or 0) * MIL_TO_MM
        vy = (vb.get("centerY") or 0) * MIL_TO_MM
        if net == "MAIN_IN_RAW" and vy < 50.0 and 7.5 < vx < 12.0:
            vb["centerY"] = mm2mil(100.0 - vy)
            set_rec(idx, hdr, vb)
            mirrored_main_vias += 1
        elif net == "GND" and 11.5 < vx < 17.5 and 51.0 < vy < 57.5:
            vb["centerY"] = mm2mil(100.0 - vy)
            set_rec(idx, hdr, vb)
            mirrored_gnd_vias += 1

    # 1c. Replace MAIN_IN_RAW lines & mirror L1 GND fanout lines around J1401
    main_lines_replaced = 0
    gnd_lines_mirrored = 0
    for (t, rid), idx in list(active_map.items()):
        if t != "LINE":
            continue
        hdr, lb = parse_body(idx)
        if lb.get("layerId") not in COPPER_LAYERS:
            continue
        net = lb.get("netName", "")
        x1 = (lb.get("startX") or 0) * MIL_TO_MM
        y1 = (lb.get("startY") or 0) * MIL_TO_MM
        x2 = (lb.get("endX") or 0) * MIL_TO_MM
        y2 = (lb.get("endY") or 0) * MIL_TO_MM
        if net == "MAIN_IN_RAW":
            tomb_rec(idx)
            active_map.pop(("LINE", rid))
            main_lines_replaced += 1
        elif net == "GND" and lb.get("layerId") == 1 and max(x1, x2) < 17.5 and min(x1, x2) > 11.5 and min(y1, y2) > 51.0 and max(y1, y2) < 57.5:
            lb["startY"] = mm2mil(100.0 - y1)
            lb["endY"] = mm2mil(100.0 - y2)
            set_rec(idx, hdr, lb)
            gnd_lines_mirrored += 1

    # Add clean mirrored MAIN_IN_RAW heavy trunk on L1, L3, L4, L6 from (15.40, 53.60) -> (3.70, 62.00)
    main_segs_245 = [
        ((15.40, 53.60), (14.70, 53.60)),
        ((14.70, 53.60), (13.40, 52.30)),
        ((13.40, 52.30), (4.90, 52.30)),
        ((4.90, 52.30), (3.70, 51.10)),
        ((3.70, 51.10), (3.70, 62.00)),
    ]
    for lyr in (1, 16, 17, 2):
        for p1, p2 in main_segs_245:
            extra_lines.append(make_line_rec("MAIN_IN_RAW", lyr, p1[0], p1[1], p2[0], p2[1], 2.45))
    # Parallel L1 heavy branch
    for p1, p2 in [
        ((14.70, 53.60), (13.35, 53.60)),
        ((13.35, 53.60), (12.90, 54.05)),
        ((12.90, 54.05), (5.70, 54.05)),
        ((5.70, 54.05), (4.70, 53.05)),
        ((4.70, 53.05), (4.70, 62.00)),
    ]:
        extra_lines.append(make_line_rec("MAIN_IN_RAW", 1, p1[0], p1[1], p2[0], p2[1], 2.00))

    # =========================================================================
    # 2. F-02: Narrow solderMaskExpansion to 1.4 mil (0.03556 mm) for >=0.128mm QFN/USB-C bridge
    # =========================================================================
    sm_key = ("RULE", '["RULE","SOLDER","solderMaskExpansion"]')
    sm_updated = False
    if sm_key in active_map:
        rhdr, rbody = parse_body(active_map[sm_key])
        rc = rbody.setdefault("ruleContext", {})
        rc["padTopExpan"] = 1.4
        rc["padBotExpan"] = 1.4
        set_rec(active_map[sm_key], rhdr, rbody)
        sm_updated = True
    embed_fp_pad_cleared = 0
    for i in range(pcb_start):
        ln = lines[i]
        if '"type":"PAD"' not in ln[:40]:
            continue
        parts = ln.split("|")
        if len(parts) < 3:
            continue
        ph = json.loads(parts[0])
        if ph.get("type") != "PAD":
            continue
        pd = json.loads(parts[2])
        if pd.get("topSolderExpansion") != 1.4 or pd.get("bottomSolderExpansion") != 1.4:
            pd["topSolderExpansion"] = 1.4
            pd["bottomSolderExpansion"] = 1.4
            parts[2] = json.dumps(pd, separators=(",", ":"), ensure_ascii=False)
            lines[i] = "|".join(parts)
            embed_fp_pad_cleared += 1
    sm_exp_mm = 1.4 * MIL_TO_MM

    # =========================================================================
    # 3. F-01: Build full-board geometry & relocate hazardous vias
    # =========================================================================
    attrs = defaultdict(dict)
    for (t, rid), idx in active_map.items():
        if t == "ATTR":
            _, ab = parse_body(idx)
            if ab.get("parentId"):
                attrs[ab["parentId"]][ab.get("key", "")] = ab.get("value", "")

    pad_net_map = {}
    for (t, rid), idx in active_map.items():
        if t == "PAD_NET":
            arr = json.loads(rid)
            _, pb = parse_body(idx)
            pad_net_map[(arr[1], str(arr[2]))] = pb.get("padNet", "")

    all_pads = []
    npth_holes = []
    for (t, rid), idx in active_map.items():
        if t == "PAD":
            _, pb = parse_body(idx)
            h = pb.get("hole") or {}
            hw = (h.get("width") or 0) * MIL_TO_MM
            if hw > 0:
                npth_holes.append(((pb.get("centerX") or 0) * MIL_TO_MM, (pb.get("centerY") or 0) * MIL_TO_MM, hw * 0.5))
            continue
        if t != "COMPONENT":
            continue
        _, cb = parse_body(idx)
        a = attrs.get(rid, {})
        des = a.get("Designator", rid)
        fp_uuid = a.get("Footprint", "")
        if fp_uuid not in fps:
            continue
        fp = fps[fp_uuid]
        title = fp["title"]
        if not title:
            for ft, fb in fp["records"].values():
                if ft == "ATTR" and isinstance(fb, dict) and fb.get("key") in ("Footprint", "Name"):
                    title = fb.get("value", "")
                    break
        cx, cy = (cb.get("x") or 0) * MIL_TO_MM, (cb.get("y") or 0) * MIL_TO_MM
        ang = math.radians(cb.get("angle") or 0)
        ca, sa = math.cos(ang), math.sin(ang)
        for pid, (pt, pb) in fp["records"].items():
            if pt != "PAD":
                continue
            pnum = str(pb.get("num", ""))
            lx, ly = (pb.get("centerX") or 0) * MIL_TO_MM, (pb.get("centerY") or 0) * MIL_TO_MM
            wx, wy = cx + lx * ca - ly * sa, cy + lx * sa + ly * ca
            dp = pb.get("defaultPad") or {}
            pw, ph = (dp.get("width") or 0) * MIL_TO_MM, (dp.get("height") or 0) * MIL_TO_MM
            if dp.get("padType") == "POLYGON" and dp.get("path"):
                nums = [v for v in dp["path"] if isinstance(v, (int, float))]
                xs = [nums[k] * MIL_TO_MM for k in range(0, len(nums) - 1, 2)]
                ys = [nums[k + 1] * MIL_TO_MM for k in range(0, len(nums) - 1, 2)]
                if xs and ys:
                    plx, ply = (min(xs) + max(xs)) * 0.5, (min(ys) + max(ys)) * 0.5
                    wx, wy = cx + plx * ca - ply * sa, cy + plx * sa + ply * ca
                    pw, ph = max(xs) - min(xs), max(ys) - min(ys)
            pang = math.radians((cb.get("angle") or 0) + (pb.get("padAngle") or 0))
            h = pb.get("hole") or {}
            hw = (h.get("width") or 0) * MIL_TO_MM
            pnet = pad_net_map.get((rid, pnum), "")
            cls = classify_pad(title, pnum, pw, ph, hw, des)
            # oriented bounding corners for Shapely distance check
            pca, psa = math.cos(pang), math.sin(pang)
            hx, hy = pw * 0.5, ph * 0.5
            corners = []
            for sx_c, sy_c in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)):
                corners.append((wx + sx_c * pca - sy_c * psa, wy + sx_c * psa + sy_c * pca))
            poly_cu = Polygon(corners)
            all_pads.append({
                "des": des, "fp": title, "num": pnum, "net": pnet, "cls": cls,
                "lyr": pb.get("layerId", 1), "wx": wx, "wy": wy, "w": pw, "h": ph,
                "ang": pang, "hole": hw, "poly": poly_cu
            })

    # Also add inductor body keepout bboxes for NTC nets
    ind_keepouts = []
    for p in all_pads:
        if "IND-SMD" in p["fp"] and p["num"] == "1":
            # find matching pad #2
            pass
    for (t, rid), idx in active_map.items():
        if t == "COMPONENT":
            _, cb = parse_body(idx)
            des = attrs.get(rid, {}).get("Designator", "")
            if des in ("L101","L201","L301","L401","L501","L601","L701"):
                lx, ly = (cb.get("x") or 0) * MIL_TO_MM, (cb.get("y") or 0) * MIL_TO_MM
                bw = 11.0 if des in ("L101","L201","L301","L401") else (13.6 if des in ("L501","L601") else 6.1)
                bh = 10.2 if des in ("L101","L201","L301","L401") else (13.0 if des in ("L501","L601") else 6.1)
                ind_keepouts.append(box(lx - bw * 0.5, ly - bh * 0.5, lx + bw * 0.5, ly + bh * 0.5))

    # Build current track & via table (including extra_lines)
    def parse_tracks_vias():
        tracks = []
        vias = []
        for (t, rid), idx in active_map.items():
            if t == "LINE":
                _, b = parse_body(idx)
                if b.get("layerId") in COPPER_LAYERS:
                    tracks.append(("active", idx, rid, b))
            elif t == "VIA":
                _, b = parse_body(idx)
                vias.append(("active", idx, rid, b))
        for ei, ln in enumerate(extra_lines):
            a, b = ln.split("||", 1)
            h = json.loads(a)
            body = json.loads(b.rstrip("|"))
            if h["type"] == "LINE" and body.get("layerId") in COPPER_LAYERS:
                tracks.append(("extra", ei, h["id"], body))
            elif h["type"] == "VIA":
                vias.append(("extra", ei, h["id"], body))
        return tracks, vias

    cur_tracks, cur_vias = parse_tracks_vias()

    # Protected USB diff pair nets & AUX_FB
    usb_nets = {f"{p}_{s}" for p in ("C1","C2","C3","C4","A1","A2") for s in ("DP","DM")}

    # Evaluate every via against all pads
    HIGH_RISK_CLASSES = {"HIGH_RISK_QFN", "HIGH_RISK_USBC", "HIGH_RISK_ESOP8", "HIGH_RISK_MOS_PIN", "HIGH_RISK_SOT23"}
    THT_LARGE_CLASSES = {"POWER_OR_LARGE_PAD"}

    candidates_to_move = []  # (priority, via_rec, worst_sm, info)
    for v_entry in cur_vias:
        src, idx_or_ei, rid, vb = v_entry
        vx = (vb.get("centerX") or 0) * MIL_TO_MM
        vy = (vb.get("centerY") or 0) * MIL_TO_MM
        vr_drill = (vb.get("holeDiameter") or 0) * MIL_TO_MM * 0.5
        vnet = vb.get("netName", "")

        # Protect USB diff pair vias and AUX_FB
        if vnet in usb_nets or vnet == "AUX_FB":
            continue

        # Check if intentional VIP inside IC_THERMAL_EP / MOS_DRAIN_LARGE / POWER_OR_LARGE_PAD
        is_intentional_vip = False
        diff_hits = []
        hr_same_hits = []
        tht_same_hits = []
        for p in all_pads:
            if abs(vx - p["wx"]) > max(p["w"], p["h"]) + 1.5 or abs(vy - p["wy"]) > max(p["w"], p["h"]) + 1.5:
                continue
            d_cu = dist_pt_to_obox(vx, vy, p["wx"], p["wy"], p["w"], p["h"], p["ang"]) - vr_drill
            d_sm = dist_pt_to_obox(vx, vy, p["wx"], p["wy"], p["w"] + 2 * sm_exp_mm, p["h"] + 2 * sm_exp_mm, p["ang"]) - vr_drill
            same = (vnet == p["net"] and vnet != "")
            if same and p["cls"] in ("IC_THERMAL_EP", "MOS_DRAIN_LARGE", "POWER_OR_LARGE_PAD") and d_cu < 0.0:
                is_intentional_vip = True
            if d_sm < 0.35:
                if not same:
                    diff_hits.append((d_sm, p))
                elif p["cls"] in HIGH_RISK_CLASSES:
                    hr_same_hits.append((d_sm, p))
                elif p["cls"] in THT_LARGE_CLASSES and p["hole"] > 0:
                    # THT pad same-net (e.g. J101..J401 GND shell 0.031mm, C1404, J1401)
                    tht_same_hits.append((d_sm, p))

        if is_intentional_vip:
            continue

        if diff_hits:
            worst = min(x[0] for x in diff_hits)
            prio = 0 if worst < 0.20 else 1
            candidates_to_move.append((prio, worst, v_entry, diff_hits, hr_same_hits, tht_same_hits))
        elif hr_same_hits:
            worst = min(x[0] for x in hr_same_hits)
            prio = 2 if worst < 0.20 else 3
            candidates_to_move.append((prio, worst, v_entry, diff_hits, hr_same_hits, tht_same_hits))
        elif tht_same_hits:
            worst = min(x[0] for x in tht_same_hits)
            if worst < 0.35:
                candidates_to_move.append((4, worst, v_entry, diff_hits, hr_same_hits, tht_same_hits))

    candidates_to_move.sort(key=lambda x: (x[0], x[1]))
    print(f"Identified {len(candidates_to_move)} vias to relocate (prio0 diff<0.2={sum(1 for x in candidates_to_move if x[0]==0)}, prio1 diff<0.35={sum(1 for x in candidates_to_move if x[0]==1)}, prio2/3 hr_same={sum(1 for x in candidates_to_move if x[0] in (2,3))}, prio4 tht_same={sum(1 for x in candidates_to_move if x[0]==4)})")

    # Pre-build track geometries
    def get_track_geom(tb):
        w = (tb.get("width") or tb.get("lineWidth") or 4.0) * MIL_TO_MM
        return LineString([
            ((tb.get("startX") or 0) * MIL_TO_MM, (tb.get("startY") or 0) * MIL_TO_MM),
            ((tb.get("endX") or 0) * MIL_TO_MM, (tb.get("endY") or 0) * MIL_TO_MM),
        ]).buffer(w * 0.5, cap_style=1, join_style=1)

    track_geoms = {}
    for tr in cur_tracks:
        track_geoms[(tr[0], tr[1])] = get_track_geom(tr[3])

    def check_seg_ok(sx1: float, sy1: float, sx2: float, sy2: float, clay: int, cw_mm: float, vnet: str, loc_pads, loc_vias, loc_tr_diff) -> bool:
        if math.hypot(sx2 - sx1, sy2 - sy1) < 1e-4:
            return True
        cseg = LineString([(sx1, sy1), (sx2, sy2)])
        cw_h = cw_mm * 0.5
        for tlay, tnet, tg in loc_tr_diff:
            if tlay == clay and cseg.distance(tg) - cw_h < 0.103:
                return False
        if clay == 1:
            for p in loc_pads:
                if p["net"] != vnet and cseg.distance(p["poly"]) - cw_h < 0.103:
                    return False
        for ov_entry in loc_vias:
            _, _, orid, ovb = ov_entry
            if ovb.get("netName", "") != vnet:
                ox, oy = (ovb.get("centerX") or 0) * MIL_TO_MM, (ovb.get("centerY") or 0) * MIL_TO_MM
                ovr = (ovb.get("viaDiameter") or 0) * MIL_TO_MM * 0.5
                if cseg.distance(Point(ox, oy)) - cw_h - ovr < 0.103:
                    return False
        return True

    def eval_candidate(nx: float, ny: float, v_entry, loc_pads, loc_vias, loc_tr_diff, loc_tr_conn, allow_hr_same_floor: float):
        _, _, rid, vb = v_entry
        vnet = vb.get("netName", "")
        vx = (vb.get("centerX") or 0) * MIL_TO_MM
        vy = (vb.get("centerY") or 0) * MIL_TO_MM
        vr_cu = (vb.get("viaDiameter") or 0) * MIL_TO_MM * 0.5
        vr_dr = (vb.get("holeDiameter") or 0) * MIL_TO_MM * 0.5
        # Board edge margin >= 0.70 mm (copper to edge >= 0.60 mm)
        if not (0.90 <= nx <= 99.10 and 0.90 <= ny <= 99.10):
            return None
        # Corner mounting holes & NPTH clearance >= 0.40 mm
        for hx, hy, hr in npth_holes:
            if math.hypot(nx - hx, ny - hy) - hr - vr_dr < 0.40:
                return None
        pt = Point(nx, ny)
        # NTC keepout
        if "NTC" in vnet:
            for kb in ind_keepouts:
                if pt.distance(kb) - vr_cu < 0.15:
                    return None

        # Check all local pads
        worst_diff_sm = 999.0
        worst_same_hr_sm = 999.0
        for p in loc_pads:
            same = (p["net"] == vnet and vnet != "")
            d_cu = dist_pt_to_obox(nx, ny, p["wx"], p["wy"], p["w"], p["h"], p["ang"]) - vr_cu
            d_sm = dist_pt_to_obox(nx, ny, p["wx"], p["wy"], p["w"] + 2 * sm_exp_mm, p["h"] + 2 * sm_exp_mm, p["ang"]) - vr_dr
            if not same:
                if d_cu < 0.115:
                    return None
                if d_sm < 0.352:  # strict >= 0.35 mm with safety margin
                    return None
                if d_sm < worst_diff_sm:
                    worst_diff_sm = d_sm
            else:
                if p["cls"] in HIGH_RISK_CLASSES:
                    if d_sm < allow_hr_same_floor:
                        return None
                    if d_sm < worst_same_hr_sm:
                        worst_same_hr_sm = d_sm
                elif p["cls"] in THT_LARGE_CLASSES and p["hole"] > 0:
                    if d_sm < allow_hr_same_floor:
                        return None

        # Check other vias: diff-net cu >= 0.120 mm, hole-to-hole >= 0.310 mm
        for ov_entry in loc_vias:
            _, _, orid, ovb = ov_entry
            if orid == rid:
                continue
            ox, oy = (ovb.get("centerX") or 0) * MIL_TO_MM, (ovb.get("centerY") or 0) * MIL_TO_MM
            ovr = (ovb.get("viaDiameter") or 0) * MIL_TO_MM * 0.5
            odr = (ovb.get("holeDiameter") or 0) * MIL_TO_MM * 0.5
            onet = ovb.get("netName", "")
            dcc = math.hypot(nx - ox, ny - oy)
            if dcc - vr_dr - odr < 0.310:
                return None
            if onet != vnet and dcc - vr_cu - ovr < 0.120:
                return None

        # Check diff-net tracks
        for tlay, tnet, tg in loc_tr_diff:
            if pt.distance(tg) - vr_cu < 0.120:
                return None

        # Mode 1: directly stretch connected segments
        mode1_ok = True
        for tsrc, tidx, trid, ctb, end1, end2 in loc_tr_conn:
            sx1 = nx if end1 else (ctb.get("startX") or 0) * MIL_TO_MM
            sy1 = ny if end1 else (ctb.get("startY") or 0) * MIL_TO_MM
            sx2 = nx if end2 else (ctb.get("endX") or 0) * MIL_TO_MM
            sy2 = ny if end2 else (ctb.get("endY") or 0) * MIL_TO_MM
            cw = (ctb.get("width") or ctb.get("lineWidth") or 4.0) * MIL_TO_MM
            if not check_seg_ok(sx1, sy1, sx2, sy2, ctb.get("layerId"), cw, vnet, loc_pads, loc_vias, loc_tr_diff):
                mode1_ok = False
                break
        if mode1_ok:
            return ("stretch", min(worst_diff_sm, worst_same_hr_sm), math.hypot(nx - vx, ny - vy), None)

        # Mode 2: keep existing tracks at (vx, vy) and add per-layer short bridge (vx,vy)->(nx,ny)
        layers_needed = {}
        for _, _, _, ctb, _, _ in loc_tr_conn:
            clay = ctb.get("layerId")
            cw = (ctb.get("width") or ctb.get("lineWidth") or 4.0) * MIL_TO_MM
            layers_needed[clay] = max(layers_needed.get(clay, 0.0), cw)
        mode2_ok = True
        for clay, cw in layers_needed.items():
            if not check_seg_ok(vx, vy, nx, ny, clay, cw, vnet, loc_pads, loc_vias, loc_tr_diff):
                mode2_ok = False
                break
        if mode2_ok:
            return ("bridge", min(worst_diff_sm, worst_same_hr_sm), math.hypot(nx - vx, ny - vy), None)

        # Mode 3: 2-segment elbow bridge per layer (vx,vy)->(mx,my)->(nx,ny) to route around adjacent pin/trace
        elbow_pts = [(nx, vy), (vx, ny), ((vx + nx) * 0.5, vy), (vx, (vy + ny) * 0.5),
                     ((vx + nx) * 0.5 + (ny - vy) * 0.4, (vy + ny) * 0.5 - (nx - vx) * 0.4),
                     ((vx + nx) * 0.5 - (ny - vy) * 0.4, (vy + ny) * 0.5 + (nx - vx) * 0.4)]
        layer_elbows = {}
        mode3_ok = True
        for clay, cw in layers_needed.items():
            if check_seg_ok(vx, vy, nx, ny, clay, cw, vnet, loc_pads, loc_vias, loc_tr_diff):
                layer_elbows[clay] = None
                continue
            found_m = None
            for mx, my in elbow_pts:
                if check_seg_ok(vx, vy, mx, my, clay, cw, vnet, loc_pads, loc_vias, loc_tr_diff) and \
                   check_seg_ok(mx, my, nx, ny, clay, cw, vnet, loc_pads, loc_vias, loc_tr_diff):
                    found_m = (round(mx, 3), round(my, 3))
                    break
            if found_m is None:
                mode3_ok = False
                break
            layer_elbows[clay] = found_m
        if mode3_ok:
            return ("elbow", min(worst_diff_sm, worst_same_hr_sm), math.hypot(nx - vx, ny - vy), layer_elbows)

        return None

    # Search grid (precomputed concentric ring offsets up to 1.80 mm)
    ring_offsets = []
    for r in [0.12, 0.18, 0.24, 0.30, 0.38, 0.46, 0.55, 0.65, 0.78, 0.92, 1.10, 1.30, 1.55, 1.80]:
        n_ang = 24 if r <= 0.6 else 36
        for k in range(n_ang):
            ang = 2.0 * math.pi * k / n_ang
            ring_offsets.append((r, r * math.cos(ang), r * math.sin(ang)))

    moved_count = 0
    moved_details = []
    unmoved_details = []

    for prio, orig_worst, v_entry, diff_hits, hr_same_hits, tht_same_hits in candidates_to_move:
        src, idx_or_ei, rid, vb = v_entry
        vx = (vb.get("centerX") or 0) * MIL_TO_MM
        vy = (vb.get("centerY") or 0) * MIL_TO_MM
        vnet = vb.get("netName", "")

        loc_pads = [p for p in all_pads if abs(p["wx"] - vx) < 4.5 and abs(p["wy"] - vy) < 4.5]
        loc_vias = [ov for ov in cur_vias if abs((ov[3].get("centerX") or 0) * MIL_TO_MM - vx) < 3.5 and abs((ov[3].get("centerY") or 0) * MIL_TO_MM - vy) < 3.5]
        loc_tr_diff = []
        loc_tr_conn = []
        for tr in cur_tracks:
            tsrc, tidx, trid, tb = tr
            tx1, ty1 = (tb.get("startX") or 0) * MIL_TO_MM, (tb.get("startY") or 0) * MIL_TO_MM
            tx2, ty2 = (tb.get("endX") or 0) * MIL_TO_MM, (tb.get("endY") or 0) * MIL_TO_MM
            if tb.get("netName", "") == vnet:
                e1 = math.hypot(tx1 - vx, ty1 - vy) < 0.03
                e2 = math.hypot(tx2 - vx, ty2 - vy) < 0.03
                if e1 or e2:
                    loc_tr_conn.append((tsrc, tidx, trid, tb, e1, e2))
            else:
                if min(tx1, tx2) < vx + 4.0 and max(tx1, tx2) > vx - 4.0 and min(ty1, ty2) < vy + 4.0 and max(ty1, ty2) > vy - 4.0:
                    loc_tr_diff.append((tb.get("layerId"), tb.get("netName", ""), track_geoms[(tsrc, tidx)]))

        best = None
        # Try strict >=0.352mm for same-net HR/THT first, then relax to >=0.215mm if needed
        floors = [0.352, 0.215] if prio in (0, 1, 2, 3, 4) else [0.352]
        for fl in floors:
            stretch_cand = None
            bridge_cand = None
            elbow_cand = None
            for _, dx, dy in ring_offsets:
                nx = round(vx + dx, 3)
                ny = round(vy + dy, 3)
                res = eval_candidate(nx, ny, v_entry, loc_pads, loc_vias, loc_tr_diff, loc_tr_conn, fl)
                if res is not None:
                    mode, new_worst, shift_d, elbows = res
                    if mode == "stretch" and stretch_cand is None:
                        stretch_cand = (mode, nx, ny, new_worst, shift_d, fl, elbows)
                        break
                    elif mode == "bridge" and bridge_cand is None:
                        bridge_cand = (mode, nx, ny, new_worst, shift_d, fl, elbows)
                    elif mode == "elbow" and elbow_cand is None:
                        elbow_cand = (mode, nx, ny, new_worst, shift_d, fl, elbows)
            best = stretch_cand or bridge_cand or elbow_cand
            if best is not None:
                break

        if best is not None:
            mode, nx, ny, new_worst, shift_d, used_fl, elbows = best
            vb["centerX"] = mm2mil(nx)
            vb["centerY"] = mm2mil(ny)
            if src == "active":
                hdr, _ = parse_body(idx_or_ei)
                set_rec(idx_or_ei, hdr, vb)
            else:
                a, _ = extra_lines[idx_or_ei].split("||", 1)
                hdr = json.loads(a); hdr["ticket"] = alloc_ticket()
                extra_lines[idx_or_ei] = f"{json.dumps(hdr, separators=(',', ':'))}||{json.dumps(vb, separators=(',', ':'), ensure_ascii=False)}|"

            if mode in ("bridge", "elbow"):
                layers_needed = {}
                for _, _, _, ctb, _, _ in loc_tr_conn:
                    clay = ctb.get("layerId")
                    cw = (ctb.get("width") or ctb.get("lineWidth") or 4.0) * MIL_TO_MM
                    layers_needed[clay] = max(layers_needed.get(clay, 0.0), cw)
                for clay, cw in layers_needed.items():
                    mid = (elbows or {}).get(clay)
                    pts_seq = [(vx, vy), mid, (nx, ny)] if mid else [(vx, vy), (nx, ny)]
                    for p1, p2 in zip(pts_seq[:-1], pts_seq[1:]):
                        rec_line = make_line_rec(vnet, clay, p1[0], p1[1], p2[0], p2[1], cw)
                        ei_new = len(extra_lines)
                        extra_lines.append(rec_line)
                        _, bstr = rec_line.split("||", 1)
                        bnew = json.loads(bstr.rstrip("|"))
                        cur_tracks.append(("extra", ei_new, json.loads(rec_line.split("||", 1)[0])["id"], bnew))
                        track_geoms[("extra", ei_new)] = get_track_geom(bnew)
            else:
                # Bridge L1 pad center for D*01 DP vias if needed
                dp_pad_anchor = {"C1_DP": (91.350, 81.800), "C3_DP": (91.350, 55.600), "C4_DP": (91.350, 42.500)}
                is_dp_bridge = vnet in dp_pad_anchor and math.hypot(vx - 92.22, vy - dp_pad_anchor[vnet][1]) < 0.1
                if is_dp_bridge:
                    extra_lines.append(make_line_rec(vnet, 1, vx, vy, nx, ny, 0.152))

                for tsrc, tidx, trid, ctb, end1, end2 in loc_tr_conn:
                    if is_dp_bridge and ctb.get("layerId") == 1:
                        continue
                    if end1:
                        ctb["startX"] = mm2mil(nx); ctb["startY"] = mm2mil(ny)
                    if end2:
                        ctb["endX"] = mm2mil(nx); ctb["endY"] = mm2mil(ny)
                    if tsrc == "active":
                        hdr, _ = parse_body(tidx)
                        set_rec(tidx, hdr, ctb)
                    else:
                        a, _ = extra_lines[tidx].split("||", 1)
                        hdr = json.loads(a); hdr["ticket"] = alloc_ticket()
                        extra_lines[tidx] = f"{json.dumps(hdr, separators=(',', ':'))}||{json.dumps(ctb, separators=(',', ':'), ensure_ascii=False)}|"
                    track_geoms[(tsrc, tidx)] = get_track_geom(ctb)
            moved_count += 1
            moved_details.append({
                "prio": prio, "mode": mode, "net": vnet,
                "from": [round(vx, 3), round(vy, 3)],
                "to": [round(nx, 3), round(ny, 3)],
                "orig_sm_mm": round(orig_worst, 3),
                "new_floor_mm": used_fl,
            })
        else:
            unmoved_details.append({
                "prio": prio, "net": vnet,
                "pos": [round(vx, 3), round(vy, 3)],
                "orig_sm_mm": round(orig_worst, 3),
                "diff_hits": [[round(x[0], 3), f"{x[1]['des']}.{x[1]['num']}({x[1]['net']})"] for x in diff_hits[:3]],
                "hr_same_hits": [[round(x[0], 3), f"{x[1]['des']}.{x[1]['num']}"] for x in hr_same_hits[:3]],
                "tht_same_hits": [[round(x[0], 3), f"{x[1]['des']}.{x[1]['num']}"] for x in tht_same_hits[:3]],
                "conn_tracks": len(loc_tr_conn),
            })

    # Write updated PCB2.epcb2
    out_lines = [ln for ln in lines if ln.strip() != ""]
    if extra_lines:
        if out_lines and not out_lines[-1].endswith("|"):
            out_lines[-1] = out_lines[-1] + "|"
        out_lines.extend(extra_lines)
    if out_lines and out_lines[-1].endswith("|") and not out_lines[-1].endswith("|||"):
        out_lines[-1] = out_lines[-1][:-1]
    out_text = "\n".join(out_lines)
    LIVE_PCB.write_bytes(out_text.encode("utf-8"))

    summary = {
        "xt60_pours_updated": pours_updated,
        "xt60_main_vias_mirrored": mirrored_main_vias,
        "xt60_gnd_vias_mirrored": mirrored_gnd_vias,
        "xt60_main_lines_replaced": main_lines_replaced,
        "xt60_gnd_lines_mirrored": gnd_lines_mirrored,
        "solder_mask_expansion_1p4mil": sm_updated,
        "embed_fp_pad_solder_cleared": embed_fp_pad_cleared,
        "f01_candidates_total": len(candidates_to_move),
        "f01_moved_count": moved_count,
        "f01_unmoved_count": len(unmoved_details),
        "f01_unmoved_sample": unmoved_details[:25],
        "f01_moved_sample": moved_details[:25],
    }
    SUMMARY_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if "sample" not in k}, ensure_ascii=False, indent=2))
    print("Unmoved breakdown by prio:", {p: sum(1 for u in unmoved_details if u["prio"] == p) for p in range(5)})
    for u in unmoved_details[:15]:
        print("  UNMOVED:", u)


if __name__ == "__main__":
    main()
