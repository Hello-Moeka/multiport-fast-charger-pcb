"""Rebuild e:\\OpenCode\\多口快充模块pcb设计\\v2.0.2\\project\\pcb_placed_pins.json directly from PCB2.epcb2."""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\v2.0.2")
EPCB = ROOT / "project" / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
OUT = ROOT / "project" / "pcb_placed_pins.json"
MIL_TO_MM = 0.0254


def main() -> None:
    lines = EPCB.read_text(encoding="utf-8").splitlines()
    fps: dict[str, dict] = {}
    cur_fp = None
    pcb_start = None

    for idx, ln in enumerate(lines):
        if "||" not in ln and "|" not in ln:
            continue
        p0 = ln.split("||", 1)[0] if "||" in ln else ln.split("|")[0]
        try:
            hdr = json.loads(p0)
        except Exception:
            continue
        t = hdr.get("type")
        b_raw = ln.split("||", 1)[1].rstrip("|").strip() if "||" in ln else (ln.split("|")[2] if len(ln.split("|")) > 2 else "")
        body = json.loads(b_raw) if b_raw else None
        if t == "DOCHEAD" and isinstance(body, dict):
            if body.get("docType") == "PCB":
                pcb_start = idx
                break
            if body.get("docType") == "FOOTPRINT":
                cur_fp = {"uuid": body.get("uuid", ""), "title": "", "records": {}}
                fps[cur_fp["uuid"]] = cur_fp
            else:
                cur_fp = None
        elif cur_fp is not None and isinstance(body, dict):
            if t == "META":
                cur_fp["title"] = body.get("title", "")
            oid = hdr.get("id", "")
            if oid:
                cur_fp["records"][oid] = (t, body)

    assert pcb_start is not None
    active: dict[tuple[str, str], dict] = {}
    for ln in lines[pcb_start + 1 :]:
        if "||" not in ln:
            continue
        a, b = ln.split("||", 1)
        h = json.loads(a)
        bs = b.rstrip("|").strip()
        rid = (h.get("type"), h.get("id"))
        if not bs:
            active.pop(rid, None)
        else:
            active[rid] = json.loads(bs)

    attrs: dict[str, dict] = {}
    pad_nets: dict[tuple[str, str], str] = {}
    for (t, oid), b in active.items():
        if t == "ATTR":
            attrs.setdefault(b.get("parentId", ""), {})[b.get("key")] = b.get("value")
        elif t == "PAD_NET":
            arr = json.loads(oid)
            pad_nets[(arr[1], str(arr[2]))] = b.get("padNet", "")

    placed: dict[str, dict] = {}
    for (t, oid), b in active.items():
        if t != "COMPONENT":
            continue
        des = attrs.get(oid, {}).get("Designator") or b.get("attrs", {}).get("Designator", "")
        if not des:
            continue
        fp_uuid = attrs.get(oid, {}).get("Footprint", "")
        fp = fps.get(fp_uuid, {})
        fp_title = fp.get("title", "") or b.get("attrs", {}).get("FootprintName", "")
        cx_mm = b["x"] * MIL_TO_MM
        cy_mm = b["y"] * MIL_TO_MM
        rot_c = b.get("angle", 0)
        ca, sa = math.cos(math.radians(rot_c)), math.sin(math.radians(rot_c))
        pins = []
        for _, (rt, rb) in fp.get("records", {}).items():
            if rt != "PAD":
                continue
            lx = rb["centerX"] * MIL_TO_MM
            ly = rb["centerY"] * MIL_TO_MM
            px_mm = round(cx_mm + lx * ca - ly * sa, 3)
            py_mm = round(cy_mm + lx * sa + ly * ca, 3)
            num = str(rb.get("num", ""))
            dp = rb.get("defaultPad", {})
            ptype = dp.get("padType", "RECT")
            pad_arr = [ptype, round(dp.get("width", 0), 3), round(dp.get("height", 0), 3)]
            hole_obj = rb.get("hole")
            hole_arr = [hole_obj.get("holeType", "ROUND"), round(hole_obj.get("width", 0), 3)] if hole_obj else None
            pins.append({
                "num": num,
                "net": pad_nets.get((oid, num), rb.get("netName", "")),
                "x_mm": px_mm,
                "y_mm": py_mm,
                "layer": rb.get("layerId", 1),
                "rot": (rot_c + rb.get("padAngle", 0)) % 360,
                "pad": pad_arr,
                "hole": hole_arr,
            })
        placed[des] = {
            "x_mm": round(cx_mm, 3),
            "y_mm": round(cy_mm, 3),
            "rot": rot_c,
            "layer": b.get("layerId", 1),
            "fp": fp_title,
            "pins": pins,
        }

    OUT.write_text(json.dumps(placed, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved pcb_placed_pins.json with {len(placed)} components")


if __name__ == "__main__":
    main()
