import collections
import json
import math
import pathlib

EPCB2_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\六口快充模块_v2\pcb\PCB2.epcb2")
OUT_JSON = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\pcb_footprint_audit.json")
MIL_TO_MM = 0.0254


def parse_records(path: pathlib.Path):
    recs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if "||" not in line:
            continue
        hdr_s, pay_s = line.split("||", 1)
        pay_s = pay_s.rstrip("|")
        if not pay_s.strip():
            continue
        try:
            recs.append((json.loads(hdr_s), json.loads(pay_s)))
        except Exception:
            continue
    return recs


def extract_path_pts(path_obj):
    pts = []
    if not isinstance(path_obj, list):
        return pts
    # Nested list (e.g. FILL)
    if path_obj and isinstance(path_obj[0], list):
        for sub in path_obj:
            pts.extend(extract_path_pts(sub))
        return pts
    if path_obj and path_obj[0] == "CIRCLE" and len(path_obj) >= 4:
        cx, cy, r = float(path_obj[1]), float(path_obj[2]), float(path_obj[3])
        pts.extend([(cx - r, cy - r), (cx + r, cy + r)])
        return pts
    # Flat coordinate stream with string commands ("L", "R", "ARC", etc.)
    nums = []
    i = 0
    while i < len(path_obj):
        v = path_obj[i]
        if isinstance(v, (int, float)):
            nums.append(float(v))
            if len(nums) == 2:
                pts.append((nums[0], nums[1]))
                nums.clear()
        elif isinstance(v, str) and v in ("CIRCLE", "ELLIPSE"):
            nums.clear()
        i += 1
    return pts


def pad_bbox_mil(p):
    cx = float(p.get("centerX", 0))
    cy = float(p.get("centerY", 0))
    dp = p.get("defaultPad") or {}
    w = float(dp.get("width", 0))
    h = float(dp.get("height", 0))
    ang = math.radians(float(p.get("padAngle", 0)) + float(p.get("relativeAngle", 0)))
    hw, hh = w / 2.0, h / 2.0
    dx = abs(hw * math.cos(ang)) + abs(hh * math.sin(ang))
    dy = abs(hw * math.sin(ang)) + abs(hh * math.cos(ang))
    return (cx - dx, cy - dy, cx + dx, cy + dy)


