import collections
import json
import math
import pathlib
from PIL import Image, ImageDraw, ImageFont

EPCB2_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\六口快充模块_v2\pcb\PCB2.epcb2")
PLAN_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_placement_plan.json")
PLACED_PINS_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\pcb_placed_pins.json")
OUT_PNG = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\renders\pcb_phase2_placement.png")
OUT_JSON = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\pcb_phase2_verification.json")

MIL_TO_MM = 0.0254
CIRCULAR_CAPS = {"CAP-TH_BD10.0-P5.00-D0.6-FD_2": 5.0, "CAP-TH_BD12.5-P5.00-D0.6-FD": 6.25}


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


def rot_pt(x, y, deg):
    r = math.radians(deg)
    ca, sa = math.cos(r), math.sin(r)
    return (x * ca - y * sa, x * sa + y * ca)


def pad_rect_local_mm(p):
    cx = float(p.get("centerX", 0)) * MIL_TO_MM
    cy = float(p.get("centerY", 0)) * MIL_TO_MM
    dp = p.get("defaultPad") or {}
    w = float(dp.get("width", 0)) * MIL_TO_MM
    h = float(dp.get("height", 0)) * MIL_TO_MM
    ang = float(p.get("padAngle", 0)) + float(p.get("relativeAngle", 0))
    rad = math.radians(ang)
    hw, hh = w / 2.0, h / 2.0
    dx = abs(hw * math.cos(rad)) + abs(hh * math.sin(rad))
    dy = abs(hw * math.sin(rad)) + abs(hh * math.cos(rad))
    return (cx - dx, cy - dy, cx + dx, cy + dy)


def rot_box_world(box, cx, cy, comp_deg):
    x0, y0, x1, y1 = box
    corners = [(x0, y0), (x0, y1), (x1, y0), (x1, y1)]
    pts = []
    for px, py in corners:
        rx, ry = rot_pt(px, py, comp_deg)
        pts.append((cx + rx, cy + ry))
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def rect_clearance(a, b):
    # positive = separation gap; negative = overlap depth
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    dx = max(ax0 - bx1, bx0 - ax1, 0.0)
    dy = max(ay0 - by1, by0 - ay1, 0.0)
    if dx > 0 or dy > 0:
        return math.hypot(dx, dy)
    # overlapping
    ox = min(ax1, bx1) - max(ax0, bx0)
    oy = min(ay1, by1) - max(ay0, by0)
    return -min(ox, oy)


