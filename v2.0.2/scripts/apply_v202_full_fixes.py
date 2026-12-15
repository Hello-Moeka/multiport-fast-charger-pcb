"""Apply complete v2.0.2 PCB fixes to e:\\OpenCode\\多口快充模块pcb设计\\v2.0.2\\project\\六口快充模块_v2\\pcb\\PCB2.epcb2:
1. Sync 8 updated embedded DEVICE META records from schematics (incl. F1401 TE60 C2998198, D1401 5.0SMDJ33A C2990367).
2. Update L101..L401 (65ba2580169b5af4) pads to 3.80 x 4.60 mm at centerX = +/-4.60 mm (13.0 mm span, 5.4 mm gap),
   clean silkscreen ticks, shift L101..L401 X +0.60 mm (59.45 mm), shift C123/R105..C423/R405 X -0.25 mm (51.96 mm),
   and update connected tracks / C*_VOUT vias / C123..C423 GND vias cleanly.
3. Update Q101..Q602 (57a5f2612290ebfe) Drain PAD 8 to centerY=+0.695 mm, H=3.89 mm (1.115 mm gap to S/G, all 9 thermal vias inside).
4. Strengthen F1401 copper pours & thermal/current vias (add Top L1 + Bottom L2 BUS_32V_FUSED pours, 2.5 mm tracks, +4 BUS vias, +3 MAIN vias).
5. Enforce 1.4 mil solderMaskExpansion on RULE + all non-M3 embedded & PCB pads.
6. Relocate ALL non-VIP vias with GTS < 0.35 mm (diff-net AND same-net fine-pitch/MOS-SG/THT) to >= 0.355 mm cleanly.
"""
from __future__ import annotations

import heapq
import json
import math
from collections import defaultdict
from pathlib import Path
import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\v2.0.2")
PROJ = ROOT / "project" / "六口快充模块_v2"
SRC_PCB = ROOT / "audit_backups" / "pre_v202_full_sync_20261213" / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
PCB_PATH = PROJ / "pcb" / "PCB2.epcb2"
SCH_DIR = PROJ / "sch" / "Schematic2"
SUMMARY_OUT = ROOT / "scripts" / "apply_v202_full_fixes_summary.json"

MIL_TO_MM = 0.0254
MM_TO_MIL = 1.0 / MIL_TO_MM
COPPER_LAYERS = {1, 2, 15, 16, 17, 18}


def mm2mil(v: float) -> float:
    return round(v * MM_TO_MIL, 3)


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


def load_sch_devices() -> dict[str, dict]:
    sch_devs: dict[str, dict] = {}
    for p in sorted(SCH_DIR.glob("*.esch2")):
        cur_uuid = None
        for ln in p.read_text(encoding="utf-8").splitlines():
            if "||{" not in ln:
                continue
            if '"docType":"SHEET"' in ln:
                break
            a, b = ln.split("||", 1)
            h = json.loads(a)
            bs = b.rstrip("|").strip()
            body = json.loads(bs) if bs else None
            if h.get("type") == "DOCHEAD" and isinstance(body, dict):
                cur_uuid = body.get("uuid") if body.get("docType") == "DEVICE" else None
            elif cur_uuid and h.get("type") == "META" and isinstance(body, dict):
                sch_devs[cur_uuid] = body
    return sch_devs


def patch_embedded_footprints(lines: list[str], new_ts: int = 1797140000000) -> dict:
    """Update all embedded FOOTPRINT docs (L*01, Q* Drain, 1.4 mil smExp, DOCHEAD updateTime/version) in-place."""
    cur_doc_type = None
    cur_doc_uuid = None
    in_L_fp = False
    in_Q_fp = False
    in_M3_fp = False
    stop_idx = None
    fp_L_updated = []
    fp_Q_updated = []
    sm_embed_updated = 0
    fp_heads_bumped = 0

    for i, ln in enumerate(lines):
        if "||" not in ln and "|" not in ln:
            continue
        parts = ln.split("||", 1) if "||" in ln else (ln.split("|")[0], "|".join(ln.split("|")[1:]))
        try:
            hdr = json.loads(parts[0])
        except Exception:
            continue
        t = hdr.get("type")
        oid = hdr.get("id", "")

        if "||" in ln:
            body_raw = ln.split("||", 1)[1].rstrip("|").strip()
        else:
            p3 = ln.split("|")
            body_raw = p3[2] if len(p3) > 2 else ""
        body = None
        if body_raw:
            try:
                body = json.loads(body_raw)
            except Exception:
                body = None

        if t == "DOCHEAD" and isinstance(body, dict):
            cur_doc_type = body.get("docType")
            cur_doc_uuid = body.get("uuid", "")
            in_L_fp = (cur_doc_type == "FOOTPRINT" and cur_doc_uuid == "65ba2580169b5af4")
            in_Q_fp = (cur_doc_type == "FOOTPRINT" and cur_doc_uuid == "57a5f2612290ebfe")
            in_M3_fp = False
            if cur_doc_type in ("PCB", "SHEET", "SCH_PAGE"):
                stop_idx = i
                break
            if cur_doc_type == "FOOTPRINT":
                body["updateTime"] = new_ts
                body["version"] = str(new_ts)
                lines[i] = f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"
                fp_heads_bumped += 1
            continue

        if cur_doc_type != "FOOTPRINT":
            continue

        if t == "META" and isinstance(body, dict):
            if "M3" in (body.get("title") or "").upper() or "HOLE" in (body.get("title") or "").upper():
                in_M3_fp = True

        # Update L101..L401 footprint (65ba2580169b5af4)
        if in_L_fp and isinstance(body, dict):
            changed = False
            if t == "PAD":
                pnum = str(body.get("num", ""))
                dp = body.setdefault("defaultPad", {})
                if pnum == "1":
                    body["centerX"] = -mm2mil(4.60)
                    body["centerY"] = 0
                    dp["width"] = mm2mil(3.80)
                    dp["height"] = mm2mil(4.60)
                    changed = True
                elif pnum == "2":
                    body["centerX"] = mm2mil(4.60)
                    body["centerY"] = 0
                    dp["width"] = mm2mil(3.80)
                    dp["height"] = mm2mil(4.60)
                    changed = True
                body["topSolderExpansion"] = 1.4
                body["bottomSolderExpansion"] = 1.4
                changed = True
                fp_L_updated.append(f"PAD{pnum}")
            elif t == "FILL" and oid in ("e2", "e3"):
                if oid == "e2":
                    body["path"] = [[-255.906, 90.551, "L", -106.299, 90.551, -106.299, -90.551, -255.906, -90.551, -255.906, 90.551]]
                else:
                    body["path"] = [[106.299, 90.551, "L", 255.906, 90.551, 255.906, -90.551, 106.299, -90.551, 106.299, 90.551]]
                changed = True
            elif t == "POLY" and body.get("layerId") == 3 and oid in ("e7", "e8", "e10", "e12"):
                if oid == "e7":
                    body["path"] = [215, -235, "L", 215, -140]
                elif oid == "e8":
                    body["path"] = [-215, -140, "L", -215, -235]
                elif oid == "e10":
                    body["path"] = [-215, 235, "L", -215, 140]
                elif oid == "e12":
                    body["path"] = [215, 140, "L", 215, 235]
                changed = True
            if changed:
                lines[i] = f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"
            continue

        # Update Q101..Q602 footprint (57a5f2612290ebfe)
        if in_Q_fp and isinstance(body, dict) and t == "PAD":
            dp = body.setdefault("defaultPad", {})
            w_mm = (dp.get("width") or 0) * MIL_TO_MM
            if str(body.get("num", "")) == "8" and w_mm > 3.0:
                body["centerY"] = mm2mil(0.695)
                dp["height"] = mm2mil(3.89)
                fp_Q_updated.append(f"PAD8_DRAIN(w={w_mm:.2f}->h=3.89,cy=0.695)")
            body["topSolderExpansion"] = 1.4
            body["bottomSolderExpansion"] = 1.4
            sm_embed_updated += 1
            lines[i] = f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"
            continue

        # General embedded pad smExp -> 1.4 mil (except M3/NPTH)
        if t == "PAD" and isinstance(body, dict):
            hw = ((body.get("hole") or {}).get("width") or 0) * MIL_TO_MM
            if in_M3_fp or hw >= 2.8:
                target_exp = 2
            else:
                target_exp = 1.4
            if body.get("topSolderExpansion") != target_exp or body.get("bottomSolderExpansion") != target_exp:
                body["topSolderExpansion"] = target_exp
                body["bottomSolderExpansion"] = target_exp
                lines[i] = f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"
                sm_embed_updated += 1

    return {
        "stop_idx": stop_idx,
        "fp_L_updated": fp_L_updated,
        "fp_Q_updated": fp_Q_updated,
        "sm_embed_updated": sm_embed_updated,
        "fp_heads_bumped": fp_heads_bumped,
    }