def main():
    recs = parse_records(EPCB2_PATH)
    docs = []
    cur = None
    for hdr, pay in recs:
        if hdr.get("type") == "DOCHEAD":
            if cur is not None:
                docs.append(cur)
            cur = {"head": pay, "items": []}
        elif cur is not None:
            cur["items"].append((hdr, pay))
    if cur is not None:
        docs.append(cur)

    footprints = {}
    devices = {}
    pcb_doc = None
    for d in docs:
        dt = d["head"].get("docType")
        uid = d["head"].get("uuid")
        if dt == "FOOTPRINT":
            footprints[uid] = d
        elif dt == "DEVICE":
            devices[uid] = d
        elif dt == "PCB":
            pcb_doc = d

    # Verify unit
    unit = None
    for hdr, pay in pcb_doc["items"]:
        if hdr.get("type") == "CANVAS":
            unit = pay.get("unit")
            break
    assert unit == "mil", f"Unexpected PCB2 CANVAS unit: {unit}"

    # Parse PCB components & attrs & nets
    comps = {}
    nets = set()
    pad_nets = collections.defaultdict(list)
    for hdr, pay in pcb_doc["items"]:
        t = hdr.get("type")
        if t == "COMPONENT":
            cid = hdr["id"]
            comps[cid] = {
                "id": cid,
                "layerId": pay.get("layerId"),
                "x_mm": round(float(pay.get("x", 0)) * MIL_TO_MM, 3),
                "y_mm": round(float(pay.get("y", 0)) * MIL_TO_MM, 3),
                "angle": pay.get("angle", 0),
                "attrs": {},
                "raw_attrs": pay.get("attrs", {}),
            }
        elif t == "ATTR":
            pid = pay.get("parentId")
            if pid in comps:
                comps[pid]["attrs"][pay.get("key")] = pay.get("value")
        elif t == "NET":
            nname = pay.get("netName") or pay.get("name") or (hdr.get("id") if isinstance(hdr.get("id"), str) else "")
            if nname:
                nets.add(nname)
        elif t == "PAD_NET":
            pnet = pay.get("padNet", "")
            if pnet:
                nets.add(pnet)
            try:
                arr = json.loads(hdr["id"])
                if isinstance(arr, list) and len(arr) >= 3:
                    pad_nets[arr[1]].append((arr[2], pnet))
            except Exception:
                pass

    # Group components by footprint UUID
    by_fp = collections.defaultdict(list)
    by_des = {}
    for cid, c in comps.items():
        des = c["attrs"].get("Designator", "")
        fp_uid = c["attrs"].get("Footprint", "")
        dev_uid = c["attrs"].get("Device", "")
        c["designator"] = des
        c["footprint_uuid"] = fp_uid
        c["device_uuid"] = dev_uid
        by_fp[fp_uid].append(des)
        by_des[des] = c

    fp_audit = {}
    for fp_uid, des_list in by_fp.items():
        fp_doc = footprints.get(fp_uid)
        if not fp_doc:
            fp_audit[fp_uid] = {"error": "FOOTPRINT_NOT_FOUND", "designators": sorted(des_list)}
            continue
        title = ""
        pads = []
        holes = []
        nonpad_cutouts = []
        all_pts = []
        pad_pts = []
        cy_pts = []
        silk_pts = []
        for hdr, pay in fp_doc["items"]:
            t = hdr.get("type")
            if t == "META":
                title = pay.get("title", "")
            elif t == "PAD":
                x0, y0, x1, y1 = pad_bbox_mil(pay)
                all_pts.extend([(x0, y0), (x1, y1)])
                pad_pts.extend([(x0, y0), (x1, y1)])
                dp = pay.get("defaultPad") or {}
                h = pay.get("hole")
                pad_rec = {
                    "num": pay.get("num"),
                    "layerId": pay.get("layerId"),
                    "x_mm": round(float(pay.get("centerX", 0)) * MIL_TO_MM, 3),
                    "y_mm": round(float(pay.get("centerY", 0)) * MIL_TO_MM, 3),
                    "angle": pay.get("padAngle", 0),
                    "plated": pay.get("plated", True),
                    "pad_w_mm": round(float(dp.get("width", 0)) * MIL_TO_MM, 3),
                    "pad_h_mm": round(float(dp.get("height", 0)) * MIL_TO_MM, 3),
                }
                if h:
                    hw = round(float(h.get("width", 0)) * MIL_TO_MM, 3)
                    hh = round(float(h.get("height", 0)) * MIL_TO_MM, 3)
                    if hw > 0 or hh > 0:
                        pad_rec["holeType"] = h.get("holeType")
                        pad_rec["hole_w_mm"] = hw
                        pad_rec["hole_h_mm"] = hh
                        holes.append(pad_rec)
                pads.append(pad_rec)
            elif t in ("POLY", "FILL"):
                lid = pay.get("layerId")
                pts = extract_path_pts(pay.get("path"))
                # Ignore 3D/pin origin dots on layer 13/49 if tiny, keep geometry on copper/silk/assy/outline/courtyard
                if lid in (1, 2, 3, 4, 9, 10, 11, 12, 14, 48):
                    all_pts.extend(pts)
                if lid == 48:
                    cy_pts.extend(pts)
                if lid in (3, 4):
                    silk_pts.extend(pts)
                if lid in (11, 12, 14, 47) and t == "POLY":
                    path_v = pay.get("path")
                    if isinstance(path_v, list) and path_v and path_v[0] == "CIRCLE":
                        nonpad_cutouts.append({
                            "layerId": lid,
                            "type": "CIRCLE",
                            "cx_mm": round(float(path_v[1]) * MIL_TO_MM, 3),
                            "cy_mm": round(float(path_v[2]) * MIL_TO_MM, 3),
                            "diam_mm": round(float(path_v[3]) * 2.0 * MIL_TO_MM, 3),
                        })
                    elif pts:
                        xs = [p[0] for p in pts]
                        ys = [p[1] for p in pts]
                        nonpad_cutouts.append({
                            "layerId": lid,
                            "type": "POLY",
                            "w_mm": round((max(xs) - min(xs)) * MIL_TO_MM, 3),
                            "h_mm": round((max(ys) - min(ys)) * MIL_TO_MM, 3),
                        })
            elif t == "RECT":
                lid = pay.get("layerId")
                pts = [(float(pay["dotX1"]), float(pay["dotY1"])), (float(pay["dotX2"]), float(pay["dotY2"]))]
                if lid in (1, 2, 3, 4, 9, 10, 11, 12, 14, 48):
                    all_pts.extend(pts)
                if lid == 48:
                    cy_pts.extend(pts)
            elif t == "CIRCLE":
                lid = pay.get("layerId")
                cx, cy, r = float(pay["centerX"]), float(pay["centerY"]), float(pay["radius"])
                pts = [(cx - r, cy - r), (cx + r, cy + r)]
                if lid in (1, 2, 3, 4, 9, 10, 11, 12, 14, 48):
                    all_pts.extend(pts)
                if lid in (11, 12, 14, 47):
                    nonpad_cutouts.append({
                        "layerId": lid,
                        "type": "CIRCLE_ELEM",
                        "cx_mm": round(cx * MIL_TO_MM, 3),
                        "cy_mm": round(cy * MIL_TO_MM, 3),
                        "diam_mm": round(2.0 * r * MIL_TO_MM, 3),
                    })

        def bbox_size(pts_list):
            if not pts_list:
                return None
            xs = [p[0] for p in pts_list]
            ys = [p[1] for p in pts_list]
            return {
                "min_x_mm": round(min(xs) * MIL_TO_MM, 3),
                "max_x_mm": round(max(xs) * MIL_TO_MM, 3),
                "min_y_mm": round(min(ys) * MIL_TO_MM, 3),
                "max_y_mm": round(max(ys) * MIL_TO_MM, 3),
                "w_mm": round((max(xs) - min(xs)) * MIL_TO_MM, 3),
                "h_mm": round((max(ys) - min(ys)) * MIL_TO_MM, 3),
            }

        fp_audit[fp_uid] = {
            "title": title,
            "count": len(des_list),
            "sample_des": sorted(des_list)[:6],
            "pad_count": len(pads),
            "hole_count": len(holes),
            "outer_bbox_mm": bbox_size(all_pts),
            "courtyard_bbox_mm": bbox_size(cy_pts),
            "pad_bbox_mm": bbox_size(pad_pts),
            "largest_pad_mm": max([(p["pad_w_mm"], p["pad_h_mm"], p["num"]) for p in pads], key=lambda x: x[0] * x[1]) if pads else None,
            "holes": holes,
            "nonpad_cutouts": nonpad_cutouts,
        }

    result = {
        "unit": unit,
        "comp_count": len(comps),
        "net_count": len(nets),
        "nets": sorted(nets),
        "unique_footprints": len(fp_audit),
        "footprints": fp_audit,
    }
    OUT_JSON.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"PCB2 unit={unit}, components={len(comps)}, named_nets={len(nets)}, unique_footprints={len(fp_audit)}")
    print("\n=== ALL UNIQUE FOOTPRINTS ===")
    for uid, info in sorted(fp_audit.items(), key=lambda kv: (-kv[1]["count"], kv[1].get("title", ""))):
        ob = info.get("outer_bbox_mm") or {}
        cy = info.get("courtyard_bbox_mm") or {}
        sz = f"{ob.get('w_mm', '?')}x{ob.get('h_mm', '?')}mm"
        cysz = f"{cy.get('w_mm', '-')}x{cy.get('h_mm', '-')}mm" if cy else "-"
        print(f"qty={info['count']:2d} | {info['title']:38s} | outer={sz:15s} | cy={cysz:15s} | pads={info['pad_count']:2d} | holes={info['hole_count']} | ex={info['sample_des'][:3]}")

    spotlight = ["J101", "J501", "J1401", "J701", "C101", "C1404", "L101", "L501", "L701", "Q101", "Q103", "U101", "U501", "U701", "F1401", "F801", "D1401", "R101"]
    print("\n=== SPOTLIGHT FOOTPRINT & DRILL DETAILS ===")
    for des in spotlight:
        c = by_des.get(des)
        if not c:
            print(f"{des}: MISSING!")
            continue
        info = fp_audit[c["footprint_uuid"]]
        ob = info["outer_bbox_mm"] or {}
        cy = info["courtyard_bbox_mm"] or {}
        print(f"{des:6s} -> {info['title']} | outer={ob.get('w_mm')}x{ob.get('h_mm')}mm | cy={cy.get('w_mm','-')}x{cy.get('h_mm','-')}mm | maxPad={info['largest_pad_mm']}")
        for h in info["holes"]:
            print(f"    HOLE num={h['num']!r} plated={h['plated']} type={h['holeType']} hole={h['hole_w_mm']}x{h['hole_h_mm']}mm pad={h['pad_w_mm']}x{h['pad_h_mm']}mm @ ({h['x_mm']}, {h['y_mm']}) ang={h['angle']}")
        for nc in info["nonpad_cutouts"]:
            print(f"    CUTOUT: {nc}")


if __name__ == "__main__":
    main()
