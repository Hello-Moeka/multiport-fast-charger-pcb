import json
import pathlib

MIL_TO_MM = 0.0254
XT60_UUID = "6a38a4f3238ce992"
USB4145_UUID = "00ad96a494acf7cf"
TP5019_FP_UUID = "2215510645640a94"
TP5019_DEV_UUID = "f33271aaedfdfd09"
TP_HDR_FP_UUID = "f2c4603003698f12"
TP_HDR_DEV_UUID = "33c86810843bc5c2"

TARGETS = [
    pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\六口快充模块_v2\sch\Schematic2\P1.esch2"),
    pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\六口快充模块_v2\sch\Schematic2\P2.esch2"),
    pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\六口快充模块_v2\sch\Schematic2\P3.esch2"),
    pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\六口快充模块_v2\sch\Schematic2\P4.esch2"),
    pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\六口快充模块_v2\sch\Schematic2\P5.esch2"),
    pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\六口快充模块_v2\pcb\PCB2.epcb2"),
]


def _scale_path_max_abs(pth, limit_mil: float):
    if not isinstance(pth, list):
        return pth
    out = []
    nums = []
    for item in pth:
        if isinstance(item, (int, float)):
            nums.append(abs(float(item)))
    mx = max(nums) if nums else 1.0
    scale = (limit_mil / mx) if mx > limit_mil else 1.0
    for item in pth:
        if isinstance(item, (int, float)):
            out.append(round(float(item) * scale, 3))
        else:
            out.append(item)
    return out


