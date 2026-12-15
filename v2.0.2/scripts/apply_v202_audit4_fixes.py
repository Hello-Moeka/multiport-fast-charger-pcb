"""Apply v2.0.2 Fourth-Audit fixes to PCB2.epcb2 and P1..P5.esch2:
1. [P0-1] Restore L6_GND_THERMAL (0e33879a53a94266, layerId=2) pour polygon to match L2_GND_PLANE (ca65cc129aba1a5b, -0.500 mm inset).
2. [P0-2] Delete reversed '+' (b2297f2fd36d6194) and '-' (200dd8aab69f5747) silkscreen strings next to J1401.
3. [P0-3] Shrink L101..L401 (IND-SMD_L11.9-W11.0_APS1060) pads to 3.10x4.60 mm at centerX=+/-4.30 mm (+/-169.291 mil) so P2 right edge has +0.650 mm clearance to C106..C406 D10mm can.
4. [P1-2a] Thicken TDSON-8_L5.9-W5.2-P1.27-BL-1 silkscreen POLYs from 3.937 mil (0.10 mm) to 6.0 mil (0.1524 mm).
5. [P1-2b] Shift R105..R405 & C123..C423 +0.250 mm (X: 51.960 -> 52.210 mm) with connected tracks and C323 outside GND via, clearing Q101..Q401 & L101..L401 silkscreen overlap.
6. [P1-2c] Update board silkscreen title '6-PORT 760W FAST CHARGER V2.0.2' -> '6-PORT 620W FAST CHARGER V2.0.2'.
7. [Quote 3] Snap the 4 sub-degree track glitches to exact 0/45/90 deg.
8. [Quote 4] Shorten AUX_SW L4 detour from ~27.3 mm to 12.64 mm (3 exact 0/45/90 deg tracks).
9. [Quote 5 + P1-3] Sync F1401 (R1245.60 / C2762530), D1401 (5.0SMDJ33A BORN / C5125699), and C113..C413 (100nF CC0805KRX7R9BB104 / C49678) across PCB2.epcb2 and P1..P3.esch2.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\v2.0.2")
PROJ = ROOT / "project" / "六口快充模块_v2"
PCB_PATH = PROJ / "pcb" / "PCB2.epcb2"
SCH_DIR = PROJ / "sch" / "Schematic2"
SUMMARY_OUT = ROOT / "scripts" / "apply_v202_audit4_fixes_summary.json"

MIL_TO_MM = 0.0254
MM_TO_MIL = 1.0 / MIL_TO_MM


def mm2mil(v: float) -> float:
    return round(v * MM_TO_MIL, 3)


def make_line_rec(ticket: int, lid: str, net: str, layer_id: int, x1_mil: float, y1_mil: float, x2_mil: float, y2_mil: float, w_mil: float) -> str:
    meta = {"type": "LINE", "ticket": ticket, "id": lid}
    body = {
        "partitionId": "",
        "groupId": 0,
        "netName": net,
        "layerId": layer_id,
        "startX": round(x1_mil, 3),
        "startY": round(y1_mil, 3),
        "endX": round(x2_mil, 3),
        "endY": round(y2_mil, 3),
        "width": round(w_mil, 3),
        "locked": False,
        "zIndex": -1,
    }
    return json.dumps(meta, ensure_ascii=False, separators=(",", ":")) + "||" + json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "|\n"


def patch_device_meta(meta_body: dict, uid: str) -> bool:
    if uid == "1e5a09c858f79f39":  # F1401 -> Reomax R1245.60 / C2762530
        meta_body["title"] = "R1245.60"
        attrs = meta_body.setdefault("attributes", {})
        attrs["LCSC Part Name"] = "60A 100V"
        attrs["Supplier Part"] = "C2762530"
        attrs["Manufacturer"] = "Reomax(瑞迈)"
        attrs["Manufacturer Part"] = "R1245.60"
        attrs["Supplier Footprint"] = "SMD,12.5x4.5mm"
        attrs["Datasheet"] = "https://item.szlcsc.com/datasheet/R1245.60/2889598.html"
        attrs["Current Rating"] = "60A"
        attrs["Voltage Rating (DC)"] = "100VDC"
        attrs["Melting I2t"] = "2887"
        attrs["Interrupt Rating"] = "300A@100VDC"
        attrs["Description"] = "类型:贴片式保险丝;额定电流:60A;额定电压:100VDC;分断能力:300A@100VDC;I2t:2887;"
        return True
    if uid == "9a6f4cf77206ed83":  # D1401 -> BORN 5.0SMDJ33A / C5125699
        meta_body["title"] = "5.0SMDJ33A"
        attrs = meta_body.setdefault("attributes", {})
        attrs["LCSC Part Name"] = "单向TVS 33V截止 峰值浪涌电流：93.9A"
        attrs["Supplier Part"] = "C5125699"
        attrs["Manufacturer"] = "BORN(伯恩)"
        attrs["Manufacturer Part"] = "5.0SMDJ33A"
        attrs["Supplier Footprint"] = "DO-214AB"
        attrs["Datasheet"] = "https://www.lcsc.com/product-detail/C5125699.html"
        attrs["Reverse Stand-Off Voltage (Vrwm)"] = "33V"
        attrs["Clamping Voltage"] = "53.3V"
        attrs["Peak Pulse Current (Ipp)"] = "93.9A"
        attrs["Peak Pulse Power Dissipation (Ppp)"] = "5kW@10/1000us"
        attrs["Description"] = "类型:TVS;极性:单向;截止电压(Vrwm):33V;钳位电压:53.3V;峰值脉冲功率:5kW;"
        return True
    return False


def patch_pcb() -> dict:
    raw_lines = PCB_PATH.read_text(encoding="utf-8").splitlines(keepends=True)
    last_dh = max(i for i, l in enumerate(raw_lines) if '"DOCHEAD"' in l)

    # First pass: collect L2_GND_PLANE path, component map (id -> designator), and max ticket
    l2_gnd_path = None
    max_ticket = 273687
    comp_des_by_id: dict[str, str] = {}
    for idx in range(last_dh, len(raw_lines)):
        s = raw_lines[idx].strip()
        if not s.startswith("{") or "||" not in s:
            continue
        ms, bs = s.split("||", 1)
        m = json.loads(ms)
        max_ticket = max(max_ticket, int(m.get("ticket", 0)))
        bs_clean = bs.rstrip("|")
        if not bs_clean:
            continue
        b = json.loads(bs_clean)
        if m.get("id") == "ca65cc129aba1a5b" and m.get("type") == "POUR":
            l2_gnd_path = b["path"]
        elif m.get("type") == "ATTR" and b.get("key") == "Designator" and b.get("parentId"):
            comp_des_by_id[b["parentId"]] = b.get("value", "")

    assert l2_gnd_path is not None, "L2_GND_PLANE ca65cc129aba1a5b not found!"

    shift_refs = {"R105", "R205", "R305", "R405", "C123", "C223", "C323", "C423"}
    c113_refs = {"C113", "C213", "C313", "C413"}
    shift_comp_ids = {cid for cid, des in comp_des_by_id.items() if des in shift_refs}
    c113_comp_ids = {cid for cid, des in comp_des_by_id.items() if des in c113_refs}

    aux_sw_del_ids = {
        "c57ea8bebdcb90bb", "0e793fe8450ac6fe", "4c6eda26b130d2be", "772ffa443d45b7e9",
        "1281965e7802a06b", "v202oct_ln_0335", "v202oct_ln_0336", "v202oct_ln_0602", "v202oct_ln_0603"
    }
    sw_stub_ids = {"110d63660d227f37", "a17d544daded99c1", "7ff19a7f7557e637", "947704c1e4fbd67e"}
    sw_split_ids = {
        "dab50063f145da58", "34b2fe7066912656",
        "4ebff0643afb1388", "8894235ce05c8ba0",
        "8521294c167f9c32", "150f542778ac55c8",
        "2f6a479194442056", "5c1e404006a63a6e",
    }
    snub_line_ids = {"7580e90992a1ef56", "0c9001be1dd16b9c", "c3eac2c643f3e05a", "be01ec76c90c0481"}
    old_5196_mil = mm2mil(51.960)
    new_5221_mil = mm2mil(52.210)
    new_5265_mil = mm2mil(52.650)

    stats = {
        "l6_pour_restored": 0,
        "deleted_j1401_stray_polarity": 0,
        "l101_pad_updated": 0,
        "tdson8_silk_thickened": 0,
        "title_updated": 0,
        "c123_r105_shifted": 0,
        "c123_r105_lines_updated": 0,
        "c323_via_shifted": 0,
        "non_oct_fixed": 0,
        "aux_sw_deleted": 0,
        "aux_sw_added": 0,
        "c113_comp_updated": 0,
        "device_meta_updated": 0,
    }

    cur_dt = None
    cur_uid = None
    cur_title = None
    out_lines: list[str] = []
    in_aux_insert_done = False

    for idx, raw in enumerate(raw_lines):
        s = raw.strip()
        if not s.startswith("{") or "||" not in s:
            out_lines.append(raw)
            continue
        ms, bs = s.split("||", 1)
        bs_clean = bs.rstrip("|")
        m = json.loads(ms)
        t = m.get("type")
        mid = m.get("id")

        if not bs_clean:
            out_lines.append(raw)
            continue
        b = json.loads(bs_clean)

        if t == "DOCHEAD":
            cur_dt = b.get("docType")
            cur_uid = b.get("uuid")
            cur_title = None
            out_lines.append(raw)
            continue

        if t == "META":
            if cur_dt == "FOOTPRINT":
                cur_title = b.get("title")
            elif cur_dt == "DEVICE" and cur_uid in ("1e5a09c858f79f39", "9a6f4cf77206ed83"):
                if patch_device_meta(b, cur_uid):
                    stats["device_meta_updated"] += 1
                    out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                    continue
            out_lines.append(raw)
            continue

        # Embedded Footprint fixes
        if idx < last_dh and cur_dt == "FOOTPRINT":
            if cur_title == "IND-SMD_L11.9-W11.0_APS1060" and t == "PAD":
                num = str(b.get("num", ""))
                if num in ("1", "2"):
                    b["centerX"] = -169.291 if num == "1" else 169.291
                    b["defaultPad"]["width"] = 122.047
                    b["defaultPad"]["height"] = 181.102
                    stats["l101_pad_updated"] += 1
                    out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                    continue
            elif cur_title == "TDSON-8_L5.9-W5.2-P1.27-BL-1" and t == "POLY" and b.get("layerId") == 3:
                if float(b.get("width", 0)) < 6.0:
                    b["width"] = 6.0
                    stats["tdson8_silk_thickened"] += 1
                    out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                    continue
            out_lines.append(raw)
            continue

        # Main PCB entities
        if idx >= last_dh:
            # 1. Restore L6_BOT pour
            if t == "POUR" and mid == "0e33879a53a94266":
                b["path"] = l2_gnd_path
                stats["l6_pour_restored"] += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue

            # 2. Tombstone stray reversed +/- next to J1401
            if t == "STRING" and mid in ("b2297f2fd36d6194", "200dd8aab69f5747"):
                stats["deleted_j1401_stray_polarity"] += 1
                out_lines.append(ms + "|||\n")
                continue

            # 3. Title 760W -> 620W
            if t == "STRING" and mid == "v202silk_title":
                b["text"] = "6-PORT 620W FAST CHARGER V2.0.2"
                stats["title_updated"] += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue

            # 4. Shift R105..R405, C123..C423 +0.250 mm
            if t == "COMPONENT" and mid in shift_comp_ids:
                b["x"] = new_5221_mil
                stats["c123_r105_shifted"] += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue

            # 5. Update C113..C413 COMPONENT -> C49678 (ca9d2a31bd4f3fc9)
            if t == "COMPONENT" and mid in c113_comp_ids:
                attrs = b.get("attrs", {})
                for k in ("LCSC Part Name", "Supplier Part", "Manufacturer", "Manufacturer Part"):
                    attrs.pop(k, None)
                attrs["DeviceName"] = json.dumps({"name": "CC0805KRX7R9BB104", "source": "", "uuid": "ca9d2a31bd4f3fc9"}, separators=(",", ":"))
                b["attrs"] = attrs
                stats["c113_comp_updated"] += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue

            if t == "ATTR" and b.get("parentId") in c113_comp_ids and b.get("key") == "Device":
                b["value"] = "ca9d2a31bd4f3fc9"
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue

            # 6. Move C323 outside GND via +0.250 mm
            if t == "VIA" and mid == "4e9ae22ebd388207":
                b["centerX"] = mm2mil(53.412)
                stats["c323_via_shifted"] += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue

            # 7. Delete long AUX_SW L4 segments and replace after last deleted one
            if t == "LINE" and mid in aux_sw_del_ids:
                stats["aux_sw_deleted"] += 1
                out_lines.append(ms + "|||\n")
                continue

            # 8. Update C*_SW, C*_SNUB, C*23 GND lines for +0.250 mm shift
            if t == "LINE" and mid in sw_stub_ids:
                b["startX"] = new_5221_mil
                b["endX"] = new_5221_mil
                stats["c123_r105_lines_updated"] += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue

            if t == "LINE" and mid in sw_split_ids:
                if abs(b["startX"] - old_5196_mil) < 0.5:
                    b["startX"] = new_5221_mil
                if abs(b["endX"] - old_5196_mil) < 0.5:
                    b["endX"] = new_5221_mil
                stats["c123_r105_lines_updated"] += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue

            if t == "LINE" and mid in snub_line_ids:
                b["startX"] = new_5221_mil
                b["endX"] = new_5221_mil
                stats["c123_r105_lines_updated"] += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue

            # C123, C223, C423 GND 45-deg links: (52.210, y_pad) -> (52.650, y_pad - 0.440) -> (52.650, y_pad - 0.700)
            if t == "LINE" and mid in ("v202oct_ln_0552", "v202oct_ln_0554", "v202oct_ln_0556"):
                y_pad_mm = b["startY"] * MIL_TO_MM
                b["startX"] = new_5221_mil
                b["endX"] = new_5265_mil
                b["endY"] = mm2mil(y_pad_mm - 0.440)
                stats["c123_r105_lines_updated"] += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue

            if t == "LINE" and mid in ("v202oct_ln_0553", "v202oct_ln_0555", "v202oct_ln_0557"):
                y_end_mm = b["endY"] * MIL_TO_MM
                b["startX"] = new_5265_mil
                b["startY"] = mm2mil(y_end_mm + 0.260)  # since y_end = y_pad - 0.700, y_pad - 0.440 = y_end + 0.260
                b["endX"] = new_5265_mil
                stats["c123_r105_lines_updated"] += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue

            # C323 GND track 75ec74389b61597d: connect (52.210, 58.050) -> (51.960, 58.050) directly to VIP a75c433f51321a0d
            if t == "LINE" and mid == "75ec74389b61597d":
                b["startX"] = new_5221_mil
                b["endX"] = old_5196_mil
                b["startY"] = mm2mil(58.050)
                b["endY"] = mm2mil(58.050)
                stats["c123_r105_lines_updated"] += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue

            # 9. Fix the 4 sub-degree non-octilinear glitches
            if t == "LINE" and mid == "0daac25d0acc8f3d":
                b["endY"] = 1625.19  # dx=-0.40, dy=-0.40 => exact 45 deg
                stats["non_oct_fixed"] += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue
            if t == "LINE" and mid == "v202fix_ntc2_0118":
                b["startX"] = 1562.55  # dx=-2.71, dy=+2.71 => exact 45 deg
                stats["non_oct_fixed"] += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue
            if t == "LINE" and mid == "db174f31b454f3f3":
                b["endY"] = b["startY"]  # exact 0 deg
                stats["non_oct_fixed"] += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue
            if t == "LINE" and mid == "c9b0f70f049c5d65":
                b["endY"] = b["startY"]  # exact 0 deg
                stats["non_oct_fixed"] += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue

        out_lines.append(raw)

    # Append 3 new short AUX_SW L4 segments right before the end (before PANELIZE / end of PCB)
    # Wait: let's insert them right after bbc3f71dd891a19c (which is in the main PCB LINE block)
    new_aux_recs = [
        make_line_rec(max_ticket + 1, "v202a4_auxsw_01", "AUX_SW", 17, 414.760, 611.300, 154.570, 611.300, 9.843),
        make_line_rec(max_ticket + 2, "v202a4_auxsw_02", "AUX_SW", 17, 154.570, 611.300, 84.570, 681.300, 9.843),
        make_line_rec(max_ticket + 3, "v202a4_auxsw_03", "AUX_SW", 17, 84.570, 681.300, 84.570, 819.800, 9.843),
    ]
    final_lines: list[str] = []
    for line in out_lines:
        final_lines.append(line)
        if not in_aux_insert_done and '"id":"bbc3f71dd891a19c"' in line:
            final_lines.extend(new_aux_recs)
            stats["aux_sw_added"] = len(new_aux_recs)
            in_aux_insert_done = True

    assert in_aux_insert_done, "Could not find bbc3f71dd891a19c insertion point!"
    PCB_PATH.write_text("".join(final_lines), encoding="utf-8")
    return stats


def patch_schematics() -> dict:
    stats = {
        "p1_device_meta_updated": 0,
        "p2_p3_c113_updated": 0,
        "p2_p3_notes_updated": 0,
    }

    # 1. Patch P1.esch2 DEVICE METAs (F1401, D1401)
    p1_path = SCH_DIR / "P1.esch2"
    p1_lines = p1_path.read_text(encoding="utf-8").splitlines(keepends=True)
    cur_dt = cur_uid = None
    p1_out = []
    for raw in p1_lines:
        s = raw.strip()
        if s.startswith("{") and "||" in s:
            ms, bs = s.split("||", 1)
            bs_clean = bs.rstrip("|")
            if bs_clean:
                m = json.loads(ms)
                b = json.loads(bs_clean)
                if m.get("type") == "DOCHEAD":
                    cur_dt = b.get("docType")
                    cur_uid = b.get("uuid")
                elif m.get("type") == "META" and cur_dt == "DEVICE" and cur_uid in ("1e5a09c858f79f39", "9a6f4cf77206ed83"):
                    if patch_device_meta(b, cur_uid):
                        stats["p1_device_meta_updated"] += 1
                        p1_out.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                        continue
        p1_out.append(raw)
    p1_path.write_text("".join(p1_out), encoding="utf-8")

    # 2. Patch P2.esch2 (C113, C213) and P3.esch2 (C313, C413) -> CC0805KRX7R9BB104 (ca9d2a31bd4f3fc9 / C49678)
    # In .esch2 SCH_PAGE, a COMPONENT is immediately followed by its ATTR lines (until next non-ATTR or COMPONENT).
    clear_keys = {
        "LCSC Part Name", "Supplier Part", "Manufacturer", "Manufacturer Part",
        "Supplier Footprint", "JLCPCB Part Class", "Datasheet", "Supplier",
        "3D Model", "3D Model Title", "3D Model Transform", "Value",
        "Tolerance", "Voltage Rating", "Temperature Coefficient", "Name", "Description"
    }
    target_c = {"C113", "C213", "C313", "C413"}
    for fn in ("P2.esch2", "P3.esch2"):
        sp = SCH_DIR / fn
        lines = sp.read_text(encoding="utf-8").splitlines(keepends=True)
        # Group sequential COMPONENT + ATTR blocks in SCH_PAGE
        blocks = []
        cur_block = None
        cur_dt = None
        for idx, raw in enumerate(lines):
            s = raw.strip()
            if s.startswith("{") and "||" in s:
                ms, bs = s.split("||", 1)
                bs_clean = bs.rstrip("|")
                m = json.loads(ms)
                t = m.get("type")
                if t == "DOCHEAD" and bs_clean:
                    cur_dt = json.loads(bs_clean).get("docType")
                if cur_dt == "SCH_PAGE":
                    if t == "COMPONENT":
                        cur_block = [idx]
                        blocks.append(cur_block)
                        continue
                    elif t == "ATTR" and cur_block is not None:
                        cur_block.append(idx)
                        continue
                    else:
                        cur_block = None
            else:
                cur_block = None

        # Identify blocks whose Designator is in target_c
        replace_map: dict[int, str] = {}
        for blk in blocks:
            des = None
            for idx in blk[1:]:
                s = lines[idx].strip()
                ms, bs = s.split("||", 1)
                bs_clean = bs.rstrip("|")
                if not bs_clean:
                    continue
                b = json.loads(bs_clean)
                if b.get("key") == "Designator":
                    des = b.get("value")
                    break
            if des in target_c:
                stats["p2_p3_c113_updated"] += 1
                # Update COMPONENT line
                c_idx = blk[0]
                cms, cbs = lines[c_idx].strip().split("||", 1)
                cb = json.loads(cbs.rstrip("|"))
                cb["partId"] = "CC0805KRX7R9BB104.1"
                attrs = cb.get("attrs", {})
                attrs["DeviceName"] = None
                cb["attrs"] = attrs
                replace_map[c_idx] = cms + "||" + json.dumps(cb, ensure_ascii=False, separators=(",", ":")) + "|\n"
                # Update ATTR lines
                for a_idx in blk[1:]:
                    ams, abs_s = lines[a_idx].strip().split("||", 1)
                    abs_clean = abs_s.rstrip("|")
                    if not abs_clean:
                        continue
                    ab = json.loads(abs_clean)
                    k = ab.get("key")
                    if k == "Symbol":
                        ab["value"] = "d602586b8cf23727"
                    elif k == "Device":
                        ab["value"] = "ca9d2a31bd4f3fc9"
                    elif k in clear_keys:
                        ab["value"] = None
                    else:
                        continue
                    replace_map[a_idx] = ams + "||" + json.dumps(ab, ensure_ascii=False, separators=(",", ":")) + "|\n"

        # Update top-of-sheet TEXT note in P2/P3
        for idx, raw in enumerate(lines):
            if idx in replace_map:
                continue
            if "Ck11/Ck13升级10uF/16V X7R" in raw:
                ms, bs = raw.strip().split("||", 1)
                tb = json.loads(bs.rstrip("|"))
                tb["value"] = tb["value"].replace(
                    "Ck11/Ck13升级10uF/16V X7R(C408142)",
                    "Ck11升级10uF/16V X7R(C380347)，Ck13统一为100nF/50V X7R(C49678)"
                )
                replace_map[idx] = ms + "||" + json.dumps(tb, ensure_ascii=False, separators=(",", ":")) + "|\n"
                stats["p2_p3_notes_updated"] += 1
            elif "10uF/16V X7R(C380347)" in raw and "Ck11/Ck13" in raw:
                ms, bs = raw.strip().split("||", 1)
                tb = json.loads(bs.rstrip("|"))
                tb["value"] = tb["value"].replace(
                    "Ck11/Ck13升级10uF/16V X7R(C380347)",
                    "Ck11升级10uF/16V X7R(C380347)，Ck13统一为100nF/50V X7R(C49678)"
                )
                replace_map[idx] = ms + "||" + json.dumps(tb, ensure_ascii=False, separators=(",", ":")) + "|\n"
                stats["p2_p3_notes_updated"] += 1

        new_lines = [replace_map.get(i, lines[i]) for i in range(len(lines))]
        sp.write_text("".join(new_lines), encoding="utf-8")

    return stats


def main():
    pcb_stats = patch_pcb()
    sch_stats = patch_schematics()
    res = {"pcb": pcb_stats, "sch": sch_stats}
    SUMMARY_OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