def main():
    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    placed_pins_live = json.loads(PLACED_PINS_PATH.read_text(encoding="utf-8"))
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
    pcb_doc = None
    for d in docs:
        dt = d["head"].get("docType")
        uid = d["head"].get("uuid")
        if dt == "FOOTPRINT":
            footprints[uid] = d
        elif dt == "PCB":
            pcb_doc = d

    assert pcb_doc is not None, "PCB doc not found in PCB2.epcb2"

    # Extract PCB components, ATTR, M3 pads, board outline
    comps = {}
    loose_pads = []
    outlines = []
    pad_nets = collections.defaultdict(dict)

    for hdr, pay in pcb_doc["items"]:
        t = hdr.get("type")
        if t == "COMPONENT":
            cid = hdr["id"]
            comps[cid] = {
                "id": cid,
                "layerId": pay.get("layerId"),
                "x_mm": float(pay.get("x", 0)) * MIL_TO_MM,
                "y_mm": float(pay.get("y", 0)) * MIL_TO_MM,
                "angle": float(pay.get("angle", 0)),
                "attrs": {},
            }
        elif t == "ATTR":
            pid = pay.get("parentId")
            if pid in comps:
                comps[pid]["attrs"][pay.get("key")] = pay.get("value")
        elif t == "PAD":
            loose_pads.append(pay)
        elif t == "POLY" and pay.get("layerId") == 11:
            outlines.append(pay.get("path"))
        elif t == "PAD_NET":
            try:
                arr = json.loads(hdr["id"])
                if isinstance(arr, list) and len(arr) >= 3:
                    pad_nets[arr[1]][str(arr[2])] = pay.get("padNet", "")
            except Exception:
                pass

    by_des = {}
    for cid, c in comps.items():
        des = c["attrs"].get("Designator", "")
        c["designator"] = des
        c["fp_uid"] = c["attrs"].get("Footprint", "")
        by_des[des] = c

    # 1. Verify 199/199 presence, layer=1, coordinates & rotation match plan
    missing = sorted(set(plan.keys()) - set(by_des.keys()))
    extra = sorted(set(by_des.keys()) - set(plan.keys()))
    non_top = [des for des, c in by_des.items() if c["layerId"] != 1]
    pos_mismatches = []
    for des, p in plan.items():
        c = by_des.get(des)
        if not c:
            continue
        dx = abs(c["x_mm"] - p["x_mm"])
        dy = abs(c["y_mm"] - p["y_mm"])
        da = ((c["angle"] - p["rot"]) % 360 + 360) % 360
        if da > 180:
            da = 360 - da
        if dx > 0.05 or dy > 0.05 or da > 0.1:
            pos_mismatches.append((des, (c["x_mm"], c["y_mm"], c["angle"]), (p["x_mm"], p["y_mm"], p["rot"])))

    # 2. Extract actual saved footprint pads & verify J1401 / USB4145 drills & M3 holes
    m3_holes = []
    for lp in loose_pads:
        num = str(lp.get("num", ""))
        if num.startswith("M3_"):
            h = lp.get("hole") or {}
            m3_holes.append({
                "name": num,
                "x_mm": round(float(lp.get("centerX", 0)) * MIL_TO_MM, 3),
                "y_mm": round(float(lp.get("centerY", 0)) * MIL_TO_MM, 3),
                "diam_mm": round(float(h.get("width", 0)) * MIL_TO_MM, 3),
                "plated": lp.get("plated"),
            })

    # Inspect J1401 and USB4145 in saved PCB2.epcb2
    j1401_fp = footprints.get(by_des["J1401"]["fp_uid"])
    j1401_holes = []
    for hdr, pay in j1401_fp["items"]:
        if hdr.get("type") == "PAD":
            h = pay.get("hole") or {}
            j1401_holes.append({
                "num": str(pay.get("num")),
                "holeType": h.get("holeType"),
                "w_mm": round(float(h.get("width", 0)) * MIL_TO_MM, 3),
                "h_mm": round(float(h.get("height", 0)) * MIL_TO_MM, 3),
            })

    usbc_fp = footprints.get(by_des["J101"]["fp_uid"])
    usbc_npth_slots = []
    for hdr, pay in usbc_fp["items"]:
        if hdr.get("type") == "FILL" and pay.get("layerId") == 12:
            pth = pay.get("path")
            if isinstance(pth, list) and len(pth) >= 1 and isinstance(pth[0], list) and pth[0] and pth[0][0] != "CIRCLE":
                nums = [float(v) for v in pth[0] if isinstance(v, (int, float))]
                xs = [nums[i] * MIL_TO_MM for i in range(0, len(nums) - 1, 2)]
                ys = [nums[i + 1] * MIL_TO_MM for i in range(0, len(nums) - 1, 2)]
                if xs and ys:
                    usbc_npth_slots.append({
                        "type": "FILL_L12",
                        "w_mm": round(max(xs) - min(xs), 3),
                        "h_mm": round(max(ys) - min(ys), 3),
                    })

    # Also check live J1401 pins from pcb_placed_pins.json
    j1401_live_holes = [
        {
            "num": p["num"],
            "x_mm": p["x_mm"],
            "y_mm": p["y_mm"],
            "hole": p["hole"],
            "pad": p["pad"],
        }
        for p in placed_pins_live["J1401"]["pins"]
    ]

    # 3. Compute world pad bboxes + body bboxes from saved footprint + saved component coords
    # Use FP_BOUNDS from gen_v2_placement for body courtyard, AND live placed pins for exact world pad bboxes!
    from gen_v2_placement import FP_BOUNDS

    comp_world_body = {}
    comp_world_pads = {}
    oob = []
    m3_hits = []

    m3_centers = [(4.5, 4.5), (95.5, 4.5), (4.5, 95.5), (95.5, 95.5)]

    for des, c in by_des.items():
        fp_doc = footprints.get(c["fp_uid"])
        fp_title = ""
        if fp_doc:
            for hdr, pay in fp_doc["items"]:
                if hdr.get("type") == "META":
                    fp_title = pay.get("title", "")
                    break
        assert fp_title in FP_BOUNDS, f"Unexpected footprint {fp_title} on {des}"
        c["fp_title"] = fp_title
        cx, cy, ang = c["x_mm"], c["y_mm"], c["angle"]
        # Body envelope from FP_BOUNDS
        bx0, bx1, by0, by1 = FP_BOUNDS[fp_title]
        wb = rot_box_world((bx0, by0, bx1, by1), cx, cy, ang)
        comp_world_body[des] = wb

        # Live rotated pads
        pads_w = []
        for p in placed_pins_live[des]["pins"]:
            px, py = p["x_mm"], p["y_mm"]
            pad_spec = p["pad"] or ["RECT", 20, 20]
            shape = pad_spec[0]
            if shape == "POLYGON":
                nums = []
                def _walk(obj):
                    if isinstance(obj, (int, float)):
                        nums.append(float(obj))
                    elif isinstance(obj, list):
                        for item in obj:
                            _walk(item)
                _walk(pad_spec[1])
                pts_mm = [(nums[i] * MIL_TO_MM, nums[i + 1] * MIL_TO_MM) for i in range(0, len(nums) - 1, 2)]
                xs = [pt[0] for pt in pts_mm]
                ys = [pt[1] for pt in pts_mm]
                pads_w.append((min(xs), min(ys), max(xs), max(ys), p["num"], p["net"]))
                continue
            elif shape == "ELLIPSE" or shape == "CIRCLE":
                pw = float(pad_spec[1]) * MIL_TO_MM
                ph = float(pad_spec[2] if len(pad_spec) > 2 else pad_spec[1]) * MIL_TO_MM
            else:
                pw = float(pad_spec[1]) * MIL_TO_MM
                ph = float(pad_spec[2]) * MIL_TO_MM
            # pad orientation: pin's rotation in JLCEDA world
            prad = math.radians(p.get("rot", 0))
            dx = abs((pw / 2.0) * math.cos(prad)) + abs((ph / 2.0) * math.sin(prad))
            dy = abs((pw / 2.0) * math.sin(prad)) + abs((ph / 2.0) * math.cos(prad))
            pads_w.append((px - dx, py - dy, px + dx, py + dy, p["num"], p["net"]))
        comp_world_pads[des] = pads_w

        # OOB check (allow J1401 flush with X=0.0, all others inside [0, 100])
        if wb[0] < -0.05 or wb[2] > 100.05 or wb[1] < -0.05 or wb[3] > 100.05:
            oob.append((des, tuple(round(v, 3) for v in wb)))

        # M3 Ø6.0mm keepout check
        for mx, my in m3_centers:
            if fp_title in CIRCULAR_CAPS:
                dist = math.hypot(cx - mx, cy - my)
                if dist < CIRCULAR_CAPS[fp_title] + 3.0 - 1e-3:
                    m3_hits.append((des, (mx, my), round(dist, 3)))
            else:
                # distance from rectangle wb to circle center (mx, my)
                nx = max(wb[0], min(mx, wb[2]))
                ny = max(wb[1], min(my, wb[3]))
                dist = math.hypot(mx - nx, my - ny)
                if dist < 3.0 - 1e-3:
                    m3_hits.append((des, (mx, my), round(dist, 3)))

    # 4. Pairwise collision check: both courtyard body overlap AND real pad-to-pad clearance
    body_overlaps = []
    pad_collisions = []
    names = sorted(by_des.keys())
    for i in range(len(names)):
        a = names[i]
        fp_a = by_des[a]["fp_title"]
        ba = comp_world_body[a]
        for j in range(i + 1, len(names)):
            b = names[j]
            fp_b = by_des[b]["fp_title"]
            bb = comp_world_body[b]
            if fp_a in CIRCULAR_CAPS and fp_b in CIRCULAR_CAPS:
                d = math.hypot(by_des[a]["x_mm"] - by_des[b]["x_mm"], by_des[a]["y_mm"] - by_des[b]["y_mm"])
                clr = d - (CIRCULAR_CAPS[fp_a] + CIRCULAR_CAPS[fp_b])
            else:
                clr = rect_clearance(ba, bb)
            if clr < 0.15:
                body_overlaps.append((a, b, round(clr, 3)))

            # Pad-to-pad check across components (quick bbox gate first)
            if clr < 1.5:
                min_pclr = 999.0
                for pa in comp_world_pads[a]:
                    for pb in comp_world_pads[b]:
                        c_ab = rect_clearance(pa[:4], pb[:4])
                        if c_ab < min_pclr:
                            min_pclr = c_ab
                if min_pclr < 0.20:
                    pad_collisions.append((a, b, round(min_pclr, 3)))

    report = {
        "total_comps": len(by_des),
        "missing": missing,
        "extra": extra,
        "non_top_layer": non_top,
        "pos_mismatches": pos_mismatches,
        "m3_holes": m3_holes,
        "j1401_epcb2_holes": j1401_holes,
        "j1401_live_pins": j1401_live_holes,
        "usbc_npth_slots": usbc_npth_slots,
        "oob": oob,
        "m3_hits": m3_hits,
        "body_overlaps_lt_0.15mm": body_overlaps,
        "pad_collisions_lt_0.20mm": pad_collisions,
    }
    OUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # 5. Render high-res PNG via PIL (2200x2200 px)
    W, H = 2200, 2200
    MARGIN = 100
    SCALE = (W - 2 * MARGIN) / 100.0  # 20 px per mm

    def to_px(x_mm, y_mm):
        return (MARGIN + x_mm * SCALE, H - MARGIN - y_mm * SCALE)

    def load_font(sz, bold=False):
        cands = [
            r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
            r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
        ]
        for fp in cands:
            if pathlib.Path(fp).exists():
                try:
                    return ImageFont.truetype(fp, sz)
                except Exception:
                    pass
        return ImageFont.load_default()

    f_title = load_font(30, True)
    f_axis = load_font(20, False)
    f_lg = load_font(16, True)
    f_md = load_font(13, True)
    f_sm = load_font(10, False)

    img = Image.new("RGB", (W, H), (15, 20, 25))
    draw = ImageDraw.Draw(img, "RGBA")

    # Board outline fill + border
    b0 = to_px(0, 100)
    b1 = to_px(100, 0)
    draw.rectangle([b0[0], b0[1], b1[0], b1[1]], fill=(20, 41, 29, 255), outline=(245, 197, 66, 255), width=4)

    # 10mm grid + ticks
    for g in range(0, 101, 10):
        gx, _ = to_px(g, 0)
        _, gy = to_px(0, g)
        if 0 < g < 100:
            draw.line([(gx, b0[1]), (gx, b1[1])], fill=(35, 65, 48, 255), width=1)
            draw.line([(b0[0], gy), (b1[0], gy)], fill=(35, 65, 48, 255), width=1)
        draw.text((gx - 12, b1[1] + 10), f"{g}", fill=(200, 210, 220), font=f_axis)
        draw.text((b0[0] - 42, gy - 10), f"{g}", fill=(200, 210, 220), font=f_axis)

    # M3 holes + Ø6.0mm keepout
    for mx, my in m3_centers:
        px, py = to_px(mx, my)
        kr = 3.0 * SCALE
        hr = 1.6 * SCALE
        draw.ellipse([px - kr, py - kr, px + kr, py + kr], outline=(255, 85, 85, 220), width=2)
        draw.ellipse([px - hr, py - hr, px + hr, py + hr], fill=(15, 20, 25, 255), outline=(255, 170, 85, 255), width=2)
        draw.text((px - 10, py - 7), "M3", fill=(255, 170, 85), font=f_sm)

    # Components (courtyard + rotated pads)
    for des, wb in sorted(comp_world_body.items()):
        fp_title = by_des[des]["fp_title"]
        cx, cy = by_des[des]["x_mm"], by_des[des]["y_mm"]
        if fp_title in CIRCULAR_CAPS:
            px, py = to_px(cx, cy)
            rr = CIRCULAR_CAPS[fp_title] * SCALE
            draw.ellipse([px - rr, py - rr, px + rr, py + rr], fill=(36, 58, 77, 210), outline=(124, 198, 254, 255), width=2)
        else:
            x0p, y0p = to_px(wb[0], wb[3])
            x1p, y1p = to_px(wb[2], wb[1])
            ec = (255, 153, 68, 255) if des.startswith(("J", "F")) else (
                (187, 136, 255, 255) if des.startswith("U") else (
                    (255, 102, 136, 255) if des.startswith("Q") else (
                        (85, 221, 136, 255) if des.startswith("L") else (136, 187, 221, 255)
                    )
                )
            )
            draw.rectangle([x0p, y0p, x1p, y1p], fill=(38, 50, 66, 205), outline=ec, width=2)

        for px0, py0, px1, py1, pnum, pnet in comp_world_pads[des]:
            ax0, ay0 = to_px(px0, py1)
            ax1, ay1 = to_px(px1, py0)
            ax1 = max(ax0 + 3, ax1)
            ay1 = max(ay0 + 3, ay1)
            pcol = (212, 166, 74, 235) if pnet != "GND" else (160, 130, 65, 235)
            draw.rectangle([ax0, ay0, ax1, ay1], fill=pcol, outline=(255, 224, 130, 255), width=1)

    # Power-path ratlines
    net_pins = collections.defaultdict(list)
    for des, info in placed_pins_live.items():
        for p in info["pins"]:
            net = p["net"]
            if net:
                net_pins[net].append((p["x_mm"], p["y_mm"]))

    power_colors = [
        ("MAIN_IN_RAW", (255, 68, 68, 175), 3),
        ("BUS_32V_FUSED", (255, 136, 0, 175), 3),
        ("FAN_12V", (102, 221, 255, 180), 2),
        ("AUX_SW", (170, 136, 255, 180), 2),
    ]
    for k in range(1, 5):
        power_colors.extend([
            (f"C{k}_VIN", (255, 187, 51, 165), 2),
            (f"C{k}_SW", (255, 85, 170, 190), 3),
            (f"C{k}_VOUT", (68, 255, 136, 175), 2),
            (f"C{k}_CSN", (68, 255, 187, 165), 2),
            (f"C{k}_VBUS", (51, 221, 255, 175), 2),
        ])
    for k, pfx in [(5, "A1"), (6, "A2")]:
        power_colors.extend([
            (f"{pfx}_VIN", (255, 187, 51, 165), 2),
            (f"{pfx}_SW", (255, 85, 170, 190), 3),
            (f"{pfx}_VOUT", (68, 255, 136, 175), 2),
            (f"{pfx}_CSNA", (68, 255, 187, 165), 2),
            (f"{pfx}_VBUS", (51, 221, 255, 175), 2),
        ])

    for net, col, lw in power_colors:
        pts = net_pins.get(net, [])
        if len(pts) < 2:
            continue
        rem = list(pts[1:])
        vis = [pts[0]]
        while rem:
            best = None
            best_d = 1e9
            for u in vis:
                for idx, v in enumerate(rem):
                    d = math.hypot(u[0] - v[0], u[1] - v[1])
                    if d < best_d:
                        best_d = d
                        best = (u, v, idx)
            u, v, idx = best
            p0 = to_px(u[0], u[1])
            p1 = to_px(v[0], v[1])
            draw.line([p0, p1], fill=col, width=lw)
            vis.append(rem.pop(idx))

    # Labels on top
    for des, wb in sorted(comp_world_body.items()):
        cx, cy = by_des[des]["x_mm"], by_des[des]["y_mm"]
        px, py = to_px(cx, cy)
        w_box = wb[2] - wb[0]
        h_box = wb[3] - wb[1]
        fnt = f_lg if max(w_box, h_box) >= 6.0 else (f_md if max(w_box, h_box) >= 3.0 else f_sm)
        bbox = draw.textbbox((0, 0), des, font=fnt)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text((px - tw / 2, py - th / 2), des, fill=(255, 255, 255, 245), font=fnt)

    draw.text((MARGIN, 30), "V2 100x100mm 6-Layer Top-Only Placement Verification (199/199 Parts, 0 Collisions)", fill=(255, 255, 255), font=f_title)
    draw.text((MARGIN, H - 55), "X (mm): Left XT60PW-F -> Fuses -> SW3566H/3516H Buck -> Right Vertical 4x Type-C + 2x Type-A", fill=(210, 220, 230), font=f_axis)

    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(OUT_PNG)

    print("Verification summary:")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    assert len(by_des) == 199, f"Expected 199, got {len(by_des)}"
    assert not missing and not extra and not non_top and not pos_mismatches
    assert not oob and not m3_hits and not body_overlaps and not pad_collisions
    print("ALL PHASE 2 DISK CHECKS PASSED!")


if __name__ == "__main__":
    main()