def main() -> None:
    lines = SRC_PCB.read_text(encoding="utf-8").splitlines()
    sch_devs = load_sch_devices()

    # 1. Sync embedded DEVICE META from schematics in PCB2.epcb2
    cur_doc_type = None
    cur_doc_uuid = None
    dev_synced = []

    for i, ln in enumerate(lines):
        if "||" not in ln and "|" not in ln:
            continue
        parts = ln.split("||", 1) if "||" in ln else (ln.split("|")[0], "|".join(ln.split("|")[1:]))
        try:
            hdr = json.loads(parts[0])
        except Exception:
            continue
        t = hdr.get("type")
        if "||" in ln:
            body_raw = ln.split("||", 1)[1].rstrip("|").strip()
        else:
            p3 = ln.split("|")
            body_raw = p3[2] if len(p3) > 2 else ""
        body = None
        if body_raw:
            try:
                body = json.loads(body_raw)
            except Exception:
                body = None

        if t == "DOCHEAD" and isinstance(body, dict):
            cur_doc_type = body.get("docType")
            cur_doc_uuid = body.get("uuid", "")
            if cur_doc_type == "PCB":
                break
            continue

        if cur_doc_type == "DEVICE" and cur_doc_uuid in sch_devs and t == "META" and isinstance(body, dict):
            sm = sch_devs[cur_doc_uuid]
            sa = sm.get("attributes", {})
            pa = body.get("attributes", {})
            if (
                sm.get("title") != body.get("title")
                or sa.get("Supplier Part") != pa.get("Supplier Part")
                or sa.get("Manufacturer Part") != pa.get("Manufacturer Part")
            ):
                new_body = dict(sm)
                new_attrs = dict(sa)
                if pa.get("Footprint"):
                    new_attrs["Footprint"] = pa["Footprint"]
                if pa.get("FootprintName"):
                    new_attrs["FootprintName"] = pa["FootprintName"]
                new_body["attributes"] = new_attrs
                lines[i] = f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(new_body, separators=(',', ':'), ensure_ascii=False)}|"
                dev_synced.append(f"{cur_doc_uuid}:{body.get('title')}->{sm.get('title')}({sa.get('Supplier Part')})")

    # 2 & 3. Patch all embedded FOOTPRINT docs in PCB2.epcb2 & bump DOCHEAD timestamp
    pcb_fp_stats = patch_embedded_footprints(lines, new_ts=1797140000000)
    pcb_start = pcb_fp_stats["stop_idx"]
    fp_L_updated = pcb_fp_stats["fp_L_updated"]
    fp_Q_updated = pcb_fp_stats["fp_Q_updated"]
    sm_embed_updated = pcb_fp_stats["sm_embed_updated"]

    assert pcb_start is not None, "PCB DOCHEAD not found"

    # Re-parse embedded footprints after edits
    docs = []
    cur_fp = None
    for idx in range(pcb_start):
        ln = lines[idx]
        if "||" not in ln and "|" not in ln:
            continue
        p0 = ln.split("||", 1)[0] if "||" in ln else ln.split("|")[0]
        try:
            hdr = json.loads(p0)
        except Exception:
            continue
        t = hdr.get("type")
        b_raw = ln.split("||", 1)[1].rstrip("|").strip() if "||" in ln else (ln.split("|")[2] if len(ln.split("|")) > 2 else "")
        body = None
        if b_raw:
            try:
                body = json.loads(b_raw)
            except Exception:
                body = None
        if t == "DOCHEAD" and isinstance(body, dict):
            if body.get("docType") == "FOOTPRINT":
                cur_fp = {"uuid": body.get("uuid", ""), "title": "", "records": {}}
                docs.append(cur_fp)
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
                    if t == "ATTR" and isinstance(body, dict) and body.get("key") in ("Footprint", "Name") and not cur_fp["title"]:
                        cur_fp["title"] = body.get("value", "")
                    cur_fp["records"][oid] = (t, body)
    fps = {d["uuid"]: d for d in docs}

    # Parse PCB active records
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

    next_ticket = max_ticket + 20
    seq_id = 100

    def alloc_ticket() -> int:
        nonlocal next_ticket
        next_ticket += 1
        return next_ticket

    def alloc_id(prefix: str) -> str:
        nonlocal seq_id
        seq_id += 1
        return f"v202f3_{prefix}_{seq_id:04d}"

    def tomb_rec(idx: int) -> None:
        a = lines[idx].split("||", 1)[0]
        lines[idx] = f"{a}|||"

    def parse_body(idx: int) -> tuple[dict, dict]:
        a, b = lines[idx].split("||", 1)
        return json.loads(a), json.loads(b.rstrip("|"))

    def set_rec(idx: int, hdr: dict, body: dict) -> None:
        hdr["ticket"] = alloc_ticket()
        lines[idx] = f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"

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

    def make_via_rec(net: str, x: float, y: float, hole_mm: float = 0.30, dia_mm: float = 0.60) -> str:
        hdr = {"type": "VIA", "ticket": alloc_ticket(), "id": alloc_id("via")}
        body = {
            "partitionId": "",
            "groupId": 0,
            "netName": net,
            "ruleName": "",
            "centerX": mm2mil(x),
            "centerY": mm2mil(y),
            "holeDiameter": mm2mil(hole_mm),
            "viaDiameter": mm2mil(dia_mm),
            "viaType": "NORMAL",
            "topSolderExpansion": None,
            "bottomSolderExpansion": None,
            "locked": False,
            "unusedInnerLayers": [],
            "propagationDelay": 0,
        }
        return f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"

    def make_pour_rec(net: str, layer_id: int, name: str, order: int, pts_mm: list[tuple[float, float]]) -> str:
        hdr = {"type": "POUR", "ticket": alloc_ticket(), "id": alloc_id("pour")}
        flat: list = [mm2mil(pts_mm[0][0]), mm2mil(pts_mm[0][1]), "L"]
        for px, py in pts_mm[1:]:
            flat.extend([mm2mil(px), mm2mil(py)])
        body = {
            "partitionId": "",
            "groupId": 0,
            "netName": net,
            "layerId": layer_id,
            "width": 0.2,
            "name": name,
            "order": order,
            "pourType": {"pourType": "SOLID", "fineness": 8},
            "keepIsland": False,
            "locked": False,
            "zIndex": -1,
            "path": [flat],
        }
        return f"{json.dumps(hdr, separators=(',', ':'), ensure_ascii=False)}||{json.dumps(body, separators=(',', ':'), ensure_ascii=False)}|"

    # Map COMPONENT -> Designator / ATTR
    attrs_idx: dict[str, dict[str, int]] = defaultdict(dict)
    attrs_val: dict[str, dict[str, str]] = defaultdict(dict)
    for (t, rid), idx in active_map.items():
        if t == "ATTR":
            _, ab = parse_body(idx)
            pid = ab.get("parentId", "")
            if pid:
                attrs_idx[pid][ab.get("key", "")] = idx
                attrs_val[pid][ab.get("key", "")] = ab.get("value", "")

    comp_by_des: dict[str, tuple[str, int]] = {}
    for (t, rid), idx in active_map.items():
        if t == "COMPONENT":
            des = attrs_val.get(rid, {}).get("Designator", "")
            if des:
                comp_by_des[des] = (rid, idx)

    # =========================================================================
    # 2b. Shift L101..L401 (+0.60 mm -> X=59.45) and C123/R105..C423/R405 (-0.25 mm -> X=51.96)
    # =========================================================================
    shifted_comps = 0
    for des in ("L101", "L201", "L301", "L401"):
        rid, idx = comp_by_des[des]
        hdr, cb = parse_body(idx)
        cb["x"] = round(cb["x"] + 0.60 * MM_TO_MIL, 3)
        set_rec(idx, hdr, cb)
        if "Designator" in attrs_idx[rid]:
            didx = attrs_idx[rid]["Designator"]
            dh, db = parse_body(didx)
            if db.get("x") is not None:
                db["x"] = round(db["x"] + 0.60 * MM_TO_MIL, 3)
                set_rec(didx, dh, db)
        shifted_comps += 1

    for des in ("C123", "R105", "C223", "R205", "C323", "R305", "C423", "R405"):
        rid, idx = comp_by_des[des]
        hdr, cb = parse_body(idx)
        cb["x"] = round(cb["x"] - 0.25 * MM_TO_MIL, 3)
        set_rec(idx, hdr, cb)
        if "Designator" in attrs_idx[rid]:
            didx = attrs_idx[rid]["Designator"]
            dh, db = parse_body(didx)
            if db.get("x") is not None:
                db["x"] = round(db["x"] - 0.25 * MM_TO_MIL, 3)
                set_rec(didx, dh, db)
        shifted_comps += 1

    # Adjust connected tracks & C*_VOUT right-edge vias & C123..C423 GND vias
    ch_ys = [87.20, 74.10, 61.00, 47.90]
    track_shifted = 0
    vias_preshaped = 0

    for (t, rid), idx in list(active_map.items()):
        if t == "VIA":
            hdr, vb = parse_body(idx)
            vx, vy = vb["centerX"] * MIL_TO_MM, vb["centerY"] * MIL_TO_MM
            vnet = vb.get("netName", "")
            # Right-edge C*_VOUT vias at X~65.651 -> shift -0.20 mm to 65.450 (0.50 mm inside PAD2 edge 65.95)
            if vnet.endswith("_VOUT") and abs(vx - 65.651) < 0.05:
                vb["centerX"] = mm2mil(65.450)
                set_rec(idx, hdr, vb)
                vias_preshaped += 1
            # Move 8 GND vias near C123.2..C423.2 safely (C3 at y0=61.00 avoids L17 C3_CC2 at Y~57.41)
            elif vnet == "GND" and 52.85 <= vx <= 53.15:
                for ch_idx, y0 in enumerate(ch_ys):
                    if y0 - 3.05 <= vy <= y0 - 2.05:
                        gy = (y0 - 2.95) if abs(y0 - 61.00) < 0.05 else (y0 - 3.65)
                        gx2 = 52.55 if abs(y0 - 61.00) < 0.05 else 52.65
                        # Upper GND via -> move to (51.96, gy), Lower GND via -> (gx2, gy)
                        if abs(vy - (y0 - 2.185)) < 0.15:
                            vb["centerX"] = mm2mil(51.96)
                            vb["centerY"] = mm2mil(gy)
                        else:
                            vb["centerX"] = mm2mil(gx2)
                            vb["centerY"] = mm2mil(gy)
                        set_rec(idx, hdr, vb)
                        vias_preshaped += 1
                        break

        elif t == "LINE":
            hdr, lb = parse_body(idx)
            if lb.get("layerId") not in COPPER_LAYERS:
                continue
            net = lb.get("netName", "")
            x1, y1 = lb["startX"] * MIL_TO_MM, lb["startY"] * MIL_TO_MM
            x2, y2 = lb["endX"] * MIL_TO_MM, lb["endY"] * MIL_TO_MM
            changed = False
            # Update C*_SW tracks centered on L*01 PAD1 (55.300 -> 54.850) and R*05.1 (52.210 -> 51.960)
            if net.endswith("_SW"):
                if abs(x1 - 55.300) < 0.02 and 42.0 <= y1 <= 93.0:
                    x1 = 54.850; changed = True
                if abs(x2 - 55.300) < 0.02 and 42.0 <= y2 <= 93.0:
                    x2 = 54.850; changed = True
                if abs(x1 - 52.210) < 0.02 and 42.0 <= y1 <= 93.0:
                    x1 = 51.960; changed = True
                if abs(x2 - 52.210) < 0.02 and 42.0 <= y2 <= 93.0:
                    x2 = 51.960; changed = True
            # Update C*_SNUB bridge between R*05.2 and C*23.1 (52.210 -> 51.960)
            elif net.endswith("_SNUB"):
                if abs(x1 - 52.210) < 0.02 and 42.0 <= y1 <= 93.0:
                    x1 = 51.960; changed = True
                if abs(x2 - 52.210) < 0.02 and 42.0 <= y2 <= 93.0:
                    x2 = 51.960; changed = True
            # Update C*_VOUT stub connected to X=65.651
            elif net.endswith("_VOUT"):
                if abs(x1 - 65.651) < 0.02:
                    x1 = 65.450; changed = True
                if abs(x2 - 65.651) < 0.02:
                    x2 = 65.450; changed = True
            # Update GND stubs connected to old C123..C423 PAD2 (52.210) or moved GND vias (52.93..53.08)
            elif net == "GND":
                for y0 in ch_ys:
                    gy = (y0 - 2.95) if abs(y0 - 61.00) < 0.05 else (y0 - 3.65)
                    gx2 = 52.550 if abs(y0 - 61.00) < 0.05 else 52.650
                    if y0 - 3.30 <= y1 <= y0 - 2.00 or y0 - 3.30 <= y2 <= y0 - 2.00:
                        if 51.75 <= x1 <= 53.20 and 51.75 <= x2 <= 53.20:
                            if abs(x1 - 52.210) < 0.02:
                                x1 = 51.960; changed = True
                            if abs(x2 - 52.210) < 0.02:
                                x2 = 51.960; changed = True
                            if abs(x1 - 52.930) < 0.02 or abs(x1 - 53.049) < 0.02:
                                x1 = 51.960; y1 = gy; changed = True
                            if abs(x2 - 52.930) < 0.02 or abs(x2 - 53.049) < 0.02:
                                x2 = 51.960; y2 = gy; changed = True
                            if abs(x1 - 53.070) < 0.02 or abs(x1 - 53.082) < 0.02:
                                x1 = gx2; y1 = gy; changed = True
                            if abs(x2 - 53.070) < 0.02 or abs(x2 - 53.082) < 0.02:
                                x2 = gx2; y2 = gy; changed = True
                            if abs(x1 - 52.570) < 0.02 or abs(x1 - 52.164) < 0.02 or abs(x1 - 52.808) < 0.02 or abs(x1 - 52.809) < 0.02:
                                x1 = 51.960; y1 = y0 - 2.95; changed = True
                            if abs(x2 - 52.570) < 0.02 or abs(x2 - 52.164) < 0.02 or abs(x2 - 52.808) < 0.02 or abs(x2 - 52.809) < 0.02:
                                x2 = 51.960; y2 = y0 - 2.95; changed = True
            if changed:
                lb["startX"] = mm2mil(x1); lb["startY"] = mm2mil(y1)
                lb["endX"] = mm2mil(x2); lb["endY"] = mm2mil(y2)
                set_rec(idx, hdr, lb)
                track_shifted += 1

    # Add clean direct tracks from C123.2..C423.2 (51.96, y0-2.95) to moved GND vias
    for y0 in ch_ys:
        if abs(y0 - 61.00) < 0.05:
            extra_lines.append(make_line_rec("GND", 1, 51.96, 58.05, 52.55, 58.05, 0.45))
        else:
            extra_lines.append(make_line_rec("GND", 1, 51.96, y0 - 2.95, 51.96, y0 - 3.65, 0.45))
            extra_lines.append(make_line_rec("GND", 1, 51.96, y0 - 3.65, 52.65, y0 - 3.65, 0.45))

    # =========================================================================
    # 4. Strengthen F1401 (TE60 60A) copper pours & thermal/current vias
    # =========================================================================
    # Extend MAIN_IN_RAW top edge from 65.45 to 65.80 on L1/L16/L17/L2
    for pid in ("b823b5e61eddb0fe", "760aaeaba556966a", "25d952dbc7458091", "53893ac44e3a510f"):
        key = ("POUR", pid)
        if key in active_map:
            hdr, pb = parse_body(active_map[key])
            path0 = pb["path"][0]
            for k in range(len(path0)):
                if isinstance(path0[k], (int, float)) and abs(path0[k] * MIL_TO_MM - 65.45) < 0.05:
                    path0[k] = mm2mil(65.80)
            set_rec(active_map[key], hdr, pb)

    # Add BUS_32V_FUSED solid pours on L1 (1oz) and L2 (1oz, order=0)
    extra_lines.append(make_pour_rec("BUS_32V_FUSED", 1, "L1_BUS32_F14", 0, [
        (11.80, 58.10), (11.80, 66.00), (19.55, 66.00), (19.55, 58.10), (11.80, 58.10)
    ]))
    extra_lines.append(make_pour_rec("BUS_32V_FUSED", 2, "L6_BUS32_F14", 0, [
        (12.90, 59.30), (12.90, 64.50), (19.65, 64.50), (19.65, 59.30), (12.90, 59.30)
    ]))
    # Add 2.20 mm wide direct center straps on L1 & L2 from F1401.2 (14.70, 62.00) -> trunk (18.40, 62.00)
    extra_lines.append(make_line_rec("BUS_32V_FUSED", 1, 14.70, 62.00, 18.40, 62.00, 2.20))
    extra_lines.append(make_line_rec("BUS_32V_FUSED", 2, 14.70, 62.00, 18.40, 62.00, 2.20))
    # Add 4 extra 0.30 mm BUS_32V_FUSED current/thermal vias right next to F1401.2 (X=18.20, avoiding existing (18.13, 62.75))
    for vy_new in (60.55, 61.65, 63.75, 64.85):
        extra_lines.append(make_via_rec("BUS_32V_FUSED", 18.20, vy_new, 0.30, 0.60))
    # Add 3 extra 0.30 mm MAIN_IN_RAW thermal/current vias above F1401.1 (Y=64.90, >=0.46 mm from pad mask edge)
    for vx_new in (2.40, 3.70, 5.00):
        extra_lines.append(make_via_rec("MAIN_IN_RAW", vx_new, 64.90, 0.30, 0.60))

    # =========================================================================
    # 5. Enforce 1.4 mil solderMaskExpansion on RULE & active PCB pads + 0.20/0.44 viaSize rule
    # =========================================================================
    sm_key = ("RULE", '["RULE","SOLDER","solderMaskExpansion"]')
    if sm_key in active_map:
        rhdr, rbody = parse_body(active_map[sm_key])
        rc = rbody.setdefault("ruleContext", {})
        rc["padTopExpan"] = 1.4
        rc["padBotExpan"] = 1.4
        set_rec(active_map[sm_key], rhdr, rbody)

    vs_key = ("RULE", '["RULE","RADIUS","viaSize"]')
    if vs_key in active_map:
        rhdr, rbody = parse_body(active_map[vs_key])
        rc = rbody.get("ruleContext") or rbody
        rc["minInner"] = 3.937   # 0.20 mm drill diameter -> 0.10 mm radius
        rc["minRadius"] = 8.6614 # 0.44 mm via pad diameter -> 0.22 mm radius
        set_rec(active_map[vs_key], rhdr, rbody)

    pcb_pad_exp_fixed = 0
    for (t, rid), idx in list(active_map.items()):
        if t == "PAD":
            hdr, pb = parse_body(idx)
            hw = ((pb.get("hole") or {}).get("width") or 0) * MIL_TO_MM
            tgt = 2 if hw >= 2.8 else 1.4
            if pb.get("topSolderExpansion") != tgt or pb.get("bottomSolderExpansion") != tgt:
                pb["topSolderExpansion"] = tgt
                pb["bottomSolderExpansion"] = tgt
                set_rec(idx, hdr, pb)
                pcb_pad_exp_fixed += 1

    sm_exp_mm = 1.4 * MIL_TO_MM

    # =========================================================================
    # 6. Full-board via relocator (ALL diff-net < 0.355 mm AND same-net HR/THT < 0.355 mm)
    # =========================================================================
    pad_net_map = {}
    for (t, rid), idx in active_map.items():
        if t == "PAD_NET":
            arr = json.loads(rid)
            _, pb = parse_body(idx)
            pad_net_map[(arr[1], str(arr[2]))] = pb.get("padNet", "")

    all_pads = []
    npth_holes = []
    ind_keepouts = []
    for (t, rid), idx in active_map.items():
        if t == "PAD":
            _, pb = parse_body(idx)
            hw = ((pb.get("hole") or {}).get("width") or 0) * MIL_TO_MM
            if hw > 0:
                npth_holes.append(((pb.get("centerX") or 0) * MIL_TO_MM, (pb.get("centerY") or 0) * MIL_TO_MM, hw * 0.5))
            continue
        if t != "COMPONENT":
            continue
        _, cb = parse_body(idx)
        a = attrs_val.get(rid, {})
        des = a.get("Designator", rid)
        fp_uuid = a.get("Footprint", "")
        if fp_uuid not in fps:
            continue
        fp = fps[fp_uuid]
        title = fp["title"] or a.get("Supplier Footprint", "")
        cx, cy = (cb.get("x") or 0) * MIL_TO_MM, (cb.get("y") or 0) * MIL_TO_MM
        if des in ("L101", "L201", "L301", "L401", "L501", "L601", "L701"):
            bw = 11.0 if des in ("L101", "L201", "L301", "L401") else (13.6 if des in ("L501", "L601") else 6.1)
            bh = 10.2 if des in ("L101", "L201", "L301", "L401") else (13.0 if des in ("L501", "L601") else 6.1)
            ind_keepouts.append(box(cx - bw * 0.5, cy - bh * 0.5, cx + bw * 0.5, cy + bh * 0.5))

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
            hw = ((pb.get("hole") or {}).get("width") or 0) * MIL_TO_MM
            pnet = pad_net_map.get((rid, pnum), "")
            cls = classify_pad(title, pnum, pw, ph, hw, des)
            pca, psa = math.cos(pang), math.sin(pang)
            hx, hy = pw * 0.5, ph * 0.5
            corners = [(wx + sx_c * pca - sy_c * psa, wy + sx_c * psa + sy_c * pca)
                       for sx_c, sy_c in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy))]
            all_pads.append({
                "des": des, "fp": title, "num": pnum, "net": pnet, "cls": cls,
                "wx": wx, "wy": wy, "w": pw, "h": ph, "ang": pang, "hole": hw, "poly": Polygon(corners),
            })

    cur_tracks = []
    cur_vias = []
    for (t, rid), idx in active_map.items():
        if t == "LINE":
            _, b = parse_body(idx)
            if b.get("layerId") in COPPER_LAYERS:
                dx_l = (b.get("endX") or 0) - (b.get("startX") or 0)
                dy_l = (b.get("endY") or 0) - (b.get("startY") or 0)
                if math.hypot(dx_l, dy_l) * MIL_TO_MM >= 1e-4:
                    cur_tracks.append(("active", idx, rid, b))
        elif t == "VIA":
            _, b = parse_body(idx)
            cur_vias.append(("active", idx, rid, b))
    for ei, ln in enumerate(extra_lines):
        a, b = ln.split("||", 1)
        h = json.loads(a)
        body = json.loads(b.rstrip("|"))
        if h["type"] == "LINE" and body.get("layerId") in COPPER_LAYERS:
            dx_l = (body.get("endX") or 0) - (body.get("startX") or 0)
            dy_l = (body.get("endY") or 0) - (body.get("startY") or 0)
            if math.hypot(dx_l, dy_l) * MIL_TO_MM >= 1e-4:
                cur_tracks.append(("extra", ei, h["id"], body))
        elif h["type"] == "VIA":
            cur_vias.append(("extra", ei, h["id"], body))

    def get_track_geom(tb):
        w = (tb.get("width") or tb.get("lineWidth") or 4.0) * MIL_TO_MM
        return LineString([
            ((tb.get("startX") or 0) * MIL_TO_MM, (tb.get("startY") or 0) * MIL_TO_MM),
            ((tb.get("endX") or 0) * MIL_TO_MM, (tb.get("endY") or 0) * MIL_TO_MM),
        ]).buffer(w * 0.5, cap_style=1, join_style=1)

    track_geoms = {(tr[0], tr[1]): get_track_geom(tr[3]) for tr in cur_tracks}

    from shapely.ops import unary_union
    from shapely import prepared

    HIGH_RISK_CLASSES = {"HIGH_RISK_QFN", "HIGH_RISK_USBC", "HIGH_RISK_ESOP8", "HIGH_RISK_MOS_PIN", "HIGH_RISK_SOT23"}
    THT_LARGE_CLASSES = {"POWER_OR_LARGE_PAD"}
    TARGET_SM = 0.355  # strictly >= 0.350 mm with RoundRect/rounding safety margin

    def collect_candidates():
        cands = []
        for v_entry in cur_vias:
            src, idx_or_ei, rid, vb = v_entry
            vx, vy = (vb.get("centerX") or 0) * MIL_TO_MM, (vb.get("centerY") or 0) * MIL_TO_MM
            vr_dr = (vb.get("holeDiameter") or 0) * MIL_TO_MM * 0.5
            vnet = vb.get("netName", "")
            if vnet == "AUX_FB":
                continue

            is_vip = False
            diff_hits, hr_same_hits, tht_same_hits = [], [], []
            for p in all_pads:
                if abs(vx - p["wx"]) > max(p["w"], p["h"]) + 1.5 or abs(vy - p["wy"]) > max(p["w"], p["h"]) + 1.5:
                    continue
                d_cu = dist_pt_to_obox(vx, vy, p["wx"], p["wy"], p["w"], p["h"], p["ang"]) - vr_dr
                d_sm = dist_pt_to_obox(vx, vy, p["wx"], p["wy"], p["w"] + 2 * sm_exp_mm, p["h"] + 2 * sm_exp_mm, p["ang"]) - vr_dr
                same = (vnet == p["net"] and vnet != "")
                if same and p["cls"] in ("IC_THERMAL_EP", "MOS_DRAIN_LARGE", "POWER_OR_LARGE_PAD") and d_cu < 0.0:
                    is_vip = True
                if d_sm < TARGET_SM:
                    if not same:
                        diff_hits.append((d_sm, p))
                    elif p["cls"] in HIGH_RISK_CLASSES:
                        hr_same_hits.append((d_sm, p))
                    elif p["cls"] in THT_LARGE_CLASSES and p["hole"] > 0:
                        tht_same_hits.append((d_sm, p))
            if is_vip:
                continue
            if diff_hits:
                worst = min(x[0] for x in diff_hits)
                cands.append((0 if worst < 0.20 else 1, worst, v_entry, diff_hits, hr_same_hits, tht_same_hits))
            elif hr_same_hits:
                worst = min(x[0] for x in hr_same_hits)
                cands.append((2 if worst < 0.20 else 3, worst, v_entry, diff_hits, hr_same_hits, tht_same_hits))
            elif tht_same_hits:
                worst = min(x[0] for x in tht_same_hits)
                cands.append((4, worst, v_entry, diff_hits, hr_same_hits, tht_same_hits))
        cands.sort(key=lambda x: (x[0], x[1]))
        return cands

    candidates = collect_candidates()
    print(f"Identified {len(candidates)} vias < {TARGET_SM} mm (diff={sum(1 for c in candidates if c[0] in (0,1))}, hr_same={sum(1 for c in candidates if c[0] in (2,3))}, tht_same={sum(1 for c in candidates if c[0]==4)})")

    CU_CLR = 0.1030  # >= 4.0157 mil = 0.102 mm JLCEDA copperThickness1oz spacing rule

    def check_seg_ok(sx1: float, sy1: float, sx2: float, sy2: float, clay: int, cw_mm: float, vnet: str, loc_pads, loc_vias, loc_tr_diff, ignore_rid: str = "") -> bool:
        if math.hypot(sx2 - sx1, sy2 - sy1) < 1e-4:
            return True
        cseg = LineString([(sx1, sy1), (sx2, sy2)])
        cw_h = cw_mm * 0.5
        for tlay, tnet, tg in loc_tr_diff:
            if tlay == clay and cseg.distance(tg) - cw_h < CU_CLR:
                return False
        if clay == 1:
            for p in loc_pads:
                if p["net"] != vnet and cseg.distance(p["poly"]) - cw_h < CU_CLR:
                    return False
        for ov_entry in loc_vias:
            _, _, orid, ovb = ov_entry
            if orid == ignore_rid:
                continue
            if ovb.get("netName", "") != vnet:
                ox, oy = (ovb.get("centerX") or 0) * MIL_TO_MM, (ovb.get("centerY") or 0) * MIL_TO_MM
                ovr = (ovb.get("viaDiameter") or 0) * MIL_TO_MM * 0.5
                if cseg.distance(Point(ox, oy)) - cw_h - ovr < CU_CLR:
                    return False
        return True

    def spot_ok(nx: float, ny: float, vr_cu: float, vr_dr: float, rid: str, vnet: str, loc_pads, loc_vias, loc_tr_diff):
        if not (0.90 <= nx <= 99.10 and 0.90 <= ny <= 99.10):
            return None
        for hx, hy, hr in npth_holes:
            if math.hypot(nx - hx, ny - hy) - hr - vr_dr < 0.40:
                return None
        pt = Point(nx, ny)
        if "NTC" in vnet:
            for kb in ind_keepouts:
                if pt.distance(kb) - vr_cu < 0.15:
                    return None
        worst_sm = 999.0
        for p in loc_pads:
            same = (p["net"] == vnet and vnet != "")
            d_cu = dist_pt_to_obox(nx, ny, p["wx"], p["wy"], p["w"], p["h"], p["ang"]) - vr_cu
            d_sm = dist_pt_to_obox(nx, ny, p["wx"], p["wy"], p["w"] + 2 * sm_exp_mm, p["h"] + 2 * sm_exp_mm, p["ang"]) - vr_dr
            if not same:
                if d_cu < 0.112 or d_sm < TARGET_SM:
                    return None
                if d_sm < worst_sm:
                    worst_sm = d_sm
            else:
                if p["cls"] in HIGH_RISK_CLASSES or (p["cls"] in THT_LARGE_CLASSES and p["hole"] > 0):
                    if d_sm < TARGET_SM:
                        return None
                    if d_sm < worst_sm:
                        worst_sm = d_sm
                elif d_cu < 0.0 and p["cls"] not in ("IC_THERMAL_EP", "MOS_DRAIN_LARGE", "POWER_OR_LARGE_PAD", "SMALL_PAD_0805"):
                    if d_sm < TARGET_SM:
                        return None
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
            if onet != vnet and dcc - vr_cu - ovr < 0.115:
                return None
        for tlay, tnet, tg in loc_tr_diff:
            if pt.distance(tg) - vr_cu < 0.115:
                return None
        return worst_sm

    def build_layer_obs_geom(clay: int, cw: float, vnet: str, loc_pads, loc_vias, loc_tr_diff, rid: str):
        obs = []
        buf_r = cw * 0.5 + CU_CLR + 0.005  # tiny extra margin for grid safety
        for tlay, tnet, tg in loc_tr_diff:
            if tlay == clay:
                obs.append(tg.buffer(buf_r, cap_style=1, join_style=1))
        if clay == 1:
            for p in loc_pads:
                if p["net"] != vnet:
                    obs.append(p["poly"].buffer(buf_r, cap_style=1, join_style=1))
        for _, _, orid, ovb in loc_vias:
            if orid == rid:
                continue
            if ovb.get("netName", "") != vnet:
                ox, oy = (ovb.get("centerX") or 0) * MIL_TO_MM, (ovb.get("centerY") or 0) * MIL_TO_MM
                ovr = (ovb.get("viaDiameter") or 0) * MIL_TO_MM * 0.5
                obs.append(Point(ox, oy).buffer(ovr + buf_r, resolution=12))
        if not obs:
            return None
        return unary_union(obs)

    def make_grid_mask(vx: float, vy: float, step: float, rad: float, obs_geom):
        n_half = int(round(rad / step))
        xs = vx + np.arange(-n_half, n_half + 1) * step
        ys = vy + np.arange(-n_half, n_half + 1) * step
        gx, gy = np.meshgrid(xs, ys, indexing="ij")
        oob = (gx < 0.90) | (gx > 99.10) | (gy < 0.90) | (gy > 99.10)
        if obs_geom is not None:
            blk = shapely.contains_xy(obs_geom, gx.ravel(), gy.ravel()).reshape(gx.shape) | oob
        else:
            blk = oob
        blk[n_half, n_half] = False
        return n_half, blk

    def simplify_grid_path(vx: float, vy: float, target_cell, parent: dict, step: float, clay: int, cw: float, vnet: str, loc_pads, loc_vias, loc_tr_diff, rid: str):
        raw_pts = []
        cur = target_cell
        while cur is not None:
            raw_pts.append((round(vx + cur[0] * step, 3), round(vy + cur[1] * step, 3)))
            cur = parent[cur]
        raw_pts.reverse()
        simp = [raw_pts[0]]
        i_cur = 0
        while i_cur < len(raw_pts) - 1:
            j = len(raw_pts) - 1
            while j > i_cur + 1:
                if check_seg_ok(raw_pts[i_cur][0], raw_pts[i_cur][1], raw_pts[j][0], raw_pts[j][1], clay, cw, vnet, loc_pads, loc_vias, loc_tr_diff, rid):
                    break
                j -= 1
            if not check_seg_ok(raw_pts[i_cur][0], raw_pts[i_cur][1], raw_pts[j][0], raw_pts[j][1], clay, cw, vnet, loc_pads, loc_vias, loc_tr_diff, rid):
                return None
            simp.append(raw_pts[j])
            i_cur = j
        return simp

    def bfs_find_best(v_entry, vr_cu: float, vr_dr: float, loc_pads, loc_vias, loc_tr_diff, loc_tr_conn, fixed_target: tuple[float, float] | None = None, wide_bfs: bool = False):
        _, _, rid, vb = v_entry
        vnet = vb.get("netName", "")
        vx = (vb.get("centerX") or 0) * MIL_TO_MM
        vy = (vb.get("centerY") or 0) * MIL_TO_MM
        layers_needed = {}
        for _, _, _, ctb, _, _ in loc_tr_conn:
            clay = ctb.get("layerId")
            cw = (ctb.get("width") or ctb.get("lineWidth") or 4.0) * MIL_TO_MM
            layers_needed[clay] = max(layers_needed.get(clay, 0.0), cw)
        if not layers_needed:
            return None

        search_cfgs = [(0.04, 3.5)] + ([(0.05, 5.8)] if wide_bfs else [])
        for step, rad in search_cfgs:
            layer_info = {}
            all_ok_layers = True
            for clay, cw_orig in layers_needed.items():
                cws = [cw_orig] if cw_orig <= 0.105 or cw_orig > 0.25 else [cw_orig, 0.104, 0.1025]
                chosen = None
                for cw_try in cws:
                    obs_g = build_layer_obs_geom(clay, cw_try, vnet, loc_pads, loc_vias, loc_tr_diff, rid)
                    nh, blk = make_grid_mask(vx, vy, step, rad, obs_g)
                    size = 2 * nh + 1
                    pq = [(0.0, 0, 0)]
                    dist = {(0, 0): 0.0}
                    parent = {(0, 0): None}
                    nbrs = [(1,0,1.0),(-1,0,1.0),(0,1,1.0),(0,-1,1.0),(1,1,1.4142),(-1,1,1.4142),(1,-1,1.4142),(-1,-1,1.4142)]
                    while pq:
                        cd, ix, iy = heapq.heappop(pq)
                        if cd > dist[(ix, iy)]:
                            continue
                        for dx_i, dy_i, dm in nbrs:
                            nix, niy = ix + dx_i, iy + dy_i
                            gx_i, gy_i = nix + nh, niy + nh
                            if not (0 <= gx_i < size and 0 <= gy_i < size):
                                continue
                            if blk[gx_i, gy_i]:
                                continue
                            nd = cd + dm * step
                            if nd < dist.get((nix, niy), 1e9):
                                dist[(nix, niy)] = nd
                                parent[(nix, niy)] = (ix, iy)
                                heapq.heappush(pq, (nd, nix, niy))
                    if len(parent) > 1:
                        chosen = (cw_try, parent)
                        if len(parent) >= 40 or cw_try == cws[-1]:
                            break
                if chosen is None:
                    all_ok_layers = False
                    break
                layer_info[clay] = chosen
            if not all_ok_layers:
                continue

            common = None
            for clay, (cw_use, pmap) in layer_info.items():
                ks = set(pmap.keys())
                common = ks if common is None else (common & ks)
            if not common:
                continue
            common.discard((0, 0))
            if fixed_target is not None:
                tx, ty = fixed_target
                sorted_cells = sorted(common, key=lambda c: math.hypot(vx + c[0] * step - tx, vy + c[1] * step - ty))
            else:
                sorted_cells = sorted(common, key=lambda c: c[0] * c[0] + c[1] * c[1])
            for cell in sorted_cells:
                nx = round(vx + cell[0] * step, 3)
                ny = round(vy + cell[1] * step, 3)
                w_sm = spot_ok(nx, ny, vr_cu, vr_dr, rid, vnet, loc_pads, loc_vias, loc_tr_diff)
                if w_sm is None:
                    continue
                lpaths = {}
                ok = True
                for clay, (cw_use, pmap) in layer_info.items():
                    sp = simplify_grid_path(vx, vy, cell, pmap, step, clay, cw_use, vnet, loc_pads, loc_vias, loc_tr_diff, rid)
                    if sp is None:
                        ok = False
                        break
                    lpaths[clay] = (cw_use, sp)
                if ok:
                    return ("bfs", nx, ny, w_sm, math.hypot(nx - vx, ny - vy), lpaths)
        return None

    def eval_candidate(nx: float, ny: float, v_entry, vr_cu: float, vr_dr: float, loc_pads, loc_vias, loc_tr_diff, loc_tr_conn):
        _, _, rid, vb = v_entry
        vnet = vb.get("netName", "")
        vx = (vb.get("centerX") or 0) * MIL_TO_MM
        vy = (vb.get("centerY") or 0) * MIL_TO_MM
        worst_sm = spot_ok(nx, ny, vr_cu, vr_dr, rid, vnet, loc_pads, loc_vias, loc_tr_diff)
        if worst_sm is None:
            return None

        # Mode 1: stretch connected tracks
        mode1_ok = True
        for tsrc, tidx, trid, ctb, end1, end2 in loc_tr_conn:
            sx1 = nx if end1 else (ctb.get("startX") or 0) * MIL_TO_MM
            sy1 = ny if end1 else (ctb.get("startY") or 0) * MIL_TO_MM
            sx2 = nx if end2 else (ctb.get("endX") or 0) * MIL_TO_MM
            sy2 = ny if end2 else (ctb.get("endY") or 0) * MIL_TO_MM
            cw = (ctb.get("width") or ctb.get("lineWidth") or 4.0) * MIL_TO_MM
            if not check_seg_ok(sx1, sy1, sx2, sy2, ctb.get("layerId"), cw, vnet, loc_pads, loc_vias, loc_tr_diff, rid):
                mode1_ok = False
                break
        if mode1_ok:
            return ("stretch", worst_sm, math.hypot(nx - vx, ny - vy), None)

        layers_needed = {}
        for _, _, _, ctb, _, _ in loc_tr_conn:
            clay = ctb.get("layerId")
            cw = (ctb.get("width") or ctb.get("lineWidth") or 4.0) * MIL_TO_MM
            layers_needed[clay] = max(layers_needed.get(clay, 0.0), cw)

        # Mode 2: straight bridge
        if all(check_seg_ok(vx, vy, nx, ny, clay, cw, vnet, loc_pads, loc_vias, loc_tr_diff, rid) for clay, cw in layers_needed.items()):
            return ("bridge", worst_sm, math.hypot(nx - vx, ny - vy), None)

        # Mode 3: 2-seg elbow
        elbow_pts = [
            (nx, vy), (vx, ny),
            ((vx + nx) * 0.5, vy), (vx, (vy + ny) * 0.5),
            ((vx + nx) * 0.5 + (ny - vy) * 0.45, (vy + ny) * 0.5 - (nx - vx) * 0.45),
            ((vx + nx) * 0.5 - (ny - vy) * 0.45, (vy + ny) * 0.5 + (nx - vx) * 0.45),
        ]
        layer_paths = {}
        for clay, cw in layers_needed.items():
            if check_seg_ok(vx, vy, nx, ny, clay, cw, vnet, loc_pads, loc_vias, loc_tr_diff, rid):
                layer_paths[clay] = (cw, [(vx, vy), (nx, ny)])
                continue
            found_m = None
            for mx, my in elbow_pts:
                if check_seg_ok(vx, vy, mx, my, clay, cw, vnet, loc_pads, loc_vias, loc_tr_diff, rid) and \
                   check_seg_ok(mx, my, nx, ny, clay, cw, vnet, loc_pads, loc_vias, loc_tr_diff, rid):
                    found_m = (round(mx, 3), round(my, 3))
                    break
            if found_m is None:
                return None
            layer_paths[clay] = (cw, [(vx, vy), found_m, (nx, ny)])
        return ("poly", worst_sm, math.hypot(nx - vx, ny - vy), layer_paths)

    ring_offsets = []
    for r in [0.08, 0.14, 0.20, 0.26, 0.34, 0.42, 0.52, 0.64, 0.78, 0.94, 1.12, 1.32, 1.55, 1.80, 2.10, 2.45, 2.85, 3.30]:
        n_ang = 24 if r <= 0.6 else 36
        for k in range(n_ang):
            ang = 2.0 * math.pi * k / n_ang
            ring_offsets.append((r, r * math.cos(ang), r * math.sin(ang)))

    moved = []

    def apply_move(prio, orig_worst, v_entry, loc_tr_conn, best, new_hole_mm=None, new_dia_mm=None):
        src, idx_or_ei, rid, vb = v_entry
        vx, vy = (vb.get("centerX") or 0) * MIL_TO_MM, (vb.get("centerY") or 0) * MIL_TO_MM
        vnet = vb.get("netName", "")
        mode, nx, ny, new_worst, shift_d, layer_paths = best
        vb["centerX"] = mm2mil(nx)
        vb["centerY"] = mm2mil(ny)
        if new_hole_mm is not None:
            vb["holeDiameter"] = mm2mil(new_hole_mm)
            vb["viaDiameter"] = mm2mil(new_dia_mm)
        if src == "active":
            hdr, _ = parse_body(idx_or_ei)
            set_rec(idx_or_ei, hdr, vb)
        else:
            a, _ = extra_lines[idx_or_ei].split("||", 1)
            hdr = json.loads(a); hdr["ticket"] = alloc_ticket()
            extra_lines[idx_or_ei] = f"{json.dumps(hdr, separators=(',', ':'))}||{json.dumps(vb, separators=(',', ':'), ensure_ascii=False)}|"

        if mode in ("bridge", "poly", "astar", "bfs", "shove"):
            if layer_paths is None:
                layers_needed = {}
                for _, _, _, ctb, _, _ in loc_tr_conn:
                    clay = ctb.get("layerId")
                    cw = (ctb.get("width") or ctb.get("lineWidth") or 4.0) * MIL_TO_MM
                    layers_needed[clay] = max(layers_needed.get(clay, 0.0), cw)
                layer_paths = {clay: (cw, [(vx, vy), (nx, ny)]) for clay, cw in layers_needed.items()}
            for clay, (cw, pts_seq) in layer_paths.items():
                for p1, p2 in zip(pts_seq[:-1], pts_seq[1:]):
                    if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-4:
                        continue
                    rec_line = make_line_rec(vnet, clay, p1[0], p1[1], p2[0], p2[1], cw)
                    ei_new = len(extra_lines)
                    extra_lines.append(rec_line)
                    bnew = json.loads(rec_line.split("||", 1)[1].rstrip("|"))
                    cur_tracks.append(("extra", ei_new, json.loads(rec_line.split("||", 1)[0])["id"], bnew))
                    track_geoms[("extra", ei_new)] = get_track_geom(bnew)
        else:
            for tsrc, tidx, trid, ctb, end1, end2 in loc_tr_conn:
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
        if vnet == "C2_DP" and math.hypot(vx - 92.220, vy - 68.700) < 0.1:
            rec_dp = make_line_rec("C2_DP", 1, 91.350, 68.700, nx, ny, 0.152)
            ei_dp = len(extra_lines)
            extra_lines.append(rec_dp)
            b_dp = json.loads(rec_dp.split("||", 1)[1].rstrip("|"))
            cur_tracks.append(("extra", ei_dp, json.loads(rec_dp.split("||", 1)[0])["id"], b_dp))
            track_geoms[("extra", ei_dp)] = get_track_geom(b_dp)
        moved.append({"prio": prio, "mode": mode + ("_020" if new_hole_mm else ""), "net": vnet,
                      "from": [round(vx, 3), round(vy, 3)], "to": [round(nx, 3), round(ny, 3)],
                      "orig_sm": round(orig_worst, 3), "new_sm": round(new_worst, 3)})

    def run_pass(cand_list, allow_shrink: bool = False, wide_bfs: bool = False):
        rem = []
        for prio, orig_worst, v_entry, dh, hh, th in cand_list:
            src, idx_or_ei, rid, vb = v_entry
            vx, vy = (vb.get("centerX") or 0) * MIL_TO_MM, (vb.get("centerY") or 0) * MIL_TO_MM
            vnet = vb.get("netName", "")
            hole_mm = (vb.get("holeDiameter") or 0) * MIL_TO_MM
            dia_mm = (vb.get("viaDiameter") or 0) * MIL_TO_MM
            vr_cu = (0.44 if (allow_shrink and hole_mm <= 0.255) else dia_mm) * 0.5
            vr_dr = (0.20 if (allow_shrink and hole_mm <= 0.255) else hole_mm) * 0.5

            loc_pads = [p for p in all_pads if abs(p["wx"] - vx) < 8.5 and abs(p["wy"] - vy) < 8.5]
            loc_vias = [ov for ov in cur_vias if abs((ov[3].get("centerX") or 0) * MIL_TO_MM - vx) < 7.5 and abs((ov[3].get("centerY") or 0) * MIL_TO_MM - vy) < 7.5]
            loc_tr_diff, loc_tr_conn = [], []
            for tr in cur_tracks:
                tsrc, tidx, trid, tb = tr
                tx1, ty1 = (tb.get("startX") or 0) * MIL_TO_MM, (tb.get("startY") or 0) * MIL_TO_MM
                tx2, ty2 = (tb.get("endX") or 0) * MIL_TO_MM, (tb.get("endY") or 0) * MIL_TO_MM
                if tb.get("netName", "") == vnet:
                    e1 = math.hypot(tx1 - vx, ty1 - vy) < 0.03
                    e2 = math.hypot(tx2 - vx, ty2 - vy) < 0.03
                    if e1 or e2:
                        loc_tr_conn.append((tsrc, tidx, trid, tb, e1, e2))
                elif min(tx1, tx2) < vx + 7.5 and max(tx1, tx2) > vx - 7.5 and min(ty1, ty2) < vy + 7.5 and max(ty1, ty2) > vy - 7.5:
                    loc_tr_diff.append((tb.get("layerId"), tb.get("netName", ""), track_geoms[(tsrc, tidx)]))

            best = None
            stretch_cand = bridge_cand = poly_cand = None
            for _, dx, dy in ring_offsets:
                nx, ny = round(vx + dx, 3), round(vy + dy, 3)
                res = eval_candidate(nx, ny, v_entry, vr_cu, vr_dr, loc_pads, loc_vias, loc_tr_diff, loc_tr_conn)
                if res is not None:
                    mode, new_worst, shift_d, lpaths = res
                    if mode == "stretch" and stretch_cand is None:
                        stretch_cand = (mode, nx, ny, new_worst, shift_d, lpaths)
                        break
                    elif mode == "bridge" and bridge_cand is None:
                        bridge_cand = (mode, nx, ny, new_worst, shift_d, lpaths)
                    elif mode == "poly" and poly_cand is None:
                        poly_cand = (mode, nx, ny, new_worst, shift_d, lpaths)
            best = stretch_cand or bridge_cand or poly_cand
            if best is None:
                best = bfs_find_best(v_entry, vr_cu, vr_dr, loc_pads, loc_vias, loc_tr_diff, loc_tr_conn, wide_bfs=wide_bfs)

            if best is not None:
                if allow_shrink and hole_mm <= 0.255:
                    apply_move(prio, orig_worst, v_entry, loc_tr_conn, best, 0.20, 0.44)
                else:
                    apply_move(prio, orig_worst, v_entry, loc_tr_conn, best)
            else:
                rem.append((prio, orig_worst, v_entry, dh, hh, th))
        return rem

    rem1 = run_pass(candidates, allow_shrink=False, wide_bfs=False)
    print(f"After Pass 1 (orig size): moved={len(moved)}, remaining={len(rem1)}", flush=True)
    rem2 = run_pass(rem1, allow_shrink=False, wide_bfs=False)
    print(f"After Pass 2 (orig size re-try): moved={len(moved)}, remaining={len(rem2)}", flush=True)
    rem3 = run_pass(rem2, allow_shrink=True, wide_bfs=True)
    print(f"After Pass 3 (rad=5.8 + 0.20/0.44): moved={len(moved)}, remaining={len(rem3)}", flush=True)

    # =========================================================================
    # Pass 4: Exact topological fence-unblocking + single/pair track shove-reroute
    # =========================================================================
    def remove_track_entry(tr_entry):
        tsrc, tidx, trid, tb = tr_entry
        if tsrc == "active":
            tomb_rec(tidx)
        else:
            extra_lines[tidx] = ""
        if tr_entry in cur_tracks:
            cur_tracks.remove(tr_entry)
        track_geoms.pop((tsrc, tidx), None)

    def add_track_seg(net: str, clay: int, p1: tuple[float, float], p2: tuple[float, float], cw: float):
        if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-4:
            return
        rec_line = make_line_rec(net, clay, p1[0], p1[1], p2[0], p2[1], cw)
        ei_new = len(extra_lines)
        extra_lines.append(rec_line)
        bnew = json.loads(rec_line.split("||", 1)[1].rstrip("|"))
        cur_tracks.append(("extra", ei_new, json.loads(rec_line.split("||", 1)[0])["id"], bnew))
        track_geoms[("extra", ei_new)] = get_track_geom(bnew)

    def route_pts_bfs(p_start: tuple[float, float], p_end: tuple[float, float], clay: int, cw: float, net: str, loc_pads, loc_vias_custom, loc_tr_diff, ignore_rid: str = ""):
        if check_seg_ok(p_start[0], p_start[1], p_end[0], p_end[1], clay, cw, net, loc_pads, loc_vias_custom, loc_tr_diff, ignore_rid):
            return [p_start, p_end]
        sx, sy = p_start
        ex, ey = p_end
        obs_g = build_layer_obs_geom(clay, cw, net, loc_pads, loc_vias_custom, loc_tr_diff, ignore_rid)
        step = 0.04
        rad = max(2.2, math.hypot(ex - sx, ey - sy) + 1.5)
        nh, blk = make_grid_mask(sx, sy, step, rad, obs_g)
        size = 2 * nh + 1
        pq = [(math.hypot(ex - sx, ey - sy), 0.0, 0, 0)]
        dist = {(0, 0): 0.0}
        parent = {(0, 0): None}
        nbrs = [(1,0,1.0),(-1,0,1.0),(0,1,1.0),(0,-1,1.0),(1,1,1.4142),(-1,1,1.4142),(1,-1,1.4142),(-1,-1,1.4142)]
        reached = None
        while pq and len(dist) < 12000:
            _, cd, ix, iy = heapq.heappop(pq)
            if cd > dist.get((ix, iy), 1e9):
                continue
            px, py = round(sx + ix * step, 3), round(sy + iy * step, 3)
            if abs(px - ex) <= 0.28 and abs(py - ey) <= 0.28:
                if check_seg_ok(px, py, ex, ey, clay, cw, net, loc_pads, loc_vias_custom, loc_tr_diff, ignore_rid):
                    reached = (ix, iy)
                    break
            for dx_i, dy_i, dm in nbrs:
                nix, niy = ix + dx_i, iy + dy_i
                gx_i, gy_i = nix + nh, niy + nh
                if not (0 <= gx_i < size and 0 <= gy_i < size) or blk[gx_i, gy_i]:
                    continue
                ngx, ngy = round(sx + nix * step, 3), round(sy + niy * step, 3)
                nd = cd + dm * step
                if nd < dist.get((nix, niy), 1e9):
                    dist[(nix, niy)] = nd
                    parent[(nix, niy)] = (ix, iy)
                    heapq.heappush(pq, (nd + math.hypot(ex - ngx, ey - ngy) * 1.15, nd, nix, niy))
        if reached is None:
            return None
        raw = []
        cur = reached
        while cur is not None:
            raw.append((round(sx + cur[0] * step, 3), round(sy + cur[1] * step, 3)))
            cur = parent[cur]
        raw.reverse()
        if math.hypot(raw[-1][0] - ex, raw[-1][1] - ey) >= 1e-4:
            raw.append((ex, ey))
        simp = [raw[0]]
        ic = 0
        while ic < len(raw) - 1:
            j = len(raw) - 1
            while j > ic + 1:
                if check_seg_ok(raw[ic][0], raw[ic][1], raw[j][0], raw[j][1], clay, cw, net, loc_pads, loc_vias_custom, loc_tr_diff, ignore_rid):
                    break
                j -= 1
            if not check_seg_ok(raw[ic][0], raw[ic][1], raw[j][0], raw[j][1], clay, cw, net, loc_pads, loc_vias_custom, loc_tr_diff, ignore_rid):
                return None
            simp.append(raw[j])
            ic = j
        return simp

    # 4a. Unblock C2_GPIO3 (reroute its L1 fence straight down U201.12 -> ~(38.78,70.37) and reconnect L16)
    rem_next = []
    did_c2_gpio3 = False
    for item in rem3:
        prio, orig_worst, v_entry, dh, hh, th = item
        _, _, rid, vb = v_entry
        vnet = vb.get("netName", "")
        vx, vy = (vb.get("centerX") or 0) * MIL_TO_MM, (vb.get("centerY") or 0) * MIL_TO_MM
        if vnet == "C2_GPIO3" and abs(vx - 36.188) < 0.2:
            # Collect L1 fence chain from U201.12 (38.70, 72.05) -> (36.19, 69.96) + L16 seg -> (35.25, 69.03)
            old_segs = []
            for tr in cur_tracks:
                _, _, _, tb = tr
                if tb.get("netName") == "C2_GPIO3":
                    x1, y1 = tb["startX"] * MIL_TO_MM, tb["startY"] * MIL_TO_MM
                    x2, y2 = tb["endX"] * MIL_TO_MM, tb["endY"] * MIL_TO_MM
                    if tb.get("layerId") == 1 and 35.8 <= min(x1, x2) and max(x1, x2) <= 39.0 and 69.8 <= min(y1, y2) and max(y1, y2) <= 72.3:
                        old_segs.append(tr)
                    elif tb.get("layerId") == 16 and (math.hypot(x1 - vx, y1 - vy) < 0.05 or math.hypot(x2 - vx, y2 - vy) < 0.05):
                        old_segs.append(tr)
            loc_pads = [p for p in all_pads if abs(p["wx"] - vx) < 7.0 and abs(p["wy"] - vy) < 7.0]
            loc_vias = [ov for ov in cur_vias if abs((ov[3].get("centerX") or 0) * MIL_TO_MM - vx) < 6.0 and abs((ov[3].get("centerY") or 0) * MIL_TO_MM - vy) < 6.0]
            old_keys = {(tr[0], tr[1]) for tr in old_segs}
            loc_tr_diff = [(tr[3].get("layerId"), tr[3].get("netName", ""), track_geoms[(tr[0], tr[1])])
                           for tr in cur_tracks if tr[3].get("netName", "") != vnet
                           and min(tr[3]["startX"] * MIL_TO_MM, tr[3]["endX"] * MIL_TO_MM) < vx + 6.0
                           and max(tr[3]["startX"] * MIL_TO_MM, tr[3]["endX"] * MIL_TO_MM) > vx - 6.0
                           and min(tr[3]["startY"] * MIL_TO_MM, tr[3]["endY"] * MIL_TO_MM) < vy + 6.0
                           and max(tr[3]["startY"] * MIL_TO_MM, tr[3]["endY"] * MIL_TO_MM) > vy - 6.0]
            # Find candidate safe spot near (38.78, 70.37)
            tx, ty = 38.78, 70.37
            l1_end = (38.70, 72.05)
            l16_end = (35.25, 69.03)
            cands_xy = []
            for ddx in [k * 0.04 for k in range(-8, 9)]:
                for ddy in [k * 0.04 for k in range(-8, 9)]:
                    nx, ny = round(tx + ddx, 3), round(ty + ddy, 3)
                    w_sm = spot_ok(nx, ny, 0.22, 0.10, rid, vnet, loc_pads, loc_vias, loc_tr_diff)
                    if w_sm is not None:
                        cands_xy.append((math.hypot(nx - tx, ny - ty), nx, ny, w_sm))
            cands_xy.sort()
            placed_c2g3 = False
            for _, nx, ny, w_sm in cands_xy:
                p1 = route_pts_bfs(l1_end, (nx, ny), 1, 0.115, vnet, loc_pads, loc_vias, loc_tr_diff, rid)
                p16 = route_pts_bfs(l16_end, (nx, ny), 16, 0.120, vnet, loc_pads, loc_vias, loc_tr_diff, rid) if p1 else None
                if p1 and p16:
                    for seg in old_segs:
                        remove_track_entry(seg)
                    src_v, idx_v, _, _ = v_entry
                    vb["centerX"] = mm2mil(nx); vb["centerY"] = mm2mil(ny)
                    vb["holeDiameter"] = mm2mil(0.20); vb["viaDiameter"] = mm2mil(0.44)
                    hdr, _ = parse_body(idx_v)
                    set_rec(idx_v, hdr, vb)
                    for a_pt, b_pt in zip(p1[:-1], p1[1:]):
                        add_track_seg(vnet, 1, a_pt, b_pt, 0.115)
                    for a_pt, b_pt in zip(p16[:-1], p16[1:]):
                        add_track_seg(vnet, 16, a_pt, b_pt, 0.120)
                    moved.append({"prio": prio, "mode": "unblock_c2gpio3_020", "net": vnet,
                                  "from": [round(vx, 3), round(vy, 3)], "to": [nx, ny],
                                  "orig_sm": round(orig_worst, 3), "new_sm": round(w_sm, 3)})
                    placed_c2g3 = True
                    did_c2_gpio3 = True
                    break
            if not placed_c2g3:
                rem_next.append(item)
        else:
            rem_next.append(item)

    if did_c2_gpio3:
        rem_next = run_pass(rem_next, allow_shrink=True, wide_bfs=True)
    print(f"After Pass 4a (C2_GPIO3 unblock + re-try): moved={len(moved)}, remaining={len(rem_next)}")

    # 4b. General shove/reroute 1..2 blocking thin tracks for remaining jammed vias (C4_NTC, C1_NTC, C1_GPIO3)
    def shove_reroute_move(item) -> bool:
        prio, orig_worst, v_entry, dh, hh, th = item
        src, idx_or_ei, rid, vb = v_entry
        vx, vy = (vb.get("centerX") or 0) * MIL_TO_MM, (vb.get("centerY") or 0) * MIL_TO_MM
        vnet = vb.get("netName", "")
        loc_pads = [p for p in all_pads if abs(p["wx"] - vx) < 6.5 and abs(p["wy"] - vy) < 6.5]
        loc_vias = [ov for ov in cur_vias if abs((ov[3].get("centerX") or 0) * MIL_TO_MM - vx) < 5.5 and abs((ov[3].get("centerY") or 0) * MIL_TO_MM - vy) < 5.5]
        loc_tr_conn = []
        cand_diff_trs = []
        for tr in cur_tracks:
            tsrc, tidx, trid, tb = tr
            tx1, ty1 = (tb.get("startX") or 0) * MIL_TO_MM, (tb.get("startY") or 0) * MIL_TO_MM
            tx2, ty2 = (tb.get("endX") or 0) * MIL_TO_MM, (tb.get("endY") or 0) * MIL_TO_MM
            if tb.get("netName", "") == vnet:
                e1 = math.hypot(tx1 - vx, ty1 - vy) < 0.03
                e2 = math.hypot(tx2 - vx, ty2 - vy) < 0.03
                if e1 or e2:
                    loc_tr_conn.append((tsrc, tidx, trid, tb, e1, e2))
            elif min(tx1, tx2) < vx + 5.5 and max(tx1, tx2) > vx - 5.5 and min(ty1, ty2) < vy + 5.5 and max(ty1, ty2) > vy - 5.5:
                cand_diff_trs.append(tr)

        layers_needed = {}
        for _, _, _, ctb, _, _ in loc_tr_conn:
            clay = ctb.get("layerId")
            cw = (ctb.get("width") or ctb.get("lineWidth") or 4.0) * MIL_TO_MM
            layers_needed[clay] = max(layers_needed.get(clay, 0.0), cw)

        # Find pad+via-safe spots within +-2.7 mm blocked by <=2 thin (<=0.185 mm) diff-net track segments
        spot_cands = []
        for dx in [i * 0.06 for i in range(-45, 46)]:
            for dy in [j * 0.06 for j in range(-45, 46)]:
                nx, ny = round(vx + dx, 3), round(vy + dy, 3)
                if math.hypot(dx, dy) < 0.10:
                    continue
                w_sm = spot_ok(nx, ny, 0.22, 0.10, rid, vnet, loc_pads, loc_vias, [])
                if w_sm is None:
                    continue
                pt = Point(nx, ny)
                blockers = [tr for tr in cand_diff_trs if pt.distance(track_geoms[(tr[0], tr[1])]) - 0.22 < 0.115]
                if len(blockers) <= 2 and all(((btr[3].get("width") or 4.0) * MIL_TO_MM) <= 0.185 for btr in blockers):
                    spot_cands.append((len(blockers), math.hypot(dx, dy), nx, ny, w_sm, blockers))
        spot_cands.sort(key=lambda z: (z[1], z[0]))
        chosen_cands = [c for c in spot_cands if c[0] > 0][:18] + [c for c in spot_cands if c[0] == 0][:8]
        chosen_cands.sort(key=lambda z: (z[1], z[0]))

        for _, _, nx, ny, w_sm, blockers in chosen_cands:
            virt_via = ("virt", -1, rid + "_virt", {"centerX": mm2mil(nx), "centerY": mm2mil(ny), "viaDiameter": mm2mil(0.44), "holeDiameter": mm2mil(0.20), "netName": vnet})
            removed_trs = list(blockers)
            removed_keys = {(tr[0], tr[1]) for tr in removed_trs}
            temp_tr_diff = [(tr[3].get("layerId"), tr[3].get("netName", ""), track_geoms[(tr[0], tr[1])])
                            for tr in cand_diff_trs if (tr[0], tr[1]) not in removed_keys]

            # Group blockers by (net, layer) and merge consecutive segments into single polylines
            by_nl = defaultdict(list)
            for btr in blockers:
                by_nl[(btr[3].get("netName", ""), btr[3].get("layerId"))].append(btr)

            chains_to_route = []
            for (bnet, blay), segs in by_nl.items():
                bw = max(0.104, min(0.115, max((s[3].get("width") or 4.0) * MIL_TO_MM for s in segs)))
                # Build endpoint graph for segs
                pts_segs = [((s[3]["startX"] * MIL_TO_MM, s[3]["startY"] * MIL_TO_MM), (s[3]["endX"] * MIL_TO_MM, s[3]["endY"] * MIL_TO_MM)) for s in segs]
                if len(pts_segs) == 2:
                    (a1, b1), (a2, b2) = pts_segs
                    if math.hypot(b1[0] - a2[0], b1[1] - a2[1]) < 0.03:
                        chains_to_route.append((bnet, blay, bw, a1, b2))
                    elif math.hypot(b1[0] - b2[0], b1[1] - b2[1]) < 0.03:
                        chains_to_route.append((bnet, blay, bw, a1, a2))
                    elif math.hypot(a1[0] - a2[0], a1[1] - a2[1]) < 0.03:
                        chains_to_route.append((bnet, blay, bw, b1, b2))
                    elif math.hypot(a1[0] - b2[0], a1[1] - b2[1]) < 0.03:
                        chains_to_route.append((bnet, blay, bw, b1, a2))
                    else:
                        chains_to_route.append((bnet, blay, bw, a1, b1))
                        chains_to_route.append((bnet, blay, bw, a2, b2))
                else:
                    for a1, b1 in pts_segs:
                        chains_to_route.append((bnet, blay, bw, a1, b1))

            new_segs_for_blockers = []
            shove_ok = True
            for bnet, blay, bw, p_a, p_b in chains_to_route:
                # If either endpoint of chain is too close to (nx, ny), walk up to 2 adjacent segments of same (net, layer)
                for end_idx in (0, 1):
                    for _step in range(2):
                        ep = p_a if end_idx == 0 else p_b
                        if math.hypot(ep[0] - nx, ep[1] - ny) >= 0.34:
                            break
                        ext_found = None
                        for tr2 in cur_tracks:
                            if (tr2[0], tr2[1]) in removed_keys:
                                continue
                            t2b = tr2[3]
                            if t2b.get("netName") == bnet and t2b.get("layerId") == blay:
                                q1 = (t2b["startX"] * MIL_TO_MM, t2b["startY"] * MIL_TO_MM)
                                q2 = (t2b["endX"] * MIL_TO_MM, t2b["endY"] * MIL_TO_MM)
                                if math.hypot(q1[0] - ep[0], q1[1] - ep[1]) < 0.03:
                                    ext_found = (tr2, q2); break
                                if math.hypot(q2[0] - ep[0], q2[1] - ep[1]) < 0.03:
                                    ext_found = (tr2, q1); break
                        if ext_found is None:
                            break
                        tr2_e, new_ep = ext_found
                        removed_trs.append(tr2_e)
                        removed_keys.add((tr2_e[0], tr2_e[1]))
                        temp_tr_diff = [x for x in temp_tr_diff if x[2] is not track_geoms.get((tr2_e[0], tr2_e[1]))]
                        if end_idx == 0:
                            p_a = new_ep
                        else:
                            p_b = new_ep
                other_diff = [(tr[3].get("layerId"), tr[3].get("netName", ""), track_geoms[(tr[0], tr[1])])
                              for tr in cur_tracks if tr[3].get("netName", "") != bnet and (tr[0], tr[1]) not in removed_keys
                              and min(tr[3]["startX"] * MIL_TO_MM, tr[3]["endX"] * MIL_TO_MM) < nx + 4.5
                              and max(tr[3]["startX"] * MIL_TO_MM, tr[3]["endX"] * MIL_TO_MM) > nx - 4.5
                              and min(tr[3]["startY"] * MIL_TO_MM, tr[3]["endY"] * MIL_TO_MM) < ny + 4.5
                              and max(tr[3]["startY"] * MIL_TO_MM, tr[3]["endY"] * MIL_TO_MM) > ny - 4.5]
                for bnet_prev, blay_prev, u_pt, v_pt, bw_prev in new_segs_for_blockers:
                    if bnet_prev != bnet:
                        other_diff.append((blay_prev, bnet_prev, LineString([u_pt, v_pt]).buffer(bw_prev * 0.5, cap_style=1, join_style=1)))
                vias_obs = [ov for ov in loc_vias if ov[2] != rid] + [virt_via]
                rpath = route_pts_bfs(p_a, p_b, blay, bw, bnet, loc_pads, vias_obs, other_diff, "")
                if rpath is None:
                    shove_ok = False
                    break
                for u_pt, v_pt in zip(rpath[:-1], rpath[1:]):
                    new_segs_for_blockers.append((bnet, blay, u_pt, v_pt, bw))
                    if bnet != vnet:
                        temp_tr_diff.append((blay, bnet, LineString([u_pt, v_pt]).buffer(bw * 0.5, cap_style=1, join_style=1)))
            if not shove_ok:
                continue

            # Now route our target via from (vx, vy) to (nx, ny) on every required layer
            via_lpaths = {}
            for clay, cw_orig in layers_needed.items():
                cws = [cw_orig] if cw_orig <= 0.105 or cw_orig > 0.25 else [cw_orig, 0.104, 0.1025]
                rp = None
                ucw = cw_orig
                for ctry in cws:
                    rp = route_pts_bfs((vx, vy), (nx, ny), clay, ctry, vnet, loc_pads, loc_vias, temp_tr_diff, rid)
                    if rp is not None:
                        ucw = ctry
                        break
                if rp is None:
                    # Try shoving 1 L1 fence segment blocking (vx, vy)->(nx, ny) if clay==1
                    rp_fence = None
                    if clay == 1:
                        corridor_g = LineString([(vx, vy), (nx, ny)]).buffer(0.45)
                        fence_cands = [ftr for ftr in cand_diff_trs
                                       if ftr[3].get("layerId") == 1 and (ftr[0], ftr[1]) not in removed_keys
                                       and (ftr[3].get("width") or 4.0) * MIL_TO_MM <= 0.16
                                       and corridor_g.intersects(track_geoms[(ftr[0], ftr[1])])]
                        for ftr in fence_cands[:4]:
                            ftb = ftr[3]
                            fnet = ftb.get("netName", "")
                            fp_a = (ftb["startX"] * MIL_TO_MM, ftb["startY"] * MIL_TO_MM)
                            fp_b = (ftb["endX"] * MIL_TO_MM, ftb["endY"] * MIL_TO_MM)
                            # Check if removing this 1 L1 fence lets (vx, vy)->(nx, ny) pass AND fence can route around
                            sub_diff = [x for x in temp_tr_diff if x[2] is not track_geoms.get((ftr[0], ftr[1]))]
                            rp_test = route_pts_bfs((vx, vy), (nx, ny), 1, 0.103, vnet, loc_pads, loc_vias, sub_diff, rid)
                            if rp_test is not None:
                                fw = min(0.115, max(0.104, (ftb.get("width") or 4.0) * MIL_TO_MM))
                                f_other = [(tr[3].get("layerId"), tr[3].get("netName", ""), track_geoms[(tr[0], tr[1])])
                                           for tr in cur_tracks if tr[3].get("netName", "") != fnet and (tr[0], tr[1]) not in removed_keys and (tr[0], tr[1]) != (ftr[0], ftr[1])
                                           and min(tr[3]["startX"] * MIL_TO_MM, tr[3]["endX"] * MIL_TO_MM) < vx + 4.5
                                           and max(tr[3]["startX"] * MIL_TO_MM, tr[3]["endX"] * MIL_TO_MM) > vx - 4.5
                                           and min(tr[3]["startY"] * MIL_TO_MM, tr[3]["endY"] * MIL_TO_MM) < vy + 4.5
                                           and max(tr[3]["startY"] * MIL_TO_MM, tr[3]["endY"] * MIL_TO_MM) > vy - 4.5]
                                for u_pt, v_pt in zip(rp_test[:-1], rp_test[1:]):
                                    f_other.append((1, vnet, LineString([u_pt, v_pt]).buffer(0.103 * 0.5, cap_style=1, join_style=1)))
                                r_f = route_pts_bfs(fp_a, fp_b, 1, fw, fnet, loc_pads, [ov for ov in loc_vias if ov[2] != rid] + [virt_via], f_other, "")
                                if r_f is not None:
                                    removed_trs.append(ftr)
                                    removed_keys.add((ftr[0], ftr[1]))
                                    temp_tr_diff = sub_diff
                                    for u_pt, v_pt in zip(r_f[:-1], r_f[1:]):
                                        new_segs_for_blockers.append((fnet, 1, u_pt, v_pt, fw))
                                        temp_tr_diff.append((1, fnet, LineString([u_pt, v_pt]).buffer(fw * 0.5, cap_style=1, join_style=1)))
                                    rp_fence = (0.103, rp_test)
                                    break
                    if rp_fence is None:
                        via_lpaths = None
                        break
                    ucw, rp = rp_fence
                via_lpaths[clay] = (ucw, rp)
            if via_lpaths is None:
                continue

            # Commit blocker removals, rerouted blocker segments, and via move!
            for tr in removed_trs:
                remove_track_entry(tr)
            for bnet, blay, u_pt, v_pt, bw in new_segs_for_blockers:
                add_track_seg(bnet, blay, u_pt, v_pt, bw)
            apply_move(prio, orig_worst, v_entry, loc_tr_conn, ("shove", nx, ny, w_sm, math.hypot(nx - vx, ny - vy), via_lpaths), 0.20, 0.44)
            return True
        return False

    rem4 = []
    for item in rem_next:
        if not shove_reroute_move(item):
            rem4.append(item)
    print(f"After Pass 4b (shove/reroute): moved={len(moved)}, remaining={len(rem4)}", flush=True)

    unmoved = []
    for prio, orig_worst, v_entry, dh, hh, th in rem4:
        _, _, _, vb = v_entry
        vx, vy = (vb.get("centerX") or 0) * MIL_TO_MM, (vb.get("centerY") or 0) * MIL_TO_MM
        unmoved.append({"prio": prio, "net": vb.get("netName", ""), "pos": [round(vx, 3), round(vy, 3)], "orig_sm": round(orig_worst, 3),
                        "diff": [[round(x[0], 3), f"{x[1]['des']}.{x[1]['num']}({x[1]['net']})"] for x in dh[:2]],
                        "hr": [[round(x[0], 3), f"{x[1]['des']}.{x[1]['num']}"] for x in hh[:2]],
                        "tht": [[round(x[0], 3), f"{x[1]['des']}.{x[1]['num']}"] for x in th[:2]]})

    # Write updated PCB2.epcb2
    out_lines = [ln for ln in lines if ln.strip() != ""]
    active_extra = [ln for ln in extra_lines if ln.strip() != ""]
    if active_extra:
        if out_lines and not out_lines[-1].endswith("|"):
            out_lines[-1] = out_lines[-1] + "|"
        out_lines.extend(active_extra)
    if out_lines and out_lines[-1].endswith("|") and not out_lines[-1].endswith("|||"):
        out_lines[-1] = out_lines[-1][:-1]
    PCB_PATH.write_bytes("\n".join(out_lines).encode("utf-8"))

    # Sync embedded FOOTPRINT docs across P1..P5.esch2 so project footprint cache matches PCB2
    sch_fp_synced = {}
    for sch_file in sorted(SCH_DIR.glob("*.esch2")):
        orig_txt = sch_file.read_text(encoding="utf-8")
        sch_lines = orig_txt.splitlines()
        sch_fp_synced[sch_file.name] = patch_embedded_footprints(sch_lines, new_ts=1797140000000)
        new_txt = "\n".join(sch_lines) + ("\n" if orig_txt.endswith("\n") else "")
        sch_file.write_bytes(new_txt.encode("utf-8"))

    summary = {
        "dev_synced": dev_synced,
        "pcb_fp_heads_bumped": pcb_fp_stats["fp_heads_bumped"],
        "fp_L_updated": fp_L_updated,
        "fp_Q_updated": fp_Q_updated,
        "sm_embed_updated": sm_embed_updated,
        "sch_fp_synced": {k: {"heads": v["fp_heads_bumped"], "sm": v["sm_embed_updated"], "L": len(v["fp_L_updated"]), "Q": len(v["fp_Q_updated"])} for k, v in sch_fp_synced.items()},
        "pcb_pad_exp_fixed": pcb_pad_exp_fixed,
        "shifted_comps": shifted_comps,
        "track_shifted": track_shifted,
        "vias_preshaped": vias_preshaped,
        "candidates_total": len(candidates),
        "moved_count": len(moved),
        "unmoved_count": len(unmoved),
        "unmoved": unmoved,
        "moved": moved,
    }
    SUMMARY_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "moved"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
