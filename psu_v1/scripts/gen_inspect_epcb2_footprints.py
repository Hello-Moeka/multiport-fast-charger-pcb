#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Inspect exact footprints, local body shapes, and pad offsets from PCB2.epcb2."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import audit_psu_v1_safety_drc as audit  # read-only import of parser helpers

EPCB = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v1\project\高压功率板_850W_v1\pcb\PCB2.epcb2")
OUT = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v1\project\pcb_footprint_catalog.json")

MIL_TO_MM = 0.0254


def main():
    dec = json.JSONDecoder()
    lines = EPCB.read_text(encoding="utf-8").splitlines()
    docs = []
    cur = None
    for ln in lines:
        if "||" not in ln:
            continue
        h_str, b_str = ln.split("||", 1)
        bs = b_str.strip()
        h = json.loads(h_str)
        if h.get("type") == "DOCHEAD":
            if cur is not None:
                docs.append(cur)
            cur = {"head": dec.raw_decode(bs)[0], "recs": {}}
        elif cur is not None:
            rid = (h.get("type"), h.get("id"))
            if not bs or bs == "|":
                cur["recs"].pop(rid, None)
            else:
                cur["recs"][rid] = (h, dec.raw_decode(bs)[0])
    if cur is not None:
        docs.append(cur)

    footprints = {}
    pcb_doc = None
    for d in docs:
        dt = d["head"].get("docType")
        uid = d["head"].get("uuid")
        if dt == "FOOTPRINT":
            footprints[uid] = d["recs"]
        elif dt == "PCB":
            pcb_doc = d["recs"]

    attrs_by_parent = {}
    raw_comps = {}
    pad_nets_by_num = {}
    for (t, rid), (_, b) in pcb_doc.items():
        if not isinstance(b, dict):
            continue
        if t == "COMPONENT":
            raw_comps[rid] = b
        elif t == "ATTR":
            pid = b.get("parentId")
            if pid:
                attrs_by_parent.setdefault(pid, {})[b.get("key")] = b.get("value")
        elif t == "PAD_NET":
            parts = json.loads(rid)
            comp_id, pnum = str(parts[1]), str(parts[2])
            pad_nets_by_num[(comp_id, pnum)] = str(b.get("padNet", "") or "").strip()

    fp_summary = {}
    comp_map = {}

    for cid in raw_comps:
        at = attrs_by_parent.get(cid, {})
        des = str(at.get("Designator", "")).strip()
        fp_uid = str(at.get("Footprint", "")).strip()
        fp_recs = footprints.get(fp_uid, {})
        title = ""
        pads_local = []
        body_geoms = []
        silk_geoms = []
        has_tht = False
        has_smd = False

        for (ft, fid), (_, fb) in fp_recs.items():
            if not isinstance(fb, dict):
                continue
            if ft == "META":
                title = str(fb.get("title", ""))
            elif ft == "PAD":
                pnum = str(fb.get("num", ""))
                lx = float(fb.get("centerX", 0.0)) * MIL_TO_MM
                ly = float(fb.get("centerY", 0.0)) * MIL_TO_MM
                flay = int(fb.get("layerId", 1))
                hole = fb.get("hole") or {}
                hw = float(hole.get("width", fb.get("holeDiameter", 0.0)) or 0.0) * MIL_TO_MM
                hh = float(hole.get("height", hw / MIL_TO_MM) or 0.0) * MIL_TO_MM
                is_tht = (flay == 12) or (hw > 0.01) or (hh > 0.01)
                if is_tht:
                    has_tht = True
                else:
                    has_smd = True
                dp = fb.get("defaultPad") or {"padType": "RECT", "width": 40, "height": 40}
                pw = float(dp.get("width", 40)) * MIL_TO_MM
                ph = float(dp.get("height", pw / MIL_TO_MM)) * MIL_TO_MM
                pang = float(fb.get("padAngle", 0.0)) + float(fb.get("relativeAngle", 0.0))
                pgeom = audit.make_pad_polygon(lx, ly, dp, pang)
                pads_local.append({
                    "num": pnum,
                    "dx": round(lx, 3),
                    "dy": round(ly, 3),
                    "w": round(pw, 3),
                    "h": round(ph, 3),
                    "ang": round(pang, 1),
                    "hole_w": round(hw, 3),
                    "hole_h": round(hh, 3),
                    "is_tht": is_tht,
                    "layer": flay,
                    "geom": pgeom,
                })
            elif ft in ("POLY", "FILL", "RECT"):
                flay = int(fb.get("layerId", 0))
                if flay in (48, 3, 4):
                    local_pts = []
                    if ft == "RECT":
                        x1, y1 = float(fb.get("dotX1", 0.0)) * MIL_TO_MM, float(fb.get("dotY1", 0.0)) * MIL_TO_MM
                        x2, y2 = float(fb.get("dotX2", 0.0)) * MIL_TO_MM, float(fb.get("dotY2", 0.0)) * MIL_TO_MM
                        local_pts = [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)]
                    else:
                        pf = fb.get("path")
                        if pf:
                            sp0 = pf[0] if isinstance(pf[0], list) else pf
                            local_pts = audit.subpath_to_points(sp0, MIL_TO_MM)
                    if len(local_pts) >= 3:
                        from shapely.geometry import Polygon
                        g = Polygon(local_pts).buffer(0)
                        if not g.is_empty and g.area > 0.05:
                            if flay == 48:
                                body_geoms.append(g)
                            else:
                                silk_geoms.append(g)

        from shapely.ops import unary_union
        from shapely.geometry import Point
        if body_geoms:
            bpoly = unary_union(body_geoms).convex_hull
            bsrc = "L48"
        elif silk_geoms:
            bpoly = unary_union(silk_geoms).convex_hull
            bsrc = "SILK"
        elif pads_local:
            bpoly = unary_union([p["geom"] for p in pads_local]).envelope
            bsrc = "PADS"
        else:
            bpoly = Point(0, 0).buffer(0.5)
            bsrc = "EMPTY"

        bx0, by0, bx1, by1 = bpoly.bounds
        mtype = "THT" if has_tht else ("SMD" if has_smd else "MECH")

        if fp_uid not in fp_summary:
            fp_summary[fp_uid] = {
                "fp_uid": fp_uid,
                "title": title,
                "mount_type": mtype,
                "body_src": bsrc,
                "bbox_local_mm": [round(bx0, 3), round(by0, 3), round(bx1, 3), round(by1, 3)],
                "size_mm": [round(bx1 - bx0, 3), round(by1 - by0, 3)],
                "designators": [],
                "pads": [{k: v for k, v in p.items() if k != "geom"} for p in pads_local],
            }
        fp_summary[fp_uid]["designators"].append(des)
        comp_map[des] = {
            "cid": cid,
            "fp_uid": fp_uid,
            "title": title,
            "mount_type": mtype,
            "pad_nets": {p["num"]: pad_nets_by_num.get((cid, p["num"]), "") for p in pads_local},
        }

    for v in fp_summary.values():
        v["designators"].sort()

    out_data = {
        "total_components": len(comp_map),
        "tht_count": sum(1 for c in comp_map.values() if c["mount_type"] == "THT"),
        "smd_count": sum(1 for c in comp_map.values() if c["mount_type"] == "SMD"),
        "footprints": fp_summary,
        "components": comp_map,
    }
    OUT.write_text(json.dumps(out_data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Total={out_data['total_components']} (THT={out_data['tht_count']}, SMD={out_data['smd_count']}), Unique Footprints={len(fp_summary)}")
    for uid, f in sorted(fp_summary.items(), key=lambda kv: (kv[1]["mount_type"], kv[1]["title"])):
        print(f"  [{f['mount_type']}] {f['title']:42s} size={f['size_mm']} bbox={f['bbox_local_mm']} src={f['body_src']} cnt={len(f['designators'])} ex={f['designators'][:4]}")


if __name__ == "__main__":
    main()