def patch_file(path: pathlib.Path) -> dict:
    raw_text = path.read_text(encoding="utf-8")
    had_eof_nl = raw_text.endswith("\n")
    raw_lines = raw_text.splitlines()

    # Check if SCH_PAGE needs CANVAS injected right after DOCHEAD
    is_sch = path.suffix.lower() == ".esch2"
    out_lines = []
    cur_doc_type = None
    cur_doc_uuid = None
    xt60_pads = 0
    usb_slots = 0
    usb_shell_pads = 0
    tp_pads_patched = 0
    tp_dev_bom_fixed = 0
    prim_display_fixed = 0
    canvas_inserted = 0
    slot_widths_mm = []
    shield_pads = []

    for idx, line in enumerate(raw_lines):
        if "||" not in line:
            out_lines.append(line)
            continue
        hdr_s, pay_s = line.split("||", 1)
        has_bar = pay_s.endswith("|")
        pay_body = pay_s[:-1] if has_bar else pay_s
        if not pay_body.strip():
            out_lines.append(line)
            continue
        try:
            hdr = json.loads(hdr_s)
            pay = json.loads(pay_body)
        except Exception:
            out_lines.append(line)
            continue
        rtype = hdr.get("type")

        modified = False
        if rtype == "DOCHEAD":
            cur_doc_type = pay.get("docType")
            cur_doc_uuid = pay.get("uuid")

        if is_sch and rtype == "PRIMITIVE" and "display" not in pay:
            pay["display"] = True
            prim_display_fixed += 1
            modified = True

        if is_sch and cur_doc_type == "DEVICE" and cur_doc_uuid in (TP5019_DEV_UUID, TP_HDR_DEV_UUID) and rtype == "META":
            attrs = pay.get("attributes")
            if isinstance(attrs, dict) and attrs.get("Add into BOM") != "no":
                attrs["Add into BOM"] = "no"
                tp_dev_bom_fixed += 1
                modified = True

        if cur_doc_type == "FOOTPRINT" and cur_doc_uuid == XT60_UUID and rtype == "PAD":
            num = str(pay.get("num", ""))
            if num in ("1", "2"):
                pay["hole"]["width"] = 74.803
                pay["hole"]["height"] = 31.496
                pay["defaultPad"]["width"] = 102.362
                pay["defaultPad"]["height"] = 59.055
                xt60_pads += 1
                modified = True
            elif num in ("3", "4"):
                pay["hole"]["width"] = 114.173
                pay["hole"]["height"] = 114.173
                pay["defaultPad"]["width"] = 149.606
                pay["defaultPad"]["height"] = 149.606
                xt60_pads += 1
                modified = True

        elif cur_doc_type == "FOOTPRINT" and cur_doc_uuid == USB4145_UUID:
            if rtype == "PAD" and str(pay.get("num", "")) == "0":
                hl = pay.get("hole") or {}
                dp = pay.get("defaultPad") or {}
                if hl.get("holeType") == "SLOT":
                    dp["padType"] = "OVAL"
                    dp["width"] = 61.024   # 1.55 mm -> 0.225 mm end annular ring over 1.10 mm slot
                    dp["height"] = 45.276  # 1.15 mm -> 0.275 mm side annular ring over 0.60 mm slot
                    pay["defaultPad"] = dp
                    usb_shell_pads += 1
                    modified = True
                shield_pads.append((
                    round(float(pay["centerX"]) * MIL_TO_MM, 3),
                    round(float(pay["centerY"]) * MIL_TO_MM, 3),
                    pay.get("padAngle", 0),
                    round(float(dp.get("width", 0)) * MIL_TO_MM, 3),
                    round(float(dp.get("height", 0)) * MIL_TO_MM, 3),
                ))
            elif rtype == "FILL" and pay.get("layerId") == 12:
                pth = pay.get("path")
                if isinstance(pth, list) and len(pth) == 1 and isinstance(pth[0], list) and pth[0] and pth[0][0] != "CIRCLE":
                    sub = pth[0]
                    new_sub = []
                    ys = []
                    for i, v in enumerate(sub):
                        if isinstance(v, (int, float)) and (abs(abs(v) - 13.976) < 0.05 or abs(abs(v) - 15.748) < 0.05):
                            nv = -15.748 if v < 0 else 15.748
                            new_sub.append(nv)
                            ys.append(nv)
                        else:
                            new_sub.append(v)
                    pay["path"][0] = new_sub
                    if ys:
                        slot_w = round((max(ys) - min(ys)) * MIL_TO_MM, 3)
                        slot_widths_mm.append(slot_w)
                        usb_slots += 1
                        modified = True

        elif cur_doc_type == "FOOTPRINT" and cur_doc_uuid == TP5019_FP_UUID:
            if rtype == "PAD" and str(pay.get("num", "")) == "1":
                pay["layerId"] = 1
                pay["defaultPad"] = {"padType": "ELLIPSE", "width": 35.433, "height": 35.433}
                tp_pads_patched += 1
                modified = True
            elif rtype == "POLY":
                if pay.get("layerId") == 3:
                    # Move oversized TOP_SILK outline to COMPONENT_SHAPE and compact to 1.0x1.0mm
                    pay["layerId"] = 48
                pay["path"] = _scale_path_max_abs(pay.get("path"), 19.685)
                modified = True

        elif cur_doc_type == "FOOTPRINT" and cur_doc_uuid == TP_HDR_FP_UUID:
            if rtype == "PAD" and str(pay.get("num", "")) == "1":
                pay["layerId"] = 12
                pay["hole"] = {"holeType": "ROUND", "width": 39.37, "height": 39.37}  # 1.00 mm PTH pin-header hole
                pay["defaultPad"] = {"padType": "ELLIPSE", "width": 61.024, "height": 61.024}  # 1.55 mm pad (0.275 mm ring)
                tp_pads_patched += 1
                modified = True
            elif rtype == "POLY":
                if pay.get("layerId") == 3:
                    # Move oversized 2.54x2.54mm box silkscreen to COMPONENT_SHAPE and compact to 1.65x1.65mm
                    pay["layerId"] = 48
                pay["path"] = _scale_path_max_abs(pay.get("path"), 32.48)
                modified = True
            elif rtype == "FILL" and pay.get("layerId") == 49:
                pay["path"] = [["CIRCLE", 26.0, 26.0, 2.361]]
                modified = True

        if modified:
            new_line = hdr_s + "||" + json.dumps(pay, ensure_ascii=False, separators=(",", ":")) + ("|" if has_bar else "")
            out_lines.append(new_line)
        else:
            out_lines.append(line)

        if is_sch and rtype == "DOCHEAD" and cur_doc_type == "SCH_PAGE":
            nxt = raw_lines[idx + 1] if idx + 1 < len(raw_lines) else ""
            if '"type":"CANVAS"' not in nxt:
                out_lines.append('{"type":"CANVAS","ticket":1,"id":"CANVAS"}||{"originX":0,"originY":0}|')
                canvas_inserted += 1

    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out_lines) + ("\n" if had_eof_nl else ""))

    min_clr = None
    if shield_pads and slot_widths_mm:
        right_shields = [sp for sp in shield_pads if sp[0] > 0]
        half_slot = max(slot_widths_mm) / 2.0
        clrs = []
        for cx, cy, ang, pw, ph in right_shields:
            hy = (pw / 2.0) if (ang % 180 == 90) else (ph / 2.0)
            clrs.append(round(abs(cy) - hy - half_slot, 3))
        min_clr = min(clrs) if clrs else None

    return {
        "file": str(path),
        "xt60_pads": xt60_pads,
        "usb_slots": usb_slots,
        "usb_shell_pads": usb_shell_pads,
        "tp_pads": tp_pads_patched,
        "tp_bom_fixed": tp_dev_bom_fixed,
        "prim_display": prim_display_fixed,
        "canvas_inserted": canvas_inserted,
        "usb_slot_to_shield_clearance_mm": min_clr,
    }


def main():
    for p in TARGETS:
        res = patch_file(p)
        print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
